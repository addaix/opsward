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
>>> eager = lambda case, names: Observed(loaded=True)
>>> report = run_triggers(cases, skill="naming", runner=eager)
>>> report.rate(True), report.rate(False)
(1.0, 0.0)
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

DFLT_TIMEOUT = 300.0
DFLT_MAX_TURNS = 10
DFLT_WORKERS = 2

#: The only built-in tools a trigger session gets: it has to pick a skill, not do the work.
READ_ONLY_TOOLS = ("Skill", "Read", "Glob", "Grep")

#: Variables a session sets for its children: with them a session started from inside another
#: one would take itself for part of it, or take over its effort.
PARENT_SESSION_VARS = (
    "CLAUDECODE",
    "CLAUDE_EFFORT",
    "CLAUDE_PID",
    "CLAUDE_CODE_BRIDGE_SESSION_ID",
    "CLAUDE_CODE_CHILD_NOTES_DIR",
    "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_MESSAGING_SOCKET",
    "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_SSE_PORT",
    "CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS",
)

#: How long a session's output may stay silent after the session itself has ended (something
#: it started still holds the pipe).
_GRACE = 1.0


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


class NotOffered(RuntimeError):
    """The session was never offered the skill, so that it did not load says nothing."""

    def __init__(self, names: Sequence[str], listed: tuple[str, ...], model: str = ""):
        super().__init__(
            f"the session was not offered {names[0]!r} ({len(listed)} skills listed)"
        )
        self.listed, self.model = listed, model


#: A runner gives one case to a fresh session and says what it did with the skill, given every
#: name it answers to; it raises when the session says nothing about the skill (it failed, was
#: stopped, or was not offered it: :class:`NotOffered`). One that has a ``stop()`` is told to
#: end its sessions when the run is interrupted.
Runner = Callable[[TriggerCase, Sequence[str]], Observed]


def load_trigger_cases(path: str | Path) -> list[TriggerCase]:
    """Cases from ``{"triggers": [{"id", "prompt", "should_load", "why"}]}``.

    :raises ValueError: when the file is not that, naming the file and the case.
    """
    name = Path(path).name
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("triggers") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError(
            f'{name}: expected {{"triggers": [...]}} with at least one case'
        )
    cases = []
    for i, row in enumerate(rows):
        if not (
            isinstance(row, dict)
            and all(
                isinstance(row.get(k), str) and row[k].strip() for k in ("id", "prompt")
            )
            and isinstance(row.get("should_load"), bool)
        ):
            raise ValueError(
                f"{name}, case {i}: needs a string `id` and `prompt`, and a true or false `should_load`"
            )
        why = row.get("why") or ""
        cases.append(
            TriggerCase(row["id"], row["prompt"], row["should_load"], str(why))
        )
    _check(cases)
    return cases


def _check(cases: Sequence[TriggerCase]) -> None:
    ids = [c.id for c in cases]
    if repeated := sorted({i for i in ids if ids.count(i) > 1}):
        raise ValueError(f"case ids must be unique, repeated: {repeated}")
    if slash := [c.id for c in cases if c.prompt.lstrip().startswith("/")]:
        raise ValueError(
            f"a prompt that starts with `/` is a command, not a request (it loads a skill by name): {slash}"
        )


def _own_names(names: Sequence[str], listed: Sequence[str]) -> set[str]:
    """The names under which a session that listed its skills calls the skill *names* (one
    skill, every name it answers to, its own first): the first of them that is listed, since
    a later one may then be another skill's; else, in the same order, ``scope:name``, as a
    plugin's or a folder's skill is listed. Empty when the session was not offered it.

    >>> sorted(_own_names(["naming"], ["x", "tools:naming"]))
    ['tools:naming']
    >>> sorted(_own_names(["naming"], ["naming", "other:naming"]))
    ['naming']
    >>> sorted(_own_names(["deploy-staging", "deploy"], ["deploy", "deploy-staging"]))
    ['deploy-staging']
    """
    for name in names:
        if name in listed:
            return {name}
    for name in names:
        if scoped := {n for n in listed if n.rpartition(":")[2] == name}:
            return scoped
    return set()


def skill_loaded(event: dict, names: Iterable[str], *, any_scope: bool = False) -> str:
    """How a stream-json *event* loads the skill called one of *names*: ``'Skill'`` (a call to
    the skill tool), ``'Read'`` (a read of the ``SKILL.md`` in its folder), or ``''``.
    *any_scope* takes ``scope:name`` for ``name`` (a session that did not list its skills).

    >>> call = lambda name, **given: {"type": "assistant", "message": {"content": [
    ...     {"type": "tool_use", "name": name, "input": given}]}}
    >>> skill_loaded(call("Skill", skill="naming"), ["naming"])
    'Skill'
    >>> skill_loaded(call("Read", file_path="/x/naming/SKILL.md"), ["naming"])
    'Read'
    >>> skill_loaded(call("Skill", skill="renaming"), ["naming"])
    ''
    """
    if event.get("type") != "assistant":
        return ""
    names = set(names)
    content = (event.get("message") or {}).get("content")
    for block in content if isinstance(content, list) else ():
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        given = block.get("input")
        given = given if isinstance(given, dict) else {}
        if block.get("name") == "Skill":
            called = str(given.get("skill") or "").lstrip("/")
            if called in names or (any_scope and called.rpartition(":")[2] in names):
                return "Skill"
        if block.get("name") == "Read":
            parts = str(given.get("file_path") or "").replace("\\", "/").split("/")
            if (
                parts[-1] == "SKILL.md"
                and parts[-2:-1]
                and parts[-2] in {n.rpartition(":")[2] for n in names}
            ):
                return "Read"
    return ""


