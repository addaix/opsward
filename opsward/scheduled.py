"""``opsward weekly`` and ``memory-audit`` as a scheduled job that speaks only when it must (opsward#95).

``python -m opsward.scheduled`` is what the whenthen intent ``opsward-weekly`` (package data,
``data/intents/opsward-weekly.json``) runs. One run:

1. reads every Claude home this machine knows (astern's, when installed; else ``~/.claude``),
   or the ``homes`` of the config;
2. runs :func:`opsward.weekly.weekly` over them, **saving the run to the history** (the
   default here, not a flag), and counts the memory audit's *stranded rules* (fleet-wide
   rules that sit in one folder's auto-memory and are not covered by their owner);
3. compares each number with its threshold and with last time: a number is *news* when it
   is on the wrong side of its bound and was on the right side, absent or better last time;
4. says nothing when no number is news (exit 0, no output, no issue touched). Otherwise it
   updates one standing issue in the configured ``repo``, found by a hidden marker so it is
   never duplicated, or prints the report when no repo is configured.

The standing-issue update is the seam ``update_issue(repo, marker, title, body) -> str``
(default :func:`gh_update_issue`, which calls ``gh``); tests pass a fake.

Config (JSON; ``$OPSWARD_WEEKLY_CONFIG`` or ``~/.config/opsward/weekly.json``)::

    {"repo": "owner/name", "days": 30, "homes": ["~/.claude"],
     "thresholds": {"search_before_write": {"min": 0.6}, "stranded_rules": {"max": 3}}}

>>> trips({"numbers": {"corrections": 0.2}}, {"corrections": {"min": 0.5}})
[Trip(key='corrections', value=0.2, bound='min', limit=0.5)]
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

CONFIG_ENVVAR = "OPSWARD_WEEKLY_CONFIG"
DFLT_CONFIG = Path("~/.config/opsward/weekly.json")
MARKER = "<!-- opsward-weekly standing issue -->"
TITLE = "Agent setup: weekly numbers past a threshold"

#: A number on the wrong side of its bound is a trip. ``min``: it must stay at or above;
#: ``max``: at or below. ``stranded_rules`` comes from the memory audit.
DFLT_THRESHOLDS: dict[str, dict[str, float]] = {
    "search_before_write": {"min": 0.5},
    "skill_use": {"max": 0.5},
    "claude_md_before_edit": {"min": 0.5},
    "corrections": {"min": 0.5},
    "component_issues": {"min": 1},
    "stranded_rules": {"max": 5},
}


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
    previous: Mapping | None,
    thresholds: Mapping[str, Mapping[str, float]] = DFLT_THRESHOLDS,
) -> list[Trip]:
    """The trips that are new or worse than in ``previous`` (a ``numbers`` mapping or None).

    >>> r = {"numbers": {"corrections": 0.2}}
    >>> th = {"corrections": {"min": 0.5}}
    >>> len(news(r, {"corrections": 0.6}, th)), len(news(r, {"corrections": 0.2}, th))
    (1, 0)
    >>> len(news(r, {"corrections": 0.3}, th)), len(news(r, None, th))
    (1, 1)
    """
    before = previous or {}
    out = []
    for t in trips(result, thresholds):
        last = before.get(t.key)
        if last is None or not t.beyond(last) or t.worse_than(last):
            out.append(t)
    return out


def known_homes() -> list[Path]:
    """Every Claude home astern knows, else ``~/.claude``."""
    try:
        from astern.sources import homes  # optional: opsward does not depend on it

        found = [h.path for h in homes("all")]
    except Exception:  # noqa: BLE001 - astern absent or broken: the plain default
        found = []
    return found or [Path("~/.claude").expanduser()]


def stranded_rules(homes: Iterable[Path]) -> int:
    """Fleet-wide, non-stub auto-memories their owner does not yet cover, over ``homes``."""
    from opsward.memory_audit import audit, memories

    homes = list(homes)
    found = [m for h in homes for m in memories(h)]
    result = audit(
        found=found,
        skills_dirs=[h / "skills" for h in homes],
        global_claude_md=homes[0] / "CLAUDE.md",
    )
    return sum(
        1
        for m in result["memories"]
        if m["scope"] == "fleet" and not m["stub"] and not m["covered"]
    )


def load_config(path: str | os.PathLike | None = None) -> dict:
    """The config file (missing: empty); thresholds in it replace the default per number."""
    p = Path(path or os.environ.get(CONFIG_ENVVAR) or DFLT_CONFIG).expanduser()
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise ValueError(f"{p}: not valid JSON: {e}") from e


def gh_update_issue(repo: str, marker: str, title: str, body: str) -> str:
    """Create or update the one open issue of ``repo`` whose body holds ``marker``; its URL."""

    def gh(*args: str) -> str:
        done = subprocess.run(
            ["gh", *args], capture_output=True, text=True, check=True, timeout=120
        )
        return done.stdout.strip()

    listing = gh(
        "issue", "list", "-R", repo, "--state", "open", "--search",
        f'"{marker}" in:body', "--json", "number,body", "--limit", "20",
    )  # fmt: skip
    mine = [i for i in json.loads(listing or "[]") if marker in (i.get("body") or "")]
    if mine:
        number = str(mine[0]["number"])
        gh("issue", "edit", number, "-R", repo, "--body", body)
        return gh("issue", "view", number, "-R", repo, "--json", "url", "--jq", ".url")
    return gh("issue", "create", "-R", repo, "--title", title, "--body", body)


def issue_body(result: Mapping, found: list[Trip]) -> str:
    """The standing issue's body: the marker, what crossed, then the weekly page."""
    from opsward.weekly import render

    lines = [MARKER, "", "Crossed a threshold since last time:", ""]
    for t in found:
        word = "below" if t.bound == "min" else "above"
        lines.append(f"- `{t.key}` is {t.value:g}, {word} its {t.bound} of {t.limit:g}")
    return "\n".join(lines) + "\n\n" + render(result)


