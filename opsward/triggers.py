"""Trigger eval (opsward#130): does a skill load when it should, and stay unloaded otherwise?

The golden tasks of :mod:`opsward.evals` ask whether work is better *with* a skill than
without it. This asks the question before that one: when a session gets a request the skill
was written for, does it load the skill at all? Each :class:`TriggerCase` is a request and
whether the skill should load; :func:`run_triggers` gives it to a *runner*, once per run, and
counts each direction on its own, since a description that fires on everything passes every
"should load" case.

The runner is injected. :func:`claude_runner` starts one fresh headless Claude Code session
per run in the directory where the skill is installed (each is a paid model session) and reads
the answer from the session's own events: a program decides, not a model
(:func:`skill_loaded`). A loaded skill ends the session there and then, so a case costs only
what it takes to decide it.

>>> cases = [TriggerCase("t1", "Name my package", True), TriggerCase("t2", "Fix a typo", False)]
>>> eager = lambda case, skill: Observed(loaded=True)
>>> report = run_triggers(cases, skill="naming", runner=eager)
>>> report.rate(True), report.rate(False)
(1.0, 0.0)
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import threading
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

DFLT_TIMEOUT = 300.0
DFLT_MAX_TURNS = 10
DFLT_WORKERS = 2

#: Tools a trigger session may not use: it only has to pick a skill, never to do the work.
NO_SIDE_EFFECTS = ("Write", "Edit", "NotebookEdit", "Bash", "Agent", "Task")

#: Variables a session sets for its children: with them a session started from inside another
#: one would take itself for part of it.
PARENT_SESSION_VARS = (
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_SSE_PORT",
)


@dataclass(frozen=True)
class TriggerCase:
    """A request, and whether the skill should load for it (``why``: which neighbour has it)."""

    id: str
    prompt: str
    should_load: bool
    why: str = ""


@dataclass(frozen=True)
class Observed:
    """What one session did. ``listed`` is the skill names it was offered, when it said."""

    loaded: bool
    by: str = ""  # 'Skill' (the tool) or 'Read' (its SKILL.md)
    listed: tuple[str, ...] | None = None
    model: str = ""


#: A runner gives one case to a fresh session and says what it did; it raises when the session
#: did not get far enough to tell.
Runner = Callable[[TriggerCase, str], Observed]


def load_trigger_cases(path: str | Path) -> list[TriggerCase]:
    """Cases from ``{"triggers": [{"id", "prompt", "should_load", "why"}]}``.

    :raises ValueError: when the file is not that, naming the file and the case.
    """
    name = Path(path).name
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("triggers") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError(f'{name}: expected {{"triggers": [...]}} with at least one case')
    cases = []
    for i, row in enumerate(rows):
        if not (
            isinstance(row, dict)
            and all(isinstance(row.get(k), str) and row[k] for k in ("id", "prompt"))
            and isinstance(row.get("should_load"), bool)
        ):
            raise ValueError(
                f"{name}, case {i}: needs a string `id` and `prompt`, and a true or false `should_load`"
            )
        why = row.get("why") or ""
        cases.append(TriggerCase(row["id"], row["prompt"], row["should_load"], str(why)))
    _check_ids(cases)
    return cases


def _check_ids(cases: Sequence[TriggerCase]) -> None:
    ids = [c.id for c in cases]
    if repeated := sorted({i for i in ids if ids.count(i) > 1}):
        raise ValueError(f"case ids must be unique, repeated: {repeated}")


def _is_named(called, skill: str) -> bool:
    """Whether *called* (``name`` or ``scope:name``, as a session writes it) is *skill*."""
    called = str(called or "").lstrip("/")
    return called == skill or (":" not in skill and called.endswith(f":{skill}"))


def skill_loaded(event: dict, skill: str) -> str:
    """How a stream-json *event* loads *skill*: ``'Skill'`` (a call to the skill tool with its
    name), ``'Read'`` (a read of the ``SKILL.md`` in its folder), or ``''``.

    >>> call = lambda name, **given: {"type": "assistant", "message": {"content": [
    ...     {"type": "tool_use", "name": name, "input": given}]}}
    >>> skill_loaded(call("Skill", skill="tools:naming"), "naming")
    'Skill'
    >>> skill_loaded(call("Read", file_path="/x/naming/SKILL.md"), "naming")
    'Read'
    >>> skill_loaded(call("Skill", skill="renaming"), "naming")
    ''
    """
    if event.get("type") != "assistant":
        return ""
    content = (event.get("message") or {}).get("content")
    for block in content if isinstance(content, list) else ():
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        given = block.get("input")
        given = given if isinstance(given, dict) else {}
        if block.get("name") == "Skill" and _is_named(given.get("skill"), skill):
            return "Skill"
        if block.get("name") == "Read":
            parts = str(given.get("file_path") or "").replace("\\", "/").split("/")
            if parts[-2:] == [skill.rpartition(":")[2], "SKILL.md"]:
                return "Read"
    return ""


def observe(lines: Iterable[str], skill: str) -> Observed:
    """What a session did, from its ``stream-json`` *lines*, read no further than the first
    load of *skill*.

    :raises RuntimeError: the lines end before the session did, or it ended in an error:
        that it did not load the skill then says nothing.
    """
    listed, model = None, ""
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            model = str(event.get("model") or "")
            if isinstance(event.get("skills"), list):
                listed = tuple(str(s) for s in event["skills"])
        if by := skill_loaded(event, skill):
            return Observed(True, by, listed, model)
        if event.get("type") == "result":
            # out of turns is an answer (it had its chances); any other error is none
            subtype = event.get("subtype")
            if event.get("is_error") and subtype != "error_max_turns":
                raise RuntimeError(f"the session failed: {event.get('result') or subtype}")
            return Observed(False, "", listed, model)
    raise RuntimeError("the session ended without a result")


def claude_runner(
    cwd: str | Path = ".",
    *,
    command: Sequence[str] = ("claude",),
    max_turns: int = DFLT_MAX_TURNS,
    timeout: float = DFLT_TIMEOUT,
    disallowed: Sequence[str] = NO_SIDE_EFFECTS,
    extra_args: Sequence[str] = (),
) -> Runner:
    """A runner that starts a fresh headless Claude Code session in *cwd* for every run.

    Each run is a paid model session, billed as ``claude -p`` is in this environment (an
    ``ANTHROPIC_API_KEY`` that is set is used). The prompt is the case's request and nothing
    else. The session gets no MCP server and none of the *disallowed* tools, and is ended as
    soon as the skill loads, or after *timeout* seconds.
    """

    def run(case: TriggerCase, skill: str) -> Observed:
        argv = [
            *command, "-p", "--output-format", "stream-json", "--verbose",
            "--max-turns", str(max_turns), "--permission-mode", "default",
            "--strict-mcp-config", "--no-session-persistence",
            f"--disallowedTools={','.join(disallowed)}", *extra_args,
        ]  # fmt: skip
        env = {k: v for k, v in os.environ.items() if k not in PARENT_SESSION_VARS}
        # the request goes in on stdin: one that starts with "-" is no option
        proc = subprocess.Popen(
            argv, cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )  # fmt: skip
        late = threading.Event()

        def stop():
            late.set()
            _end(proc)

        timer = threading.Timer(timeout, stop)
        timer.start()
        try:
            try:
                proc.stdin.write(case.prompt)
                proc.stdin.close()
            except OSError:
                pass  # it ended before reading: observe says so
            return observe(proc.stdout, skill)
        except RuntimeError as error:
            if late.is_set():
                raise RuntimeError(f"stopped after {timeout:g} s") from error
            raise
        finally:
            timer.cancel()
            _end(proc)
            proc.stdout.close()
            proc.wait()

    return run


def _end(proc: subprocess.Popen) -> None:
    """End *proc* and what it started."""
    if proc.poll() is not None:
        return
    try:
        if hasattr(os, "killpg"):
            os.killpg(proc.pid, signal.SIGKILL)
        else:  # pragma: no cover - Windows
            proc.kill()
    except (ProcessLookupError, PermissionError):
        pass


@dataclass
class CaseResult:
    """The runs of one case: how many loaded the skill, how many did not, and the errors."""

    case: TriggerCase
    loaded: int = 0
    not_loaded: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def completed(self) -> int:
        return self.loaded + self.not_loaded

    @property
    def passed(self) -> int:
        """The runs that did what the case asks for."""
        return self.loaded if self.case.should_load else self.not_loaded


@dataclass
class TriggerReport:
    """Every case's runs, counted per direction. A run whose session failed is left out of
    the rates and listed: it says nothing about the skill's description."""

    skill: str
    runs: int
    results: list[CaseResult] = field(default_factory=list)
    models: tuple[str, ...] = ()
    #: how many skills the sessions were offered (the result depends on the neighbours), and
    #: whether this one was among them; ``None`` when no session said
    skills_listed: int | None = None
    was_listed: bool | None = None

    def _side(self, should_load: bool | None) -> list[CaseResult]:
        return [
            r for r in self.results if should_load in (None, r.case.should_load)
        ]

    def passed(self, should_load: bool | None = None) -> int:
        return sum(r.passed for r in self._side(should_load))

    def completed(self, should_load: bool | None = None) -> int:
        return sum(r.completed for r in self._side(should_load))

    def errored(self) -> int:
        return sum(len(r.errors) for r in self.results)

    def rate(self, should_load: bool | None = None) -> float | None:
        """Passed over completed runs of one direction (``None``: both), or ``None`` when no
        run of it completed."""
        done = self.completed(should_load)
        return self.passed(should_load) / done if done else None

    def to_dict(self) -> dict:
        def side(should_load):
            return {
                "passed": self.passed(should_load),
                "completed": self.completed(should_load),
                "rate": self.rate(should_load),
            }

        return {
            "skill": self.skill,
            "runs": self.runs,
            "should_load": side(True),
            "should_not_load": side(False),
            "errored": self.errored(),
            "models": list(self.models),
            "skills_listed": self.skills_listed,
            "was_listed": self.was_listed,
            "cases": [
                {
                    **asdict(r.case),
                    "loaded": r.loaded,
                    "not_loaded": r.not_loaded,
                    "passed": r.passed,
                    "errors": r.errors,
                }
                for r in self.results
            ],
        }

    def __str__(self) -> str:
        def side(should_load, label):
            done = self.completed(should_load)
            if not self._side(should_load):
                return f"{label}: no case"
            if not done:
                return f"{label}: no run completed"
            return f"{label}: {self.passed(should_load)}/{done} ({self.rate(should_load):.0%})"

        lines = [
            f"Trigger `{self.skill}`: {len(self.results)} case(s) x {self.runs} run(s)",
            f"  {side(True, 'loads when it should')}",
            f"  {side(False, 'stays unloaded when it should')}",
        ]
        if self.was_listed is False:
            lines.append(
                f"  WARNING: no session was offered `{self.skill}` (not installed there, or "
                "switched off): the counts say nothing about its description"
            )
        if self.skills_listed is not None:
            lines.append(f"  skills listed in the session: {self.skills_listed}")
        for r in self.results:
            want = "should load" if r.case.should_load else "should not load"
            why = f"; {r.case.why}" if r.case.why else ""
            lines.append(
                f"  {r.case.id} ({want}{why}): {r.passed}/{r.completed} as it should"
            )
            lines += [f"    error: {e}" for e in r.errors]
        return "\n".join(lines)


