"""``opsward weekly`` and ``memory-audit`` as a scheduled job that speaks only when it must (opsward#95).

``python -m opsward.scheduled`` is what the whenthen intent ``opsward-weekly`` (package data,
``data/intents/opsward-weekly.json``) runs. One run:

1. reads every Claude home this machine knows (astern's, when installed; else ``~/.claude``),
   or the ``homes`` of the config;
2. runs :func:`opsward.weekly.weekly` over them, **saving the run to the history** (the
   default here, not a flag), and counts the memory audit's *stranded rules* (fleet-wide
   rules that sit in one folder's auto-memory, until each is moved to its owner or deleted);
3. compares each number with its threshold and with what was last *reported*: a number is
   *news* when it is on the wrong side of its bound and was not reported, or was reported
   at a better value (so a value hovering past its bound is not news every other week);
4. says nothing when no number is news (exit 0, no output, no issue touched). Otherwise it
   updates one standing issue in the configured ``repo``, found by a hidden marker (and its
   author) so it is never duplicated, and adds a comment, since an edit notifies nobody;
   or prints the report when no repo is configured. When every reported number is back on
   the right side the issue gets an all-clear.

The scheduled job keeps its own history (``<history>/scheduled``), so a manual ``opsward
weekly`` with another window or home never becomes its comparison point, and a run is
recorded only after its report went out: a failed post is retried next week.

5. with a ``page`` in the config, republishes the week-by-week page
   (:func:`opsward.trend.refresh_page`; needs ``astern``), news or not. A page that fails does
   not undo the run: it is recorded, and the job exits 1 saying why.

The standing-issue update is the seam ``update_issue(repo, marker, title, body) -> str``
(default :func:`gh_update_issue`, which calls ``gh``); tests pass a fake.

Config (JSON; ``$OPSWARD_WEEKLY_CONFIG`` or ``~/.config/opsward/weekly.json``)::

    {"repo": "owner/name", "days": 30, "homes": ["~/.claude"],
     "thresholds": {"search_before_write": {"min": 0.6}, "stranded_rules": {"max": 3}},
     "candidates": {"open_prs": false, "repo": "owner/private-name"},
     "fixes": {"search_before_write": "what the issue says to do when this number crosses its line"},
     "page": {"since": "2026-07-06", "publish": ["my-publisher", "{file}"],
              "marks": [{"date": "2026-10-03", "letter": "A", "label": "a new rule"}]}}

``candidates.open_prs`` (off by default) opens each stranded rule as an unmerged PR in
``candidates.repo`` (:mod:`opsward.candidates`); the standing issue lists them either way.

>>> trips({"numbers": {"corrections": 0.2}}, {"corrections": {"min": 0.5}})
[Trip(key='corrections', value=0.2, bound='min', limit=0.5)]
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

CONFIG_ENVVAR = "OPSWARD_WEEKLY_CONFIG"
DFLT_CONFIG = Path("~/.config/opsward/weekly.json")
MARKER = "<!-- opsward-weekly standing issue -->"
TITLE = "Agent setup: weekly numbers past a threshold"
#: How many stranded rules the standing issue lists by name.
MAX_LISTED = 30

#: A number on the wrong side of its bound is a trip. ``min``: it must stay at or above;
#: ``max``: at or below. ``stranded_rules`` comes from the memory audit.
DFLT_THRESHOLDS: dict[str, dict[str, float]] = {
    "search_before_write": {"min": 0.5},
    "skill_use": {"min": 0.5},
    "claude_md_before_edit": {"min": 0.5},
    "corrections_held": {"min": 0.8},
    "component_issues": {"min": 0.5},
    "stranded_rules": {"max": 5},
}


#: With fewer folders than this, one corrected again is enough to cross the default line: a low
#: share is then on the weekly page only.
MIN_FOLDERS = 5


@dataclass(frozen=True)
class Trip:
    """One number on the wrong side of its bound."""

    key: str
    value: float
    bound: str
    limit: float

    def beyond(self, value: float | None) -> bool:
        """Whether ``value`` is on this trip's wrong side of its limit."""
        if value is None:
            return False
        return value < self.limit if self.bound == "min" else value > self.limit

    def worse_than(self, before: float) -> bool:
        """Whether this value is worse than ``before``."""
        return self.value < before if self.bound == "min" else self.value > before


