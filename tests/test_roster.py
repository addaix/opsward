"""``opsward roster``: roster.yaml from metadata.equerry (opsward#82, part 1)."""

import shutil
from pathlib import Path

import pytest

from opsward import roster as r

FIXTURE = Path(__file__).parent / "fixtures" / "roster_project"


@pytest.fixture
def project(tmp_path):
    dest = tmp_path / "p"
    shutil.copytree(FIXTURE, dest)
    return dest


def _skill(project, name, equerry):
    d = project / ".claude" / "skills" / name
    d.mkdir(parents=True, exist_ok=True)
    meta = f"metadata:\n  equerry: {equerry}\n" if equerry is not None else ""
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: x\n{meta}---\nbody\n")


def test_entries_are_derived_sorted_and_typed(project):
    items, problems = r.entries(project)
    assert problems == []
    assert [e["id"] for e in items] == ["legal/counsel", "legal/ip-check"]
    ip = items[1]
    assert ip["kind"] == "skill" and ip["class"] == "mechanic" and ip["version"] == "2"
    assert ip["where"] == ".claude/skills/ip-check/SKILL.md" and ip["sources"] == ["a", "b"]
    assert items[0]["kind"] == "subagent" and items[0]["version"] == "1"


def test_a_primitive_without_the_key_is_not_on_the_roster(project):
    _skill(project, "plain", None)
    assert [e["id"] for e in r.entries(project)[0]] == ["legal/counsel", "legal/ip-check"]


@pytest.mark.parametrize(
    "bad, fragment",
    [
        ("{team: legal}", "missing 'class'"),
        ("{team: legal, class: wizard, origin: human, version: 1, status: active}", "class 'wizard'"),
        ("{team: Legal Team, class: fleet, origin: human, version: 1, status: active}", "team 'Legal Team'"),
        ("{team: 2legal, class: fleet, origin: human, version: 1, status: active}", "a letter first"),
        ("{team: legal, class: fleet, origin: human, version: 1, status: active, colour: red}", "unknown key 'colour'"),
        ("just text", "must be a map"),
        ("{team: legal, class: fleet", "must be a map"),
    ],
)
def test_a_malformed_declaration_is_a_problem_naming_the_file(project, bad, fragment):
    _skill(project, "broken", bad)
    items, problems = r.entries(project)
    assert any(".claude/skills/broken/SKILL.md" in p and fragment in p for p in problems)
    assert "legal/broken" not in [e["id"] for e in items]


def test_duplicate_ids_are_a_problem(project):
    _skill(project, "counsel", "{team: legal, class: fleet, origin: human, version: 1, status: active}")
    assert any("duplicate id 'legal/counsel'" in p for p in r.entries(project)[1])


def test_check_follows_the_file(project):
    assert r.check(project)[0] is False  # missing
    (project / "roster.yaml").write_text(r.render(r.entries(project)[0]))
    assert r.check(project) == (True, "")
    _skill(project, "ip-check", "{team: legal, class: mechanic, origin: agent, version: 3, status: active}")
    ok, why = r.check(project)
    assert not ok and "differs" in why


def test_render_is_deterministic_yaml_like_the_teams_doc():
    text = r.render([{"id": "t/x", "kind": "skill", "version": "1", "sources": ["a"], "author_model": None}])
    assert text == '- id: "t/x"\n  kind: "skill"\n  version: "1"\n  sources: ["a"]\n  author_model: null\n'
    assert r.render([]) == "[]\n"


def test_the_command_writes_checks_and_refuses(project, capsys):
    from opsward.cli import roster

    roster(str(project))
    assert (project / "roster.yaml").read_text() == r.render(r.entries(project)[0])
    with pytest.raises(SystemExit) as e:
        roster(str(project), check=True)
    assert e.value.code == 0
    (project / "roster.yaml").write_text("[]\n")
    with pytest.raises(SystemExit) as e:
        roster(str(project), check=True)
    assert e.value.code == 1
    _skill(project, "broken", "{team: legal}")
    before = (project / "roster.yaml").read_text()
    with pytest.raises(SystemExit) as e:
        roster(str(project))
    assert e.value.code == 2 and (project / "roster.yaml").read_text() == before
