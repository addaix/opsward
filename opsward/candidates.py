"""Improvement candidates, opened as unmerged pull requests for a human (opsward#95).

A candidate is one change the weekly look proposes and no agent applies. The only kind so far
is ``stranded-rule``: a fleet-wide rule that sits in one folder's auto-memory and that its
proposed owner (a skill, or the global ``CLAUDE.md``) does not say yet. The candidate names the
rule and its owner; a person decides whether to move it, and merges or closes the PR.

Opening a PR is behind a flag that is **off by default** (``candidates.open_prs`` in the weekly
config), and goes to the repository named by ``candidates.repo``, which **must be private**: a
rule's name and one-line description can name a client or a project, so :func:`open_candidates`
refuses a repository that is not (or whose visibility cannot be read). The PR adds one proposal
file under :data:`PROPOSAL_DIR`; it never carries the memory body, and the texts are made inert
(no ``@mention`` or issue cross-reference reaches anyone).

The GitHub write is the seam ``gh(*args) -> str`` (default :func:`run_gh`); tests pass a fake and
the real one is never run by them.

>>> c = Candidate("stranded-rule", "use-uv", "skill:python-env", "Prefer uv over pip.")
>>> c.branch
'opsward/stranded-rule-use-uv-ad4ee5'
>>> c.path
'opsward-candidates/stranded-rule-use-uv-ad4ee5.md'
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

KIND_STRANDED = "stranded-rule"
PROPOSAL_DIR = "opsward-candidates"
BRANCH_PREFIX = "opsward/"
MAX_OPEN = 5
_SLUG = re.compile(r"[^a-z0-9]+")
_REPO = re.compile(r"\w[\w.-]*/[\w.-]+")


@dataclass(frozen=True)
class Candidate:
    """One proposed change: its ``kind``, the ``name`` of what it concerns, who should own it, and a line saying what."""

    kind: str
    name: str
    owner: str
    description: str

    @property
    def slug(self) -> str:
        """Kind, a readable form of the name and a short hash of the exact name (so names that
        differ by case, punctuation or a long tail, or are not ASCII, never share a branch)."""
        readable = _SLUG.sub("-", self.name.lower()).strip("-")[:50] or "unnamed"
        digest = hashlib.sha1(self.name.encode("utf-8")).hexdigest()[:6]
        return f"{self.kind}-{readable}-{digest}"

    @property
    def branch(self) -> str:
        return BRANCH_PREFIX + self.slug

    @property
    def path(self) -> str:
        return f"{PROPOSAL_DIR}/{self.slug}.md"

    @property
    def title(self) -> str:
        return f"opsward: {self.kind} {self.slug.removeprefix(self.kind + '-')}"

    def body(self) -> str:
        """The proposal file: what was found and what a person is asked to decide."""
        return (
            f"# {self.kind}: {inert(self.name)}\n\n"
            f"A rule that reads as fleet-wide sits in one folder's auto-memory, and its proposed owner "
            f"({inert(self.owner)}) does not say it in the same words.\n\n"
            f"Description: {inert(self.description) if self.description else '(none)'}\n\n"
            "To decide: move the rule into the owner and delete the memory, keep it where it is, or close "
            "this PR. Nothing was changed anywhere else.\n"
        )


def inert(text: str) -> str:
    """``text`` as one line in a code span: no ``@mention``, ``owner/repo#N`` link or markup fires.

    >>> inert("ping @alice about acme/x#3\\nnow")
    '`ping @alice about acme/x#3 now`'
    """
    return "`" + " ".join(str(text).replace("`", "'").split()) + "`"


def is_stranded(memory: Mapping) -> bool:
    """Whether a row of ``audit()['memories']`` is a fleet-wide, non-stub rule its owner does not
    surely hold. A match of words alone (``covered`` but not ``verbatim``) is no proof: hiding the
    rule then would lose it.

    >>> row = {"scope": "fleet", "stub": False, "covered": True}
    >>> is_stranded({**row, "verbatim": False}), is_stranded({**row, "verbatim": True}), is_stranded(row)
    (True, False, False)
    """
    held = memory.get("covered") and memory.get("verbatim", True)
    return memory.get("scope") == "fleet" and not memory.get("stub") and not held


def stranded_candidates(memories: Iterable[Mapping]) -> list[Candidate]:
    """One candidate per name of the memories that :func:`is_stranded` (``audit()['memories']``).

    >>> m = {"scope": "fleet", "stub": False, "covered": False, "name": "x", "owner": "CLAUDE.md", "description": "d"}
    >>> [c.name for c in stranded_candidates([m, {**m, "covered": True}, {**m, "scope": "project"}])]
    ['x']
    """
    seen: set[str] = set()
    out = []
    for m in memories:
        if not is_stranded(m):
            continue
        hint = " (perhaps already said by its owner: compare first)" if m.get("covered") else ""  # fmt: skip
        c = Candidate(
            KIND_STRANDED,
            str(m.get("name") or ""),
            str(m.get("owner") or "CLAUDE.md"),
            " ".join(str(m.get("description") or "").split())[:300] + hint,
        )
        if c.slug not in seen:
            seen.add(c.slug)
            out.append(c)
    return out


def run_gh(*args: str) -> str:
    """``gh`` with ``args``; its stdout. A failure raises ``RuntimeError`` with gh's message."""
    try:
        done = subprocess.run(
            ["gh", *args], capture_output=True, text=True, check=True, timeout=120
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"gh {args[0]}: {(e.stderr or '').strip()[:200]}") from e
    return done.stdout.strip()