def trips(
    result: Mapping, thresholds: Mapping[str, Mapping[str, float]] = DFLT_THRESHOLDS
) -> list[Trip]:
    """The numbers of ``result`` (its ``numbers`` mapping) past their bounds."""
    found = []
    for key, bounds in thresholds.items():
        value = (result.get("numbers") or {}).get(key)
        if value is None:
            continue
        for bound, limit in bounds.items():
            t = Trip(key, value, bound, limit)
            if t.beyond(value):
                found.append(t)
    return found


def news(
    result: Mapping,
    reported: Mapping | None,
    thresholds: Mapping[str, Mapping[str, float]] = DFLT_THRESHOLDS,
) -> list[Trip]:
    """The trips not yet reported, or worse than when they were (``reported``: key to value).

    >>> r = {"numbers": {"corrections": 0.2}}
    >>> th = {"corrections": {"min": 0.5}}
    >>> len(news(r, {}, th)), len(news(r, {"corrections": 0.2}, th))
    (1, 0)
    >>> len(news(r, {"corrections": 0.3}, th)), len(news(r, {"corrections": 0.1}, th))
    (1, 0)
    """
    reported = reported or {}
    return [
        t
        for t in trips(result, thresholds)
        if t.key not in reported or t.worse_than(reported[t.key])
    ]


def known_homes() -> list[Path]:
    """Every Claude home astern knows, else ``~/.claude``."""
    try:
        from astern.sources import homes  # optional: opsward does not depend on it
    except ImportError:
        return [Path("~/.claude").expanduser()]
    return [h.path for h in homes("all")] or [Path("~/.claude").expanduser()]


def _audit_memories(homes: Iterable[Path]) -> list[dict]:
    """The memory audit's rows over ``homes`` (fleet-wide ones carry their proposed owner)."""
    from opsward.memory_audit import audit, memories

    homes = list({Path(h).resolve(): Path(h) for h in homes}.values())
    found = [m for h in homes for m in memories(h)]
    return audit(
        found=found,
        skills_dirs=[h / "skills" for h in homes],
        global_claude_md=homes[0] / "CLAUDE.md",
    )["memories"]


#: Said beside a stranded rule that a line of its owner matches by its words.
PERHAPS_SAID = "perhaps said there already: compare first"


def stranded(homes: Iterable[Path]) -> tuple[int, list]:
    """``(count, candidates)`` of the stranded rules over ``homes``, from one audit.

    The count is every fleet-wide, non-stub auto-memory. One that its owner perhaps says already
    is in it, with a hint: the audit only matches words, so leaving it out could lose a rule. The
    candidates are one :class:`opsward.candidates.Candidate` per name.
    """
    from opsward.candidates import stranded_candidates

    rows = [
        {**m, "covered": False, "hint": PERHAPS_SAID if m["covered"] else ""}
        for m in _audit_memories(homes)
    ]
    count = sum(
        1 for m in rows if m["scope"] == "fleet" and not m["stub"] and not m["covered"]
    )
    return count, stranded_candidates(rows)


def stranded_rules(homes: Iterable[Path]) -> int:
    """Fleet-wide, non-stub auto-memories over ``homes``, until each is moved or deleted."""
    return stranded(homes)[0]


_REPO = re.compile(r"\w[\w.-]*/[\w.-]+")


def _texts(value: object) -> bool:
    return isinstance(value, dict) and all(isinstance(v, str) for v in value.values())


def _validate_page(page: object, bad: Callable[[str], None]) -> None:
    from datetime import date

    known = {
        "since",
        "marks",
        "notes",
        "worry",
        "appendix",
        "publish",
        "own_packages",
        "leave_out",
    }
    if not isinstance(page, dict) or set(page) - known:
        bad(f"page may hold only {', '.join(sorted(known))}")
    for key in ("own_packages", "leave_out"):
        given = page.get(key, [])
        if not isinstance(given, list) or not all(isinstance(x, str) for x in given):
            bad(f"page.{key} must be a list of texts")
    if not isinstance(page.get("appendix", ""), str):
        bad("page.appendix must be the path of an html file")
    worry, notes = page.get("worry", {}), page.get("notes", {})
    if not _texts(worry):
        bad("page.worry must map a number to a text")
    if not isinstance(notes, dict) or not all(
        isinstance(v, list) and all(isinstance(x, str) for x in v)
        for v in notes.values()
    ):
        bad("page.notes must map a number to a list of texts")
    command = page.get("publish", ["{file}"])
    if not (
        isinstance(command, list)
        and all(isinstance(x, str) for x in command)
        and any("{file}" in x for x in command)
    ):
        bad("page.publish must be a list of words, one of them holding {file}")
    marks = page.get("marks", [])
    if not isinstance(marks, list) or not all(
        _texts(m) and set(m) == {"date", "letter", "label"} for m in marks
    ):
        bad("page.marks must be a list of {date, letter, label}, each a text")
    for day in [m["date"] for m in marks] + [page.get("since", "2026-01-01")]:
        try:
            date.fromisoformat(day)
        except (TypeError, ValueError):
            bad(f"page: {day!r} is not a date (YYYY-MM-DD)")


