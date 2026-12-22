"""The trigger eval: grading, counting, the headless runner (with a stand-in for `claude`)
and the CLI. No test starts a real session."""

import json
import os
import signal
import subprocess
import sys
import threading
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
    assert triggers.skill_loaded(event, ["naming"]) == by


def test_a_skill_named_with_its_scope_matches_only_that_one():
    for called, loads in (("a:naming", True), ("b:naming", False), ("naming", False)):
        for listed in (["a:naming", "b:naming", "naming"], None):
            init = {**INIT, "skills": listed}
            got = observe(_lines(init, _call("Skill", skill=called), DONE), ["a:naming"])
            assert got.loaded is loads, (called, listed)


def test_a_scope_counts_only_when_no_skill_has_the_name_itself():
    call = _call("Skill", skill="other:naming")
    both = {**INIT, "skills": ["naming", "other:naming"]}
    assert not observe(_lines(both, call, DONE), ["naming"]).loaded
    scoped = {**INIT, "skills": ["other:naming"]}
    assert observe(_lines(scoped, call, DONE), ["naming"]).loaded
    assert observe(_lines({**INIT, "skills": None}, call, DONE), ["naming"]).loaded


def test_a_skill_is_known_by_every_name_it_answers_to():
    init = {**INIT, "skills": ["deploy"]}
    got = observe(_lines(init, _call("Skill", skill="deploy")), ["deploy-staging", "deploy"])
    assert got.loaded


def test_a_session_is_read_no_further_than_the_first_load():
    def lines():
        yield from _lines(INIT, _call("Skill", skill="naming"))
        raise AssertionError("read on after the answer")

    assert observe(lines(), ["naming"]) == Observed(True, "Skill", ("naming", "x"), "m-1")


def test_a_session_that_ends_without_the_skill():
    done = observe(["not json", "3", *_lines(INIT, _call("Read"), DONE)], ["naming"])
    assert not done.loaded and done.model == "m-1"
    out_of_turns = {"type": "result", "subtype": "error_max_turns", "is_error": True}
    assert not observe(_lines(INIT, out_of_turns), ["naming"]).loaded


@pytest.mark.parametrize(
    "events",
    [
        [INIT],
        [],
        [INIT, {"type": "result", "subtype": "success", "is_error": True, "result": "no credit"}],
        [INIT, {"type": "result", "subtype": "error_during_execution", "is_error": False}],
        [INIT, {"type": "result", "subtype": "error_max_budget_usd"}],
        [INIT, {**DONE, "terminal_reason": "aborted_streaming"}],
        [INIT, {**DONE, "num_turns": 0, "result": "Unknown command: /x"}],
        [DONE],
    ],
)
def test_a_session_that_failed_says_nothing(events):
    with pytest.raises(RuntimeError):
        observe(_lines(*events), ["naming"])


def test_a_session_that_was_not_offered_the_skill_says_nothing():
    without = {**INIT, "skills": ["x"]}
    with pytest.raises(triggers.NotOffered):
        observe(_lines(without, DONE), ["naming"])
    # known from the first event: a session that then fails or hangs says it all the same
    with pytest.raises(triggers.NotOffered):
        observe(_lines(without), ["naming"])


def test_a_name_that_another_listed_skill_has_is_that_skill():
    names = ["deploy-staging", "deploy"]
    both = {**INIT, "skills": ["deploy", "deploy-staging"]}
    for call in (
        _call("Skill", skill="deploy"),
        _call("Read", file_path="/h/.claude/skills/deploy/SKILL.md"),
    ):
        assert not observe(_lines(both, call, DONE), names).loaded
    assert observe(_lines(both, _call("Skill", skill="deploy-staging")), names).loaded


def test_a_failure_says_its_reason():
    with pytest.raises(RuntimeError, match="aborted_streaming"):
        observe(_lines(INIT, {**DONE, "terminal_reason": "aborted_streaming"}), ["naming"])


def test_a_session_out_of_turns_was_given_its_chance():
    for reason in ("completed", "max_turns"):
        assert not observe(_lines(INIT, {**DONE, "terminal_reason": reason}), ["naming"]).loaded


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


