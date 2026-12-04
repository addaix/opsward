"""Tests for opsward.cards: finding, validating, fingerprinting and acknowledging cards."""

import json

import pytest

from opsward.cards import (
    ack_card,
    card_files,
    card_status,
    cards_for_source,
    fingerprint,
    find_card,
    load_card,
    render_card_file,
    svg_path,
    validate_card,
)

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


def test_missing_source_and_unrendered(skill_dir):
    card = ack_card(load_card(skill_dir / "card.json"))
    assert card_status(card, render=lambda c: "<svg/>").state == "unrendered"
    render_card_file(card, render=lambda c: "<svg/>")
    assert card_status(card, render=lambda c: "<svg/>").state == "fresh"
    (skill_dir / "SKILL.md").unlink()
    assert card_status(card).state == "missing-source"


def test_cards_for_source(skill_dir, tmp_path):
    found = list(cards_for_source(skill_dir / "SKILL.md", tmp_path / "skills"))
    assert [c["name"] for c in found] == ["demo"]