def _validate(cfg: object, where: str) -> dict:
    """The config as a dict, or a ``ValueError`` naming what is wrong with it."""
    from opsward.weekly import NUMBERS

    def bad(what: str):
        raise ValueError(f"{where}: {what}")

    if not isinstance(cfg, dict):
        bad("must be a JSON object")
    known = {n.key for n in NUMBERS} | {"stranded_rules", "corrections"}
    if "repo" in cfg and not (
        isinstance(cfg["repo"], str) and _REPO.fullmatch(cfg["repo"])
    ):
        bad("repo must look like owner/name")
    if "days" in cfg and not (
        isinstance(cfg["days"], (int, float))
        and not isinstance(cfg["days"], bool)
        and cfg["days"] > 0
    ):
        bad("days must be a positive number")
    if "homes" in cfg and not (
        isinstance(cfg["homes"], list) and all(isinstance(h, str) for h in cfg["homes"])
    ):
        bad("homes must be a list of paths")
    cand = cfg.get("candidates", {})
    if not isinstance(cand, dict) or set(cand) - {"open_prs", "repo"}:
        bad("candidates may hold only 'open_prs' and 'repo'")
    if "open_prs" in cand and not isinstance(cand["open_prs"], bool):
        bad("candidates.open_prs must be true or false")
    if "repo" in cand and not (
        isinstance(cand["repo"], str) and _REPO.fullmatch(cand["repo"])
    ):
        bad("candidates.repo must look like owner/name")
    if cand.get("open_prs") and "repo" not in cand:
        bad("candidates.open_prs needs candidates.repo (a private repository)")
    _validate_page(cfg.get("page", {}), bad)
    if not _texts(cfg.get("fixes", {})) or set(cfg.get("fixes", {})) - known:
        bad("fixes must map a number to what to do when it crosses its line")
    for key, bounds in (cfg.get("thresholds") or {}).items():
        if key not in known:
            bad(
                f"unknown number {key!r} in thresholds (known: {', '.join(sorted(known))})"
            )
        if not isinstance(bounds, dict) or set(bounds) - {"min", "max"}:
            bad(f"thresholds.{key} may hold only 'min' and 'max'")
        if not all(
            isinstance(v, (int, float)) and not isinstance(v, bool)
            for v in bounds.values()
        ):
            bad(f"thresholds.{key} bounds must be numbers")
        if key == "stranded_rules":
            continue
        if "max" in bounds:
            bad(
                f"thresholds.{key}: every share is better higher, so its bound is a 'min'"
            )
        if "min" in bounds and not 0 <= bounds["min"] < 1:
            bad(
                f"thresholds.{key}: its 'min' is a share, from 0 to below 1"
                " (component_issues was a count per week in older versions)"
            )
    return cfg


def load_config(path: str | os.PathLike | None = None) -> dict:
    """The config file, validated (missing: empty); a threshold in it replaces the default of
    that number, and ``{}`` switches the number off."""
    p = Path(path or os.environ.get(CONFIG_ENVVAR) or DFLT_CONFIG).expanduser()
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise ValueError(f"{p}: not valid JSON: {e}") from e
    return _validate(raw, str(p))


