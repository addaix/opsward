"""How much of the merged work had to be repaired: read from the history of local checkouts.

Counting merged pull requests rewards splitting work, and hardly any title says "revert". This
module asks the history instead: a merged pull request **was repaired** when a file it changed was
changed again within :data:`WITHIN_DAYS` days by another one that says it fixes something.

:func:`repairs` gives the pairs, for reading them; :func:`repair_rate` the share per week over a
list of repositories. Everything comes from ``git log``, so it costs no GitHub quota, and a
checkout is only read.

What counts, and what does not:

- a *merged pull request* is a commit on the default branch's first-parent line whose subject ends in
  ``(#12)`` (a squash), or a ``Merge pull request #12`` commit;
- it *says it fixes something* when its title does (:data:`FIX_TITLE`), or one of its commits is
  a ``fix:``. "Fixes #12" in a body only closes an issue, so it does not count;
- a file most pull requests change (a changelog, a version, a lock file) links nothing: it is left out
  by name (:data:`ROUTINE_FILES`) and by how often it is changed (``common_share``).

**It is not on the trend page, because most of what it flags is not a repair.** A file changed again
by a fix is no proof that the first change was wrong: the fix is often about something else in the same
file. Of 20 flagged pairs drawn at random over 259 repositories and read by hand (December 2026), 4
were true repairs. Asking also that the fix replaces a line the first one wrote gave 7 of 20. Read the
pairs (:func:`repairs`) for what they are, and do not read the share as a rate of failure.

>>> says_fix("fix(cli): the exit code"), says_fix("Fixing the clock"), says_fix("feat: a prefix")
(True, True, False)
>>> says_fix("feat: a page", "* feat: a page\\n* fix: its title"), says_fix("feat: x", "Fixes #12")
(True, False)
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import partial
from pathlib import Path

WITHIN_DAYS = 14
#: A file changed by more than this share of a repository's pull requests links nothing.
COMMON_SHARE = 0.2
#: ... once there are this many of them: in a young repository every file is a common one.
COMMON_FROM = 10
FIX_TITLE = re.compile(
    r"\b(hot)?fix(e[sd]|ing|up)?\b|\brepair(s|ed)?\b|\bregression\b|\brevert(s|ed)?\b",
    re.IGNORECASE,
)
#: One commit of a squashed pull request, as GitHub lists them in the body.
_FIX_COMMIT = re.compile(
    r"^\s*(?:[*-]\s+)?(?:hot)?fix(?:\([^)\n]*\))?!?:", re.IGNORECASE | re.MULTILINE
)
_SQUASHED = re.compile(r"\(#(\d+)\)\s*$")
_MERGED = re.compile(r"^Merge pull request #(\d+) ")
ROUTINE_FILES = re.compile(
    r"(^|/)(changelog[^/]*|changes\.(md|rst|txt)|version[^/]*|_version\.py|pyproject\.toml|setup\.(cfg|py)"
    r"|package\.json|[^/]*\.lock|[^/]*-lock\.(json|yaml)|go\.sum)$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MergedPR:
    """One merged pull request, as the history shows it."""

    repo: str
    number: int
    commit: str
    at: datetime
    title: str
    fixes: bool
    files: frozenset[str]


@dataclass(frozen=True)
class Repair:
    """``first`` was repaired by ``fix``, which changed ``files`` again."""

    first: MergedPR
    fix: MergedPR
    files: tuple[str, ...]


def says_fix(title: str, commits: str = "") -> bool:
    """Whether a pull request's title, or one of its commits, says that it fixes something."""
    return bool(FIX_TITLE.search(title) or _FIX_COMMIT.search(commits))


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, encoding="utf-8", errors="replace", timeout=120, check=False,
    )  # fmt: skip
    if done.returncode:
        raise RuntimeError(f"git could not read {repo}: {done.stderr.strip()[-200:]}")
    return done.stdout


def _default_branch(repo: Path) -> str:
    try:
        return _git(
            repo, "rev-parse", "--abbrev-ref", "--verify", "origin/HEAD"
        ).strip()
    except RuntimeError:  # no remote, or its HEAD is not known here
        return "HEAD"


