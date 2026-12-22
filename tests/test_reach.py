"""Tests for the reachability report of user-level skills (opsward.reach)."""

import json

import pytest

from opsward.cli import reach as reach_command
from opsward.reach import reach, render
from opsward.weekly import skill_use


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def home(tmp_path):
    """A home with one listed router, a chain behind it, and skills nothing leads to."""
    home = tmp_path / "home"

    def skill(name, body="Body.", *, front=""):
        text = f"---\nname: {name}\ndescription: Does {name}.\n{front}---\n\n{body}\n"
        _write(home / "skills" / name / "SKILL.md", text)

    skill("router", "Read the `near` skill first.")
    skill("near", "See references/more.md.")
    _write(home / "skills" / "near" / "references" / "more.md", "Then far-one.\n")
    skill("far-one", "Back to `router` and `near`.")
    skill("told", "Nothing more.")
    skill("imported")
    skill("by-agent")
    skill("ruled")
    skill("island", "Its friend is island-two.")
    skill("island-two", "Its friend is `island`.")
    skill("nobody", "I am `nobody`.")
    skill("switched-off", "Read `nobody`.")
    skill("mine", front="disable-model-invocation: true\n")
    skill("in-project")
    listed_by_name = [
        "near", "far-one", "told", "imported", "by-agent", "ruled", "island",
        "island-two", "nobody", "in-project",
    ]  # fmt: skip
    overrides = {**dict.fromkeys(listed_by_name, "name-only"), "switched-off": "off"}
    _write(home / "settings.json", json.dumps({"skillOverrides": overrides}))
    _write(home / "CLAUDE.md", "Always read ~/x/skills/told/SKILL.md. @more/also.md\n")
    _write(home / "more" / "also.md", "The imported skill, and @../CLAUDE.md again.\n")
    _write(home / "agents" / "helper.md", "---\nname: helper\n---\nUse by-agent.\n")
    _write(home / "rules" / "r.md", "Load `ruled`.\n")
    _write(home / "rules" / "bound.md", "---\npaths: x/**\n---\nLoad `nobody`.\n")
    return home


def test_each_skill_has_its_fewest_hops(home):
    found = reach(home=home)
    assert found["hops"] == {
        "router": 0,
        "by-agent": 1,
        "imported": 1,
        "near": 1,
        "ruled": 1,
        "told": 1,
        "far-one": 2,
    }
    assert found["unreachable"] == ["in-project", "island", "island-two", "nobody"]
    assert found["listing"]["off"] == ["switched-off"]
    assert found["listing"]["hidden"] == ["mine"]


def test_unnamed_is_what_no_file_names(home):
    # the two islands name each other; what a skill says of itself, or one that is off, is no mention
    assert reach(home=home)["unnamed"] == ["in-project", "nobody"]


def test_a_project_brings_its_own_skills_nearer(home, tmp_path):
    project = tmp_path / "project"
    _write(project / "CLAUDE.md", "Use the in-project skill, and far-one.\n")
    found = reach(project, home=home)
    assert found["by_project"] == {str(project): {"far-one": 1, "in-project": 1}}
    assert "in-project" in found["unreachable"]


def test_the_local_settings_win(home):
    _write(
        home / "settings.local.json",
        json.dumps({"skillOverrides": {"nobody": "on", "router": "name-only"}}),
    )
    found = reach(home=home)
    assert found["hops"]["nobody"] == 0
    assert "router" not in found["hops"]


def test_never_loaded_is_the_weekly_definition(home):
    def use(tool, **args):
        block = {"type": "tool_use", "name": tool, "input": args}
        return {"type": "assistant", "message": {"content": [block]}}

    sessions = [
        ("a", [use("Skill", skill="near")]),
        ("b", [use("Read", file_path="/h/.claude/skills/nobody/SKILL.md")]),
    ]
    found = reach(home=home, sessions=sessions)
    names = [n for names in found["listing"].values() for n in names]
    weekly = skill_use(sessions, installed=names)["never_invoked"]
    assert found["never_loaded"] == weekly
    assert {"near", "nobody"}.isdisjoint(weekly) and "island" in weekly
    assert "Unreachable and never loaded (3)" in render(found)
    assert reach(home=home)["never_loaded"] is None


def test_a_home_with_no_settings_lists_every_skill(tmp_path):
    _write(tmp_path / "skills" / "a" / "SKILL.md", "---\ndescription: x\n---\n")
    _write(tmp_path / "skills" / "b" / "SKILL.md", "no frontmatter\n")
    found = reach(home=tmp_path)
    assert found["hops"] == {"a": 0}
    assert found["unreachable"] == ["b"]


def test_the_command_prints_the_page_or_json(home, tmp_path, capsys):
    reach_command(home=str(home))
    page = capsys.readouterr().out
    assert "7 of 11 skills a session can load are within reach; 4 are not" in page
    assert "**Unreachable, and no file names them (2):** in-project, nobody" in page
    reach_command(home=str(home), format="json")
    assert json.loads(capsys.readouterr().out)["installed"] == 13
    with pytest.raises(SystemExit) as stopped:
        reach_command(home=str(tmp_path / "none"))
    assert stopped.value.code == 2