def gh_update_issue(repo: str, marker: str, title: str, body: str) -> str:
    """Create, or update and comment on, the one open issue of ``repo`` that this account
    opened and whose body holds ``marker``; its URL.

    An edit notifies nobody, so an existing issue gets its body replaced (the current state)
    and a comment with the same text (the notification).
    """
    if not _REPO.fullmatch(repo):
        raise ValueError(f"repo must look like owner/name, not {repo!r}")

    def gh(*args: str) -> str:
        try:
            done = subprocess.run(
                ["gh", *args], capture_output=True, text=True, check=True, timeout=120
            )
        except subprocess.CalledProcessError as e:
            raise RuntimeError(
                f"gh {args[0]} {args[1]}: {(e.stderr or '').strip()[:200]}"
            ) from e
        return done.stdout.strip()

    listing = gh(
        "issue", "list", "-R", repo, "--state", "open", "--author", "@me", "--json",
        "number,body,url", "--limit", "50",
    )  # fmt: skip
    mine = [i for i in json.loads(listing or "[]") if marker in (i.get("body") or "")]
    if not mine:
        return gh("issue", "create", "-R", repo, "--title", title, "--body", body)
    number = str(mine[0]["number"])
    gh("issue", "edit", number, "-R", repo, "--body", body)
    gh(
        "issue",
        "comment",
        number,
        "-R",
        repo,
        "--body",
        body.replace(marker, "").strip(),
    )
    return mine[0].get("url") or ""


def issue_body(
    result: Mapping,
    found: list[Trip],
    names: Iterable = (),
    *,
    fixes: Mapping[str, str] | None = None,
) -> str:
    """The standing issue's body: the marker, what crossed, the stranded rules, then the weekly page.

    ``names`` are the stranded-rule candidates to list; pass none unless the issue's repository
    is private (a rule's name can name a client). ``fixes`` says, for a number, what to do about it.
    """
    from opsward.candidates import candidate_names
    from opsward.weekly import render

    lines = [MARKER, "", "Crossed a threshold since last time:", ""]
    for t in found:
        word = "below" if t.bound == "min" else "above"
        lines.append(f"- `{t.key}` is {t.value:g}, {word} its {t.bound} of {t.limit:g}")
        if (fixes or {}).get(t.key):
            lines.append(f"  - **What to do:** {fixes[t.key]}")
    listed = candidate_names(names)
    if listed:
        total = (result.get("numbers") or {}).get("stranded_rules")
        of = f" of {total}" if isinstance(total, int) and total != len(listed) else ""
        lines += [
            "",
            f"Stranded rules ({len(listed)}{of}), each with the owner that should say it:",
            "",
        ]
        lines += [f"- {n}" for n in listed[:MAX_LISTED]]
        if len(listed) > MAX_LISTED:
            lines.append(f"- and {len(listed) - MAX_LISTED} more")
    return "\n".join(lines) + "\n\n" + render(result)


def _history(config: Mapping, weekly_kwargs: Mapping) -> Path:
    from opsward.weekly import DFLT_HISTORY, HISTORY_ENVVAR

    base = (
        weekly_kwargs.get("history") or os.environ.get(HISTORY_ENVVAR) or DFLT_HISTORY
    )
    return Path(base).expanduser() / "scheduled"


