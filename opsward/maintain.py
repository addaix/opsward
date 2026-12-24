"""Drift and staleness detection. ScanResult -> list[MaintenanceSuggestion].

Checks for stale paths, out-of-sync docs_guide, and other maintenance issues.
"""

import re
import subprocess
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Optional

from opsward.base import DiagnosisReport, MaintenanceSuggestion, ScanResult
from opsward.score import _CONCISENESS_MAX_CHARS, claude_md_size_overrun, docs_dir_hint
from opsward.decisions import check_decisions
from opsward.subagents import check_subagent_twins
from opsward.util import extract_paths, read_text_safe


def maintain(
    scan_result: ScanResult,
    *,
    previous_report: Optional[DiagnosisReport] = None,
    claude_md_max_chars: int = _CONCISENESS_MAX_CHARS,
) -> list[MaintenanceSuggestion]:
    """Detect maintenance issues and return suggestions.

    >>> from pathlib import Path
    >>> from opsward.base import ScanResult
    >>> maintain(ScanResult(project_root=Path('/tmp/empty')))
    []
    """
    suggestions: list[MaintenanceSuggestion] = []

    suggestions.extend(_check_stale_paths(scan_result))
    suggestions.extend(_check_claude_md_size(scan_result, claude_md_max_chars))
    suggestions.extend(_check_docs_guide_sync(scan_result))
    suggestions.extend(_check_doc_freshness(scan_result))
    suggestions.extend(_check_skills_without_description(scan_result))
    suggestions.extend(_check_empty_docs(scan_result))
    suggestions.extend(check_subagent_twins(scan_result))
    suggestions.extend(check_decisions(scan_result))
    suggestions.extend(_check_config_changelog(scan_result))
    suggestions.extend(_check_contract_tests(scan_result))
    suggestions.extend(_check_card_drift(scan_result))

    return [
        s if s.triage else replace(s, triage=DFLT_TRIAGE.get(s.category, "align"))
        for s in suggestions
    ]


#: The governance vocabulary for a drift finding (opsward#17, gap 5): who is right, the
#: config or the code? Every finding carries the recommended one; the human or agent decides.
TRIAGE_ACTIONS = {
    "align": "the code is right: update the config or doc to match it",
    "revert": "the config is right: restore the code or file it describes",
    "ignore": "the reference is legitimately volatile: mark it `opsward: ignore-path`",
}

#: Recommended triage per finding category. Drift is usually the config lagging the code,
#: so ``align`` is the default; nothing is recommended as ``revert`` or ``ignore`` blindly.
DFLT_TRIAGE: dict[str, str] = {
    "stale_path": "align",
    "claude_md_size": "align",
    "sync_issue": "align",
    "outdated_doc": "align",
    "incomplete_skill": "align",
    "empty_doc": "align",
    "subagent_twin": "align",
    "stale_adr": "align",
    "config_changelog": "align",
    "card_drift": "align",
}


# ---------------------------------------------------------------------------
# Stale paths in CLAUDE.md
# ---------------------------------------------------------------------------


def _check_stale_paths(sr: ScanResult) -> Iterable[MaintenanceSuggestion]:
    """Find file paths referenced in CLAUDE.md, or in the AGENTS.md it imports, that don't
    exist on disk."""
    for name, content in _files_claude_reads(sr):
        for path_str in _extract_paths(content):
            full = sr.project_root / path_str
            if not full.exists():
                yield MaintenanceSuggestion(
                    category="stale_path",
                    description=(
                        f"{name} references `{path_str}` but it does not exist"
                    ),
                )


def _files_claude_reads(sr: ScanResult) -> Iterable[tuple[str, str]]:
    """``(name, text)`` of CLAUDE.md, and of AGENTS.md when CLAUDE.md imports it: apart, so a
    finding names the file to edit and each file keeps its own ignore markers."""
    from opsward.portability import claude_md_as_read

    if not sr.claude_md_content:
        return
    yield "CLAUDE.md", sr.claude_md_content
    if sr.claude_md_content == sr.agents_md_content:
        return  # one a link to, or a copy of, the other: each path is reported once
    if claude_md_as_read(sr) != sr.claude_md_content.lstrip("\ufeff"):
        yield "AGENTS.md", sr.agents_md_content


# ---------------------------------------------------------------------------
# CLAUDE.md size
# ---------------------------------------------------------------------------


def _check_claude_md_size(
    sr: ScanResult, max_chars: int
) -> Iterable[MaintenanceSuggestion]:
    """Flag a CLAUDE.md over the size budget (same finding as ``diagnose``)."""
    from opsward.portability import claude_md_as_read

    overrun = claude_md_size_overrun(
        claude_md_as_read(sr),
        max_chars=max_chars,
        docs_dir=docs_dir_hint(sr),
    )
    if overrun is not None:
        yield MaintenanceSuggestion(
            category="claude_md_size", description=overrun.describe()
        )


