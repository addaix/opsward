"""How much of the merged work had to be repaired: read from the history of local checkouts.

Counting merged pull requests rewards splitting work, and hardly any title says "revert". This
module asks the history instead: a merged pull request **was repaired** when a file it changed was
changed again within :data:`WITHIN_DAYS` days by another one that says it fixes something.

:func:`repairs` gives the pairs, for reading them; :func:`repair_rate` the share per week over a
list of repositories. Everything comes from ``git log``, so it costs no GitHub quota, and a
checkout is only read.

What counts, and what does not:

- a *merged pull request* is a commit on the default branch's first-parent line whose subject ends in
  ``(#12)``, or a ``Merge pull request #12`` commit. One merged by rebasing leaves no such trace and is
  not counted; a direct commit whose subject ends in an issue's number is;
- it *says it fixes something* when the type of its title does (``fix:``), or a word of a title that has
  no type (:data:`FIX_TITLE`), or one of its commits is a ``fix:``. "Fixes #12" in a body only closes an
  issue, and a looser word in one commit of many says little: neither counts;
- a file that many pull requests change (a changelog, a version, a lock file) links nothing: it is left
  out by name (:data:`ROUTINE_FILES`) and by how often it is changed (``common_share``);
- a file that was renamed in between is another file.

**A checkout knows only what it last fetched.** A week is read from a checkout only when its default
branch was fetched after the days a repair may take (:func:`known_until`), so an old one gives fewer
cases, not a good share, but for three odd cases it names. Fetch the checkouts first.

**It is not on the trend page, because most of what it flags is not a repair.** A file changed again
by a fix is no proof that the first change was wrong: the fix is often about something else in the same
file. In December 2026 one reader read 20 flagged pairs drawn at random, and 4 were true repairs. The
rule was made stricter since and still flags 16 of them, the 4 true ones included: 10% to 49% of the
pairs that both rules flag in those repositories, at 95%. Of 20 other pairs, whose fix also replaced a line the first one
wrote, 7 were (18% to 57%): too few to say that this second rule is better. Read the pairs (:func:`repairs`) for
what they are, and do not read the share as a rate of failure.

>>> says_fix("fix(cli): the exit code"), says_fix("Fixing the clock"), says_fix("feat: a fixed prefix")
(True, True, False)
>>> says_fix("feat: a page", "* feat: a page\\n* fix: its title"), says_fix("feat: x", "Fixes #12")
(True, False)
"""

from __future__ import annotations

import os
import re
import subprocess
import warnings
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