def test_a_session_not_offered_the_skill_stops_the_run():
    started = []

    def runner(case, names):
        started.append(case.id)
        if len(started) == 2:
            raise triggers.NotOffered(names, ("a", "b"), "m")
        return Observed(False, listed=("s", "a", "b"))

    report = run_triggers(CASES, skill="s", runner=runner, runs=3, workers=1)
    assert started == ["yes", "yes"] and report.was_listed is False
    assert "STOPPED" in str(report) and "4 run(s) not started" in str(report)
    assert report.rate(False) is None and report.errored() == 1
    assert triggers.exam_line(report, subject="x", exam="y") is None


def test_the_report_says_when_no_session_listed_its_skills():
    report = run_triggers(CASES, skill="s", runner=lambda c, s: Observed(c.should_load))
    assert report.was_listed is None and "not known whether" in str(report)
    assert report.to_dict()["was_listed"] is None


def test_an_interrupt_ends_the_sessions_and_is_raised():
    stopped = threading.Event()

    def runner(case, names):
        if case.should_load:
            raise KeyboardInterrupt  # as in the main thread: it comes out of result()
        assert stopped.wait(20)
        return Observed(False)

    runner.stop = stopped.set
    with pytest.raises(KeyboardInterrupt):
        run_triggers(CASES, skill="s", runner=runner)
    assert stopped.is_set()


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
        '{"triggers": [{"id": "a", "prompt": " /naming it", "should_load": true}]}',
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
def say(e): print(json.dumps(e), flush=True)
prompt = sys.stdin.read(4)
if prompt == "TALK":  # and does not read the rest of a long request
    say({"type": "system", "subtype": "init", "skills": ["naming"]})
    for _ in range(600):
        say({"type": "assistant", "message": None})
        time.sleep(0.1)
prompt += sys.stdin.read()
say({"type": "system", "subtype": "init", "model": "m-1", "skills": ["naming"],
     "seen": sorted(os.environ)})
with open(os.environ["SEEN"], "w") as f:
    json.dump({"argv": sys.argv[1:], "prompt": prompt, "cwd": os.getcwd(),
               "env": sorted(os.environ)}, f)
if "HANG" in prompt or "LEAVE" in prompt:
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                             start_new_session="APART" in prompt)
    with open(os.environ["SEEN"] + ".pid", "w") as f:
        f.write(str(child.pid))
    if "LEAVE" in prompt:
        sys.exit(0)
    time.sleep(60)