def merged_prs(
    repo: str | Path, *, since: str = "", branch: str | None = None
) -> list[MergedPR]:
    """The pull requests merged into ``branch`` (default: the remote's default branch as last
    fetched, else ``HEAD``), oldest first."""
    repo = Path(repo).expanduser()
    log = _git(
        repo, "-c", "core.quotepath=off", "log", branch or _default_branch(repo), "--first-parent",
        "--diff-merges=first-parent", "--name-only", "--no-renames", "--reverse",
        *([f"--since={since}T00:00:00Z"] if since else []),
        "--format=%x1e%H%x1f%cI%x1f%P%x1f%s%x1f%b%x1f",
    )  # fmt: skip
    found = []
    for entry in log.split("\x1e")[1:]:
        commit, at, parents, title, body, files = entry.split("\x1f", 5)
        squashed, merged = _SQUASHED.search(title), _MERGED.match(title)
        if not (squashed or merged):
            continue
        if (
            merged
        ):  # its title is the body's first line, its commits are the other parent's
            title = (body.strip().splitlines() or [""])[0]
            body = _git(repo, "log", "--format=%s", "..".join(parents.split()[:2]))
        found.append(
            MergedPR(
                repo.name, int((squashed or merged)[1]), commit,
                datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(timezone.utc), title, says_fix(title, body),
                frozenset(filter(None, files.strip().splitlines())),
            )
        )  # fmt: skip
    return found


def _common_files(prs: list[MergedPR], share: float) -> set[str]:
    n = Counter(f for pr in prs for f in pr.files)
    if len(prs) < COMMON_FROM:
        return set()
    return {f for f, times in n.items() if times > share * len(prs)}


def repairs(
    prs: list[MergedPR],
    *,
    within_days: float = WITHIN_DAYS,
    common_share: float = COMMON_SHARE,
) -> Iterator[Repair]:
    """Each pull request of one repository that was repaired, with the first one that did it."""
    routine = _common_files(prs, common_share)
    kept = {
        pr.commit: {
            f for f in pr.files if f not in routine and not ROUTINE_FILES.search(f)
        }
        for pr in prs
    }
    prs = sorted(prs, key=lambda pr: pr.at)
    for i, first in enumerate(prs):
        for later in prs[i + 1 :]:
            if later.at - first.at > timedelta(days=within_days):
                break
            again = kept[first.commit] & kept[later.commit]
            if later.fixes and again and later.number != first.number:
                yield Repair(first, later, tuple(sorted(again)))
                break


def repair_rate(
    repos: Iterable[str | Path],
    *,
    since: str,
    now: datetime | None = None,
    within_days: float = WITHIN_DAYS,
    common_share: float = COMMON_SHARE,
):
    """The share of each week's merged pull requests that were repaired, over ``repos``, as a
    :class:`opsward.trend.Series`. A week has a value once ``within_days`` have passed since its
    end, and when it has enough of them (:data:`opsward.trend.MIN_CASES`)."""
    from opsward.trend import Series, _last_day, _shares, week_of, weeks_between

    now = now or datetime.now(timezone.utc)
    ended = (now - timedelta(days=now.weekday() + 1)).date().isoformat()
    weeks = weeks_between(since, ended)
    merged, repaired = Counter(), Counter()
    find = partial(repairs, within_days=within_days, common_share=common_share)
    for repo in repos:
        prs = merged_prs(
            repo
        )  # all of them: what is a common file is told over the whole life
        merged.update(week_of(pr.at.isoformat()) for pr in prs)
        repaired.update(week_of(r.first.at.isoformat()) for r in find(prs))
    known = {
        k for k in weeks
        if date.fromisoformat(_last_day(k)) + timedelta(days=within_days) < now.date()
    }  # fmt: skip
    points = {
        k: v if k in known else None
        for k, v in _shares(repaired, merged, weeks).items()
    }
    return Series(
        "repair_rate", f"Merged pull requests repaired within {within_days:g} days", "lower",
        points, {k: merged[k] for k in weeks},
    )  # fmt: skip
