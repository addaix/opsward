"""Eval harness (opsward#17, gap 3): opt-in, report-only quality signals beyond the rubric.

Two layers, both of which *report* and never gate (model calls cost money and are
nondeterministic, so the deterministic rubric stays the only gate):

* **LLM-as-judge** for the rubric's subjective dimensions (actionability, conciseness):
  :func:`judge_claude_md` asks a *judge* to score CLAUDE.md against an explicit rubric,
  ``samples`` times, and reports the median next to the rubric's own score.
* **Golden tasks**: :func:`run_golden_tasks` runs an *agent* on repo-specific tasks with
  and without a candidate config, and checks each output against the task's ``expect`` /
  ``forbid`` patterns. The with-minus-without pass rate is the signal that a config helps.
  :func:`run_primitive_eval` is the same two arms for one skill or agent: the config as it
  is, with and without that primitive's text, and a bound on the delta below which the
  primitive is flagged as hurting (``--primitive NAME --min-delta BOUND``).

The judge and the agent are injected. :func:`rubric_judge` (the default judge) and
:func:`echo_agent` are free and deterministic -- they exercise the harness and anchor the
scale -- while :func:`anthropic_judge` and :func:`anthropic_agent` make paid calls through
the ``anthropic`` SDK (``pip install 'opsward[eval]'``) and are never used by default.
:func:`claude_cli_judge` asks the same questions through the Claude Code CLI, on a Claude
subscription and without an API key (``pip install 'opsward[claude-cli]'``).

>>> report = judge_claude_md("# P\\n\\n## Commands\\n\\n```bash\\npytest\\n```\\n")
>>> sorted(report.scores), report.judge
(['actionability', 'conciseness'], 'rubric')
>>> tasks = [GoldenTask("kw", "Write f(a, b, c)", expect=[r"\\*,"])]
>>> golden = run_golden_tasks(tasks, agent=echo_agent, config="Use `*,` before the 3rd arg.")
>>> golden.delta()
1.0
"""

from __future__ import annotations

import json
import re
import statistics
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

#: Default model for the paid judge and agent; override with ``model=``.
DFLT_JUDGE_MODEL = "claude-opus-5-5"
DFLT_MAX_TOKENS = 16000

#: Explicit rubrics: vague "rate the quality" prompts give noise, anchored bands do not.
JUDGE_RUBRICS: dict[str, dict] = {
    "actionability": {
        "max": 15,
        "question": "Can a coding agent act on these instructions without guessing?",
        "bands": {
            "13-15": "Every instruction names a concrete command, path, pattern or rule; nothing needs interpretation.",
            "9-12": 'Mostly concrete; a few instructions are vague ("keep code clean") or lack the command to run.',
            "5-8": "About half is aspiration or description rather than instruction.",
            "1-4": "Mostly generic advice an agent cannot turn into an action.",
            "0": "Empty, or nothing actionable.",
        },
    },
    "conciseness": {
        "max": 15,
        "question": "Is it dense and scannable, with every line earning its place in an agent's context?",
        "bands": {
            "13-15": "No filler, no repetition, no prose where a list or a command would do; detail lives in linked docs.",
            "9-12": "Mostly tight; some repetition or paragraphs that could be one line.",
            "5-8": "Noticeable padding: restated points, long explanations an agent does not need every session.",
            "1-4": "Bloated: the useful instructions are hard to find.",
            "0": "Empty.",
        },
    },
}
DFLT_DIMENSIONS = tuple(JUDGE_RUBRICS)

_JUDGE_TEMPLATE = """You are grading one dimension of a CLAUDE.md file, the instructions a coding agent reads at the start of every session.

Dimension: {dimension}
Question: {question}
Score bands (integer 0-{max}):
{bands}

Rules:
- Judge only against this rubric. Length is not quality: do not reward a longer file, and do not reward a confident or authoritative tone.
- Quote the lines that decide the score before giving it.
- Reply with one JSON object and nothing else: {{"reasoning": "<your quotes and argument>", "score": <integer 0-{max}>}}

<claude_md>
{content}
</claude_md>"""


