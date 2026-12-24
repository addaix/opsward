"""The weekly look's numbers, week by week, as far back as the transcripts go.

:mod:`opsward.weekly` answers "how are we doing now" over one window. This module answers "is
it getting better": it computes the same numbers, by the same definitions, for every past week,
says of each whether it is **better, worse, or cannot be told**, and draws the page that shows it.

It reads astern's metadata-only index (:mod:`astern.facts`, an optional dependency, imported
only here), so months of transcripts cost seconds, not a second read of them. Every source is
an argument of :func:`trend`, so a test or another machine can give its own.

How a past week differs from :func:`opsward.weekly.weekly`'s window:

- a call belongs to the week it was made in, not to the last time its transcript changed, and a
  call repeated in a resumed session's transcript counts once;
- "skills used" looks back 30 days from the end of the week, and a skill counts as
  installed from the first time a session was shown it;
- a session a program started (``claude -p``) is left out, as :func:`opsward.weekly.weekly` does;
- a package counts for "CLAUDE.md before edit" only from the day its ``CLAUDE.md`` was committed.

>>> week_of("2026-12-24T12:00:00"), week_of("2026-12-21")
('2026-12-21', '2026-12-21')
>>> verdict([1, 2, 1, 2], [5, 6, 5, 6], better="higher").word
'better'
>>> verdict([1, 9, 1, 9], [5, 6, 5, 6], better="higher").word
'cannot tell'
"""

from __future__ import annotations

import json
import math
import subprocess
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache, partial
from pathlib import Path
from statistics import mean, median, stdev
from typing import Any

from opsward import weekly as w

#: How many weeks a verdict compares: the last ones that ended, against as many before them.
VERDICT_WEEKS = 4
#: A difference is told from week-to-week noise when it is this many standard errors (Student's
#: t at 95% for two groups of four).
VERDICT_T = 2.45
#: A share must also move by this much, a count by this share of itself, to be worth a word.
MIN_SHIFT = 0.05
#: A week with fewer cases than this gives a share too shaky to draw.
MIN_CASES = 10
#: Fewer weeks with a value than this on a side, and nothing is said.
MIN_WEEKS = 3
#: How many sessions skill use is also counted at, so that a busier month is not a better one.
SAME_SESSIONS = 60
USE_DAYS = 30
#: The numbers whose every point looks back over :data:`USE_DAYS`.
WINDOWED = ("skill_use", "skill_use_same", "skills_used", "skills_same")
#: Issues are compared by whether they were closed this soon: older ones had more time to be closed.
CLOSED_WITHIN = 14
#: What "a fleet search" meant when the number was first defined: the search agents and skills
#: made since then are missing from it, so the old and the new count are both kept.
FIRST_SEARCH_AGENTS = ("Explore",)
FIRST_SEARCH_SKILLS = (
    "fleet-protocol",
    "do-research",
    "components-and-combinators",
    "my-packages",
    "projreg",
)


def week_of(ts: str) -> str:
    """The Monday (UTC, ISO date) of the week ``ts`` falls in."""
    day = date.fromisoformat(ts[:10])
    return (day - timedelta(days=day.weekday())).isoformat()


def weeks_between(first: str, last: str) -> list[str]:
    """Every week's Monday from ``first``'s to ``last``'s.

    >>> weeks_between("2026-12-01", "2026-12-15")
    ['2026-11-30', '2026-12-07', '2026-12-14']
    """
    day, end, out = date.fromisoformat(week_of(first)), week_of(last), []
    while day.isoformat() <= end:
        out.append(day.isoformat())
        day += timedelta(days=7)
    return out


@dataclass(frozen=True)
class Verdict:
    """``better``, ``worse``, ``no change`` or ``cannot tell``, and the two means it rests on."""

    word: str
    before: float | None = None
    now: float | None = None
    weeks: tuple[int, int] = (0, 0)  # how many weeks with a value each mean rests on


def verdict(
    before: Sequence[float | None],
    now: Sequence[float | None],
    *,
    better: str,
    share: bool = True,
) -> Verdict:
    """Whether the weeks ``now`` differ from the weeks ``before`` by more than weeks differ among
    themselves. ``better`` is ``"higher"``, ``"lower"`` or ``""`` (a number with no good side:
    then ``up`` or ``down``). Fewer than three weeks on a side cannot be told."""
    a = [x for x in before if x is not None]
    b = [x for x in now if x is not None]
    n = (len(a), len(b))
    if min(n) < MIN_WEEKS:
        return Verdict("cannot tell", mean(a) if a else None, mean(b) if b else None, n)
    m0, m1 = mean(a), mean(b)
    error = math.sqrt(stdev(a) ** 2 / len(a) + stdev(b) ** 2 / len(b))
    least = MIN_SHIFT if share else MIN_SHIFT * max(abs(m0), 1e-9)
    if abs(m1 - m0) < max(least, VERDICT_T * error):
        still = error * VERDICT_T <= 2 * least
        return Verdict("no change" if still else "cannot tell", m0, m1, n)
    rose = m1 > m0
    if not better:
        return Verdict("up" if rose else "down", m0, m1, n)
    return Verdict("better" if rose == (better == "higher") else "worse", m0, m1, n)


