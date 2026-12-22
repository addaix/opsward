"""The trigger eval: grading, counting, the headless runner (with a stand-in for `claude`)
and the CLI. No test starts a real session."""

import json
import os
import subprocess
import sys
import time

import pytest

from opsward import cli, triggers
from opsward.triggers import Observed, TriggerCase, observe, run_triggers

CASES = [
    TriggerCase("yes", "Name my package", True),
    TriggerCase("no", "Fix a typo", False, "plain editing"),
]


def _call(name, **given):
    block = {"type": "tool_use", "name": name, "input": given}
    return {"type": "assistant", "message": {"content": [{"type": "text"}, block]}}


INIT = {"type": "system", "subtype": "init", "model": "m-1", "skills": ["naming", "x"]}
DONE = {"type": "result", "subtype": "success", "is_error": False}


def _lines(*events):
    return [json.dumps(e) for e in events]


@pytest.mark.parametrize(
    "event, by",
    [
        (_call("Skill", skill="naming"), "Skill"),
        (_call("Skill", skill="/naming"), "Skill"),
        (_call("Skill", skill="tools:naming"), "Skill"),
        (_call("Read", file_path="/h/.claude/skills/naming/SKILL.md"), "Read"),
        (_call("Read", file_path="C:\\s\\naming\\SKILL.md"), "Read"),
        (_call("Skill", skill="renaming"), ""),
        (_call("Skill"), ""),
        (_call("Read", file_path="/s/naming/references/a.md"), ""),
        (_call("Read", file_path="/s/renaming/SKILL.md"), ""),
        (_call("Bash", command="cat naming/SKILL.md"), ""),
        ({"type": "user", "message": {"content": "naming"}}, ""),
        ({"type": "assistant", "message": None}, ""),
        ({"type": "assistant", "message": {"content": ["naming", None]}}, ""),
    ],
)
def test_what_counts_as_loading_the_skill(event, by):
    assert triggers.skill_loaded(event, "naming") == by


def test_a_skill_named_with_its_scope_matches_only_that_one():
    assert triggers.skill_loaded(_call("Skill", skill="a:naming"), "a:naming")
    assert not triggers.skill_loaded(_call("Skill", skill="b:naming"), "a:naming")
    assert not triggers.skill_loaded(_call("Skill", skill="naming"), "a:naming")


def test_a_session_is_read_no_further_than_the_first_load():
    def lines():
        yield from _lines(INIT, _call("Skill", skill="naming"))
        raise AssertionError("read on after the answer")

    assert observe(lines(), "naming") == Observed(True, "Skill", ("naming", "x"), "m-1")


def test_a_session_that_ends_without_the_skill():
    done = observe(["not json", "3", *_lines(INIT, _call("Read"), DONE)], "naming")
    assert not done.loaded and done.model == "m-1"
    out_of_turns = {"type": "result", "subtype": "error_max_turns", "is_error": True}
    assert not observe(_lines(INIT, out_of_turns), "naming").loaded


@pytest.mark.parametrize(
    "events",
    [
        [INIT],
        [],
        [INIT, {"type": "result", "subtype": "success", "is_error": True, "result": "no credit"}],
        [{"type": "result", "subtype": "error_during_execution", "is_error": True}],
    ],
)
def test_a_session_that_failed_says_nothing(events):
    with pytest.raises(RuntimeError):
        observe(_lines(*events), "naming")


def test_each_direction_is_counted_on_its_own():
    eager = run_triggers(CASES, skill="s", runner=lambda c, s: Observed(True), runs=3)
    assert (eager.rate(True), eager.rate(False)) == (1.0, 0.0)
    lazy = run_triggers(CASES, skill="s", runner=lambda c, s: Observed(False), runs=3)
    assert (lazy.rate(True), lazy.rate(False)) == (0.0, 1.0)
    assert lazy.completed(True) == 3 and lazy.passed() == 3


def test_a_failed_session_is_left_out_of_the_rate_and_listed():
    calls = []

    def flaky(case, skill):
        calls.append(case.id)
        if case.should_load and calls.count("yes") == 1:
            raise RuntimeError("stopped after 1 s")
        return Observed(case.should_load, model="m")

    report = run_triggers(CASES, skill="s", runner=flaky, runs=2, workers=1)
    assert calls == ["yes", "yes", "no", "no"]
    assert report.completed(True) == 1 and report.rate(True) == 1.0
    assert "stopped after 1 s" in str(report) and report.errored() == 1
    line = triggers.exam_line(report, subject="x", exam="y")
    assert (line["pass"], line["total"], line["errored"]) == (3, 3, 1)