# ---------------------------------------------------------------------------
# docs_guide.md sync
# ---------------------------------------------------------------------------


def _check_docs_guide_sync(sr: ScanResult) -> Iterable[MaintenanceSuggestion]:
    """Check that docs_guide.md accurately reflects the actual docs directory."""
    if not sr.has_docs_guide or sr.docs_guide_path is None:
        return

    guide_content = read_text_safe(sr.docs_guide_path)
    if not guide_content:
        return

    docs_dir = sr.docs_guide_path.parent
    actual_docs = {
        d.name
        for d in sr.docs
        if d.name != "docs_guide"  # don't expect docs_guide to list itself
    }

    # Extract doc names referenced in docs_guide.md (look for .md links)
    referenced = set(_extract_doc_refs(guide_content))

    # Docs on disk but not listed in guide
    unlisted = actual_docs - referenced
    for name in sorted(unlisted):
        yield MaintenanceSuggestion(
            category="sync_issue",
            description=(
                f"`{name}.md` exists in docs/ but is not listed in docs_guide.md"
            ),
            diff=_suggest_guide_addition(name),
        )

    # Docs listed in guide but not on disk
    missing = referenced - actual_docs
    for name in sorted(missing):
        # Check the actual file doesn't exist (the ref might use a different stem)
        candidate = docs_dir / f"{name}.md"
        if not candidate.exists():
            yield MaintenanceSuggestion(
                category="sync_issue",
                description=(
                    f"docs_guide.md references `{name}.md` but the file does not exist"
                ),
            )


# ---------------------------------------------------------------------------
# Doc freshness (via git log if available)
# ---------------------------------------------------------------------------

_STALE_DAYS = 90


def _check_doc_freshness(sr: ScanResult) -> Iterable[MaintenanceSuggestion]:
    """Flag docs not updated in the last 90 days (if git is available)."""
    if not sr.docs:
        return

    git_dir = sr.project_root / ".git"
    if not git_dir.is_dir():
        return

    for doc in sr.docs:
        days = _days_since_last_commit(doc.path, sr.project_root)
        if days is not None and days > _STALE_DAYS:
            yield MaintenanceSuggestion(
                category="outdated_doc",
                description=(f"`{doc.name}.md` has not been updated in {days} days"),
            )


def _days_since_last_commit(file_path: Path, repo_root: Path) -> Optional[int]:
    """Return days since last git commit touching *file_path*, or None."""
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%ct", "--", str(file_path)],
            capture_output=True,
            text=True,
            cwd=str(repo_root),
            timeout=5,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return None
        import time

        timestamp = int(result.stdout.strip())
        return int((time.time() - timestamp) / 86400)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


# ---------------------------------------------------------------------------
# Skills without descriptions
# ---------------------------------------------------------------------------


def _check_skills_without_description(
    sr: ScanResult,
) -> Iterable[MaintenanceSuggestion]:
    for skill in sr.skills:
        if not skill.has_skill_md:
            yield MaintenanceSuggestion(
                category="incomplete_skill",
                description=(
                    f"Skill `{skill.name}` has no SKILL.md — "
                    f"agents cannot discover when to use it"
                ),
            )
        elif not skill.description:
            yield MaintenanceSuggestion(
                category="incomplete_skill",
                description=(f"Skill `{skill.name}` SKILL.md has no description line"),
            )


# ---------------------------------------------------------------------------
# Empty docs
# ---------------------------------------------------------------------------

_MIN_DOC_BYTES = 50


def _check_empty_docs(sr: ScanResult) -> Iterable[MaintenanceSuggestion]:
    for doc in sr.docs:
        if doc.size_bytes < _MIN_DOC_BYTES:
            yield MaintenanceSuggestion(
                category="empty_doc",
                description=(
                    f"`{doc.name}.md` appears to be an empty stub "
                    f"({doc.size_bytes} bytes)"
                ),
            )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_extract_paths = extract_paths  # the shared extractor; honours `opsward: ignore-path`


def _extract_doc_refs(guide_content: str) -> Iterable[str]:
    """Extract doc names referenced in a docs_guide.md.

    Matches both markdown links ``[text](name.md)`` and backtick references
    `` `name.md` ``.
    """
    seen = set()
    # Markdown links: [anything](something.md)
    for m in re.finditer(r"\[.*?\]\((\w[\w\-]*)\.md[^)]*\)", guide_content):
        name = m.group(1)
        if name != "docs_guide" and name not in seen:
            seen.add(name)
            yield name
    # Backtick references: `something.md`
    for m in re.finditer(r"`(\w[\w\-]*)\.md`", guide_content):
        name = m.group(1)
        if name != "docs_guide" and name not in seen:
            seen.add(name)
            yield name