def run(
    *,
    config: Mapping | None = None,
    homes: Iterable[str | os.PathLike] | None = None,
    update_issue: Callable[[str, str, str, str], str] = gh_update_issue,
    weekly_kwargs: Mapping | None = None,
    open_candidates: Callable[..., object] | None = None,
    is_private: Callable[[str], bool] | None = None,
    refresh_page: Callable[[Mapping, Path], object] | None = None,
) -> dict:
    """One scheduled run: ``{"spoke": bool, "news": [keys], "issue": url or None}``.

    The run is saved to the history only after its report went out (or when there was
    nothing to report), with ``reported``: what the standing issue currently says, and
    ``reported_basis`` (``corrections``) and ``held_reported_basis`` (``corrections_held``):
    the basis a reported corrections share was counted on. A
    :data:`~opsward.weekly.MIXED_BASIS` share counts prompts that may be weak, so it reads
    low: below a reported resolvable one it is news only when it would be with every such
    prompt left out (:func:`_may_reach`, :func:`_held_may_reach`), and once the window turns
    resolvable the reported mixed share gives way to the current one, news or not.

    The share of corrections written back is a guard of the weekly look; it is judged here only
    when the config gives ``corrections`` a threshold.

    The stranded rules are listed by name in the standing issue only when its repository is
    private (``is_private(repo)``, default :func:`opsward.candidates.repo_is_private`). When a
    number is news and ``candidates.open_prs`` is on, each stranded rule is also opened as an
    unmerged PR (``open_candidates(candidates, repo)``, default
    :func:`opsward.candidates.open_candidates`), after the issue is updated and whatever it
    does: the PR URLs are under ``"candidates"``, any failure under ``"candidates_errors"``.
    """
    from opsward.weekly import (
        CORRECTIONS_BASIS,
        MIXED_BASIS,
        _previous,
        comparable,
        corrections_basis,
        weekly,
    )

    config = load_config() if config is None else _validate(config, "config")
    thresholds = {**DFLT_THRESHOLDS, **(config.get("thresholds") or {})}
    chosen = [
        Path(h).expanduser() for h in (homes or config.get("homes") or known_homes())
    ]
    kwargs = {"days": float(config.get("days", 30)), **(weekly_kwargs or {})}
    folder = _history(config, kwargs)
    kwargs["history"] = folder
    result = weekly(homes=chosen, save=False, **kwargs)
    result["numbers"]["corrections"] = result["corrections"]["ratio"]
    few = result["corrections_held"]["folders_with_writeback"] < MIN_FOLDERS
    if few and any(t.key == "corrections_held" for t in trips(result, thresholds)):
        result["numbers"]["corrections_held"] = None
    listing: list = []
    try:
        count, listing = stranded(chosen)
        result["numbers"]["stranded_rules"] = count
    except (OSError, ValueError, KeyError) as e:
        result["numbers"]["stranded_rules"] = None
        result["stranded_rules_error"] = str(e)[:200]
    day = str(result["at"])[:10]
    # a second run on the same day goes on from the first: what that one reported is not news
    stored = _previous(folder, day + "~") or {}
    last = comparable(stored, result) or {}
    reported = dict(last.get("reported") or {})
    found = news(result, reported, thresholds)
    still = {t.key: t.value for t in trips(result, thresholds)}
    # a reported number that has no value this time is neither past its line nor back from it
    unknown = {
        k: v for k, v in {**(stored.get("reported") or {}), **reported}.items()
        if thresholds.get(k) and result["numbers"].get(k) is None
    }  # fmt: skip
    # reported, and nobody looks at it any more: said when the rest is clear
    dropped = sorted(
        k
        for k in {*(stored.get("reported") or ()), *(stored.get("dropped") or ())}
        if not thresholds.get(k)
    )
    bases = dict.fromkeys(_SHARES, corrections_basis(result))
    for key, (basis_field, may_reach) in _SHARES.items():
        if key not in reported:
            continue
        held = last.get(basis_field)
        ratio = (stored.get("numbers") or {}).get(key)
        if not held and reported[key] == ratio:  # that run's own number
            held = corrections_basis(stored)
        if result["numbers"].get(key) is None:  # nothing new to judge it by
            bases[key] = held or bases[key]
            continue
        if (held, bases[key]) == (CORRECTIONS_BASIS, MIXED_BASIS) and may_reach(
            result[key], reported[key]
        ):
            found, bases[key] = [t for t in found if t.key != key], held
        elif (held, bases[key]) == (MIXED_BASIS, CORRECTIONS_BASIS):
            reported[key] = still.get(key, reported[key])
    out: dict = {"spoke": bool(found), "news": [t.key for t in found], "issue": None}
    repo = config.get("repo")
    if found:
        private = bool(repo) and _private(repo, is_private)
        body = issue_body(
            result, found, listing if private else (), fixes=config.get("fixes")
        )
        if repo:
            out["issue"] = update_issue(repo, MARKER, TITLE, body)
        else:
            out["report"] = body
        cand = config.get("candidates") or {}
        if cand.get("open_prs") and listing:
            _open_candidates(out, listing, cand["repo"], open_candidates)
        reported = {
            **unknown,
            **{k: reported.get(k, v) for k, v in still.items()},
            **{t.key: t.value for t in found},
        }
    elif (
        (reported or stored.get("reported")) and not still and not unknown
    ):  # a report on another basis still stands
        out["spoke"], out["cleared"] = True, True
        body = f"{MARKER}\n\nAll clear: no number is past a threshold now.\n"
        if dropped:
            names = ", ".join(f"`{k}`" for k in dropped)
            body = (
                f"{MARKER}\n\nNo number that has a threshold is past it now. Reported before and no "
                f"longer judged, for want of a threshold: {names}.\n"
            )
        if repo:
            out["issue"] = update_issue(repo, MARKER, TITLE, body)
        else:
            out["report"] = body
        reported, dropped = {}, []
    else:
        reported = {**unknown, **{k: v for k, v in reported.items() if k in still}}
    result["reported"] = reported
    if dropped:
        result["dropped"] = dropped
    for key, (basis_field, _) in _SHARES.items():
        if key in reported:
            result[basis_field] = bases[key]
    _save(result, folder)
    if config.get("page"):
        given = (
            chosen if homes or config.get("homes") else None
        )  # None: all astern knows
        _republish(out, config["page"], folder.parent / "page", refresh_page, given)
    return out