def expected_used(
    sessions_using: Iterable[int], sessions: int, drawn: int = SAME_SESSIONS
) -> float | None:
    """How many different skills ``drawn`` sessions picked at random from ``sessions`` are
    expected to use, given how many sessions used each (rarefaction, exact). More sessions use
    more skills whatever the setup, so only a count at a fixed number of sessions says whether
    each session does. ``None`` when there are fewer sessions than that.

    >>> expected_used([10, 1], 10, drawn=1)
    1.1
    >>> expected_used([10, 1], 10, drawn=10), expected_used([3], 5, drawn=10)
    (2.0, None)
    """
    if sessions < drawn:
        return None
    every = math.comb(sessions, drawn)
    return round(
        sum(1 - math.comb(sessions - k, drawn) / every for k in sessions_using), 3
    )


@dataclass
class Series:
    """One number over the weeks: ``points`` is ``{week: value or None}``, ``cases`` how many
    things each value was counted over."""

    key: str
    label: str
    better: str
    points: dict[str, float | None]
    cases: dict[str, int] = field(default_factory=dict)
    share: bool = True
    source: str = "transcripts"  # a key of SOURCES
    until: str = ""  # the last week the verdicts read
    verdict: Verdict | None = None
    since_start: Verdict | None = None


# --- sources ------------------------------------------------------------------------------------


def _facts():
    try:
        from astern import facts  # optional dependency
    except ImportError as e:
        raise RuntimeError(
            "the trend reads astern's index of the transcripts (pip install astern)"
        ) from e
    return facts


def _as_records(calls: Iterable[Sequence]) -> list[dict]:
    """astern's ``calls`` rows as the records :mod:`opsward.weekly` reads, so that a past week is
    counted by the same code as this one."""
    out, cwd = [], ""
    for ts, ident, name, target, _, here in calls:
        cwd = cwd if here is None else here
        if name == "Bash":
            args = {"command": target}
        elif name == "Skill":
            args = {"skill": target}
        elif name in ("Agent", "Task"):
            args = {"subagent_type": target.split("|")[0]}
        else:
            args = {"file_path": target} if target else {}
        block = {"type": "tool_use", "id": ident, "name": name, "input": args}
        out.append({"type": "assistant", "timestamp": ts, "cwd": cwd, "message": {"content": [block]}})  # fmt: skip
    return out