def _suggest_guide_addition(doc_name: str) -> str:
    """Return a diff-like suggestion for adding a doc to docs_guide.md."""
    return f"+ | [{doc_name}.md]({doc_name}.md) | <!-- add description --> |"


# ---------------------------------------------------------------------------
# Config changelog (opsward#53): a dated line per change to the agent config
# ---------------------------------------------------------------------------

#: The convention's file, in the project's docs folder. Opt-in: the check runs only
#: when the file exists.
CONFIG_CHANGELOG = "config_changelog.md"

#: What counts as "the agent config" for the changelog check, relative to the root.
CONFIG_PATHS = ("CLAUDE.md", "AGENTS.md", ".claude")


def _check_config_changelog(sr: ScanResult) -> Iterable[MaintenanceSuggestion]:
    """Flag agent-config commits newer than the last commit to ``config_changelog.md``."""
    from opsward.scan import docs_dir_for

    log = (
        docs_dir_for(sr.project_root, sr.project_type, sr.docs_guide_path)
        / CONFIG_CHANGELOG
    )
    if not log.is_file() or not (sr.project_root / ".git").exists():
        return
    logged = _last_commit_time(sr.project_root, [log])
    changed = _last_commit_time(
        sr.project_root,
        [sr.project_root / p for p in CONFIG_PATHS if (sr.project_root / p).exists()],
    )
    if logged is not None and changed is not None and changed > logged:
        rel = log.relative_to(sr.project_root).as_posix()
        yield MaintenanceSuggestion(
            category="config_changelog",
            description=(
                f"the agent config changed after the last `{rel}` entry: "
                "add a dated line saying what changed and why"
            ),
        )


def _last_commit_time(repo_root: Path, paths: list[Path]) -> Optional[int]:
    """Unix time of the newest commit touching any of ``paths``, or None (no git, no commit)."""
    if not paths:
        return None
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%ct", "--", *map(str, paths)],
            capture_output=True,
            text=True,
            cwd=str(repo_root),
            timeout=5,
        )
        out = result.stdout.strip()
        return int(out) if result.returncode == 0 and out else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _check_contract_tests(sr: ScanResult) -> Iterable[MaintenanceSuggestion]:
    """Relations this project consumes that the fleet map records without a contract test,
    and contract tests the map names in this project that do not exist.

    A fitness function over the fleet's integration map: a consumer-driven contract test
    lives in the consumer's repo and pins what it relies on from the provider.

    >>> sr = ScanResult(project_root=Path("/tmp/x"), fleet_relations=[
    ...     {"id": "x->y", "provider": "y", "pattern": "customer-supplier",
    ...      "contract_status": "missing", "tests": []}])
    >>> [s.category for s in _check_contract_tests(sr)]
    ['contract_test']
    """
    for r in sr.fleet_relations:
        if r.get("contract_status") == "missing":
            yield MaintenanceSuggestion(
                category="contract_test",
                description=(
                    f"`{r['id']}`: this project relies on `{r['provider']}` ({r['pattern']}) "
                    "and the fleet map records no contract test for it; add one here and "
                    "record it on the relation"
                ),
            )
        for t in r.get("tests") or []:
            _, _, rel = t.partition(":")
            if rel and not (sr.project_root / rel).is_file():
                yield MaintenanceSuggestion(
                    category="contract_test",
                    description=f"`{rel}`: the fleet map names it as the contract test for `{r['id']}`, but it does not exist",
                )


# ---------------------------------------------------------------------------
# Primitive cards whose committed SVG no longer matches the renderer
# ---------------------------------------------------------------------------


def _check_card_drift(sr: ScanResult) -> Iterable[MaintenanceSuggestion]:
    """A committed card SVG that differs from what the renderer draws for its card.

    Content changes are the business of ``opsward cards``; this catches the other
    cause: the renderer or its style changed and the committed drawing was not
    redrawn. A card that is invalid, or has no SVG yet, is left to ``opsward cards``.
    """
    from opsward.cards import card_files, load_card, svg_path, validate_card
    from opsward.svgcard import render_card

    for path in card_files(sr.project_root):
        card = load_card(path)
        if validate_card(card):
            continue
        svg = svg_path(path)
        if not svg.is_file():
            continue
        try:
            committed = svg.read_text(encoding="utf-8")
            drawn = render_card(card)
        except (OSError, ValueError, KeyError):
            continue
        if committed != drawn:
            try:
                rel = svg.relative_to(sr.project_root).as_posix()
            except ValueError:
                rel = svg
            yield MaintenanceSuggestion(
                category="card_drift",
                description=(
                    f"`{rel}` no longer matches what the renderer draws for its card; "
                    f"run: opsward cards render {card['name']}"
                ),
            )