def repo_is_private(repo: str, *, gh: Callable[..., str] = run_gh) -> bool:
    """Whether ``repo`` is private; ``False`` when that cannot be read (unknown counts as public)."""
    if not _REPO.fullmatch(repo):
        return False
    try:
        return (
            gh("repo", "view", repo, "--json", "isPrivate", "-q", ".isPrivate")
            == "true"
        )
    except RuntimeError:
        return False


@dataclass(frozen=True)
class Opened:
    """What one :func:`open_candidates` call did: the PRs it opened and the candidates that failed."""

    urls: list[str]
    errors: list[str]


def _branch_exists(repo: str, branch: str, gh: Callable[..., str]) -> bool:
    try:
        gh("api", f"repos/{repo}/git/ref/heads/{branch}", "-q", ".ref")
    except RuntimeError as e:
        if "404" in str(e) or "Not Found" in str(e):
            return False
        raise
    return True


def open_candidates(
    candidates: Iterable[Candidate],
    repo: str,
    *,
    gh: Callable[..., str] = run_gh,
    limit: int = MAX_OPEN,
) -> Opened:
    """Open each candidate as an unmerged PR in the private ``repo``.

    A candidate that already has a PR (open, merged or closed) is skipped, so a weekly run
    never repeats a proposal. A branch left without a PR by a half-finished earlier run is
    resumed, not wedged on. One candidate failing is recorded in ``errors`` and the next is
    tried. At most ``limit`` PRs are opened per run. Nothing is merged. A repository that is
    not private is refused (``ValueError``) before anything is written.
    """
    if not _REPO.fullmatch(repo):
        raise ValueError(f"repo must look like owner/name, not {repo!r}")
    if not repo_is_private(repo, gh=gh):
        raise ValueError(
            f"{repo} is not a private repository (or its visibility cannot be read): "
            "candidates carry rule names and descriptions"
        )
    urls: list[str] = []
    errors: list[str] = []
    base = gh(
        "repo",
        "view",
        repo,
        "--json",
        "defaultBranchRef",
        "-q",
        ".defaultBranchRef.name",
    )
    head_sha = gh("api", f"repos/{repo}/git/ref/heads/{base}", "-q", ".object.sha")
    for c in candidates:
        if len(urls) >= limit:
            break
        try:
            if json.loads(
                gh(
                    "pr",
                    "list",
                    "-R",
                    repo,
                    "--state",
                    "all",
                    "--head",
                    c.branch,
                    "--json",
                    "url",
                )
                or "[]"
            ):
                continue
            if not _branch_exists(repo, c.branch, gh):
                gh(
                    "api",
                    f"repos/{repo}/git/refs",
                    "-f",
                    f"ref=refs/heads/{c.branch}",
                    "-f",
                    f"sha={head_sha}",
                )
            try:
                gh(
                    "api", "-X", "PUT", f"repos/{repo}/contents/{c.path}",
                    "-f", f"message=opsward: propose {c.kind} {c.slug}",
                    "-f", f"branch={c.branch}",
                    "-f", f"content={base64.b64encode(c.body().encode()).decode()}",
                )  # fmt: skip
            except RuntimeError as e:  # a resumed branch already holds the file
                if "sha" not in str(e).lower() and "422" not in str(e):
                    raise
            urls.append(
                gh(
                    "pr",
                    "create",
                    "-R",
                    repo,
                    "--head",
                    c.branch,
                    "--base",
                    base,
                    "--title",
                    c.title,
                    "--body",
                    c.body(),
                )  # fmt: skip
            )
        except (RuntimeError, ValueError) as e:
            errors.append(f"{c.slug}: {str(e)[:150]}")
    return Opened(urls, errors)


def candidate_names(candidates: Iterable[Candidate]) -> list[str]:
    """``name -> owner`` lines for the standing issue, each inert (code spans)."""
    return [f"{inert(c.name)} → {inert(c.owner)}" for c in candidates]