@lru_cache(maxsize=None)
def committed_on(path: Path) -> str:
    """The date a file entered its repository (``""``: not tracked, so taken as always there)."""
    try:
        done = subprocess.run(
            ["git", "-C", str(path.parent), "log", "--diff-filter=A", "--format=%as", "--", path.name],
            capture_output=True, text=True, timeout=30, check=False,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return ""
    return (done.stdout.split() or [""])[-1]


_ISSUE_DATES_QUERY = """
query($q: String!, $n: Int!, $after: String) { search(query: $q, type: ISSUE, first: $n, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { ... on Issue { title createdAt closedAt } } } }
"""


def gh_issue_dates(*, title: str = w.COMPONENT_TITLE) -> list[dict]:
    """The ``gh`` user's ``title`` issues: ``{created, closed}`` (dates, ``""`` when open).
    GitHub's search answers at most 1000."""

    def page(after):
        q = f'"{title}" in:title author:@me is:issue'
        data, failed = w._graphql(_ISSUE_DATES_QUERY, q=q, n=100, after=after)
        return data.get("search") or {}, failed

    found, _ = w._walk(page)
    return [
        {"created": i["createdAt"][:10], "closed": (i.get("closedAt") or "")[:10]}
        for i in found
        if title in i["title"]
    ]


def gh_weekly_counts(weeks: Sequence[str], query: str) -> dict[str, int]:
    """How many issues or pull requests ``query`` finds in each week (``{since}``, ``{until}``)."""
    out = {}
    for i in range(0, len(weeks), 20):
        part = weeks[i : i + 20]
        fields = " ".join(
            f"w{j}: search(query: {json.dumps(query.format(since=a, until=_last_day(a)))}, type: ISSUE) {{ issueCount }}"
            for j, a in enumerate(part)
        )
        data, failed = w._graphql(f"query {{ {fields} }}")
        if failed and not data:
            raise RuntimeError(f"gh api graphql failed: {failed}")
        out.update({a: data[f"w{j}"]["issueCount"] for j, a in enumerate(part)})
    return out


def _last_day(monday: str) -> str:
    return (date.fromisoformat(monday) + timedelta(days=6)).isoformat()


# --- the numbers, week by week --------------------------------------------------------------------


class _Once:
    """Says whether an id is met for the first time (an empty id always is)."""

    def __init__(self):
        self.seen: set[str] = set()

    def __call__(self, ident: str) -> bool:
        if ident and ident in self.seen:
            return False
        self.seen.add(ident)
        return True


def _shares(
    hits: Counter, cases: Counter, weeks: Iterable[str]
) -> dict[str, float | None]:
    return {
        k: round(hits[k] / cases[k], 3) if cases[k] >= MIN_CASES else None
        for k in weeks
    }


def _search_before_write(sessions, weeks) -> tuple[Series, Series]:
    n, fleet_n, once = Counter(), Counter(), _Once()
    first_n, once_first = Counter(), _Once()
    first_kind = partial(
        w._search_kind, agents=FIRST_SEARCH_AGENTS, skills=FIRST_SEARCH_SKILLS
    )
    for _, records in sessions:
        for use, fleet, _ in w.new_source_files(records):
            if once(use.id):
                week = week_of(use.ts)
                n[week] += 1
                fleet_n[week] += fleet
        for use, fleet, _ in w.new_source_files(records, kind_of=first_kind):
            if once_first(use.id):
                first_n[week_of(use.ts)] += fleet
    cases = {k: n[k] for k in weeks}
    return (
        Series("search_before_write", "New source files written after a fleet search", "higher",
               _shares(fleet_n, n, weeks), cases),
        Series("search_before_write_first", "The same, counting only the search tools of November",
               "higher", _shares(first_n, n, weeks), cases),
    )  # fmt: skip


def _claude_md_before_edit(sessions, weeks, *, is_file, stop, born) -> Series:
    n, k, once = Counter(), Counter(), _Once()
    roots: dict[str, Path | None] = {}

    def root_of(path: str) -> Path | None:
        if path not in roots:
            roots[path] = w._nearest_claude_md(path, is_file=is_file, stop=stop)
        return roots[path]

    for _, records in sessions:
        for use, root, loaded in w.package_first_edits(records, root_of=root_of):
            if once(use.id) and use.ts[:10] >= born(root / "CLAUDE.md"):
                n[week_of(use.ts)] += 1
                k[week_of(use.ts)] += loaded
    return Series("claude_md_before_edit", "Packages whose CLAUDE.md was loaded before the first edit",
                  "higher", _shares(k, n, weeks), {x: n[x] for x in weeks})  # fmt: skip


def _may_load_a_skill(record: Mapping) -> bool:
    use = record["message"]["content"][0]
    return use["name"] == "Skill" or any(
        "SKILL.md" in str(v) for v in use["input"].values()
    )


def _skill_use(sessions, weeks, *, installed: Mapping[str, str]) -> list[Series]:
    """``installed`` maps each skill to the first day a session was shown it."""
    share, have, used, same, same_share = {}, {}, {}, {}, {}
    span = {
        sid: (r[0]["timestamp"][:10], r[-1]["timestamp"][:10])
        for sid, r in sessions
        if r
    }
    oldest = min((first for first, _ in span.values()), default="")
    loads = [(sid, [x for x in r if _may_load_a_skill(x)]) for sid, r in sessions]
    for week in weeks:
        end = _last_day(week)
        start = (date.fromisoformat(end) - timedelta(days=USE_DAYS - 1)).isoformat()
        there = [s for s, day in installed.items() if day <= end]
        active = sum(first <= end and last >= start for first, last in span.values())
        window = [
            (sid, [r for r in records if start <= r["timestamp"][:10] <= end])
            for sid, records in loads
            if records and span[sid][0] <= end and span[sid][1] >= start
        ]
        never = set(w.skill_use(window, installed=there)["never_invoked"])
        by = Counter()
        for sid, records in window:
            one = w.skill_use([(sid, records)], installed=there)
            by.update(set(there) - set(one["never_invoked"]) - never)
        full = (
            start >= oldest
        )  # else the window reaches back before the first transcript
        have[week] = len(there)
        used[week] = len(there) - len(never) if full else None
        share[week] = (
            w._ratio(used[week], have[week])
            if full and have[week] >= MIN_CASES
            else None
        )
        same[week] = expected_used(by.values(), active) if full else None
        same_share[week] = (
            round(same[week] / have[week], 3)
            if same[week] is not None and have[week] >= MIN_CASES else None
        )  # fmt: skip
    return [
        Series("skill_use", "Installed skills used in the last 30 days", "higher", share, have),
        Series("skill_use_same", f"The same, by any {SAME_SESSIONS} sessions of those days", "higher",
               same_share, have),
        Series("skills_installed", "Skills installed", "", dict(have), share=False),
        Series("skills_used", "Skills loaded at least once in 30 days", "", dict(used), share=False),
        Series("skills_same", f"Different skills any {SAME_SESSIONS} sessions of those 30 days use", "higher",
               same, share=False),
    ]  # fmt: skip


def _component_issues(issues, weeks, *, today: str) -> tuple[Series, Series]:
    def days_later(day: str, n: int) -> str:
        return (date.fromisoformat(day) + timedelta(days=n)).isoformat()

    filed = Counter(week_of(i["created"]) for i in issues)
    closed = Counter(
        week_of(i["created"]) for i in issues
        if i["closed"] and i["closed"] <= days_later(i["created"], CLOSED_WITHIN)
    )  # fmt: skip
    first = min(filed, default=None)
    points = {k: (filed[k] if first and k >= first else None) for k in weeks}
    done = {
        k: round(closed[k] / filed[k], 3)
        if filed[k] >= MIN_CASES and days_later(_last_day(k), CLOSED_WITHIN) <= today else None
        for k in weeks
    }  # fmt: skip
    return (
        Series("component_issues", f"Missing-part requests resolved within {CLOSED_WITHIN} days",
               "higher", done, {k: filed[k] for k in weeks}, source="issues"),
        Series("component_issues_filed", "Missing-part requests filed in the week", "", points,
               {k: filed[k] for k in weeks}, share=False, source="issues"),
    )  # fmt: skip


def _corrections(events, weeks) -> tuple[Series, Series]:
    points, cases, volume = {}, {}, {}
    for week in weeks:
        end = datetime.fromisoformat(week).replace(tzinfo=timezone.utc) + timedelta(
            days=7
        )
        inside = [
            e for e in events if str(e.get("ts", "")) < end.strftime("%Y-%m-%dT%H")
        ]
        found = w.corrections(inside, days=7, now=end)
        cases[week] = found["triggers"]
        points[week] = found["ratio"] if found["triggers"] >= MIN_CASES else None
        volume[week] = (
            sum(week_of(e["ts"]) == week for e in events if e.get("ts")) or None
        )
    return (
        Series("corrections", "Corrections written back", "higher", points, cases, source="hook"),
        Series("fix_events", "Events of the fix-at-source hook", "", volume, share=False, source="hook"),
    )  # fmt: skip


def _calls(sessions, weeks) -> list[Series]:
    skills, agents, typed, once = Counter(), Counter(), Counter(), _Once()
    for _, records in sessions:
        for use in w.timed_tool_uses(records):
            if use.name not in ("Skill", "Agent", "Task") or not once(use.id):
                continue
            week = week_of(use.ts)
            if use.name == "Skill":
                skills[week] += 1
                continue
            agents[week] += 1
            typed[week] += use.args.get("subagent_type") not in (
                "",
                "general-purpose",
                None,
            )
    return [
        Series("skill_calls", "Skill calls in the week", "", {k: skills[k] for k in weeks}, share=False),
        Series("agent_calls", "Subagents started in the week", "", {k: agents[k] for k in weeks}, share=False),
        Series("agents_specialist", "Subagents started as a named specialist", "higher",
               _shares(typed, agents, weeks), {k: agents[k] for k in weeks}),
    ]  # fmt: skip


def _listing(rows, weeks) -> Series:
    sizes = defaultdict(list)
    for ts, _, _, chars, initial, _ in rows:
        if initial:
            sizes[week_of(ts)].append(chars)
    return Series("listing_chars", "Characters of the skill list a session starts with (median)", "",
                  {k: median(sizes[k]) if len(sizes[k]) >= 3 else None for k in weeks},
                  {k: len(sizes[k]) for k in weeks}, share=False)  # fmt: skip


@dataclass
class Sources:
    """Everything :func:`trend` reads, already loaded."""

    sessions: list[tuple[str, list]]
    listings: list[Sequence]
    issues: list[dict]
    events: list[Mapping]
    installed: list[str]


def load_sources(
    *, db: str | None = None, skills_dirs: Iterable[str | Path] | None = None,
    issues: Callable[[], list[dict]] = gh_issue_dates, events: Iterable[Mapping] | None = None,
) -> Sources:  # fmt: skip
    """The default sources: astern's index (main sessions), GitHub, the hook's log, the homes'
    skills folders."""
    facts = _facts()
    sessions, listings = [], []
    tables = ("calls", "listings", "about")
    for t in facts.transcripts(db=db, tables=tables, kinds=("session",)):
        if w.is_headless([t.get("about") or {}]):
            continue
        listings += t.get("listings") or []
        rows = [r for r in t.get("calls") or [] if r[0]]
        if rows:
            sessions.append((t["session"], _as_records(rows)))
    if skills_dirs is None:
        skills_dirs = [h / "skills" for h in w.all_homes()]
    return Sources(
        sessions, listings, issues(),
        list(w.read_events() if events is None else events), w.installed_skills(skills_dirs),
    )  # fmt: skip


def trend(
    sources: Sources, *, since: str | None = None, now: datetime | None = None,
    is_file: Callable[[Path], bool] = Path.is_file, born: Callable[[Path], str] = committed_on,
    stop: str | Path = "~",
) -> dict[str, Any]:  # fmt: skip
    """The numbers for every week from ``since`` (default: the first call) to the last week that
    ended, each with its verdict."""
    now = now or datetime.now(timezone.utc)
    first = since or min(r[0]["timestamp"] for _, r in sources.sessions if r)
    last = (now - timedelta(days=now.weekday() + 1)).date().isoformat()
    weeks = weeks_between(first, last)
    seen: dict[str, str] = {}
    wanted = set(sources.installed)
    for row in sources.listings:
        for name in row[5]:
            if name in wanted and row[0][:10] < seen.get(name, "9"):
                seen[name] = row[0][:10]
    sessions = sources.sessions
    series = [
        *_search_before_write(sessions, weeks),
        *_skill_use(sessions, weeks, installed=seen),
        _claude_md_before_edit(sessions, weeks, is_file=is_file, stop=Path(stop).expanduser(), born=born),
        *_component_issues(sources.issues, weeks, today=now.date().isoformat()),
        *_corrections(sources.events, weeks),
        *_calls(sessions, weeks),
        _listing(sources.listings, weeks),
    ]  # fmt: skip
    by_key = {s.key: s for s in series}
    for s in series:
        if s.key in WINDOWED:
            judge_windowed(
                s,
                weeks,
                same=by_key["skill_use_same"] if s.key == "skill_use" else None,
            )
        else:
            judge(s, weeks)
    return {"at": now.isoformat(timespec="seconds"), "weeks": weeks,
            "series": {s.key: asdict(s) for s in series}}  # fmt: skip


def judge(series: Series, weeks: Sequence[str]) -> Series:
    """Give ``series`` its two verdicts: the last :data:`VERDICT_WEEKS` weeks against those just
    before, and against the first ones known."""
    known = [k for k in weeks if series.points.get(k) is not None]
    while weeks and known and weeks[-1] > known[-1]:
        weeks = weeks[
            :-1
        ]  # a number that takes time to be known is judged on the weeks it has
    recent = weeks[-VERDICT_WEEKS:]
    earlier = weeks[-2 * VERDICT_WEEKS : -VERDICT_WEEKS] or recent[:1]
    start = [k for k in known[:VERDICT_WEEKS] if k < earlier[0]]

    def against(others: Sequence[str]) -> Verdict:
        return verdict(
            [series.points.get(k) for k in others],
            [series.points.get(k) for k in recent],
            better=series.better, share=series.share,
        )  # fmt: skip

    series.until = _last_day(recent[-1]) if recent else ""
    series.verdict, series.since_start = against(earlier), against(start)
    return series


def judge_windowed(
    series: Series, weeks: Sequence[str], *, same: Series | None = None
) -> Series:
    """:func:`judge` for a number whose every point looks back :data:`USE_DAYS` days. Neighbouring
    points share most of their days, so weeks are no measure of its noise: the last window is
    compared with the last one that shares no day with it, and with the first. ``same`` is the
    number at a fixed number of sessions: when it does not move the same way, the change may be
    the number of sessions, and nothing can be told."""
    known = [k for k in weeks if series.points.get(k) is not None]
    now = known[-1] if known else ""
    apart = math.ceil(USE_DAYS / 7)
    before = (
        [k for k in weeks_between(known[0], now)[:-apart] if k in known]
        if known
        else []
    )

    def against(other: str) -> Verdict:
        if not other:
            return Verdict("cannot tell", None, series.points.get(now), (0, 1))
        x, y = series.points[other], series.points[now]
        n, m = series.cases.get(other) or 1, series.cases.get(now) or 1
        error = math.sqrt(x * (1 - x) / n + y * (1 - y) / m) if series.share else 0.0
        least = MIN_SHIFT if series.share else MIN_SHIFT * max(abs(x), 1e-9)
        ends = (1, 1)
        if abs(y - x) < max(least, 2 * error):
            return Verdict(
                "no change" if 2 * error <= 2 * least else "cannot tell", x, y, ends
            )
        if same is not None:
            a, b = same.points.get(other), same.points.get(now)
            if (
                a is None
                or b is None
                or (b - a) * (y - x) <= 0
                or abs(b - a) < MIN_SHIFT
            ):
                return Verdict("cannot tell", x, y, ends)
        if not series.better:
            return Verdict("up" if y > x else "down", x, y, ends)
        return Verdict(
            "better" if (y > x) == (series.better == "higher") else "worse", x, y, ends
        )

    series.until = _last_day(now) if now else ""
    series.verdict = against(before[-1] if before else "")
    series.since_start = against(before[0] if before else "")
    return series


# --- the page -------------------------------------------------------------------------------------

#: How a verdict is shown: a glyph and its word, never a colour alone.
GLYPHS = {
    "better": "▲",
    "worse": "▼",
    "no change": "=",
    "cannot tell": "?",
    "up": "↑",
    "down": "↓",
}
#: The five numbers, in order; everything else on the page is context.
FIVE = tuple(n.key for n in w.NUMBERS)
#: Series drawn in another's chart.
BESIDE = {
    "search_before_write": ("search_before_write_first",),
    "skill_use": ("skill_use_same",),
}
#: Where a number comes from, as its figure says it.
SOURCES = {
    "transcripts": "session transcripts, reduced to times, tools, paths and token counts",
    "issues": "the dates of the issues on GitHub",
    "hook": "the event log of the fix-at-source hook",
}

_CSS = """
:root{--bg:#fff;--fg:#1c2126;--mut:#5b6570;--border:#d8dde2;--card:#f7f8f9;--good:#0b6e4f;--bad:#a8321e}
@media (prefers-color-scheme:dark){:root{--bg:#14181c;--fg:#e6e9ec;--mut:#9aa5b0;--border:#333b43;--card:#1b2025;--good:#5fcf9f;--bad:#ff9a85}}
*{box-sizing:border-box}body{margin:0 auto;max-width:60rem;padding:1.2rem 1rem 3rem;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
h1{font-size:1.5rem;line-height:1.25;margin:.2rem 0 .6rem}h2{font-size:1.15rem;margin:2rem 0 .4rem}h3{font-size:1rem;margin:0 0 .2rem;line-height:1.35}
p{margin:.4rem 0}.mut,figcaption,small{color:var(--mut)}figcaption{font-size:.85rem}a{color:inherit}
table{border-collapse:collapse;width:100%;font-size:.95rem}th,td{text-align:left;padding:.4rem .5rem;border-bottom:1px solid var(--border);vertical-align:top}th{color:var(--mut);font-weight:600;font-size:.85rem}
.num{font-variant-numeric:tabular-nums;white-space:nowrap}.wide{overflow-x:auto}
.v{white-space:nowrap;font-weight:600}.v-better{color:var(--good)}.v-worse{color:var(--bad)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr));gap:1rem;margin-top:.8rem}
figure{margin:0;padding:.8rem;border:1px solid var(--border);border-radius:.6rem;background:var(--card)}figure svg{width:100%;height:auto;display:block}
details{margin:.6rem 0}summary{cursor:pointer;font-weight:600}
ul{padding-left:1.2rem;margin:.3rem 0}
@media(max-width:30rem){table{font-size:.82rem}th{font-size:.75rem}th,td{padding:.35rem .25rem}}
"""


def _shown(value: float | None, share: bool) -> str:
    if value is None:
        return "n/a"
    if share:
        return f"{100 * value:.0f}%"
    return f"{value:,.0f}" if abs(value) >= 20 else f"{value:.3g}"


def _word(v: Mapping | None) -> str:
    if not v:
        return ""
    return f'<span class="v v-{v["word"].replace(" ", "-")}">{GLYPHS[v["word"]]} {v["word"]}</span>'


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%b}"