def run(
    *,
    config: Mapping | None = None,
    homes: Iterable[str | os.PathLike] | None = None,
    update_issue: Callable[[str, str, str, str], str] = gh_update_issue,
    weekly_kwargs: Mapping | None = None,
) -> dict:
    """One scheduled run: ``{"spoke": bool, "news": [keys], "issue": url or None}``."""
    from opsward.weekly import weekly

    config = load_config() if config is None else config
    thresholds = {**DFLT_THRESHOLDS, **(config.get("thresholds") or {})}
    chosen = [
        Path(h).expanduser() for h in (homes or config.get("homes") or known_homes())
    ]
    kwargs = {"days": float(config.get("days", 30)), **(weekly_kwargs or {})}
    result = weekly(homes=chosen, save=False, **kwargs)
    result["numbers"]["stranded_rules"] = stranded_rules(chosen)
    found = news(result, (result.get("previous") or {}).get("numbers"), thresholds)
    _save(result, kwargs.get("history"))
    out: dict = {"spoke": bool(found), "news": [t.key for t in found], "issue": None}
    if not found:
        return out
    body = issue_body(result, found)
    repo = config.get("repo")
    if repo:
        out["issue"] = update_issue(repo, MARKER, TITLE, body)
    else:
        out["report"] = body
    return out


def _save(result: Mapping, history: str | os.PathLike | None) -> None:
    """Write this run to the weekly history, with ``stranded_rules`` among its numbers."""
    from opsward.weekly import DFLT_HISTORY, HISTORY_ENVVAR

    folder = Path(history or os.environ.get(HISTORY_ENVVAR) or DFLT_HISTORY).expanduser()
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
    args = ap.parse_args(argv)
    try:
        out = run(config=load_config(args.config))
    except (subprocess.SubprocessError, OSError, ValueError) as e:
        print(f"opsward weekly job failed: {str(e)[:300]}", file=sys.stderr)
        return 1
    if out["spoke"]:
        print(out.get("report") or f"weekly numbers past a threshold: {out['issue']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
