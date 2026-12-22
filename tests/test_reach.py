"""Tests for the reachability report of user-level skills (opsward.reach)."""

import json
import time

import pytest

from opsward.cli import reach as reach_command
from opsward.reach import mentions, reach, render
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
    assert found["by_project"] == {
        str(project): {"nearer": {"far-one": 1, "in-project": 1}, "farther": {}}
    }
    assert "in-project" in found["unreachable"]


def test_a_project_can_set_how_a_skill_is_listed(home, tmp_path):
    project = tmp_path / "project"
    for name, value in (("settings.json", "off"), ("settings.local.json", "on")):
        overrides = {"skillOverrides": {"nobody": value}}
        _write(project / ".claude" / name, json.dumps(overrides))
    there = reach(project, home=home)["by_project"][str(project)]
    assert there == {"nearer": {"nobody": 0}, "farther": {}}


def test_a_project_can_put_skills_out_of_reach(home, tmp_path):
    _write(
        tmp_path / ".claude" / "settings.json",
        json.dumps({"skillOverrides": {"router": "off"}}),
    )
    found = reach(tmp_path, home=home)
    lost = {"far-one": None, "near": None, "router": None}
    assert found["by_project"][str(tmp_path)]["farther"] == lost
    assert "far-one (unreachable), near (unreachable)" in render(found)


def test_what_else_a_project_brings(home, tmp_path):
    _write(tmp_path / "AGENTS.md", "Read `nobody`.\n")
    _write(tmp_path / ".claude" / "agents" / "a.md", "---\nname: a\n---\nUse in-project.\n")
    nearer = {"in-project": 1, "nobody": 1}
    assert reach(tmp_path, home=home)["by_project"][str(tmp_path)]["nearer"] == nearer
    _write(tmp_path / "CLAUDE.md", "AGENTS.md is not read now.\n")
    del nearer["nobody"]
    assert reach(tmp_path, home=home)["by_project"][str(tmp_path)]["nearer"] == nearer


def test_a_project_with_nothing_nearer_says_so_and_a_missing_one_stops(home, tmp_path):
    page = render(reach(tmp_path, home=home))
    assert f"**Nearer in {tmp_path}:** nothing" in page
    with pytest.raises(FileNotFoundError, match="project"):
        reach(tmp_path / "typo", home=home)


@pytest.mark.parametrize(
    "ref", ["@~nobody-here", "@" + "x" * 300, "@a\0b", "@CLAUDE.md", "@more", "@"]
)
def test_an_at_word_that_is_no_file_is_skipped(ref, home):
    _write(home / "CLAUDE.md", f"{ref} and the told skill\n")
    assert reach(home=home)["hops"]["told"] == 1


def test_an_import_inside_code_or_a_comment_is_no_import(home):
    for text in (
        "`@more/also.md`",
        "`two\n@more/also.md`",
        "```\n@more/also.md\n```",
        "````\n```\n@more/also.md\n````",
        "```\nnever closed\n@more/also.md",
        "> ~~~\n> @more/also.md\n> ~~~",
        "<!--\n@more/also.md\n-->",
    ):
        _write(home / "CLAUDE.md", text + "\n")
        assert "imported" not in reach(home=home)["hops"]


def test_the_text_around_comments_and_code_is_read(home):
    also = home / "a b" / "also.md"
    _write(also, "The imported skill.\n")
    for text in (
        "<!-- begin -->The told skill.\nMore.\n<!-- end -->",
        "```\n<!--\n```\nThe told skill.\n<!-- x -->",
        "```a``` in a line\nThe told skill.\n",
        "- ```bash\n  x\n  ```\nThe told skill.",
        "1. ~~~\n   x\n   ~~~\nThe told skill.",
        "\t```\n\tx\n\t```\nThe told skill.",
        "a page break\f``` in a line\nThe told skill.",
    ):
        _write(home / "CLAUDE.md", text + "\n@a\\ b/also.md\n")
        hops = reach(home=home)["hops"]
        assert hops["told"] == hops["imported"] == 1, text


def test_imports_go_four_hops_by_the_shortest_way(home):
    _write(home / "CLAUDE.md", "@1.md @4.md\n")
    for i in range(1, 9):
        _write(home / f"{i}.md", f"@{i + 1}.md\n")
    _write(home / "7.md", "The told skill.\n")
    assert reach(home=home)["hops"]["told"] == 1  # 4, 5, 6, 7
    _write(home / "CLAUDE.md", "@3.md\n")
    assert "told" not in reach(home=home)["hops"]