def chart(result: Mapping, key: str, *, marks: Sequence[Mapping] = ()) -> str:
    """One number over the weeks as an SVG: its own line, the ones beside it, and a labelled rule
    at each mark (``{"date", "letter"}``) inside its span."""
    from svgtype import line_chart

    shown = [k for k in (key, *BESIDE.get(key, ())) if k in result["series"]]
    lines = {
        result["series"][k]["label"]: _trimmed(result["series"][k]["points"])
        for k in shown
    }
    days = [d for run in lines.values() for d, v in run if v is not None]
    if not days:
        return ""
    bands = [
        (m["date"], m["date"], m["letter"])
        for m in marks
        if min(days) <= m["date"] <= max(days)
    ]
    share = result["series"][key]["share"]
    return line_chart(
        lines, bands=bands, number=lambda v: _shown(v, share), when=lambda s: _axis_day(s),
        include=(0, 1) if share else (0,), scope=f"t-{key.replace('_', '-')}", plot_height=150,
    )  # fmt: skip


def _axis_day(seconds: float) -> str:
    return _day(datetime.fromtimestamp(seconds, timezone.utc).date().isoformat())


def _trimmed(points: Mapping[str, float | None]) -> list[tuple[str, float | None]]:
    rows = list(points.items())
    while rows and rows[0][1] is None:
        rows.pop(0)
    while rows and rows[-1][1] is None:
        rows.pop()
    return rows