def run_triggers(
    cases: Iterable[TriggerCase],
    *,
    skill: str,
    runner: Runner,
    runs: int = 1,
    workers: int = DFLT_WORKERS,
) -> TriggerReport:
    """Give every case to *runner* ``runs`` times (at most *workers* at once) and count.

    A run that raises is recorded, never raised.

    :raises ValueError: no case, two cases share an id, or a count below 1.
    """
    cases = list(cases)
    if not cases:
        raise ValueError("there is no trigger case to run")
    if runs < 1 or workers < 1:
        raise ValueError("runs and workers must be at least 1")
    _check_ids(cases)

    def attempt(case: TriggerCase) -> Observed | str:
        try:
            return runner(case, skill)
        except Exception as error:
            return f"{type(error).__name__}: {error}"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(attempt, [c for c in cases for _ in range(runs)]))
    report = TriggerReport(skill, runs)
    seen = [o for o in outcomes if isinstance(o, Observed)]
    for i, case in enumerate(cases):
        result = CaseResult(case)
        for outcome in outcomes[i * runs : (i + 1) * runs]:
            if isinstance(outcome, str):
                result.errors.append(outcome)
            elif outcome.loaded:
                result.loaded += 1
            else:
                result.not_loaded += 1
        report.results.append(result)
    report.models = tuple(sorted({o.model for o in seen if o.model}))
    listings = [o.listed for o in seen if o.listed is not None]
    if listings:
        report.skills_listed = max(map(len, listings))
        report.was_listed = any(_is_named(n, skill) for names in listings for n in names)
    return report