@dataclass(frozen=True)
class JudgeRequest:
    """One dimension to judge: the rubric, the content, and the rendered prompt."""

    dimension: str
    content: str

    @property
    def rubric(self) -> dict:
        return JUDGE_RUBRICS[self.dimension]

    @property
    def prompt(self) -> str:
        r = self.rubric
        bands = "\n".join(f"- {band}: {text}" for band, text in r["bands"].items())
        return _JUDGE_TEMPLATE.format(
            dimension=self.dimension,
            question=r["question"],
            max=r["max"],
            bands=bands,
            content=self.content,
        )


#: A judge reads a request and returns its raw reply (expected: the JSON object above).
Judge = Callable[[JudgeRequest], str]


def rubric_judge(request: JudgeRequest) -> str:
    """The free, deterministic judge: answers with opsward's own rubric score.

    It exercises the harness end to end and anchors the scale (a real judge's scores are
    read next to it), but it is not an independent opinion.
    """
    from opsward import score

    dim = {
        "actionability": score._dim_actionability,
        "conciseness": score._dim_conciseness,
    }
    notes: list[str] = []
    value = dim[request.dimension](request.content, notes)
    return json.dumps({"reasoning": "; ".join(notes) or "rubric score", "score": value})


rubric_judge.judge_name = "rubric"  # type: ignore[attr-defined]


def _client(client):
    if client is not None:
        return client
    try:
        import anthropic
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise ImportError(
            "the paid judge needs the anthropic SDK: pip install 'opsward[eval]'"
        ) from error
    return anthropic.Anthropic()


def _text_of(response) -> str:
    if getattr(response, "stop_reason", None) == "refusal":
        raise RuntimeError("the model declined the request (stop_reason: refusal)")
    return "".join(
        b.text for b in response.content if getattr(b, "type", None) == "text"
    )