def test_there_is_no_result_line_when_the_run_says_nothing():
    def down(case, skill):
        if case.should_load:
            raise OSError("no")
        return Observed(False)

    report = run_triggers(CASES, skill="s", runner=down)
    assert report.rate(True) is None and "no run completed" in str(report)
    assert triggers.exam_line(report, subject="x", exam="y") is None

    unlisted = run_triggers(
        CASES, skill="s", runner=lambda c, s: Observed(False, listed=("a", "b"))
    )
    assert unlisted.was_listed is False and "WARNING" in str(unlisted)
    assert triggers.exam_line(unlisted, subject="x", exam="y") is None


def test_one_direction_alone_is_a_result():
    report = run_triggers(CASES[:1], skill="s", runner=lambda c, s: Observed(True))
    line = triggers.exam_line(report, subject="x", exam="y")
    assert line["directions"] == {"should_load": {"pass": 1, "total": 1}}
    assert "stays unloaded when it should: no case" in str(report)


@pytest.mark.parametrize(
    "content",
    [
        "[]",
        "{}",
        '{"triggers": []}',
        '{"triggers": [{"id": "a", "prompt": "p"}]}',
        '{"triggers": [{"id": "a", "prompt": "p", "should_load": "false"}]}',
        '{"triggers": [{"id": "a", "prompt": "", "should_load": true}]}',
        '{"triggers": [{"id": "a", "prompt": "p", "should_load": true}, {"id": "a", "prompt": "q", "should_load": true}]}',
        "{",
    ],
)
def test_a_bad_case_file_is_refused(tmp_path, content):
    path = tmp_path / "cases.json"
    path.write_text(content)
    with pytest.raises(ValueError):
        triggers.load_trigger_cases(path)


def test_bad_counts_are_refused():
    runner = lambda c, s: Observed(True)  # noqa: E731
    for kwargs in ({"runs": 0}, {"workers": 0}):
        with pytest.raises(ValueError):
            run_triggers(CASES, skill="s", runner=runner, **kwargs)
    with pytest.raises(ValueError):
        run_triggers([], skill="s", runner=runner)


# ------------------------------------------------------- the headless runner, on a stand-in

STAND_IN = """
import json, os, subprocess, sys, time
prompt = sys.stdin.read()
def say(e): print(json.dumps(e), flush=True)
say({"type": "system", "subtype": "init", "model": "m-1", "skills": ["naming"],
     "seen": sorted(os.environ)})
with open(os.environ["SEEN"], "w") as f:
    json.dump({"argv": sys.argv[1:], "prompt": prompt, "cwd": os.getcwd(),
               "env": sorted(os.environ)}, f)
if "HANG" in prompt:
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    open(os.environ["SEEN"] + ".pid", "w").write(str(child.pid))
    time.sleep(60)
if "Name" in prompt:
    say({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Skill", "input": {"skill": "naming"}}]}})
    time.sleep(60)
if "DIE" in prompt:
    sys.exit(3)
say({"type": "result", "subtype": "success", "is_error": False})
"""


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    script = tmp_path / "claude.py"
    script.write_text(STAND_IN)
    monkeypatch.setenv("SEEN", str(tmp_path / "seen.json"))
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    return script


def _runner(script, **kwargs):
    kwargs.setdefault("timeout", 30)
    return triggers.claude_runner(
        script.parent, command=(sys.executable, str(script)), **kwargs
    )


def test_the_runner_gives_the_request_and_nothing_else(stand_in):
    case = TriggerCase("t", "--help me: fix `this`\nplease", False)
    assert _runner(stand_in)(case, "naming") == Observed(False, "", ("naming",), "m-1")
    seen = json.loads((stand_in.parent / "seen.json").read_text())
    assert seen["prompt"] == case.prompt and "naming" not in " ".join(seen["argv"])
    assert os.path.samefile(seen["cwd"], stand_in.parent)
    assert "CLAUDECODE" not in seen["env"] and "CLAUDE_CONFIG_DIR" in seen["env"]
    assert "--strict-mcp-config" in seen["argv"]
    assert any("Bash" in a and a.startswith("--disallowedTools=") for a in seen["argv"])