WITHIN_DAYS = 14
#: A file changed by more than this share of a repository's pull requests links nothing.
COMMON_SHARE = 0.2
#: ... a repository with fewer of them counting as one of this size: in a young one every file is
#: changed often.
COMMON_FROM = 20
#: What says "fix" in a title that has no conventional type.
FIX_TITLE = re.compile(
    r"\b(hot|bug)?fix(e[sd]|ing|up)?\b(?!-)|\brevert(s|ed|ing)?\b"
    r"|^(correct|repair)(s|ed|ing)?\b|^resolv(e[sd]?|ing)\b(?!.*\bconflicts?\b)",
    re.IGNORECASE,
)
_TYPE = re.compile(r"^(\w+)(?:\([^)]*\))?!?:")
_FIX_TYPES = frozenset({"fix", "hotfix", "bugfix", "bug", "revert"})
_OTHER_TYPES = frozenset(
    "feat feature docs doc test tests chore refactor perf ci build style release".split()
)
#: One commit of a squashed pull request, as GitHub lists them in the body.
_FIX_COMMIT = re.compile(
    r"^\s*(?:[*-]\s+)?(?:hot|bug)?fix(?:\([^)\n]*\))?!?:", re.IGNORECASE | re.MULTILINE
)
_SQUASHED = re.compile(r"\(#(\d+)\)\s*$")
_MERGED = re.compile(r"^Merge pull request #(\d+) ")
ROUTINE_FILES = re.compile(
    r"(^|/)((changelog|changes|history)(\.(md|rst|txt))?|version(\.(md|txt|py|json|ts|js))?|_version\.py"
    r"|pyproject\.toml|cargo\.toml|setup\.(cfg|py)|package\.json|[^/]*\.lockb?|[^/]*-lock\.(json|yaml)"
    r"|go\.sum)$",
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
    if _FIX_COMMIT.search(commits):
        return True
    typed = _TYPE.match(title)
    kind = typed[1].lower() if typed else ""
    if kind in _FIX_TYPES or kind in _OTHER_TYPES:
        return kind in _FIX_TYPES
    return bool(FIX_TITLE.search(title))


#: Settings of the caller that would make git read another repository than the one asked for.
_ELSEWHERE = frozenset(
    "GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_NAMESPACE".split()
)


def _git(repo: Path, *args: str) -> str:
    """What a git command that only reads prints. In a partial clone, what is missing is not
    fetched: the command fails instead (git 2.45 and later)."""
    env = {k: v for k, v in os.environ.items() if k not in _ELSEWHERE}
    done = subprocess.run(
        ["git", "-C", str(repo), *args], env={**env, "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"},
        capture_output=True, encoding="utf-8", errors="replace", timeout=120, check=False,
    )  # fmt: skip
    if done.returncode:
        raise RuntimeError(f"git could not read {repo}: {done.stderr.strip()[-200:]}")
    return done.stdout


def _default_branch(repo: Path) -> str | None:
    """The remote's default branch as last fetched, else ``HEAD``; None before the first commit."""
    _git(repo, "rev-parse", "--git-dir")  # says so when it is no repository
    for name in ("origin/HEAD", "origin/main", "origin/master", "HEAD"):
        try:
            _git(repo, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
        except RuntimeError:
            continue
        return name
    return None


def _log(repo: Path, branch: str) -> Iterator[tuple[list[str], list[str]]]:
    """``([commit, time, parents, title, body], files)`` for each commit of the first-parent line,
    oldest first. The separator is NUL, which neither a message nor a path can hold."""
    out = _git(
        repo, "-c", "log.showRoot=true", "log", "--first-parent", "--diff-merges=first-parent", "--name-only", "--no-renames",
        "--no-relative", "--no-show-signature", "--reverse", "-z",
        "--format=%x00%H%x00%cI%x00%P%x00%s%x00%b%x00", branch, "--",
    )  # fmt: skip
    # each commit: "", its five fields, "", then its paths, a line end before the first
    parts, i = out.split("\0"), 0
    while i + 5 < len(parts):
        if not parts[i]:
            i += 1
            continue
        fields, i = parts[i : i + 5], i + 6
        end = i
        if i < len(parts) and parts[i].startswith("\n"):
            end = parts.index("", i)
        files, i = parts[i:end], end
        yield (
            fields,
            [f.removeprefix("\n") if not n else f for n, f in enumerate(files)],
        )


def _time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def _commits(repo: Path, main: str, side: str, *, shallow: bool) -> str:
    """The titles of the commits a merge brought to ``main``; none when a cut history does not
    say where ``side`` left it."""
    if shallow:
        try:
            _git(repo, "merge-base", main, side)
        except RuntimeError:
            return ""
    return _git(
        repo, "log", "--no-show-signature", "--format=%s", f"{main}..{side}", "--"
    )


def merged_prs(
    repo: str | Path, *, since: str = "", branch: str | None = None
) -> list[MergedPR]:
    """The pull requests merged into ``branch`` (default: the remote's default branch as last
    fetched, else ``HEAD``), oldest first; from the day ``since`` on, when it is given."""
    repo = Path(repo).expanduser()
    branch = branch or _default_branch(repo)
    if branch is None:
        return []
    shallow = _git(repo, "rev-parse", "--is-shallow-repository").strip() == "true"
    found = []
    for (commit, at, parents, title, body), files in _log(repo, branch):
        squashed, merged = _SQUASHED.search(title), _MERGED.match(title)
        if not (squashed or merged) or _time(at).date().isoformat() < since:
            continue
        if shallow and not parents:
            continue  # where the history was cut: its files are those of all before it
        if merged:  # the title of the pull request is the body's first line
            title = (body.strip().splitlines() or [""])[0]
        if len(parents.split()) == 2:  # its commits are the other parent's
            body = _commits(repo, *parents.split(), shallow=shallow)
        found.append(
            MergedPR(
                repo.name, int((squashed or merged)[1]), commit, _time(at), title,
                says_fix(title, body), frozenset(files),
            )
        )  # fmt: skip
    return found


def known_until(repo: str | Path) -> datetime | None:
    """Up to when a checkout knows what was merged. None when it has no remote: it is the
    repository itself, and knows everything.

    That is when the branch that is read was last brought from its remote, or its last commit's
    time when that is later or nothing better is known. ``FETCH_HEAD`` alone proves nothing: a fetch
    that failed writes it too, and so does one of another branch or another remote. A checkout whose
    remote is not called ``origin``, and a bare one, never count.

    Three cases look current and are not: a new clone of a checkout that was itself behind, a remote
    whose default branch was renamed while the old one stayed (``git remote set-head origin -a``
    cures it), and a checkout copied without the times of its files."""
    repo = Path(repo).expanduser()
    if not _git(repo, "remote").strip():
        return None
    never = datetime.min.replace(tzinfo=timezone.utc)
    branch = _default_branch(repo)
    if branch is None:
        return never
    ref = _git(repo, "rev-parse", "--symbolic-full-name", branch).strip()
    if not ref.startswith("refs/remotes/origin/"):
        return never  # a local branch: one's own late commit says nothing of the remote
    tip, committed = _git(
        repo, "log", "-1", "--no-show-signature", "--format=%H %cI", branch, "--"
    ).split()
    return max([
        _time(committed),
        *_fetched(repo, ref.removeprefix("refs/remotes/origin/"), tip),
        *_logged(repo, ref, tip),
    ])  # fmt: skip


def _fetched(repo: Path, branch: str, tip: str) -> Iterator[datetime]:
    """When a fetch found ``tip`` at the end of origin's ``branch``, by ``FETCH_HEAD``."""
    home = _address(_git(repo, "remote", "get-url", "origin").strip())
    folders = _git(
        repo, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir"
    )
    for folder in set(folders.splitlines()):
        file = Path(folder) / "FETCH_HEAD"
        if not file.exists():
            continue
        for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
            found, _, what = line.partition("\t")
            name, _, url = what.rpartition("\t")[2].partition(" of ")
            if (found, name, _address(url)) == (tip, f"branch '{branch}'", home):
                yield datetime.fromtimestamp(file.stat().st_mtime, timezone.utc)


def _address(url: str) -> str:
    """A remote's address as ``FETCH_HEAD`` writes it: no user, no ``.git``.

    >>> _address("git@example.com:a/b.git") == _address("example.com:a/b")
    True
    >>> _address("git+ssh://git@example.com/a/")
    'git+ssh://example.com/a'
    """
    url = re.sub(r"^([\w+.-]+://)?[^/@]*@", lambda m: m[1] or "", url)
    return url.rstrip("/").removesuffix(".git").rstrip("/")


def _logged(repo: Path, ref: str, tip: str) -> Iterator[datetime]:
    """When ``ref`` was last moved to ``tip`` (a fetch or a push), or cloned, by git's own log."""
    moved = ("fetch", "pull", "update by push")  # and not "remote: renamed"
    for name, said in ((ref, moved), ("refs/remotes/origin/HEAD", "clone:")):
        try:
            last = _git(
                repo, "log", "-g", "-1", "--no-show-signature", "--date=unix", "--format=%H %gd %gs", name, "--"
            )  # fmt: skip
        except RuntimeError:  # it has no log
            continue
        found = re.match(r"(\w+) \S+@\{(\d+)\} (.*)", last)
        if found and found[1] == tip and found[3].startswith(said):
            yield datetime.fromtimestamp(int(found[2]), timezone.utc)


def _common_files(prs: list[MergedPR], share: float) -> set[str]:
    n = Counter(f for pr in prs for f in pr.files)
    return {f for f, times in n.items() if times > share * max(len(prs), COMMON_FROM)}


def repairs(
    prs: list[MergedPR],
    *,
    within_days: float = WITHIN_DAYS,
    common_share: float = COMMON_SHARE,
) -> Iterator[Repair]:
    """Each pull request of one repository that was repaired, with the first one that did it.
    ``prs`` are in the order they were merged, which their times may not quite follow."""
    routine = _common_files(prs, common_share)
    kept = [
        {f for f in pr.files if f not in routine and not ROUTINE_FILES.search(f)}
        for pr in prs
    ]
    fixes = [i for i, pr in enumerate(prs) if pr.fixes and kept[i]]
    for i, first in enumerate(prs):
        for j in fixes[bisect_right(fixes, i) :]:
            fix, again = prs[j], kept[i] & kept[j]
            soon = abs(fix.at - first.at) <= timedelta(days=within_days)
            if soon and again and fix.number != first.number:
                yield Repair(first, fix, tuple(sorted(again)))
                break


def _warn(repo: Path, error: Exception) -> None:
    warnings.warn(f"left out: {error}", stacklevel=3)


def repair_rate(
    repos: Iterable[str | Path],
    *,
    since: str,
    now: datetime | None = None,
    within_days: float = WITHIN_DAYS,
    common_share: float = COMMON_SHARE,
    on_error: Callable[[Path, Exception], object] = _warn,
):
    """The share of each week's merged pull requests that were repaired, over ``repos``, as a
    :class:`opsward.trend.Series`. A week has a value once ``within_days`` have passed since its
    end, and when it has enough of them (:data:`opsward.trend.MIN_CASES`).

    A checkout counts in a week only when it knows of the repairs that week could have
    (:func:`known_until`). A pull request found in several checkouts counts once. A folder that git
    cannot read is left out and given to ``on_error`` (default: a warning)."""
    from opsward.trend import Series, _last_day, _shares, week_of, weeks_between

    now = now or datetime.now(timezone.utc)
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    ended = (now - timedelta(days=now.weekday() + 1)).date().isoformat()
    weeks = weeks_between(since, ended)
    # the day after which every repair of a week has been merged
    settled = {
        k: date.fromisoformat(_last_day(k)) + timedelta(days=within_days) for k in weeks
    }
    merged, repaired, seen = Counter(), Counter(), set()
    for repo in repos:
        try:
            # all of them: which files are common is told over the whole life
            prs, until = merged_prs(repo), known_until(repo) or now
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            on_error(Path(repo), e)
            continue
        until = min(until, now).date()
        flagged = {
            r.first.commit
            for r in repairs(prs, within_days=within_days, common_share=common_share)
        }
        for pr in prs:
            week = week_of(pr.at.isoformat())
            if pr.commit in seen or not (week in settled and settled[week] < until):
                continue
            seen.add(pr.commit)
            merged[week] += 1
            repaired[week] += pr.commit in flagged
    return Series(
        "repair_rate", f"Merged pull requests repaired within {within_days:g} days", "lower",
        _shares(repaired, merged, weeks), {k: merged[k] for k in weeks}, source="git",
    )  # fmt: skip