def observe(lines: Iterable[str], names: Sequence[str]) -> Observed:
    """What a session did with the skill called one of *names*, from its ``stream-json``
    *lines*, read no further than the first load.

    "Not loaded" is an answer only from a session that started and then finished or ran out
    of turns.

    :raises NotOffered: the session listed its skills, and this one is not among them. Said
        as soon as it is known: the session need not go on.
    :raises RuntimeError: the session ended in any other way, or its lines stop before it did.
    """
    started, listed, model, own = False, None, "", set(names)
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            started, model = True, str(event.get("model") or "")
            if isinstance(event.get("skills"), list):
                listed = tuple(str(s) for s in event["skills"])
                own = _own_names(names, listed)
                if not own:
                    raise NotOffered(names, listed, model)
        if by := skill_loaded(event, own, any_scope=listed is None):
            return Observed(True, by, listed, model)
        if event.get("type") == "result":
            if not started or not _took_its_turns(event):
                keys = ("result", "terminal_reason", "subtype")
                fine = (
                    "success",
                    "completed",
                )  # the session's end, not what went wrong
                said = "; ".join(
                    str(event[k])[:200]
                    for k in keys
                    if event.get(k) and event[k] not in fine
                )
                raise RuntimeError(f"the session failed: {said or 'no reason given'}")
            return Observed(False, "", listed, model)
    raise RuntimeError("the session ended without a result")


def _took_its_turns(result: dict) -> bool:
    """Whether a ``result`` event ends a session that had its chances: it finished, or it ran
    out of turns (which the event may call an error)."""
    if result.get("num_turns") == 0:
        return False  # answered without the model: a local command
    subtype, reason = result.get("subtype"), result.get("terminal_reason")
    if subtype == "error_max_turns":
        return True
    finished = subtype == "success" and not result.get("is_error")
    return finished and reason in (None, "completed", "max_turns")


def claude_runner(
    cwd: str | Path = ".",
    *,
    command: Sequence[str] = ("claude",),
    max_turns: int = DFLT_MAX_TURNS,
    timeout: float = DFLT_TIMEOUT,
    tools: Sequence[str] = READ_ONLY_TOOLS,
    extra_args: Sequence[str] = (),
) -> Runner:
    """A runner that starts a fresh headless Claude Code session in *cwd* for every run.

    Each run is a paid model session, billed as ``claude -p`` is in this environment (an
    ``ANTHROPIC_API_KEY`` that is set is used). The prompt is the case's request and nothing
    else. The session gets only the built-in *tools* and no MCP server; the user's and the
    project's hooks run in it as in any session. It is ended, with what it started, as soon as
    the skill loads or after *timeout* seconds, and by the runner's ``stop()``.
    """
    live: set[subprocess.Popen] = set()
    lock, stopped = threading.Lock(), threading.Event()

    def start(errors) -> subprocess.Popen:
        program = (
            shutil.which(command[0]) or command[0]
        )  # Windows: `claude` is claude.cmd
        argv = [
            program, *command[1:], "-p", "--output-format", "stream-json", "--verbose",
            "--max-turns", str(max_turns), "--permission-mode", "default",
            "--strict-mcp-config", "--no-session-persistence",
            f"--tools={','.join(tools)}", *extra_args,
        ]  # fmt: skip
        env = {k: v for k, v in os.environ.items() if k not in PARENT_SESSION_VARS}
        with lock:  # a session started while stop() runs would be missed by it
            if stopped.is_set():
                raise RuntimeError("the run was stopped")
            proc = subprocess.Popen(
                argv, cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace",
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                start_new_session=True,
            )  # fmt: skip
            live.add(proc)
        return proc

    def run(case: TriggerCase, names: Sequence[str]) -> Observed:
        with tempfile.TemporaryFile() as errors:
            proc = start(errors)
            try:
                # the request goes in on stdin: one that starts with "-" is no option
                _in_background(_send, proc.stdin, case.prompt)
                return observe(_lines(proc, timeout=timeout), names)
            except NotOffered:
                raise
            except RuntimeError as error:
                errors.seek(0)
                said = errors.read().decode("utf-8", "replace").strip()[-300:]
                raise RuntimeError(
                    f"{error}: {said}" if said else str(error)
                ) from error
            finally:
                _end(proc)
                with lock:
                    live.discard(proc)

    def stop() -> None:
        stopped.set()
        with lock:
            for proc in live:  # all of them first, then wait: this may be interrupted
                _kill(proc)

    run.stop = stop  # type: ignore[attr-defined]
    return run