def headline(result: Mapping) -> tuple[str, str]:
    """The page's title and opening, said from the verdicts of the five numbers: what is better
    and worse than in the first weeks, then what moved lately."""
    series = [result["series"][k] for k in FIVE if k in result["series"]]

    def named(which: str, word: str) -> list[str]:
        return [
            f"{s['label'][0].lower()}{s['label'][1:]} ({_shown(s[which]['before'], s['share'])} to "
            f"{_shown(s[which]['now'], s['share'])})"
            for s in series if s[which]["word"] == word
        ]  # fmt: skip

    better, worse = named("since_start", "better"), named("since_start", "worse")
    count = lambda n: ("none", "one", "two", "three", "four", "five")[n]
    title = (
        f"Agent setup since {_day(result['weeks'][0])}: {count(len(better))} of the {count(len(series))} "
        f"numbers clearly better, {count(len(worse))} clearly worse"
    )
    said = [
        f"{word}: {'; '.join(found)}."
        for word, found in (("Better", better), ("Worse", worse))
        if found
    ]
    lately = [
        f"{'; '.join(found)} {word}" for word in ("worse", "better") if (found := named("verdict", word))
    ]  # fmt: skip
    said.append(
        f"Lately: {', and '.join(lately)}."
        if lately
        else "Lately nothing moved clearly."
    )
    return title, " ".join(said)


