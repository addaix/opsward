"""Tests for opsward.cards: finding, validating, fingerprinting and acknowledging cards."""

import json

import pytest

from opsward.cards import (
    SCHEMA_KEYWORDS,
    _SCHEMA_PATH,
    ack_card,
    card_files,
    card_status,
    cards_for_source,
    fingerprint,
    find_card,
    load_card,
    source_fingerprint,
    statuses,
    svg_path,
    validate_card,
)
from opsward.svgcard import RENDER_VERSION

SKILL_MD = """---
name: demo
description: Do the demo thing when asked.
---

# demo

Some prose.

## 1. First step

More prose.
"""


def _card(**over):
    card = {
        "card": 1,
        "kind": "skill",
        "name": "demo",
        "tagline": "Do the demo thing.",
        "fires_when": ["asked for a demo"],
        "steps": [{"label": "One", "detail": "first"}, {"label": "Two"}],
        "returns": ["a demo"],
        "sources": ["SKILL.md"],
    }
    card.update(over)
    return card


@pytest.fixture
def skill_dir(tmp_path):
    (tmp_path / ".git").mkdir()
    d = tmp_path / "skills" / "demo"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(SKILL_MD)
    (d / "card.json").write_text(json.dumps(_card()))
    return d


def test_card_files_finds_skill_and_sibling_cards(skill_dir, tmp_path):
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "x.md").write_text("# x")
    (agents / "x.card.json").write_text(json.dumps(_card(name="x", sources=["x.md"])))
    found = {p.name for p in card_files(tmp_path / "skills", agents)}
    assert found == {"card.json", "x.card.json"}
    assert find_card("x", tmp_path / "skills", agents).name == "x.card.json"
    assert svg_path(agents / "x.card.json").name == "x.card.svg"


def test_validate_reports_schema_breaks():
    assert validate_card(_card()) == []
    problems = validate_card(_card(kind="tool", tagline="x" * 200, extra=1))
    assert any("kind" in p for p in problems)
    assert any("characters" in p for p in problems)
    assert any("unknown field 'extra'" in p for p in problems)


def test_lifecycle_unreviewed_fresh_stale(skill_dir):
    card = load_card(skill_dir / "card.json")
    assert card_status(card).state == "unreviewed"
    ack_card(card, today="2026-12-04")
    assert svg_path(card["_path"]).is_file()
    card = load_card(skill_dir / "card.json")
    assert card["reviewed"]["date"] == "2026-12-04"
    assert card_status(card).state == "fresh"

    # Prose edits do not flag the card ...
    md = skill_dir / "SKILL.md"
    md.write_text(SKILL_MD.replace("More prose.", "Better prose, fixed typo."))
    assert card_status(card).state == "fresh"
    # ... a new step does, and so does a new trigger in the description.
    md.write_text(SKILL_MD + "\n## 2. Second step\n")
    assert card_status(card).state == "stale"
    md.write_text(SKILL_MD.replace("when asked", "when asked or told"))
    assert card_status(card).state == "stale"


def test_headings_inside_code_fences_do_not_count(skill_dir):
    card = load_card(skill_dir / "card.json")
    before = fingerprint(card)
    md = skill_dir / "SKILL.md"
    md.write_text(SKILL_MD + "\n```bash\n# a shell comment\n```\n")
    assert fingerprint(card) == before


def test_python_source_fingerprints_its_docstring(tmp_path):
    (tmp_path / ".git").mkdir()
    hook = tmp_path / "h.py"
    hook.write_text('"""Block X."""\nx = 1\n')
    (tmp_path / "h.card.json").write_text(
        json.dumps(_card(kind="hook", name="h", sources=["h.py"]))
    )
    card = ack_card(load_card(tmp_path / "h.card.json"))
    hook.write_text('"""Block X."""\nx = 2\n')
    assert card_status(card).state == "fresh"
    hook.write_text('"""Block X and Y."""\nx = 2\n')
    assert card_status(card).state == "stale"


