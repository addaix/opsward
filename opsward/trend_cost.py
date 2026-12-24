"""What the weeks cost in tokens and what set the work off: context for :mod:`opsward.trend`.

None of these series has a good side. They explain the numbers of the page, they do not score it,
and each says what can mislead in it (``Series.misleads``, shown under its figure):

- **token units** of a week: its tokens weighted by :data:`WEIGHTS`, what each kind costs beside
  a new input token. The unit is comparable within one model, not across models;
- the share of those units **by model family** and **by effort**;
- in main sessions, the share **set off by** the person, a finished background task, another
  session or a schedule: the units spent after each message, until the next one;
- **the longest run of messages from other sessions** with no person in between.

The rows come from astern's index (``messages`` and ``prompts`` of :mod:`astern.facts`), one
:class:`Usage` per transcript, subagents included. A resumed session's transcript repeats the
messages of the one it goes on from, so a message id counts once, where it is met first.

>>> units([ "", "", "", "", 100, 20, 1000, 10])  # input, cache write, cache read, output
275.0
>>> model_family("claude-opus-4-8"), model_family("claude-3-5-sonnet-20241022"), model_family("")
('Opus', 'Sonnet', 'Not recorded')
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from opsward.trend import MIN_CASES, Series, week_of

#: What a token of each kind costs beside a new input token. A cache write kept for an hour
#: costs 2, not 1.25; the transcript's row does not say which it was.
WEIGHTS: Mapping[str, float] = {
    "input": 1.0,
    "cache_write": 1.25,
    "cache_read": 0.1,
    "output": 5.0,
}
#: The section of the page these series are drawn under.
SECTION = "What the weeks cost, and what set the work off"
NOT_RECORDED = "Not recorded"
#: How many values of a share (families, efforts) are named; the others are one line, "Other".
MAX_NAMED = 4
#: Who set work off, by astern's word for the writer of a message. A connector is a person
#: writing through an app.
SET_OFF = {
    "person": "The person",
    "connector": "The person",
    "task": "A finished background task",
    "session": "Another session",
    "schedule": "A schedule",
}
#: Writers that start nothing: what follows still belongs to the message before.
GO_ON = ("harness",)
#: Writers after whom nobody can say that no person came in between.
MAYBE_A_PERSON = ("person", "connector", "unknown")

_NOT_MONEY = (
    "Units are not money: a unit of one model family costs more than a unit of another."
)


@dataclass(frozen=True)
class Usage:
    """What one transcript spent: astern's ``messages`` rows (``[time, id, model, effort, input,
    cache write, cache read, output]``) and ``prompts`` rows (``[time, id, writer, characters]``)."""

    messages: Sequence[Sequence] = ()
    prompts: Sequence[Sequence] = ()
    main: bool = True  # not a subagent's
    headless: bool = False  # a program started the session
    session: str = ""


def units(message: Sequence, weights: Mapping[str, float] = WEIGHTS) -> float:
    """The tokens of one ``messages`` row, weighted."""
    kinds = ("input", "cache_write", "cache_read", "output")
    return float(sum(weights[k] * n for k, n in zip(kinds, message[4:8], strict=True)))


def model_family(model: str) -> str:
    """The family of a model id: its first part that is a word, but for the maker's name."""
    words = (w for w in model.split("-") if w.isalpha() and w != "claude")
    return next(words, "").capitalize() or NOT_RECORDED


@dataclass
class _Tally:
    """Units by week, and by a name in each week."""

    by: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    cases: Counter = field(default_factory=Counter)

    def add(self, week: str, name: str, spent: float) -> None:
        self.by[week][name] += spent
        self.cases[week] += 1

    def shares(
        self, weeks: Sequence[str], *, key: str, title: str, misleads: Sequence[str],
        names: Sequence[str] = (),
    ) -> list[Series]:  # fmt: skip
        """One series per name, the largest first, and in the last one ("Other") those past the
        first :data:`MAX_NAMED`; ``names`` are always given a series of their own."""
        total = Counter()
        for week in weeks:
            total.update(self.by[week])
        ranked = [n for n, _ in total.most_common() if n not in names]
        room = max(0, MAX_NAMED - len(names))
        named = sorted([*names, *ranked[:room]], key=lambda n: -total[n])
        rest = ranked[room:]
        lines = [(n, (n,)) for n in named] + ([("Other", rest)] if rest else [])

        def share(week: str, of: Iterable[str]) -> float | None:
            spent = sum(self.by[week].values())
            if self.cases[week] < MIN_CASES or not spent:
                return None
            return round(sum(self.by[week][n] for n in of) / spent, 3)

        cases = {k: self.cases[k] for k in weeks}
        slug = lambda name: name.lower().replace(" ", "_")
        keys = [f"{key}_{slug(name)}" for name, _ in lines]
        return [
            Series(k, name, "", {week: share(week, of) for week in weeks}, cases, title=title,
                   section=SECTION, within=keys[0] if i else "", misleads=[] if i else list(misleads))
            for i, (k, (name, of)) in enumerate(zip(keys, lines))
        ]  # fmt: skip