def _create(
    client, *, model: str, max_tokens: int, messages: list, system: str | None = None
):
    kwargs = dict(
        model=model,
        max_tokens=max_tokens,
        messages=messages,
        # On a policy decline the API re-runs the request on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if system:
        kwargs["system"] = system
    return client.beta.messages.create(**kwargs)


def anthropic_judge(
    *, model: str = DFLT_JUDGE_MODEL, client=None, max_tokens: int = DFLT_MAX_TOKENS
) -> Judge:
    """A paid judge over the Messages API. ``client`` defaults to ``anthropic.Anthropic()``."""
    client = _client(client)

    def judge(request: JudgeRequest) -> str:
        messages = [{"role": "user", "content": request.prompt}]
        return _text_of(
            _create(client, model=model, max_tokens=max_tokens, messages=messages)
        )

    judge.judge_name = model  # type: ignore[attr-defined]
    return judge


def claude_cli_judge(
    *, model: str = DFLT_JUDGE_MODEL, complete: Callable[..., object] | None = None
) -> Judge:
    """A judge through the Claude Code CLI (``claude -p``), on a Claude subscription.

    ``model`` is a name the CLI takes (``opus``, ``haiku`` or a full id), with or without
    aix's ``claude-cli/`` prefix. ``complete`` is the seam: ``(messages, *, model) ->
    completion`` with a ``texts`` sequence, by default
    ``aix.claude_cli.claude_cli_complete``, which drops API credentials from the call's
    environment. With the default, the login the CLI reports is checked once, here.

    :raises ImportError: the default is asked for and aix is not installed.
    :raises RuntimeError: the CLI is missing, or is not signed in to a subscription.
    """
    if complete is None:
        try:
            from aix.claude_cli import claude_cli_complete, claude_cli_login
        except ImportError as error:  # pragma: no cover - depends on the environment
            raise ImportError(
                "the subscription judge needs aix: pip install 'opsward[claude-cli]'"
            ) from error
        claude_cli_login()
        complete = claude_cli_complete

    model = f"claude-cli/{model.removeprefix('claude-cli/')}"

    def judge(request: JudgeRequest) -> str:
        messages = [{"role": "user", "content": request.prompt}]
        return "".join(complete(messages, model=model).texts)

    judge.judge_name = model  # type: ignore[attr-defined]
    return judge


def parse_verdict(reply: str, *, max_score: int) -> tuple[int, str]:
    """``(score, reasoning)`` from a judge reply: the *last* JSON object in it with a ``score``.

    The last, because a judge that quotes a snippet or restates the format writes its
    verdict at the end. ``9``, ``9.0`` and ``"9"`` are all read as 9.

    :raises ValueError: no JSON object with a ``score``, or one that is not an integer in
        ``0..max_score``.

    >>> parse_verdict('Quote {"a": 1}. Verdict: {"reasoning": "ok", "score": 12}', max_score=15)
    (12, 'ok')
    """
    decoder = json.JSONDecoder()
    verdict = None
    for start in (i for i, ch in enumerate(reply) if ch == "{"):
        try:
            data, _ = decoder.raw_decode(reply, start)
        except ValueError:
            continue
        if isinstance(data, dict) and "score" in data:
            verdict = data
    if verdict is None:
        raise ValueError("no JSON object with a `score` in the judge reply")
    value = _as_int(verdict["score"])
    if value is None or not 0 <= value <= max_score:
        raise ValueError(
            f"score must be an integer in 0..{max_score}, got {verdict['score']!r}"
        )
    return value, str(verdict.get("reasoning", ""))


def _as_int(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    return None


@dataclass
class DimensionVerdict:
    """A dimension's judged score (median of the samples) next to the rubric's own."""

    score: float | None
    max_score: int
    rubric_score: int
    samples: list[int] = field(default_factory=list)
    reasoning: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def spread(self) -> int:
        return max(self.samples) - min(self.samples) if self.samples else 0


@dataclass
class JudgeReport:
    """Every judged dimension. Report-only: nothing here is meant to fail a build."""

    judge: str
    scores: dict[str, DimensionVerdict] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "judge": self.judge,
            "scores": {k: asdict(v) for k, v in self.scores.items()},
        }

    def __str__(self) -> str:
        lines = [f"Judge: {self.judge}"]
        for name, v in self.scores.items():
            shown = "n/a" if v.score is None else f"{v.score:g}/{v.max_score}"
            extra = f", spread {v.spread}" if len(v.samples) > 1 else ""
            lines.append(
                f"  {name}: {shown} (rubric {v.rubric_score}/{v.max_score}{extra})"
            )
            lines += [f"    error: {e}" for e in v.errors]
        return "\n".join(lines)


def judge_claude_md(
    content: str,
    *,
    judge: Judge = rubric_judge,
    dimensions: Sequence[str] = DFLT_DIMENSIONS,
    samples: int = 1,
) -> JudgeReport:
    """Score CLAUDE.md ``content`` on each subjective dimension, ``samples`` times each.

    A reply that cannot be parsed is recorded as an error on its dimension, never raised.

    :raises ValueError: ``samples < 1`` or an unknown dimension (a mistake in the call).
    """
    if samples < 1:
        raise ValueError("samples must be at least 1")
    if unknown := [d for d in dimensions if d not in JUDGE_RUBRICS]:
        raise ValueError(
            f"unknown dimension(s) {unknown} (known: {', '.join(JUDGE_RUBRICS)})"
        )
    report = JudgeReport(
        judge=getattr(judge, "judge_name", getattr(judge, "__name__", "judge"))
    )
    for dimension in dimensions:
        request = JudgeRequest(dimension, content)
        max_score = request.rubric["max"]
        rubric_score, _ = parse_verdict(rubric_judge(request), max_score=max_score)
        verdict = DimensionVerdict(None, max_score, rubric_score)
        for _ in range(samples):
            try:
                value, why = parse_verdict(judge(request), max_score=max_score)
            except Exception as error:  # a bad sample is data, not a crash
                verdict.errors.append(f"{type(error).__name__}: {error}")
                continue
            verdict.samples.append(value)
            verdict.reasoning.append(why)
        if verdict.samples:
            verdict.score = statistics.median(verdict.samples)
        report.scores[dimension] = verdict
    return report


# -- golden tasks ------------------------------------------------------------------------


@dataclass(frozen=True)
class GoldenTask:
    """A repo-specific task, passed when the output matches every ``expect`` regex and no ``forbid``."""

    name: str
    prompt: str
    expect: Sequence[str] = ()
    forbid: Sequence[str] = ()

    def __post_init__(self):
        for field_name in ("expect", "forbid"):
            patterns = getattr(self, field_name)
            if isinstance(patterns, str) or not all(
                isinstance(p, str) for p in patterns
            ):
                raise ValueError(
                    f"task {self.name!r}: `{field_name}` must be a list of regexes"
                )
            for p in patterns:
                try:
                    re.compile(p)
                except (
                    re.error
                ) as error:  # a bad pattern must not look like an agent failure
                    raise ValueError(
                        f"task {self.name!r}: bad regex {p!r}: {error}"
                    ) from error

    def passed(self, output: str) -> bool:
        return all(re.search(p, output, flags=re.M) for p in self.expect) and not any(
            re.search(p, output, flags=re.M) for p in self.forbid
        )


#: An agent does a task under a config (CLAUDE.md text; ``""`` = no config) and returns its output.
Agent = Callable[[GoldenTask, str], str]


def echo_agent(task: GoldenTask, config: str) -> str:
    """The free agent: "does" the task by quoting its config, so a config that states the
    convention passes and an empty one does not. It tests the harness, not a model."""
    return f"{config}\n{task.prompt}"


def anthropic_agent(
    *, model: str = DFLT_JUDGE_MODEL, client=None, max_tokens: int = DFLT_MAX_TOKENS
) -> Agent:
    """A paid single-call agent: the config is the system prompt, the task the user turn."""
    client = _client(client)

    def agent(task: GoldenTask, config: str) -> str:
        messages = [{"role": "user", "content": task.prompt}]
        return _text_of(
            _create(
                client,
                model=model,
                max_tokens=max_tokens,
                messages=messages,
                system=config or None,
            )
        )

    return agent


#: Where a repo keeps its golden tasks, relative to its docs folder
#: (:func:`opsward.scan.docs_dir_for`: ``misc/docs`` for Python, ``docs`` for JS/TS).
DFLT_GOLDEN_TASKS_RELPATH = "evals/golden_tasks.json"


def golden_tasks_path(scan_result) -> Path:
    """The default golden-tasks file of a scanned project (it may not exist).

    >>> import tempfile
    >>> from opsward.scan import scan
    >>> root = Path(tempfile.mkdtemp())
    >>> _ = (root / "pyproject.toml").write_text("")
    >>> golden_tasks_path(scan(root, claude_config_dir=None)).relative_to(root).as_posix()
    'misc/docs/evals/golden_tasks.json'
    """
    from opsward.scan import docs_dir_for

    docs_dir = docs_dir_for(
        scan_result.project_root,
        scan_result.project_type,
        scan_result.docs_guide_path,
    )
    return docs_dir / DFLT_GOLDEN_TASKS_RELPATH


def load_golden_tasks(path: str | Path) -> list[GoldenTask]:
    """Tasks from a JSON list of ``{"name", "prompt", "expect": [...], "forbid": [...]}``."""
    name = Path(path).name
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{name}: expected a JSON list of tasks")
    tasks = []
    for i, d in enumerate(data):
        if not (
            isinstance(d, dict)
            and isinstance(d.get("name"), str)
            and isinstance(d.get("prompt"), str)
        ):
            raise ValueError(f"{name}, task {i}: needs a string `name` and `prompt`")
        for key in ("expect", "forbid"):
            if not isinstance(d.get(key, []), list):
                raise ValueError(f"{name}, task {i}: `{key}` must be a list of regexes")
        tasks.append(
            GoldenTask(
                d["name"],
                d["prompt"],
                tuple(d.get("expect", ())),
                tuple(d.get("forbid", ())),
            )
        )
    return tasks


@dataclass
class GoldenReport:
    """Per task and arm (``with`` / ``without`` the config): runs passed and runs that errored.

    A run whose agent raised is left out of its arm's pass rate (it says nothing about the
    config), so a flaky agent cannot skew :meth:`delta`; the errors are listed.
    """

    runs: int
    results: dict[str, dict[str, int]] = field(default_factory=dict)
    errors: dict[str, list[str]] = field(default_factory=dict)
    arm_label: str = "the config"  # what the "with" arm adds, for the text report

    def completed(self, arm: str) -> int:
        """Runs in ``arm`` whose agent did not raise (the sample size of its pass rate)."""
        return sum(self.runs - r[f"{arm}_errors"] for r in self.results.values())

    def rate(self, arm: str) -> float:
        """Passed / completed (non-errored) runs in ``arm``; 0.0 when none completed."""
        done = self.completed(arm)
        return sum(r[arm] for r in self.results.values()) / done if done else 0.0

    def delta(self) -> float:
        """Pass rate with the config minus without: positive means the config helps."""
        return self.rate("with") - self.rate("without")

    def to_dict(self) -> dict:
        return {
            "runs": self.runs,
            "results": self.results,
            "errors": self.errors,
            "with": self.rate("with"),
            "without": self.rate("without"),
            "delta": self.delta(),
        }

    def __str__(self) -> str:
        lines = [
            f"Golden tasks: {len(self.results)} x {self.runs} run(s); "
            f"pass rate {self.rate('with'):.0%} with {self.arm_label}, {self.rate('without'):.0%} without "
            f"(delta {self.delta():+.0%})"
        ]
        for name, r in self.results.items():
            arms = [
                f"{r[a]}/{self.runs - r[a + '_errors']} {a}"
                for a in ("with", "without")
            ]
            lines.append(f"  {name}: {', '.join(arms)}")
        lines += [
            f"  error in {name}: {e}"
            for name, errs in self.errors.items()
            for e in errs
        ]
        return "\n".join(lines)


def run_golden_tasks(
    tasks: Iterable[GoldenTask],
    *,
    agent: Agent,
    config: str,
    baseline: str = "",
    runs: int = 1,
) -> GoldenReport:
    """Run every task ``runs`` times under ``config`` and under ``baseline``; count passes.

    An agent error is recorded, never raised, and leaves that run out of the pass rate.

    :raises ValueError: two tasks share a name, or ``runs < 1``.
    """
    tasks = list(tasks)
    if runs < 1:
        raise ValueError("runs must be at least 1")
    names = [t.name for t in tasks]
    if dupes := sorted({n for n in names if names.count(n) > 1}):
        raise ValueError(f"task names must be unique, repeated: {dupes}")
    report = GoldenReport(runs=runs)
    for task in tasks:
        counts = {"with": 0, "without": 0, "with_errors": 0, "without_errors": 0}
        report.results[task.name] = counts
        for arm, text in (("with", config), ("without", baseline)):
            for _ in range(runs):
                try:
                    counts[arm] += task.passed(agent(task, text))
                except Exception as error:
                    counts[f"{arm}_errors"] += 1
                    report.errors.setdefault(task.name, []).append(
                        f"{arm}: {type(error).__name__}: {error}"
                    )
    return report


# --------------------------------------------------------------------------- one primitive


@dataclass(frozen=True)
class Primitive:
    """One skill or agent of a project, as the text a run would have installed."""

    kind: str  # 'skill' | 'agent'
    name: str
    text: str
    path: Path | None = None  # the file the text was read from


def find_primitive(scan_result, spec: str) -> Primitive:
    """The skill or agent named ``spec`` (``name``, ``skill:name`` or ``agent:name``).

    A skill and its subagent twin share a name: the bare name is then ambiguous and the
    error says to qualify it. A primitive with no readable text is refused: both arms
    would be the same and the delta would mean nothing.

    >>> from opsward.base import ScanResult, SkillInfo
    >>> import tempfile
    >>> d = Path(tempfile.mkdtemp()); _ = (d / "SKILL.md").write_text("Do x.")
    >>> sr = ScanResult(project_root=d, skills=[SkillInfo(name="x", path=d, has_skill_md=True)])
    >>> find_primitive(sr, "x").kind, find_primitive(sr, "skill:x").text
    ('skill', 'Do x.')
    >>> find_primitive(sr, "agent:x")
    Traceback (most recent call last):
    ...
    LookupError: no agent named 'x' (found: skill:x)
    """
    from opsward.util import read_text_safe

    kind, _, name = spec.partition(":") if ":" in spec else ("", "", spec)
    if kind not in ("", "skill", "agent"):
        raise LookupError(f"{spec!r}: the kind must be 'skill' or 'agent'")
    found = []
    if kind in ("", "skill"):
        found += [
            Primitive(
                "skill",
                s.name,
                read_text_safe(s.path / "SKILL.md"),
                s.path / "SKILL.md",
            )
            for s in scan_result.skills
            if s.name == name
        ]
    if kind in ("", "agent"):
        found += [
            Primitive("agent", a.name, read_text_safe(a.path), Path(a.path))
            for a in scan_result.agents
            if a.name == name
        ]
    if len(found) > 1:
        raise LookupError(
            f"{name!r} is both a skill and an agent: say `skill:{name}` or `agent:{name}`"
        )
    if found and not found[0].text.strip():
        raise LookupError(
            f"the {found[0].kind} {name!r} has no readable text (empty file or a broken link)"
        )
    if not found:
        known = sorted(
            [f"skill:{s.name}" for s in scan_result.skills]
            + [f"agent:{a.name}" for a in scan_result.agents]
        )
        raise LookupError(
            f"no {kind or 'skill or agent'} named {name!r} (found: {', '.join(known) or 'none'})"
        )
    return found[0]


@dataclass
class PrimitiveReport:
    """The golden-task report of one primitive: with it installed vs without, and the bound.

    ``min_delta`` is the lowest with-minus-without pass-rate difference that is acceptable:
    below it the primitive is flagged (a report, never a gate). When either arm completed no
    run (every agent call raised) there is no delta to judge: the verdict is ``inconclusive``,
    never a flag and never an ``ok``. The arms measure the primitive's text as always-on
    context next to CLAUDE.md, not Claude Code's own loading (a skill's body is read on
    invocation, an agent runs in its own context).
    """

    primitive: Primitive
    golden: GoldenReport
    min_delta: float = 0.0

    def delta(self) -> float:
        return self.golden.delta()

    def inconclusive(self) -> bool:
        return not (self.golden.completed("with") and self.golden.completed("without"))

    def regressed(self) -> bool:
        """The delta is below the bound: the primitive does worse than none at all."""
        return not self.inconclusive() and self.delta() < self.min_delta

    def verdict(self) -> str:
        """``inconclusive``, ``flag`` or ``ok``."""
        if self.inconclusive():
            return "inconclusive"
        return "flag" if self.regressed() else "ok"

    def to_dict(self) -> dict:
        return {
            "primitive": {"kind": self.primitive.kind, "name": self.primitive.name},
            "min_delta": self.min_delta,
            "verdict": self.verdict(),
            "regressed": self.regressed(),
            "completed": {a: self.golden.completed(a) for a in ("with", "without")},
            **self.golden.to_dict(),
        }

    def __str__(self) -> str:
        p, g = self.primitive, self.golden
        n = f"{g.completed('with')} runs with, {g.completed('without')} without"
        text = {
            "inconclusive": f"INCONCLUSIVE: an arm completed no run ({n})",
            "flag": f"FLAG: delta {self.delta():+.0%} is below the bound {self.min_delta:+.0%} ({n})",
            "ok": f"ok: delta {self.delta():+.0%} is at or above the bound {self.min_delta:+.0%} ({n})",
        }[self.verdict()]
        return f"Primitive {p.kind} `{p.name}`: {text}\n{g}"


#: What decides pass or fail in a golden task: its ``expect`` / ``forbid`` patterns.
GOLDEN_GRADERS = ("program",)


def exam_line(
    golden: GoldenReport,
    *,
    subject: str,
    exam: str,
    model: str,
    subject_version: str | None = None,
    when: str | None = None,
    **extra,
) -> dict | None:
    """One machine-readable result of a golden-task run, for a results registry: the field
    names of equerry's ``ExamLine`` (``equerry.schema.json``), so that registry takes it as
    is and any other one can map it. The ``with`` arm is the result and ``without`` the
    ``baseline``. With one run per task, ``pass`` / ``total`` count the cases that
    completed; with several (``trials``), each arm is its ``rate`` over the completed runs,
    since a case's runs can disagree. Runs whose agent raised are left out of both and
    counted in ``errored``. *extra* keys (``team``, ``subject_commit``) are added as given.

    ``None`` when an arm completed no run: there is no result to record (the report says
    INCONCLUSIVE).

    >>> g = GoldenReport(runs=1, results={"t": {"with": 1, "without": 0, "with_errors": 0, "without_errors": 0}})
    >>> line = exam_line(g, subject="team/py", exam="tasks.json", model="m", when="2026-12-21")
    >>> line["pass"], line["total"], line["baseline"], line["cost"], "errored" in line
    (1, 1, {'pass': 0, 'total': 1, 'arm': 'without'}, {'agent_calls': 2}, False)
    >>> g3 = GoldenReport(runs=3, results={
    ...     "a": {"with": 3, "without": 1, "with_errors": 0, "without_errors": 0},
    ...     "b": {"with": 0, "without": 0, "with_errors": 3, "without_errors": 0}})
    >>> line = exam_line(g3, subject="x", exam="y", model="m")
    >>> line["rate"], line["baseline"], line["errored"], line["cases"], "pass" in line
    (1.0, {'rate': 0.167, 'arm': 'without'}, {'with': 3, 'without': 0}, 2, False)
    >>> g.results["t"]["without_errors"] = 1
    >>> exam_line(g, subject="x", exam="y", model="m") is None
    True
    """
    if not (golden.completed("with") and golden.completed("without")):
        return None
    import datetime

    def result(arm: str) -> dict:
        if golden.runs == 1:
            return {
                "pass": sum(r[arm] for r in golden.results.values()),
                "total": golden.completed(arm),
            }
        return {"rate": round(golden.rate(arm), 3)}

    errored = {
        arm: sum(r[f"{arm}_errors"] for r in golden.results.values())
        for arm in ("with", "without")
    }
    line = {
        "when": when
        or datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "subject": subject,
        "exam": exam,
        "kind": "value-added",
        "status": "run",
        **result("with"),
        "cases": len(golden.results),
        "trials": golden.runs,
        "model": model,
        "baseline": {**result("without"), "arm": "without"},
        "graders": list(GOLDEN_GRADERS),
        "cost": {"agent_calls": 2 * golden.runs * len(golden.results)},
        "run_by": "opsward eval",
    }
    if any(errored.values()):
        line["errored"] = errored
    if subject_version:
        line["subject_version"] = subject_version
    line.update({k: v for k, v in extra.items() if v is not None})
    return line


def run_primitive_eval(
    tasks: Iterable[GoldenTask],
    *,
    agent: Agent,
    config: str,
    primitive: Primitive,
    runs: int = 1,
    min_delta: float = 0.0,
) -> PrimitiveReport:
    """Run the golden tasks with ``primitive`` installed next to ``config``, and without it.

    The arms differ only by the primitive's text, so the pass-rate delta is that primitive's.
    The text goes after a bare ``---`` divider (no header that a task's regex could match).

    >>> tasks = [GoldenTask("t", "Write f", expect=["use uv"])]
    >>> p = Primitive("skill", "py", "Always use uv.")
    >>> run_primitive_eval(tasks, agent=echo_agent, config="# P", primitive=p).delta()
    1.0
    >>> bad = Primitive("skill", "py", "Always use pip.")
    >>> run_primitive_eval(tasks, agent=echo_agent, config="# P", primitive=bad, min_delta=0.5).regressed()
    True
    >>> run_primitive_eval(tasks, agent=lambda t, c: 1 / 0, config="# P", primitive=p).verdict()
    'inconclusive'
    """
    # a bare divider: a header naming the kind or the primitive would match the tasks' patterns
    installed = f"{config}\n\n---\n\n{primitive.text}"
    golden = run_golden_tasks(
        tasks, agent=agent, config=installed, baseline=config, runs=runs
    )
    golden.arm_label = "the primitive"
    return PrimitiveReport(primitive, golden, min_delta)