def test_unrendered_rerender_and_missing_source(skill_dir):
    card = ack_card(load_card(skill_dir / "card.json"))
    assert card_status(card).state == "fresh"
    svg = svg_path(card["_path"])
    svg.write_text("<svg/>")
    assert card_status(card).state == "unrendered"
    ack_card(card)
    old = svg.read_text().replace(
        f" render {RENDER_VERSION} -->", f" render {RENDER_VERSION - 1} -->"
    )
    assert old != svg.read_text()
    svg.write_text(old)
    st = card_status(card)
    assert st.state == "re-render" and not st.failing
    (skill_dir / "SKILL.md").unlink()
    assert card_status(card).state == "missing-source"


def test_sources_must_stay_in_the_repository(skill_dir, tmp_path):
    card = load_card(skill_dir / "card.json")
    card["sources"] = ["../../../outside.md"]
    (tmp_path.parent / "outside.md").write_text("# x")
    assert card_status(card).state == "missing-source"
    with pytest.raises(ValueError):
        ack_card(card)


def test_broken_cards_are_invalid_not_crashes(tmp_path):
    for i, body in enumerate(["[1, 2]", "not json", '{"name": null}', '{"card": true}']):
        p = tmp_path / f"x{i}.card.json"
        p.write_text(body)
        card = load_card(p)
        assert card_status(card).state == "invalid"
        with pytest.raises(ValueError):
            ack_card(card)
        assert p.read_text() == body  # untouched


def test_control_characters_are_invalid():
    assert any("control" in p for p in validate_card(_card(tagline="a\x01b")))
    assert validate_card(_card(name="abc\n"))  # fullmatch, not match


def test_duplicate_names(skill_dir, tmp_path):
    other = tmp_path / "agents"
    other.mkdir()
    (other / "demo.md").write_text("# d")
    (other / "demo.card.json").write_text(json.dumps(_card(sources=["demo.md"])))
    cards = [load_card(p) for p in card_files(tmp_path)]
    assert {s.state for s in statuses(cards)} == {"duplicate-name"}
    with pytest.raises(LookupError):
        find_card("demo", tmp_path)


def test_ack_is_atomic_and_refuses_unencodable(skill_dir):
    p = skill_dir / "card.json"
    before = p.read_text()
    card = load_card(p)
    card["tagline"] = "a\ud800"
    with pytest.raises(ValueError):
        ack_card(card)
    assert p.read_text() == before


def test_fingerprint_reads_yaml_and_markdown_variants():
    fp = source_fingerprint
    assert fp("a.md", "---\ndescription: >-\n  Do X\n  now.\n---\n") == "Do X now."
    assert fp("a.md", '---\ndescription: "Do X."\n---\n') == "Do X."
    assert fp("a.md", "\ufeff---\ndescription: Do X.\n---\n") == "Do X."
    assert fp("a.md", "Title\n=====\n\nbody") == "\nTitle"
    assert fp("a.md", "```\n~~~\n# not\n```\n# yes") == "\n# yes"
    assert fp("a.md", "a\r\n# h\r\n") == "\n# h"


def test_fingerprint_is_algorithm_tagged(skill_dir):
    card = ack_card(load_card(skill_dir / "card.json"))
    assert card["reviewed"]["fingerprint"].startswith("fp1:")
    card["reviewed"]["fingerprint"] = "fp0:abc"
    st = card_status(card)
    assert st.state == "re-ack" and not st.failing


def test_schema_uses_only_supported_keywords():
    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                yield key
                if key == "properties":
                    for sub in value.values():
                        yield from walk(sub)
                else:
                    yield from walk(value)
        elif isinstance(node, list):
            for item in node:
                yield from walk(item)

    used = set(walk(json.loads(_SCHEMA_PATH.read_text())))
    assert used <= SCHEMA_KEYWORDS, used - SCHEMA_KEYWORDS


def test_cards_for_source(skill_dir, tmp_path):
    found = list(cards_for_source(skill_dir / "SKILL.md", tmp_path / "skills"))
    assert [c["name"] for c in found] == ["demo"]