def test_a_large_file_of_comments_and_code_takes_no_time(tmp_path):
    _write(tmp_path / "skills" / "a" / "SKILL.md", "Body\n")
    _write(tmp_path / "CLAUDE.md", "- ```rst and\n" + "  ``x`` and ``y``\n" * 5000)
    reach(home=tmp_path)  # an unclosed run: it took for ever
    for line in ("<!--\n", "<!-- a --> x\n", "<!-- a -->", "` `` ", "```\n", "@a "):
        _write(tmp_path / "CLAUDE.md", line * (300_000 // len(line)))
        started = time.perf_counter()
        reach(home=tmp_path)
        assert time.perf_counter() - started < 5, line


def test_a_linked_folder_of_rules_and_an_import_in_a_rule_are_read(home, tmp_path):
    _write(tmp_path / "shared" / "s.md", "Read `nobody`. @more.txt\n")
    _write(tmp_path / "shared" / "more.txt", "Read `island`.\n")
    try:
        (home / "rules" / "shared").symlink_to(
            tmp_path / "shared", target_is_directory=True
        )
    except (OSError, NotImplementedError) as exc:  # pragma: no cover
        pytest.skip(f"no symlinks here: {exc}")
    hops = reach(home=home)["hops"]
    assert hops["nobody"] == hops["island"] == 1


def test_an_agent_does_not_name_a_skill_by_its_own_name(home):
    _write(home / "agents" / "nobody.md", "---\nname: nobody\n---\nHelp.\n")
    assert "nobody" in reach(home=home)["unnamed"]


def test_an_agent_whose_yaml_does_not_parse_is_read_as_text(home):
    front = "---\nname: nobody\ndescription: Its way: read island.\nskills: [in-project]\n---\n"
    _write(home / "agents" / "x.md", front.replace("island", "the island skill"))
    found = reach(home=home)
    assert found["hops"]["island"] == found["hops"]["in-project"] == 1
    assert "nobody" in found["unnamed"]


def test_a_file_beside_the_agents_and_a_rule_s_front_matter_are_not_read(home):
    _write(home / "agents" / "README.md", "Agents that use `nobody`.\n")
    _write(home / "rules" / "d.md", "---\ndescription: replaces nobody, the nobody skill\n---\nX\n")
    assert "nobody" in reach(home=home)["unnamed"]


def test_two_skills_that_declare_one_name_share_its_override(tmp_path):
    for folder in ("a", "b"):
        _write(tmp_path / "skills" / folder / "SKILL.md", "---\nname: dup\n---\nB\n")
    _write(tmp_path / "settings.json", json.dumps({"skillOverrides": {"dup": "off"}}))
    assert reach(home=tmp_path)["listing"]["off"] == ["a", "b"]


def test_a_skill_only_the_user_can_call_leads_nowhere(home):
    _write(home / "CLAUDE.md", "Read `mine`.\n")
    body = "---\ndescription: x\ndisable-model-invocation: true # why\n---\nRead island.\n"
    _write(home / "skills" / "mine" / "SKILL.md", body + "The island skill.\n")
    found = reach(home=home)
    assert found["listing"]["hidden"] == ["mine"]
    assert "island" not in found["hops"]


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("---\ndescription:\n  on the next line\n---\n", "listed"),
        ("---\ndescription: >\n  disable-model-invocation: true\n---\n", "listed"),
        ("---\ndisable-model-invocation: yes\n---\nBody\n", "hidden"),
        ("---\nmetadata:\n  description: x\n---\n", "name-only"),
        ("No front matter: the first line describes it.\n", "listed"),
        ("---\ndescription: a: b: c\n---\nBody\n", "listed"),
        ("---\nupdated: 2025-02-30\n---\nBody\n", "listed"),
        ("---\nx: !!timestamp foo\n---\nBody\n", "listed"),
        ("---\nx: !!bool foo\n---\nBody\n", "listed"),
        ("---\nx: !!int ''\n---\nBody\n", "listed"),
        ("---\nx: " + "[" * 3000 + "\n---\nBody\n", "listed"),
    ],
)
def test_how_a_skill_is_listed(text, state, tmp_path):
    _write(tmp_path / "skills" / "a" / "SKILL.md", text)
    assert reach(home=tmp_path)["listing"][state] == ["a"]


@pytest.mark.parametrize("skills", ["audio", "[audio]", "\n  - audio", "x, audio"])
def test_a_skill_an_agent_preloads_is_named(skills, tmp_path):
    _write(tmp_path / "skills" / "audio" / "SKILL.md", "Body\n")
    overrides = {"skillOverrides": {"audio": "name-only"}}
    _write(tmp_path / "settings.json", json.dumps(overrides))
    _write(tmp_path / "agents" / "a.md", f"---\nname: a\nskills: {skills}\n---\nBody\n")
    assert reach(home=tmp_path)["hops"] == {"audio": 1}


def test_a_skill_goes_by_the_name_it_declares_too(tmp_path):
    _write(tmp_path / "skills" / "folder-x" / "SKILL.md", "---\nname: real-name\n---\nB\n")
    overrides = {"skillOverrides": {"real-name": "name-only"}}
    _write(tmp_path / "settings.json", json.dumps(overrides))
    assert reach(home=tmp_path)["unreachable"] == ["folder-x"]
    _write(tmp_path / "CLAUDE.md", "Read real-name.\n")
    assert reach(home=tmp_path)["hops"] == {"folder-x": 1}


@pytest.mark.parametrize(
    "text",
    [
        "`audio`", "**audio**", "**audio:**", "**/audio**", "[[audio|the label]]",
        '"audio" skill', 'Skill(skill="audio")', "/audio now", "The skill audio.",
        "skill:audio", "skill=audio", '"skill": "audio"',
        r"C:\x\skills\audio\SKILL.md", "../audio/references/x.md", "audio/SKILL.md",
    ],
)  # fmt: skip
def test_what_names_a_one_word_skill(text):
    assert mentions(["audio"])(text) == {"audio"}


@pytest.mark.parametrize(
    "text",
    [
        "an audio file", "src/audio/x.py", "`plugin:audio`", "`audio.py`", "?q=audio",
        "/audio/x", "`audio-tools`", "audio, video", "`/audio:sub`", '"type": "audio"',
        "https://x.org/#audio", "how to audio skills", "audio skill-creator",
    ],
)  # fmt: skip
def test_what_does_not_name_it(text):
    assert mentions(["audio"])(text) == set()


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


def test_the_command_prints_the_page_or_json(home, tmp_path, capsys):
    reach_command(home=str(home))
    page = capsys.readouterr().out
    assert "7 of 11 skills a session can load are within reach; 4 are not" in page
    assert "**Unreachable, and nothing read here names them (2):** in-project, nobody" in page
    reach_command(home=str(home), format="json")
    assert json.loads(capsys.readouterr().out)["installed"] == 13
    with pytest.raises(SystemExit) as stopped:
        reach_command(home=str(tmp_path / "none"))
    assert stopped.value.code == 2
