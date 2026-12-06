"""Improvement candidates, opened as unmerged pull requests for a human (opsward#95).

A candidate is one change the weekly look proposes and no agent applies. The only kind so far
is ``stranded-rule``: a fleet-wide rule that sits in one folder's auto-memory and that its
proposed owner (a skill, or the global ``CLAUDE.md``) does not say yet. The candidate names the
rule and its owner; a person decides whether to move it, and merges or closes the PR.

Opening a PR is behind a flag that is **off by default** (``candidates.open_prs`` in the weekly
config), and goes to the repository named by ``candidates.repo``. The PR adds one proposal file
under :data:`PROPOSAL_DIR` and carries the rule's name and one-line description, never the memory
body, but a description can still be private: point ``candidates.repo`` at a private repository.

The GitHub write is the seam ``gh(*args) -> str`` (default :func:`run_gh`); tests pass a fake and
the real one is never run by them.

>>> c = Candidate("stranded-rule", "use-uv", "skill:python-env", "Prefer uv over pip.")
>>> c.branch
'opsward/stranded-rule-use-uv'
>>> c.path
'opsward-candidates/stranded-rule-use-uv.md'
"""

from __future__ import annotations

import base64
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
_REPO = re.compile(r"[\w.-]+/[\w.-]+")


@dataclass(frozen=True)
class Candidate:
    """One proposed change: its ``kind``, the ``name`` of what it concerns, who should own it, and a line saying what."""

    kind: str
    name: str
    owner: str
    description: str

    @property
    def slug(self) -> str:
        return (
            f"{self.kind}-{_SLUG.sub('-', self.name.lower()).strip('-') or 'unnamed'}"[
                :80
            ]
        )

    @property
    def branch(self) -> str:
        return BRANCH_PREFIX + self.slug

    @property
    def path(self) -> str:
        return f"{PROPOSAL_DIR}/{self.slug}.md"

    def body(self) -> str:
        """The proposal file: what was found and what a person is asked to decide."""
        return (
            f"# {self.kind}: {self.name}\n\n"
            f"A rule that reads as fleet-wide sits in one folder's auto-memory, and its proposed owner "
            f"(`{self.owner}`) does not say it yet.\n\n"
            f"> {self.description or '(no description)'}\n\n"
            "To decide: move the rule into the owner and delete the memory, keep it where it is, or close "
            "this PR. Nothing was changed anywhere else.\n"
        )


def stranded_candidates(memories: Iterable[Mapping]) -> list[Candidate]:
    """One candidate per fleet-wide, non-stub memory its owner does not cover (``audit()['memories']``).

    >>> m = {"scope": "fleet", "stub": False, "covered": False, "name": "x", "owner": "CLAUDE.md", "description": "d"}
    >>> [c.name for c in stranded_candidates([m, {**m, "covered": True}, {**m, "scope": "project"}])]
    ['x']
    """
    seen: set[str] = set()
    out = []
    for m in memories:
        if m.get("scope") != "fleet" or m.get("stub") or m.get("covered"):
            continue
        c = Candidate(
            KIND_STRANDED,
            str(m.get("name") or ""),
            str(m.get("owner") or "CLAUDE.md"),
            str(m.get("description") or "").strip()[:300],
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


def open_candidates(
    candidates: Iterable[Candidate],
    repo: str,
    *,
    gh: Callable[..., str] = run_gh,
    limit: int = MAX_OPEN,
) -> list[str]:
    """Open each candidate as an unmerged PR in ``repo``; the URLs of the new ones.

    A candidate whose branch already exists (open or merged earlier) is skipped, so a weekly
    run never duplicates a proposal; at most ``limit`` are opened per run. Nothing is merged.
    """
    if not _REPO.fullmatch(repo):
        raise ValueError(f"repo must look like owner/name, not {repo!r}")
    opened: list[str] = []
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
        if len(opened) >= limit:
            break
        existing = json.loads(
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
        )
        if existing:
            continue
        gh(
            "api",
            f"repos/{repo}/git/refs",
            "-f",
            f"ref=refs/heads/{c.branch}",
            "-f",
            f"sha={head_sha}",
        )
        gh(
            "api", "-X", "PUT", f"repos/{repo}/contents/{c.path}",
            "-f", f"message=opsward: propose {c.kind} {c.name}",
            "-f", f"branch={c.branch}",
            "-f", f"content={base64.b64encode(c.body().encode()).decode()}",
        )  # fmt: skip
        opened.append(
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
                f"opsward: {c.kind} {c.name}",
                "--body",
                c.body(),
            )  # fmt: skip
        )
    return opened


def candidate_names(candidates: Iterable[Candidate]) -> list[str]:
    """``name -> owner`` lines, for the standing issue's body."""
    return [f"`{c.name}` → {c.owner}" for c in candidates]