def render_page(
    result: Mapping, *, title: str = "", lead: str = "", marks: Sequence[Mapping] = (),
    notes: Mapping[str, Sequence[str]] | None = None, worry: Mapping[str, str] | None = None, appendix: str = "",
) -> str:  # fmt: skip
    """The trend as one html page: the verdicts first, one chart per number, the values folded.

    ``marks`` are the days the setup changed, ``{"date", "letter", "label"}``; ``notes`` maps a
    number to what a reader must know about it (where it changed meaning), ``worry`` to how much
    it matters and what a good value is; ``lead`` and
    ``appendix`` are html of the caller's. Without a ``title``, title and lead say the verdicts
    (:func:`headline`).
    """
    from html import escape

    series, notes, worry = result["series"], notes or {}, worry or {}
    if not title:
        title, opening = headline(result)
        lead = lead or f"<p>{escape(opening)}</p>"
    weeks = result["weeks"]
    span = f"{_day(weeks[0])} to {_day(_last_day(weeks[-1]))} {weeks[-1][:4]}"

    def lately(s: Mapping) -> str:
        if s["key"] in WINDOWED:
            return f"against the {USE_DAYS} days before the last {USE_DAYS}"
        return f"against the {VERDICT_WEEKS} weeks before"

    def figure(key: str) -> str:
        s = series[key]
        drawn = chart(result, key, marks=marks)
        said = "".join(f"<li>{n}</li>" for n in notes.get(key, ()))
        why = (
            f"<details><summary>What can mislead here</summary><ul>{said}</ul></details>"
            if said
            else ""
        )
        much = f"<p><b>How worried?</b> {worry[key]}</p>" if key in worry else ""
        body = drawn or "<p class='mut'>Too few cases in every week to draw.</p>"
        good = {"higher": "Higher is better.", "lower": "Lower is better."}.get(
            s["better"], "No good side: context."
        )
        return (
            f'<figure id="{key}"><h3>{escape(s["label"])}</h3><p class="mut">{_word(s["verdict"])} '
            f'{lately(s)}. {good}</p>{body}<figcaption>Source: {escape(SOURCES[s["source"]])}. Each point is the '
            f'week starting that day.</figcaption>{much}{why}</figure>'
        )  # fmt: skip

    def moved(s: Mapping, v: Mapping) -> str:
        was = (
            f"was {_shown(v['before'], s['share'])}"
            if v["before"] is not None
            else "no record"
        )
        if (
            v["before"] is not None
            and s["key"] not in WINDOWED
            and min(v["weeks"]) < MIN_WEEKS
        ):
            was += f", {min(v['weeks'])} week{'s' * (min(v['weeks']) > 1)} only"
        return f"<td>{_word(v)}<br><small>{was}</small></td>"

    def row(key: str) -> str:
        s = series[key]
        small = [f"last {USE_DAYS} days"] if key in WINDOWED else []
        small += (
            [f"to {_day(s['until'])}"]
            if s["until"] and s["until"] != _last_day(weeks[-1])
            else []
        )
        for other in BESIDE.get(key, ()):
            if other in series:
                small.append(
                    f"dashed line: {_shown(series[other]['verdict']['now'], s['share'])}"
                )
        return (
            f'<tr><td><a href="#{key}">{escape(s["label"])}</a></td>'
            f'<td><b class="num">{_shown(s["verdict"]["now"], s["share"])}</b><br><small>{"; ".join(small)}</small></td>'
            f"{moved(s, s['verdict'])}{moved(s, s['since_start'])}</tr>"
        )

    def values() -> str:
        keys = list(series)
        head = "".join(f"<th>{escape(series[k]['label'])}</th>" for k in keys)
        body = "".join(
            f"<tr><td class='num'>{_day(week)}</td>"
            + "".join(
                f"<td class='num'>{_shown(series[k]['points'].get(week), series[k]['share'])}</td>"
                for k in keys
            )
            + "</tr>"
            for week in weeks
        )
        return f"<div class='wide'><table><tr><th>Week of</th>{head}</tr>{body}</table></div>"

    heads = (
        f"<tr><th>Number (higher is better)</th><th>Last {VERDICT_WEEKS} weeks</th>"
        f"<th>Against the {VERDICT_WEEKS} before</th><th>Against the first {VERDICT_WEEKS}</th></tr>"
    )
    named = "".join(
        f"<tr><td><b>{escape(m['letter'])}</b></td><td class='num'>{_day(m['date'])}</td><td>{m['label']}</td></tr>"
        for m in marks
    )
    others = [k for k in series if k not in FIVE and k not in sum(BESIDE.values(), ())]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><style>{_CSS}</style></head><body>