def test_the_runner_ends_the_session_once_the_skill_loads(stand_in):
    started = time.monotonic()
    got = _runner(stand_in)(CASES[0], "naming")
    assert got.loaded and got.by == "Skill"
    assert time.monotonic() - started < 20  # the stand-in would go on for 60 s


@pytest.mark.skipif(os.name != "posix", reason="process groups")
def test_a_session_over_its_time_is_stopped_with_what_it_started(stand_in):
    with pytest.raises(RuntimeError, match="stopped after 3 s"):
        _runner(stand_in, timeout=3)(TriggerCase("t", "HANG", True), "naming")
    pid = (stand_in.parent / "seen.json.pid").read_text()
    for _ in range(50):
        state = subprocess.run(
            ["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True
        ).stdout.strip()
        if not state or state.startswith("Z"):
            break
        time.sleep(0.1)
    else:
        pytest.fail("the session's child is still running")


def test_a_session_that_dies_is_an_error(stand_in):
    with pytest.raises(RuntimeError, match="without a result"):
        _runner(stand_in)(TriggerCase("t", "DIE", True), "naming")


# ------------------------------------------------------------------------------- the CLI


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    skill = root / ".claude" / "skills" / "naming"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: naming\ndescription: Names.\n---\nDo.\n")
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n")
    rows = [{"id": c.id, "prompt": c.prompt, "should_load": c.should_load} for c in CASES]
    (root / "cases.json").write_text(json.dumps({"triggers": rows}))
    return root


@pytest.fixture
def no_session(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a session was started")

    monkeypatch.setattr(triggers, "claude_runner", refuse)


def test_the_free_default_starts_no_session(project, no_session, tmp_path, capsys):
    cli.eval_(
        str(project), trigger=str(project / "cases.json"), primitive="naming", runs=3,
        exam_line=str(tmp_path / "lines.jsonl"),
    )  # fmt: skip
    out, err = capsys.readouterr()
    assert "no session was started" in out and "starts 6" in out
    assert "No result line" in err and not (tmp_path / "lines.jsonl").exists()


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"primitive": "agent:naming"},
        {"primitive": "skill:"},
        {"primitive": "naming", "tasks": "t.json"},
        {"primitive": "naming", "min_delta": 0.1},
        {"primitive": "naming", "trigger": "nope.json"},
    ],
)
def test_usage_errors_exit_2(project, no_session, kwargs, capsys):
    kwargs = {"trigger": str(project / "cases.json"), **kwargs}
    with pytest.raises(SystemExit) as stopped:
        cli.eval_(str(project), judge="anthropic", **kwargs)
    assert stopped.value.code == 2 and "Error:" in capsys.readouterr().err


@pytest.mark.parametrize(
    "spec, subject",
    [
        ("naming", ".claude/skills/naming/SKILL.md"),
        ("skill:naming", ".claude/skills/naming/SKILL.md"),
        ("elsewhere", "skill:elsewhere"),
        ("plug:naming", "skill:plug:naming"),
    ],
)
def test_a_paid_run_reports_and_writes_its_line(
    project, monkeypatch, tmp_path, capsys, spec, subject
):
    asked = []

    def runner(case, skill):
        asked.append(skill)
        return Observed(case.should_load, "Skill", None, "m-1")

    monkeypatch.setattr(triggers, "claude_runner", lambda cwd: runner)
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/claude")
    lines = tmp_path / "lines.jsonl"
    cli.eval_(
        str(project), trigger=str(project / "cases.json"), primitive=spec,
        judge="anthropic", format="json", exam_line=str(lines), owner_team="py",
    )  # fmt: skip
    report = json.loads(capsys.readouterr().out)["trigger"]
    assert report["should_load"]["rate"] == report["should_not_load"]["rate"] == 1.0
    assert set(asked) == {spec.removeprefix("skill:")}
    line = json.loads(lines.read_text())
    assert (line["subject"], line["exam"], line["kind"], line["team"]) == (
        subject, "cases.json", "trigger", "py",
    )  # fmt: skip
    assert (line["pass"], line["total"], line["model"]) == (2, 2, "m-1")


def test_a_paid_run_needs_the_claude_command(project, no_session, monkeypatch, capsys):
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit) as stopped:
        cli.eval_(
            str(project), trigger=str(project / "cases.json"), primitive="naming",
            judge="anthropic",
        )  # fmt: skip
    assert stopped.value.code == 2 and "PATH" in capsys.readouterr().err