def _in_background(function: Callable, *args) -> None:
    threading.Thread(target=function, args=args, daemon=True).start()


def _send(stream, text: str) -> None:
    try:
        stream.write(text)
        stream.close()
    except (OSError, ValueError):
        pass  # the session ended before reading it: its output says so


def _lines(proc: subprocess.Popen, *, timeout: float) -> Iterator[str]:
    """The lines *proc* writes, until it ends or for *timeout* seconds, whoever else holds its
    output open.

    :raises RuntimeError: the time is up.
    """
    lines: queue.SimpleQueue = queue.SimpleQueue()

    def read():
        try:
            with proc.stdout as out:
                for line in out:
                    lines.put(line)
        except (OSError, ValueError):
            pass
        lines.put(None)

    _in_background(read)
    deadline, ended_at = time.monotonic() + timeout, None
    while True:
        try:
            line = lines.get(timeout=0.2)
        except queue.Empty:
            now = time.monotonic()
            if ended_at is None and proc.poll() is not None:
                ended_at = now
            if ended_at is not None and now - ended_at > _GRACE:
                return
            line = ""
        if line is None:
            return
        if time.monotonic() > deadline:
            raise RuntimeError(f"stopped after {timeout:g} s")
        if line:
            yield line


def _kill(proc: subprocess.Popen) -> None:
    """Kill *proc* and what it started, also when *proc* itself has ended already."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(proc.pid, signal.SIGKILL)
        else:  # pragma: no cover - Windows
            proc.kill()
    except (ProcessLookupError, PermissionError):
        pass


def _end(proc: subprocess.Popen) -> None:
    _kill(proc)
    proc.wait()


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
    #: whether each was offered this one; ``None`` when no session said
    skills_listed: int | None = None
    was_listed: bool | None = None
    #: why the run ended before every case had its runs, if it did
    stopped: str = ""

    def _side(self, should_load: bool | None) -> list[CaseResult]:
        return [r for r in self.results if should_load in (None, r.case.should_load)]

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
            "stopped": self.stopped,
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
        if self.stopped:
            lines.append(f"  STOPPED: {self.stopped}")
        elif self.was_listed is None and self.completed():
            lines.append(
                f"  not known whether the sessions were offered `{self.skill}`"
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
    aliases: Sequence[str] = (),
    runs: int = 1,
    workers: int = DFLT_WORKERS,
) -> TriggerReport:
    """Give every case to *runner* ``runs`` times (at most *workers* at once) and count.

    *aliases* are the other names the skill answers to (its folder's, when its frontmatter
    names it otherwise). A run that raises is recorded, never raised. A session that is not
    offered the skill stops the run: the others would say as little and cost as much. An
    interrupt ends the sessions under way (the runner's ``stop()``) before it is raised.

    :raises ValueError: no case, a case :func:`load_trigger_cases` would refuse, or a count
        below 1.
    """
    cases, names = list(cases), [skill, *aliases]
    if not cases:
        raise ValueError("there is no trigger case to run")
    if runs < 1 or workers < 1:
        raise ValueError("runs and workers must be at least 1")
    _check(cases)
    absent = threading.Event()

    def attempt(case: TriggerCase) -> Observed | Exception | None:
        if absent.is_set():
            return None  # not started
        try:
            return runner(case, names)
        except NotOffered as error:
            absent.set()
            return error
        except Exception as error:
            return error

    stop = getattr(runner, "stop", lambda: None)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        try:
            futures = [pool.submit(attempt, c) for c in cases for _ in range(runs)]
            outcomes = [f.result() for f in futures]
        except BaseException:
            try:
                stop()
            except BaseException:  # a second interrupt: no session is left behind
                stop()
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    report = TriggerReport(skill, runs)
    for i, case in enumerate(cases):
        result = CaseResult(case)
        for outcome in outcomes[i * runs : (i + 1) * runs]:
            if isinstance(outcome, Exception):
                result.errors.append(f"{type(outcome).__name__}: {outcome}")
            elif outcome is not None and outcome.loaded:
                result.loaded += 1
            elif outcome is not None:
                result.not_loaded += 1
        report.results.append(result)
    seen = [o for o in outcomes if isinstance(o, (Observed, NotOffered))]
    report.models = tuple(sorted({o.model for o in seen if o.model}))
    listings = [o.listed for o in seen if o.listed is not None]
    if listings:
        report.skills_listed = max(map(len, listings))
        report.was_listed = not absent.is_set()
    if absent.is_set():
        report.stopped = (
            f"a session was not offered `{skill}` (not installed there, or switched off); "
            f"{outcomes.count(None)} run(s) not started"
        )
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
    that has cases completed no run, or a session was not offered the skill.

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