def cost_series(
    usage: Iterable[Usage],
    weeks: Sequence[str],
    *,
    weights: Mapping[str, float] = WEIGHTS,
) -> list[Series]:
    """The series of this module, for each of ``weeks``. ``usage`` is read once, in its order."""
    spent, seen = Counter(), set()
    models, efforts, causes = _Tally(), _Tally(), _Tally()
    longest: Counter = Counter()
    wanted = set(weeks)
    for transcript in usage:
        # every prompt is kept, repeated or not: it says what the messages after it answer
        prompts = sorted((p for p in transcript.prompts if p[0]), key=lambda p: p[0])
        typed = transcript.main and not transcript.headless
        if typed:
            for week, run in _runs(prompts):
                longest[week] = max(longest[week], run)
        i, cause = 0, ""
        for m in sorted((m for m in transcript.messages if m[0]), key=lambda m: m[0]):
            while i < len(prompts) and prompts[i][0] <= m[0]:
                if prompts[i][2] not in GO_ON:
                    cause = prompts[i][2]
                i += 1
            week = week_of(m[0])
            if m[1] in seen or week not in wanted:
                continue
            if m[1]:
                seen.add(m[1])
            cost = units(m, weights)
            spent[week] += cost
            models.add(week, model_family(m[2] or ""), cost)
            efforts.add(week, (m[3] or NOT_RECORDED).capitalize(), cost)
            if typed:
                causes.add(week, SET_OFF.get(cause, NOT_RECORDED), cost)
    cases = {k: models.cases[k] for k in weeks}
    return [
        Series(
            "cost_units", "Token units in the week, in millions", "",
            {k: round(spent[k] / 1e6, 3) if spent[k] else None for k in weeks}, cases, share=False,
            section=SECTION, misleads=[
                _NOT_MONEY,
                "More units is not worse: a week with more work done costs more.",
                "Every transcript counts, subagents and the sessions a program started too. One "
                "deleted before it was indexed is missing, and so is work done on a machine not read.",
            ],
        ),
        *models.shares(weeks, key="cost_model", title="Share of token units by model family", misleads=[
            _NOT_MONEY,
            "A new model moves the shares by itself.",
        ]),
        *efforts.shares(weeks, key="cost_effort", title="Share of token units by effort", misleads=[
            f'"{NOT_RECORDED}": older versions of Claude Code did not write the effort down.',
            "A higher effort also makes more tokens, so its share is larger than its share of the work.",
        ]),
        *causes.shares(
            weeks, key="cost_set_off", title="Share of main sessions' token units, by what set them off",
            names=(*dict.fromkeys(SET_OFF.values()), NOT_RECORDED), misleads=[
                "Units go to the last message before them. Work the person asked for counts under "
                "background tasks as soon as one of its tasks reports.",
                "Subagents' own tokens are left out, and so are the sessions a program started.",
                f'"{NOT_RECORDED}": older transcripts do not say who wrote a message.',
            ],
        ),
        Series(
            "session_run", "Longest run of messages from other sessions, no person in between", "",
            {k: longest[k] if cases[k] else None for k in weeks}, cases, share=False,
            section=SECTION, misleads=[
                "One session decides it: it is the longest of the week, not the usual one.",
                "A long run is not waste by itself: most of its messages may be needed.",
                "A run that goes on into the next week is counted from its start. A message whose "
                "writer is not known ends a run, since it may be a person's.",
            ],
        ),
    ]  # fmt: skip


def _runs(prompts: Iterable[Sequence]) -> Iterable[tuple[str, int]]:
    """``(week, length so far)`` at each message from another session."""
    run = 0
    for ts, _, writer, *_ in prompts:
        if writer in MAYBE_A_PERSON:
            run = 0
        elif writer == "session":
            run += 1
            yield week_of(ts), run