if "Name" in prompt:
    say({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Skill", "input": {"skill": "naming"}}]}})
    time.sleep(60)
if "DIE" in prompt:
    sys.exit("bad flag --x")
say({"type": "result", "subtype": "success", "is_error": False})
"""


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    script = tmp_path / "claude.py"
    script.write_text(STAND_IN)
    monkeypatch.setenv("SEEN", str(tmp_path / "seen.json"))
    for name in triggers.PARENT_SESSION_VARS:
        monkeypatch.setenv(name, "1")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    return script


def _runner(script, **kwargs):
    kwargs.setdefault("timeout", 30)
    return triggers.claude_runner(
        script.parent, command=(sys.executable, str(script)), **kwargs
    )


def test_the_runner_gives_the_request_and_nothing_else(stand_in):
    case = TriggerCase("t", "--help me: fix `this`\nplease", False)
    assert _runner(stand_in)(case, ["naming"]) == Observed(False, "", ("naming",), "m-1")
    seen = json.loads((stand_in.parent / "seen.json").read_text())
    assert seen["prompt"] == case.prompt and "naming" not in " ".join(seen["argv"])
    assert os.path.samefile(seen["cwd"], stand_in.parent)
    assert not set(triggers.PARENT_SESSION_VARS) & set(seen["env"])
    assert "CLAUDE_CONFIG_DIR" in seen["env"]
    assert seen["argv"] == [
        "-p", "--output-format", "stream-json", "--verbose", "--max-turns", "10",
        "--permission-mode", "default", "--strict-mcp-config", "--no-session-persistence",
        "--tools=Skill,Read,Glob,Grep",
    ]  # fmt: skip


def test_the_runner_ends_the_session_once_the_skill_loads(stand_in):
    started = time.monotonic()
    got = _runner(stand_in)(CASES[0], ["naming"])
    assert got.loaded and got.by == "Skill"
    assert time.monotonic() - started < 20  # the stand-in would go on for 60 s


def _gone(pid_file):
    pid = pid_file.read_text()
    for _ in range(50):
        state = subprocess.run(
            ["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True
        ).stdout.strip()
        if not state or state.startswith("Z"):
            return True
        time.sleep(0.1)
    return False


@pytest.mark.skipif(os.name != "posix", reason="process groups")
@pytest.mark.parametrize(
    "prompt, error, timeout",
    [
        ("HANG", "stopped after 8 s", 8),
        ("LEAVE", "without a result", 50),  # the session ends, what it started does not
        ("LEAVE it APART", "without a result", 50),  # nor is that in its process group
    ],
)
def test_a_session_ends_in_time_with_what_it_started(stand_in, prompt, error, timeout):
    started, pid_file = time.monotonic(), stand_in.parent / "seen.json.pid"
    try:
        with pytest.raises(RuntimeError, match=error):
            _runner(stand_in, timeout=timeout)(TriggerCase("t", prompt, True), ["naming"])
        assert time.monotonic() - started < 40  # what it started sleeps for 60 s
        if "APART" not in prompt:
            assert _gone(pid_file)
    finally:
        if "APART" in prompt:
            os.kill(int(pid_file.read_text()), signal.SIGKILL)


def test_a_talkative_session_ends_in_time_too(stand_in):
    started = time.monotonic()
    with pytest.raises(RuntimeError, match="stopped after 5 s"):
        _runner(stand_in, timeout=5)(TriggerCase("t", "TALK", True), ["naming"])
    assert time.monotonic() - started < 30


def test_a_long_request_does_not_block(stand_in):
    case = TriggerCase("t", "TALK first" + "x" * 2_000_000, True)
    with pytest.raises(RuntimeError, match="stopped after 5 s"):
        _runner(stand_in, timeout=5)(case, ["naming"])


def test_the_runner_says_when_the_skill_was_not_offered(stand_in):
    report = run_triggers(
        CASES, skill="other", runner=_runner(stand_in), runs=2, workers=1
    )
    assert "3 run(s) not started" in str(report)


def test_a_session_that_dies_is_an_error_with_its_last_words(stand_in):
    with pytest.raises(RuntimeError, match="without a result: bad flag --x"):
        _runner(stand_in)(TriggerCase("t", "DIE", True), ["naming"])


@pytest.mark.skipif(os.name != "posix", reason="process groups")
@pytest.mark.parametrize("signum", ["SIGINT", "SIGTERM", "SIGHUP"])
def test_an_interrupted_command_leaves_no_session_running(stand_in, project, signum):
    code = (
        "import signal; signal.signal(signal.SIGINT, signal.default_int_handler)\n"
        # not as inherited: pytest may run under nohup
        "[signal.signal(s, signal.SIG_DFL) for s in (signal.SIGTERM, signal.SIGHUP)]\n"
        "import sys; from functools import partial; from opsward import cli, triggers\n"
        "real = triggers.claude_runner\n"
        f"triggers.claude_runner = partial(real, command=(sys.executable, {str(stand_in)!r}))\n"
        "cli.shutil.which = lambda name: name\n"
        f"cli.eval_({str(project)!r}, trigger={str(project / 'hang.json')!r},"
        " primitive='naming', judge='anthropic', runs=3)\n"
    )
    rows = [{"id": "h", "prompt": "HANG", "should_load": True}]
    (project / "hang.json").write_text(json.dumps({"triggers": rows}))
    pid_file = stand_in.parent / "seen.json.pid"
    command = subprocess.Popen(
        [sys.executable, "-c", code], stderr=subprocess.DEVNULL, start_new_session=True
    )
    try:
        for _ in range(300):
            if pid_file.exists() and pid_file.read_text():
                break
            time.sleep(0.1)
        command.send_signal(getattr(signal, signum))
        assert command.wait(15) != 0
        assert _gone(pid_file)
    finally:
        command.kill()
        command.wait()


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
    asked, runs_in = [], []

    def runner(case, names):
        asked.extend(names)
        return Observed(case.should_load, "Skill", None, "m-1")

    monkeypatch.setattr(triggers, "claude_runner", lambda cwd: runs_in.append(cwd) or runner)
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/claude")
    lines = tmp_path / "lines.jsonl"
    cli.eval_(
        str(project), trigger=str(project / "cases.json"), primitive=spec,
        judge="anthropic", format="json", exam_line=str(lines), owner_team="py",
    )  # fmt: skip
    report = json.loads(capsys.readouterr().out)["trigger"]
    assert report["should_load"]["rate"] == report["should_not_load"]["rate"] == 1.0
    assert set(asked) == {spec.removeprefix("skill:")}
    assert runs_in == [project]
    line = json.loads(lines.read_text())
    assert (line["subject"], line["exam"], line["kind"], line["team"]) == (
        subject, "cases.json", "trigger", "py",
    )  # fmt: skip
    assert (line["pass"], line["total"], line["model"]) == (2, 2, "m-1")


def test_a_skill_goes_by_its_folder_and_by_its_declared_name(
    project, monkeypatch, capsys
):
    folder = project / ".claude" / "skills" / "deploy-staging"
    folder.mkdir()
    (folder / "SKILL.md").write_text("---\nname: deploy\ndescription: D.\n---\nDo.\n")
    asked = []

    def runner(case, names):
        asked.append(tuple(names))
        return Observed(case.should_load)

    monkeypatch.setattr(triggers, "claude_runner", lambda cwd: runner)
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/claude")
    for name in ("deploy", "deploy-staging"):
        cli.eval_(
            str(project), trigger=str(project / "cases.json"), primitive=name,
            judge="anthropic", runs=2,
        )  # fmt: skip
    assert asked == [("deploy-staging", "deploy")] * 8


def test_a_declared_name_that_is_another_folder_is_that_skill(project):
    folder = project / ".claude" / "skills" / "copy-of-naming"
    folder.mkdir()
    (folder / "SKILL.md").write_text("---\nname: naming\ndescription: D.\n---\nDo.\n")
    sr = cli.scan(project, claude_config_dir=None)
    assert cli._skill_names(sr, "copy-of-naming") == ("copy-of-naming", (), True)
    assert cli._skill_names(sr, "naming") == ("naming", (), True)


@pytest.mark.skipif(os.name != "posix", reason="SIGHUP")
@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP"])
def test_the_signal_handlers_are_given_back(name):
    signum = getattr(signal, name)
    outer = signal.signal(signum, signal.SIG_DFL)
    try:
        with cli._terminated_as_exit():
            assert signal.getsignal(signum) is not signal.SIG_DFL
        assert signal.getsignal(signum) is signal.SIG_DFL
    finally:
        signal.signal(signum, outer)


def test_a_scoped_name_is_the_first_names_own():
    listed = ["b:deploy", "a:deploy-staging"]
    assert triggers._own_names(["deploy-staging", "deploy"], listed) == {"a:deploy-staging"}


def test_a_skill_the_project_does_not_have_is_said_before_any_session(
    project, no_session, capsys
):
    for name, warned in (("naming", False), ("namng", True)):
        cli.eval_(str(project), trigger=str(project / "cases.json"), primitive=name)
        assert ("no skill `namng`" in capsys.readouterr().err) is warned


def test_a_paid_run_needs_the_claude_command(project, no_session, monkeypatch, capsys):
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit) as stopped:
        cli.eval_(
            str(project), trigger=str(project / "cases.json"), primitive="naming",
            judge="anthropic",
        )  # fmt: skip
    assert stopped.value.code == 2 and "PATH" in capsys.readouterr().err