def exam_line(
    report: TriggerReport,
    *,
    subject: str,
    exam: str,
    model: str = "",
    subject_version: str | None = None,
    when: str | None = None,
    **extra,
) -> dict | None:
    """One machine-readable result of a trigger run, in the fields of equerry's ``ExamLine``
    (as :func:`opsward.evals.exam_line`): both directions together as the result, each on its
    own under ``directions``. ``None`` when the run says nothing about the skill: a direction
    that has cases completed no run, or no session was offered the skill.

    >>> cases = [TriggerCase("t1", "a", True), TriggerCase("t2", "b", False)]
    >>> r = run_triggers(cases, skill="x", runner=lambda c, s: Observed(True, model="m"))
    >>> line = exam_line(r, subject="skill:x", exam="cases.json", when="2026-12-22")
    >>> line["kind"], line["pass"], line["total"], line["model"]
    ('trigger', 1, 2, 'm')
    >>> line["directions"]
    {'should_load': {'pass': 1, 'total': 1}, 'should_not_load': {'pass': 0, 'total': 1}}
    """
    sides = {"should_load": True, "should_not_load": False}
    asked = {k: v for k, v in sides.items() if report._side(v)}
    if report.was_listed is False or not all(
        report.completed(side) for side in asked.values()
    ):
        return None
    import datetime

    line = {
        "when": when
        or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "subject": subject,
        "exam": exam,
        "kind": "trigger",
        "status": "run",
        "pass": report.passed(),
        "total": report.completed(),
        "cases": len(report.results),
        "trials": report.runs,
        "model": ", ".join(report.models) or model or "unknown",
        "directions": {
            k: {"pass": report.passed(v), "total": report.completed(v)}
            for k, v in asked.items()
        },
        "graders": ["program"],
        "cost": {"sessions": report.runs * len(report.results)},
        "run_by": "opsward eval --trigger",
    }
    if report.skills_listed is not None:
        line["skills_listed"] = report.skills_listed
    if report.errored():
        line["errored"] = report.errored()
    if subject_version:
        line["subject_version"] = subject_version
    line.update({k: v for k, v in extra.items() if v is not None})
    return line