def _republish(
    out: dict,
    page: Mapping,
    folder: Path,
    refresh: Callable | None,
    homes: Iterable[Path] | None,
) -> None:
    """Refresh the page; a failure is recorded in ``out``, never raised: the run is saved."""
    from opsward.trend import refresh_page

    try:
        out["page"] = str((refresh or refresh_page)(page, folder, homes=homes))
    except Exception as e:  # whatever it is, the report of the run must still go out
        out["page_error"] = f"{type(e).__name__}: {e}"[:300]


def _may_reach(corrections: Mapping, ratio: float) -> bool:
    """Whether a mixed window's corrections could be at ``ratio`` or above, were every unrated
    prompt weak (and so not counted): below it even then, the ratio did fall.

    >>> _may_reach({"writebacks": 1, "triggers": 5, "unrated": 3}, 0.4)
    True
    >>> _may_reach({"writebacks": 1, "triggers": 20, "unrated": 1}, 0.4)
    False
    >>> _may_reach({"writebacks": 1, "triggers": 7, "unrated": 1}, 0.167)  # 1 of 6, rounded
    True
    """
    from opsward.weekly import _ratio

    sure = corrections["triggers"] - corrections["unrated"]
    done = corrections["writebacks"]
    if not done:
        return ratio <= 0  # nothing was written back, whatever is counted
    return sure <= 0 or _ratio(min(done, sure), sure) >= ratio


def _held_may_reach(held: Mapping, ratio: float) -> bool:
    """The same for the share of folders not corrected again: whether it could be at ``ratio`` or
    above, were every unrated prompt weak.

    >>> _held_may_reach({"folders_with_writeback": 10, "again_for_certain": 1}, 0.9)
    True
    >>> _held_may_reach({"folders_with_writeback": 10, "again_for_certain": 2}, 0.9)
    False
    """
    from opsward.weekly import _ratio

    judged = held["folders_with_writeback"]
    return not judged or _ratio(judged - held["again_for_certain"], judged) >= ratio


#: The shares counted from the hook's log: where a run stores the basis each was reported on, and
#: whether a mixed window could still be at a reported value.
_SHARES = {
    "corrections": ("reported_basis", _may_reach),
    "corrections_held": ("held_reported_basis", _held_may_reach),
}


def _private(repo: str, is_private: Callable[[str], bool] | None) -> bool:
    from opsward.candidates import repo_is_private

    return (is_private or repo_is_private)(repo)


def _open_candidates(
    out: dict, listing: list, repo: str, opener: Callable | None
) -> None:
    """Open the stranded rules as PRs; a failure is recorded in ``out``, never raised."""
    from opsward.candidates import open_candidates as _open

    try:
        done = (opener or _open)(listing, repo)
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
        out["candidates_errors"] = [str(e)[:200]]
        return
    out["candidates"] = list(getattr(done, "urls", done))
    if getattr(done, "errors", None):
        out["candidates_errors"] = list(done.errors)


def _save(result: Mapping, folder: Path) -> None:
    """Write this run to the scheduled history as ``YYYY-MM-DD.json``."""
    folder.mkdir(parents=True, exist_ok=True)
    day = str(result["at"])[:10]
    (folder / f"{day}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """``python -m opsward.scheduled``: silent unless a number is news."""
    import argparse

    ap = argparse.ArgumentParser(
        prog="python -m opsward.scheduled", description=__doc__.split("\n")[0]
    )
    ap.add_argument(
        "--config", help=f"JSON config (default: ${CONFIG_ENVVAR} or {DFLT_CONFIG})"
    )
    ap.add_argument(
        "--print-intent",
        action="store_true",
        help="print the path of the whenthen intent file",
    )
    args = ap.parse_args(argv)
    if args.print_intent:
        print(Path(__file__).parent / "data" / "intents" / "opsward-weekly.json")
        return 0
    try:
        out = run(config=load_config(args.config))
    except (subprocess.SubprocessError, RuntimeError, OSError, ValueError) as e:
        print(f"opsward weekly job failed: {str(e)[:300]}", file=sys.stderr)
        return 1
    if out["spoke"]:
        print(out.get("report") or f"weekly numbers past a threshold: {out['issue']}")
    if "page_error" in out:
        print(
            f"opsward weekly page not republished: {out['page_error']}", file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