<h1>{escape(title)}</h1>
{lead}
<div class="wide"><table>{heads}{"".join(row(k) for k in FIVE)}</table></div>
<p class="mut">{span}. "Cannot tell": the weeks differ too much among themselves, or too few are known.</p>
{f"<h2>What changed in the setup, and when</h2><div class='wide'><table>{named}</table></div>" if named else ""}
<h2>The five numbers</h2><div class="grid">{"".join(figure(k) for k in FIVE)}</div>
<h2>Beside them</h2><div class="grid">{"".join(figure(k) for k in others)}</div>
{appendix}
<details><summary>Every value, week by week</summary>{values()}</details>
<details><summary>How a verdict is reached</summary><p>The mean of the last {VERDICT_WEEKS} weeks with
a value is compared with the mean of the {VERDICT_WEEKS} before, and with the first {VERDICT_WEEKS} known. A difference
counts when it is larger than {VERDICT_T} times its standard error, computed from how much the weeks differ, and at
least {100 * MIN_SHIFT:.0f} points for a share or {100 * MIN_SHIFT:.0f}% for a count. "No change": the weeks are steady enough to
have shown one. With fewer than {MIN_WEEKS} weeks on a side nothing is said, and a share over fewer than {MIN_CASES} cases
in a week is left out.</p><p>Skill use looks back {USE_DAYS} days at every point, so its last window is compared with the
last one that shares no day with it, and with the first. It is "better" only when any {SAME_SESSIONS} sessions also use a
larger share: more sessions use more skills whatever the setup.</p><p>"Better" says the number moved to its good side, not why.</p></details>
<p class="mut"><small>Computed {escape(str(result["at"])[:16].replace("T", " "))} UTC by opsward {escape(result.get("version", ""))}.</small></p>
</body></html>
"""


def refresh_page(
    page: Mapping[str, Any], folder: Path, *, scan: Callable[[], Any] | None = None,
    sources: Callable[[], Sources] = load_sources, publish: Callable[[Sequence[str]], Any] | None = None,
    now: datetime | None = None, **kwargs,
) -> Path:  # fmt: skip
    """Bring the index up to date, compute the trend, write its page and values in ``folder``,
    and publish it. Returns the page's path.

    ``page`` is the ``page`` section of the scheduled job's config, every key optional: ``since``
    (the first week), ``marks``, ``notes`` and ``worry`` (see :func:`render_page`), ``appendix``
    (the path of an html fragment) and ``publish``, the command that republishes the page as a
    list of words, ``{file}`` standing for its path.
    """
    (scan or _facts().scan)()
    result = trend(sources(), since=page.get("since"), now=now, **kwargs)
    result["version"] = _version()
    appendix = page.get("appendix")
    html = render_page(
        result, marks=page.get("marks") or (), notes=page.get("notes"), worry=page.get("worry"),
        appendix=Path(appendix).expanduser().read_text(encoding="utf-8") if appendix else "",
    )  # fmt: skip
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "trend.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    path = folder / "agent-setup-trend.html"
    path.write_text(html, encoding="utf-8")
    if page.get("publish"):
        words = [str(x).replace("{file}", str(path)) for x in page["publish"]]
        (publish or _run_command)(words)
    return path


def _run_command(words: Sequence[str]) -> None:
    done = subprocess.run(
        words, capture_output=True, text=True, timeout=600, check=False
    )
    if done.returncode:
        raise RuntimeError(
            f"{words[0]} failed: {(done.stderr or done.stdout).strip()[-200:]}"
        )


def _version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("opsward")
    except PackageNotFoundError:
        return ""
