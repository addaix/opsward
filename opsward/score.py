"""Pure scoring functions. ScanResult -> DiagnosisReport.

All functions are pure — same input, same output.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from opsward.publication import CHECK_FAILED, MAP_BEGIN
from opsward.subagents import twin_summary
from opsward.base import (
    ComponentScore,
    DiagnosisReport,
    ProjectType,
    PublicationInfo,
    ScanResult,
    SkillInfo,
)

if TYPE_CHECKING:
    from opsward.portability import PortabilityReport


# ---------------------------------------------------------------------------
# Weights for overall health score (from scoring_rubric.md)
# ---------------------------------------------------------------------------

_OVERALL_WEIGHTS: dict[str, float] = {
    "CLAUDE.md quality": 0.30,
    "Documentation": 0.25,
    "Skills": 0.20,
    "Setup (rules/agents/hooks)": 0.10,
    "Cross-references": 0.10,
    # Drift between AGENTS.md and its renders only, never hosts covered (ADR 0012)
    "Portability": 0.05,
}

#: Portability points each AGENTS.md drift finding costs (stale, diverged or host-only).
_PORTABILITY_DRIFT_PENALTY = 10
#: Without an AGENTS.md nothing can drift: Portability's weight counts towards this
#: component instead, so a repo without one scores exactly as before ADR 0012.
_PORTABILITY_FALLBACK = "CLAUDE.md quality"

#: CLAUDE.md size (chars) above which Conciseness loses points. An always-loaded
#: file is paid for on every request; narrative belongs in docs/.
_CONCISENESS_MAX_CHARS = 10_000
#: Most Conciseness points the size overrun can cost (reached at 2x the threshold).
_CONCISE_SIZE_PENALTY_MAX = 6
#: How many of the longest H2 sections a size finding names.
_SIZE_TOP_SECTIONS = 3

# Core docs the rubric expects
_CORE_DOCS = {"architecture", "known_issues", "conventions"}

#: The Publication component's share of the overall score, when the project is a
#: publication project (opsward#114). The other weights are scaled by
#: ``1 - _PUBLICATION_WEIGHT``, so they still sum to 1.0 and every other project
#: scores exactly as before.
_PUBLICATION_WEIGHT = 0.10
# Publication sub-checks (sum = 100)
_PUB_MAP_MAX = 25  # the generated map region of AGENTS.md is there and current
_PUB_MAP_STALE = 10  # ... there but stale
_PUB_RENDERED_MAX = 25  # rendered agent and skill files are unedited
_PUB_LISTED_MAX = 15  # every top-level folder is in the map
_PUB_RULES_MAX = 10  # every rule file the map names exists
_PUB_VERIFIER_MAX = 10  # a verifier agent exists
_PUB_GUARD_MAX = 15  # ... and a write guard covers it
#: How many of the publication tool's own warnings the component's notes name.
_PUB_NOTE_FINDINGS = 3


# The host's skill listing budget: 1% of the context window, observed as 30,000
# characters on a 1M-token window (misc/docs/research/skill_tiering_and_reachability.md §3.1);
# a 200K window gets about 6,000. Each entry's description text is capped at 1,536.
_LISTING_BUDGET_CHARS = 30_000
_LISTING_ENTRY_DESC_CAP = 1_536


def diagnose(
    scan_result: ScanResult,
    *,
    claude_md_max_chars: int = _CONCISENESS_MAX_CHARS,
    listing_budget_chars: int = _LISTING_BUDGET_CHARS,
) -> DiagnosisReport:
    """Score a ScanResult and return a DiagnosisReport.

    ``claude_md_max_chars`` is the CLAUDE.md size above which Conciseness
    loses points (see :func:`claude_md_size_overrun`).

    >>> from pathlib import Path
    >>> from opsward.base import ScanResult
    >>> r = diagnose(ScanResult(project_root=Path('/tmp/empty')))
    >>> r.grade
    'F'
    """
    scores: list[ComponentScore] = []
    missing: list[str] = []
    suggestions: list[str] = []
    from opsward.portability import analyze, claude_md_as_read, has_canonical

    # CLAUDE.md as Claude reads it: an `@AGENTS.md` shim is judged with its import inlined
    read = replace(scan_result, claude_md_content=claude_md_as_read(scan_result))

    # 1. CLAUDE.md quality (max 100, 6 dimensions)
    claude_score = _score_claude_md(
        read.claude_md_content,
        scan_result.project_root,
        missing=missing,
        suggestions=suggestions,
        max_chars=claude_md_max_chars,
        docs_dir=docs_dir_hint(scan_result),
    )
    scores.append(claude_score)

    # 2. Documentation completeness (max 100)
    doc_score = _score_docs(read, missing=missing, suggestions=suggestions)
    scores.append(doc_score)

    # 3. Skills (max 100)
    skills_score = _score_skills(
        scan_result,
        missing=missing,
        suggestions=suggestions,
        listing_budget_chars=listing_budget_chars,
    )
    scores.append(skills_score)

    # 4. Setup: rules, agents, hooks (max 100)
    setup_score = _score_setup(scan_result, suggestions=suggestions)
    scores.append(setup_score)

    # 5. Cross-reference integrity (max 100)
    xref_score = _score_cross_references(read, suggestions=suggestions)
    scores.append(xref_score)

    # 6. Portability: AGENTS.md↔render drift (coverage itself is reported, not scored)
    portability = analyze(scan_result.agents_md_content, scan_result.host_files)
    has_agents_md = has_canonical(scan_result.agents_md_content)
    scores.append(_score_portability(portability, applies=has_agents_md))
    _check_agents_md(scan_result, portability, suggestions=suggestions)

    # 7. Publication layout: only for a publication project (opsward#114)
    if scan_result.publication is not None:
        scores.append(
            _score_publication(scan_result.publication, suggestions=suggestions)
        )

    # Weighted overall
    score_map = {s.name: s.score for s in scores}
    weights = dict(_OVERALL_WEIGHTS)
    if not has_agents_md:
        weights[_PORTABILITY_FALLBACK] += weights.pop("Portability")
    if scan_result.publication is not None:
        weights = {k: w * (1 - _PUBLICATION_WEIGHT) for k, w in weights.items()}
        weights["Publication"] = _PUBLICATION_WEIGHT
    weighted = sum(score_map.get(name, 0) * weight for name, weight in weights.items())

    from opsward import security  # advisory dimension: reported, never weighted

    try:
        advisories = list(security.security_advisories(scan_result))
    except Exception as error:  # a heuristic must never take the report down with it
        advisories = [
            security.Advisory(".", "check-failed", f"{type(error).__name__}: {error}")
        ]

    return DiagnosisReport(
        project_root=scan_result.project_root,
        project_type=scan_result.project_type,
        scores=scores,
        missing_items=missing,
        suggestions=suggestions,
        weighted_score=weighted,
        advisories=advisories,
        portability=portability,
    )


# ---------------------------------------------------------------------------
# CLAUDE.md scoring — 6 dimensions, mapped to 0-100
# ---------------------------------------------------------------------------

# Dimension max scores (sum = 100)
_CMD_MAX = 20
_ARCH_MAX = 20
_CONV_MAX = 15
_CONCISE_MAX = 15
_CURRENCY_MAX = 15
_ACTION_MAX = 15


def _score_claude_md(
    content: str,
    project_root: Path,
    *,
    missing: list[str],
    suggestions: list[str],
    max_chars: int = _CONCISENESS_MAX_CHARS,
    docs_dir: str = "misc/docs",
) -> ComponentScore:
    if not content:
        missing.append("CLAUDE.md")
        suggestions.append("Create a CLAUDE.md at the project root")
        return ComponentScore(
            name="CLAUDE.md quality", score=0, notes=["No CLAUDE.md found"]
        )

    notes: list[str] = []
    total = 0

    total += _dim_commands(content, notes)
    total += _dim_architecture(content, notes)
    total += _dim_conventions(content, notes)
    total += _dim_conciseness(content, notes, max_chars=max_chars, docs_dir=docs_dir)
    total += _dim_currency(content, project_root, notes)
    total += _dim_actionability(content, notes)

    return ComponentScore(name="CLAUDE.md quality", score=total, notes=notes)


def _dim_commands(content: str, notes: list[str]) -> int:
    """Commands & Workflows (0-20)."""
    code_blocks = re.findall(r"```[\s\S]*?```", content)
    lower = content.lower()

    cmd_keywords = {"test", "build", "lint", "run", "dev", "start", "install"}
    found = {kw for kw in cmd_keywords if kw in lower}

    if not code_blocks:
        notes.append(
            "Commands: no code blocks found "
            "→ add a fenced code block with the build, test, and run commands"
        )
        return 0

    if len(found) >= 5:
        return _CMD_MAX
    if len(found) >= 3:
        notes.append(
            f"Commands: {len(found)} command keyword(s) found "
            "→ document the rest (build, test, lint, run, install) for full credit"
        )
        return 13
    if len(found) >= 1:
        notes.append(
            f"Commands: only {len(found)} command keyword(s) found "
            "→ document build, test, lint, run, and install commands"
        )
        return 7
    notes.append(
        "Commands: code blocks present but no build/test/lint keywords "
        "→ label the commands (build, test, run) so an agent knows what they do"
    )
    return 3


def _dim_architecture(content: str, notes: list[str]) -> int:
    """Architecture Clarity (0-20)."""
    section = _find_section(
        content,
        (
            "architecture",
            "module map",
            "structure",
            "project layout",
            "where things go",
        ),
    )
    if not section:
        notes.append(
            "Architecture: no architecture/structure section found "
            "→ add a '## Architecture' section mapping key modules to one-line descriptions"
        )
        return 0

    # Check for descriptions alongside paths
    has_descriptions = bool(re.search(r"[/\w]+\.\w+.*[-–—:]", section))
    has_paths = bool(re.search(r"\w+/\w+", section))

    if has_descriptions and has_paths:
        return _ARCH_MAX
    if has_paths:
        notes.append(
            "Architecture: paths listed without descriptions "
            "→ add a one-line description after each module path (e.g. `path/ — what it does`)"
        )
        return 10
    notes.append(
        "Architecture: section has no module paths "
        "→ list the key modules by path with a one-line description each"
    )
    return 5


def _dim_conventions(content: str, notes: list[str]) -> int:
    """Conventions (0-15)."""
    section = _find_section(
        content, ("conventions", "style", "patterns", "coding", "rules")
    )
    if not section:
        notes.append(
            "Conventions: no conventions/style section found "
            "→ add a '## Conventions' section documenting non-obvious patterns"
        )
        return 0

    # Check for specificity indicators
    specific_indicators = 0
    for pattern in (
        r"`\w+`",  # inline code
        r"```",  # code blocks
        r"\.(py|ts|js|json|toml|yaml)\b",  # file extensions
        r"(ruff|black|eslint|prettier|mypy)\b",  # tool names
    ):
        if re.search(pattern, section, re.IGNORECASE):
            specific_indicators += 1

    if specific_indicators >= 3:
        return _CONV_MAX
    if specific_indicators >= 1:
        notes.append(
            "Conventions: low specificity "
            "→ name the tools (e.g. ruff), cite file extensions, and show code snippets"
        )
        return 9
    notes.append(
        "Conventions: section is vague "
        "→ replace generic advice with concrete patterns: tool names, file paths, code examples"
    )
    return 5


def _dim_conciseness(
    content: str,
    notes: list[str],
    *,
    max_chars: int = _CONCISENESS_MAX_CHARS,
    docs_dir: str = "misc/docs",
) -> int:
    """Conciseness (0-15): line count, minus a deduction for a file over *max_chars*."""
    base = _conciseness_by_lines(content, notes)
    if base == 0:
        return 0
    overrun = claude_md_size_overrun(content, max_chars=max_chars, docs_dir=docs_dir)
    if overrun is None:
        return base
    score = max(0, base - overrun.penalty)
    notes.append(overrun.describe(deducted=base - score))
    return score


def _conciseness_by_lines(content: str, notes: list[str]) -> int:
    line_count = len(content.splitlines())

    if line_count == 0:
        return 0
    if line_count <= 80:
        return _CONCISE_MAX
    if line_count <= 200:
        notes.append(
            f"Conciseness: {line_count} lines — healthy, but trimming "
            "→ move reference detail into docs/ to get under 80 lines for full marks"
        )
        return 11
    if line_count <= 500:
        notes.append(
            f"Conciseness: {line_count} lines "
            "→ move detail into docs/ and link it, keeping CLAUDE.md scannable"
        )
        return 6
    notes.append(
        f"Conciseness: {line_count} lines — likely too long "
        "→ extract sections into docs/ and reference them from a short CLAUDE.md"
    )
    return 2


@dataclass(frozen=True)
class SizeOverrun:
    """A CLAUDE.md over its size budget, with the sections worth moving out."""

    chars: int
    max_chars: int
    penalty: int
    sections: tuple[tuple[str, int], ...]  # (H2 title, chars), longest first
    docs_dir: str

    def describe(self, *, deducted: Optional[int] = None) -> str:
        """One-paragraph finding naming the longest sections and where to move them.

        ``deducted`` is the points actually lost (the line-count rule may have
        left fewer than ``penalty`` to take); omit it to leave the figure out.
        """
        head = (
            f"Conciseness: CLAUDE.md is {self.chars:,} chars, over the "
            f"{self.max_chars:,} budget"
        )
        if deducted is not None:
            head += f" (-{deducted})"
        head += " → move narrative sections out and leave a one-line pointer"
        if not self.sections:
            return head + f" in `{self.docs_dir}/`"
        moves = "; ".join(
            f'"{title}" ({size:,} chars) → move to `{self.docs_dir}/{_slug(title)}.md`'
            for title, size in self.sections
        )
        return f"{head}. Longest sections: {moves}"


def claude_md_size_overrun(
    content: str,
    *,
    max_chars: int = _CONCISENESS_MAX_CHARS,
    docs_dir: str = "misc/docs",
    top: int = _SIZE_TOP_SECTIONS,
) -> Optional[SizeOverrun]:
    """Return a :class:`SizeOverrun` if *content* exceeds *max_chars*, else None.

    The penalty is proportional to the overrun: ``_CONCISE_SIZE_PENALTY_MAX``
    points at twice the threshold (at least 1 once over it).

    >>> claude_md_size_overrun("x" * 11, max_chars=10).penalty
    1
    >>> claude_md_size_overrun("short", max_chars=10) is None
    True
    """
    if max_chars <= 0:
        raise ValueError(f"max_chars must be positive, got {max_chars!r}")
    chars = len(content)
    if chars <= max_chars:
        return None
    ratio = (chars - max_chars) / max_chars
    penalty = max(
        1, min(_CONCISE_SIZE_PENALTY_MAX, round(_CONCISE_SIZE_PENALTY_MAX * ratio))
    )
    merged: dict[str, int] = {}
    for title, size in _h2_section_sizes(content):
        merged[title] = (
            merged.get(title, 0) + size
        )  # repeated titles share one target file
    sizes = sorted(merged.items(), key=lambda t: -t[1])[:top]
    return SizeOverrun(chars, max_chars, penalty, tuple(sizes), docs_dir)


#: An ATX H2 line: ``## Title`` (optional closing ``#``s).
_ATX_H2 = re.compile(r"##\s+(.+?)(?:\s+#+)?\s*$")
#: A setext H2 underline: up to 3 spaces, then dashes only.
_SETEXT_H2_UNDERLINE = re.compile(r" {0,3}-+\s*$")
#: Lines that cannot be a setext title: blank, indented code, an ATX heading,
#: a list item, a block quote, or an underline itself (``---`` after a blank is
#: a thematic break, not a heading).
_NOT_A_SETEXT_TITLE = re.compile(
    r"\s*$| {4,}|\t|\s{0,3}(#|>|<|\[[^\]]+\]:|[-*+]\s|\d+[.)]\s|[-=]+\s*$)"
)
#: A YAML front matter key line (``name: x``), the only thing that may open one.
_FRONT_MATTER_KEY = re.compile(r"[\w-]+\s*:")


def _front_matter_end(lines: list[str]) -> int:
    """Index of the first line after a leading ``---`` front matter block, else 0.

    Only a block that starts with a ``key:`` line and closes before any blank
    line counts: a document opening with a decorative rule must not have
    everything up to its next rule skipped.
    """
    if len(lines) < 2 or lines[0].strip() != "---":
        return 0
    if not _FRONT_MATTER_KEY.match(lines[1]):
        return 0
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() in ("---", "..."):
            return i + 1
        if not line.strip():
            return 0
    return 0


def _h2_section_sizes(content: str) -> list[tuple[str, int]]:
    r"""(title, chars) for every H2 section; fenced code is never read as headings.

    Both H2 spellings count: ATX (``## Title``) and setext (``Title`` over a
    line of dashes, opsward#32; a multi-line paragraph over the dashes is one
    title, as in CommonMark). A leading front matter block is skipped, so its
    closing ``---`` is not read as an underline.

    >>> _h2_section_sizes("## A\nxx\n\nB\n---\nyyy\n")
    [('A', 9), ('B', 10)]
    """
    lines = content.splitlines(keepends=True)
    sections: list[tuple[str, int]] = []
    title: Optional[str] = None
    size = 0
    fence: Optional[str] = None  # the opening fence run (e.g. "```"), while inside one
    para: list[str] = []  # the paragraph just above, while it could be a setext title
    for line in lines[_front_matter_end(lines) :]:
        run = re.match(r"\s*(`{3,}|~{3,})", line)
        if run:
            marker = run.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
        atx = None if fence or run else _ATX_H2.match(line)
        if atx:
            if title is not None:
                sections.append((title, size))
            title, size = atx.group(1), 0
        elif para and _SETEXT_H2_UNDERLINE.match(line):
            # The title lines were counted in the section they close; move them.
            moved = sum(map(len, para))
            if title is not None:
                sections.append((title, size - moved))
            title, size = " ".join(p.strip() for p in para), moved
        if title is not None:
            size += len(line)
        settled = not (fence or run or atx)
        if settled and not _NOT_A_SETEXT_TITLE.match(line):
            para.append(line)
        else:
            para = []
    if title is not None:
        sections.append((title, size))
    return sections


def _slug(title: str) -> str:
    return re.sub(r"[\W_]+", "_", title.lower()).strip("_") or "section"


def docs_dir_hint(sr: ScanResult) -> str:
    """Project-relative docs dir to suggest moving sections into."""
    for path in (sr.docs_guide_path, *(d.path for d in sr.docs)):
        if path is not None:
            try:
                return path.parent.relative_to(sr.project_root).as_posix()
            except ValueError:
                pass
    return "docs" if sr.project_type is ProjectType.jsts else "misc/docs"


def _dim_currency(content: str, project_root: Path, notes: list[str]) -> int:
    """Currency (0-15). Check that referenced paths actually exist."""
    paths = _extract_paths(content)
    if not paths:
        # No paths to validate — can't penalize, give moderate score
        return 10

    broken = [p for p in paths if not (project_root / p).exists()]
    ratio = (len(paths) - len(broken)) / len(paths)

    if ratio == 1.0:
        return _CURRENCY_MAX

    notes.append(
        f"Currency: {len(broken)} broken path reference(s) "
        f"({', '.join(broken[:3])}) → update or remove the stale paths"
    )
    return 3 if ratio < 0.5 else 9


def _dim_actionability(content: str, notes: list[str]) -> int:
    """Actionability (0-15)."""
    lines = [l.strip() for l in content.splitlines() if l.strip()]
    if not lines:
        return 0

    # Count actionable indicators: imperative verbs, code refs, specifics
    actionable = 0
    vague = 0
    imperative_pattern = re.compile(
        r"^[-*]?\s*(use|run|add|create|prefer|avoid|always|never|ensure|set|call|import)\b",
        re.IGNORECASE,
    )
    vague_pattern = re.compile(
        r"\b(appropriate|as needed|consider|if possible|when necessary)\b",
        re.IGNORECASE,
    )

    for line in lines:
        if imperative_pattern.search(line):
            actionable += 1
        if vague_pattern.search(line):
            vague += 1

    if actionable == 0:
        notes.append(
            "Actionability: no imperative instructions found "
            "→ phrase guidance as commands (use/run/add/avoid/never/always …)"
        )
        return 3

    ratio = actionable / (actionable + vague) if (actionable + vague) else 0.5
    if ratio >= 0.8:
        return _ACTION_MAX
    if ratio >= 0.5:
        notes.append(
            "Actionability: some vague instructions "
            "→ replace hedges (appropriate, as needed, consider) with concrete directives"
        )
        return 10
    notes.append(
        "Actionability: many vague instructions "
        "→ replace hedges (appropriate, as needed, consider) with concrete directives"
    )
    return 5


# ---------------------------------------------------------------------------
# Documentation scoring (0-100)
# ---------------------------------------------------------------------------


def _score_docs(
    sr: ScanResult, *, missing: list[str], suggestions: list[str]
) -> ComponentScore:
    notes: list[str] = []
    total = 0
    # A publication project's map (map.yaml, shown in AGENTS.md) is its docs index
    # and its architecture (opsward#114).
    map_index = sr.publication is not None and sr.publication.has_map_markers
    if map_index:
        notes.append(
            "Publication project: the map in AGENTS.md stands for docs_guide.md and architecture.md"
        )

    # docs_guide.md exists (25 pts)
    if sr.has_docs_guide or map_index:
        total += 25
    else:
        missing.append("docs_guide.md")
        suggestions.append("Create a docs_guide.md to index your documentation")

    # Core docs present (30 pts, 10 each)
    doc_names = {d.name for d in sr.docs}
    for core in sorted(_CORE_DOCS):
        if core in doc_names or (map_index and core == "architecture"):
            total += 10
        else:
            missing.append(f"docs/{core}.md")

    # Docs have content (20 pts) — check they're not tiny stubs
    if sr.docs:
        non_empty = sum(1 for d in sr.docs if d.size_bytes > 50)
        content_ratio = non_empty / len(sr.docs)
        content_pts = round(20 * content_ratio)
        total += content_pts
        if content_ratio < 1.0:
            stub_names = ", ".join(d.name for d in sr.docs if d.size_bytes <= 50)
            notes.append(
                f"{len(sr.docs) - non_empty} doc(s) appear to be empty stubs "
                f"({stub_names}) → flesh them out with real content or remove them"
            )
    else:
        notes.append(
            "No documentation files found "
            "→ run `opsward generate` to scaffold architecture/conventions docs"
        )

    # Cross-references (15 pts) — does CLAUDE.md mention docs_guide?
    if sr.claude_md_content and (
        "docs_guide" in sr.claude_md_content
        or (map_index and MAP_BEGIN in sr.claude_md_content)
    ):
        total += 15
    elif sr.claude_md_content:
        notes.append(
            "CLAUDE.md does not reference docs_guide.md "
            "→ link docs_guide.md from CLAUDE.md so agents discover the docs"
        )

    # Freshness (10 pts) — we can't check git dates in a pure function,
    # so award if docs exist at all
    if sr.docs:
        total += 10

    return ComponentScore(name="Documentation", score=min(total, 100), notes=notes)


# ---------------------------------------------------------------------------
# Skills scoring (0-100)
# ---------------------------------------------------------------------------


def _score_skills(
    sr: ScanResult,
    *,
    missing: list[str],
    suggestions: list[str],
    listing_budget_chars: int = _LISTING_BUDGET_CHARS,
) -> ComponentScore:
    notes: list[str] = []

    if not sr.skills:
        notes.append("No skills defined")
        suggestions.append(
            "Consider adding skills in .claude/skills/ for recurring tasks"
        )
        return ComponentScore(name="Skills", score=0, notes=notes)

    # Each skill earns a quality fraction in [0, 1]: 40% for a SKILL.md, 30% for
    # a description, 30% for spec compliance. We average across skills and scale
    # to 100, rounding once — so N perfect skills score a full 100 (an earlier
    # per-skill integer floor silently capped perfect setups below 100).
    quality = 0.0
    for skill in sr.skills:
        q = 0.0
        if skill.has_skill_md:
            q += 0.40
        else:
            notes.append(
                f'Skill "{skill.name}": missing SKILL.md '
                "→ add a SKILL.md with `name` and `description` frontmatter"
            )
        if skill.description:
            q += 0.30
        else:
            notes.append(
                f'Skill "{skill.name}": no description '
                "→ add a `description:` line to the frontmatter so the skill can be triggered"
            )
        violations = _validate_skill_spec(skill)
        if not violations:
            q += 0.30
        else:
            for v in violations:
                notes.append(f'Skill "{skill.name}": {v}')
        quality += q

    rendered = _rendered(sr, [s.path / "SKILL.md" for s in sr.skills])
    if rendered:
        notes.append(
            f"{rendered} skill(s) rendered by the publication tool: fix them at their source, not in place"
        )

    # Reachability findings (opsward#35): advisory, no points either way.
    notes.extend(
        skill_reachability_findings(
            sr, suggestions=suggestions, listing_budget_chars=listing_budget_chars
        )
    )

    score = round(100 * quality / len(sr.skills))
    return ComponentScore(name="Skills", score=min(score, 100), notes=notes)


def _listed(skills):
    """The skills the host puts in its listing: with a SKILL.md and model-invocable."""
    for s in skills:
        if not s.has_skill_md:
            continue
        if str(s.frontmatter.get("disable-model-invocation", "")).strip().lower() in (
            "true",
            "yes",
            "1",
        ):
            continue
        yield s


def _listing_chars(skills) -> int:
    """Characters a set of skills costs in the host's listing (``- name: description``).

    The entry text is ``description`` plus ``when_to_use``, capped per entry as the host
    caps it; a 1,000-char description with a 1,000-char ``when_to_use`` counts 1,536.
    """
    total = 0
    for s in _listed(skills):
        text = " ".join(str(s.frontmatter.get("when_to_use") or "").split())
        entry = len(s.description) + (len(text) + 1 if text else 0)
        total += len(s.name) + 3 + min(entry, _LISTING_ENTRY_DESC_CAP) + 1
    return total


def skill_reachability_findings(
    sr: ScanResult,
    *,
    suggestions: list[str],
    listing_budget_chars: int = _LISTING_BUDGET_CHARS,
) -> list[str]:
    """Why a project skill may never trigger, as note lines (and one suggestion each).

    Three shapes from the #23 report: a project skill **shadowed** by a global one of the
    same name (Claude Code resolves personal > project, verified in a fresh session); an
    **unmigrated bridge** (a real directory under ``.claude/skills`` while the repo also
    holds the skill at its canonical location); and a **listing budget** that the global
    scope plus this project's skills cannot fit, so descriptions get dropped
    least-invoked-first. The global scope comes from ``ScanResult.global_skills``;
    with none (``scan(..., claude_config_dir=None)``) only the bridge check runs.

    >>> from pathlib import Path
    >>> from opsward.base import ScanResult, SkillInfo
    >>> g = SkillInfo(name='lint', path=Path('/g/lint'), has_skill_md=True, description='Global lint.', real_path=Path('/g/lint'))
    >>> p = SkillInfo(name='lint', path=Path('/p/.claude/skills/lint'), has_skill_md=True, description='Project lint.', real_path=Path('/p/.claude/skills/lint'))
    >>> sr = ScanResult(project_root=Path('/p'), skills=[p], global_skills=[g])
    >>> s = []
    >>> skill_reachability_findings(sr, suggestions=s)[0][:46]
    'Skill "lint": shadowed by the global skill of '
    >>> len(s)
    1
    """
    notes: list[str] = []
    global_by_name = {
        g.name: g for g in sr.global_skills if g.has_skill_md
    }  # no SKILL.md, no skill

    shadowed = [
        s
        for s in sr.skills
        if s.name in global_by_name
        and (s.real_path is None or s.real_path != global_by_name[s.name].real_path)
    ]
    for s in shadowed:
        notes.append(
            f'Skill "{s.name}": shadowed by the global skill of the same name '
            "(Claude Code resolves personal > project, so this copy never loads) "
            "→ rename it with the package prefix, or unlink the global one"
        )
    if shadowed:
        suggestions.append(
            "Rename or unlink the project skill(s) shadowed by a same-named global skill: "
            + ", ".join(s.name for s in shadowed)
        )

    unmigrated = [
        s for s in sr.skills if not s.is_link and s.canonical_path is not None
    ]
    for s in unmigrated:
        try:
            canonical = s.canonical_path.relative_to(sr.project_root).as_posix()
        except ValueError:
            canonical = s.canonical_path.as_posix()
        notes.append(
            f'Skill "{s.name}": `.claude/skills/{s.name}` is a real directory while `{canonical}` '
            "also exists → replace it with a relative symlink to the canonical copy (skill-package-setup)"
        )
    if unmigrated:
        suggestions.append(
            "Bridge the unmigrated skill(s) under .claude/skills with relative symlinks: "
            + ", ".join(s.name for s in unmigrated)
        )

    listed_global, listed_project = (
        list(_listed(sr.global_skills)),
        list(_listed(sr.skills)),
    )
    if listed_global and listed_project:
        g_chars, p_chars = _listing_chars(listed_global), _listing_chars(listed_project)
        if g_chars + p_chars > listing_budget_chars:
            cause = (
                "the global scope alone exceeds it"
                if g_chars > listing_budget_chars
                else "global plus project exceed it"
            )
            notes.append(
                f"Listing budget (estimate for a 1M-token window): ~{g_chars + p_chars:,} chars of skill entries "
                f"(global {len(listed_global)} skills ≈ {g_chars:,}, this project {len(listed_project)} ≈ {p_chars:,}) "
                f"against a ~{listing_budget_chars:,}-char listing, {cause}; descriptions are dropped "
                f"least-invoked-first, so this project's {len(listed_project)} skill(s) are at risk of listing name-only "
                "→ shorten descriptions, or route the skill from CLAUDE.md by name"
            )
            suggestions.append(
                "The skill listing exceeds the host's budget — shorten descriptions or "
                "route this project's skills from CLAUDE.md by name (report §5)"
            )
    return notes


# ---------------------------------------------------------------------------
# agentskills.io spec validation
# ---------------------------------------------------------------------------


def validate_skill_spec(skill: SkillInfo) -> list[str]:
    """Validate a SkillInfo against the agentskills.io specification.

    Returns a list of human-readable violation strings (empty = compliant).

    >>> from pathlib import Path
    >>> from opsward.base import SkillInfo
    >>> s = SkillInfo(name='good-skill', path=Path('.'), has_skill_md=True,
    ...     frontmatter={'name': 'good-skill', 'description': 'Does X.'}, line_count=50)
    >>> validate_skill_spec(s)
    []
    """
    return _validate_skill_spec(skill)


_NAME_PATTERN = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")
_MAX_SKILL_LINES = 500
_MAX_NAME_LEN = 64
_MAX_DESC_LEN = 1024
_MAX_COMPAT_LEN = 500


def _validate_skill_spec(skill) -> list[str]:
    """Validate a SkillInfo against the agentskills.io specification.

    Returns a list of human-readable violation strings (empty = compliant).
    """
    violations: list[str] = []
    if not skill.has_skill_md:
        return violations  # Can't validate without SKILL.md

    fm = skill.frontmatter

    # name field
    fm_name = fm.get("name", "")
    if not fm_name:
        violations.append("frontmatter missing required `name` field")
    else:
        if len(fm_name) > _MAX_NAME_LEN:
            violations.append(f"`name` exceeds {_MAX_NAME_LEN} chars")
        if not _NAME_PATTERN.match(fm_name):
            violations.append(
                "`name` must be lowercase alphanumeric + hyphens, "
                "no leading/trailing/consecutive hyphens"
            )
        if "--" in fm_name:
            violations.append("`name` contains consecutive hyphens")
        if fm_name != skill.name:
            violations.append(
                f"`name` field ({fm_name!r}) must match directory name ({skill.name!r})"
            )

    # description field
    fm_desc = fm.get("description", "")
    if not fm_desc:
        violations.append("frontmatter missing required `description` field")
    elif len(fm_desc) > _MAX_DESC_LEN:
        violations.append(f"`description` exceeds {_MAX_DESC_LEN} chars")

    # compatibility field length
    compat = fm.get("compatibility", "")
    if compat and len(compat) > _MAX_COMPAT_LEN:
        violations.append(f"`compatibility` exceeds {_MAX_COMPAT_LEN} chars")

    # SKILL.md size
    if skill.line_count > _MAX_SKILL_LINES:
        violations.append(
            f"SKILL.md has {skill.line_count} lines (max {_MAX_SKILL_LINES})"
        )

    return violations


# ---------------------------------------------------------------------------
# Setup scoring: rules, agents, hooks (0-100)
# ---------------------------------------------------------------------------


# Setup point budget (sums to 100): rules 35, agents 35, hooks 30
_SETUP_RULES_MAX = 35
_SETUP_AGENTS_MAX = 35
_SETUP_HOOKS_MAX = 30
_SETUP_PER_ARTIFACT = 15  # per rule / agent, capped at the section max

# A rule shorter than this (stripped) reads as a bare stub, not a real invariant.
_RULE_MIN_CHARS = 40

# Hook event names Claude Code recognizes (anything else silently never fires).
# Source: the "Hook lifecycle" table of https://code.claude.com/docs/en/hooks
# (2026-12-23), in its order.
_KNOWN_HOOK_EVENTS = frozenset(
    {
        "SessionStart",
        "Setup",
        "UserPromptSubmit",
        "UserPromptExpansion",
        "PreSkillShellCommand",
        "PreToolUse",
        "PermissionRequest",
        "PermissionDenied",
        "PostToolUse",
        "PostToolUseFailure",
        "PostToolBatch",
        "Notification",
        "MessageDisplay",
        "SubagentStart",
        "SubagentStop",
        "TaskCreated",
        "TaskCompleted",
        "Stop",
        "StopFailure",
        "Interrupt",
        "TeammateIdle",
        "InstructionsLoaded",
        "ConfigChange",
        "CwdChanged",
        "DirectoryAdded",
        "FileChanged",
        "WorktreeCreate",
        "WorktreeRemove",
        "PreCompact",
        "PostCompact",
        "PreModelSwitch",
        "PostModelSwitch",
        "Elicitation",
        "ElicitationResult",
        "SessionEnd",
    }
)

# Hook handler types, each with the fields it cannot run without (same page,
# "Hook handler fields").
_HOOK_HANDLER_FIELDS = {
    "command": ("command",),
    "http": ("url",),
    "mcp_tool": ("server", "tool"),
    "prompt": ("prompt",),
    "agent": ("prompt",),
}


def _rendered(sr: ScanResult, paths) -> int:
    """How many of *paths* a publication project marks as rendered (stamped) files."""
    if sr.publication is None or not sr.publication.generated:
        return 0
    return sum(_rel_to(p, sr.project_root) in sr.publication.generated for p in paths)


def _rel_to(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def validate_hooks_config(cfg: object) -> list[str]:
    """Validate a hooks config against Claude Code's expected shape.

    Returns a list of human-readable violation strings (empty = valid). Catches
    the silent-failure traps: a non-string ``matcher``, an unknown event name,
    or an entry with no runnable hook (an unknown ``type``, or one without the
    field it runs) — none of which Claude Code honors, so the hook never fires
    even though the file "looks" configured.

    >>> validate_hooks_config({'hooks': {'PostToolUse': [
    ...     {'matcher': 'Edit', 'hooks': [{'type': 'command', 'command': 'x'}]}]}})
    []
    >>> validate_hooks_config({'pre_commit': ['ruff']})
    ['no top-level `hooks` key']
    >>> 'matcher' in validate_hooks_config({'hooks': {'PostToolUse': [
    ...     {'matcher': {'tool_name': 'Edit'}, 'hooks': [
    ...         {'type': 'command', 'command': 'x'}]}]}})[0]
    True
    """
    return _validate_hooks_config(cfg)


def _validate_hooks_config(cfg: object) -> list[str]:
    violations: list[str] = []
    if not isinstance(cfg, dict):
        return ["hooks config is not a JSON object"]
    hooks = cfg.get("hooks")
    if hooks is None:
        return ["no top-level `hooks` key"]
    if not isinstance(hooks, dict):
        return ["`hooks` is not an object of event -> entries"]
    if not hooks:
        return ["`hooks` is empty"]

    for event, entries in hooks.items():
        if event not in _KNOWN_HOOK_EVENTS:
            violations.append(f"unknown hook event {event!r}")
        if not isinstance(entries, list):
            violations.append(f"event {event!r}: entries must be a list")
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                violations.append(f"event {event!r}: entry is not an object")
                continue
            matcher = entry.get("matcher")
            if matcher is not None and not isinstance(matcher, str):
                violations.append(
                    f"event {event!r}: `matcher` must be a string regex, "
                    f"not {type(matcher).__name__} (Claude Code ignores a dict matcher)"
                )
            hook_list = entry.get("hooks")
            if not isinstance(hook_list, list) or not hook_list:
                violations.append(
                    f"event {event!r}: entry has no non-empty `hooks` list"
                )
                continue
            for h in hook_list:
                problem = _hook_handler_problem(h)
                if problem:
                    violations.append(f"event {event!r}: {problem}")
    return violations


def _hook_handler_problem(handler: object) -> str:
    """Why Claude Code cannot run this hook handler, or ``""`` when it can.

    >>> _hook_handler_problem({"type": "prompt", "prompt": "Is it done?"})
    ''
    >>> _hook_handler_problem({"type": "http"})
    'a hook of `type: http` needs a `url`'
    """
    kind = handler.get("type") if isinstance(handler, dict) else None
    if kind == "command" and not handler.get("command") or not isinstance(kind, str):
        return "each hook needs `type: command` and a `command`"
    if kind not in _HOOK_HANDLER_FIELDS:
        return f"unknown hook type {kind!r}"
    missing = [f"`{f}`" for f in _HOOK_HANDLER_FIELDS[kind] if not handler.get(f)]
    if missing:
        return f"a hook of `type: {kind}` needs a {' and a '.join(missing)}"
    return ""


def _hooks_file_name(sr: ScanResult) -> str:
    """The file under ``.claude/`` the scanned hooks came from."""
    return sr.hooks_path.name if sr.hooks_path is not None else "settings.json"


def _score_setup(sr: ScanResult, *, suggestions: list[str]) -> ComponentScore:
    notes: list[str] = []
    total = 0

    # Rules (up to 35) — credit substantive rules, not bare stubs.
    if sr.rules:
        substantive = [r for r in sr.rules if len(r.content.strip()) >= _RULE_MIN_CHARS]
        stubs = [r for r in sr.rules if r not in substantive]
        total += min(_SETUP_RULES_MAX, _SETUP_PER_ARTIFACT * len(substantive))
        for r in stubs:
            notes.append(f'Rule "{r.name}": looks like a stub — add a real invariant')
        if stubs:
            suggestions.append(
                "Flesh out stub rule(s) in .claude/rules/ — a heading alone is not an invariant"
            )
    else:
        notes.append("No rules defined")

    # Agents (up to 35) — credit each *name* once, when it carries a description.
    if sr.agents:
        by_name: dict[str, list] = {}
        for a in sr.agents:
            by_name.setdefault(a.name, []).append(a)
        described = [
            n
            for n, group in by_name.items()
            if any(a.description.strip() for a in group)
        ]
        total += min(_SETUP_AGENTS_MAX, _SETUP_PER_ARTIFACT * len(described))
        for n, group in by_name.items():
            if not any(a.description.strip() for a in group):
                notes.append(f'Agent "{n}": no description')
            if len(group) > 1:
                files = ", ".join(_rel_to(a.path, sr.project_root) for a in group)
                notes.append(
                    f'Agent "{n}": defined {len(group)} times ({files}) — Claude Code loads only one of them'
                )
                suggestions.append(
                    f'Rename or remove the duplicate agent definitions of "{n}" — only one is loaded'
                )
    else:
        notes.append("No agents defined")
    rendered = _rendered(sr, [a.path for a in sr.agents])
    if rendered:
        notes.append(
            f"{rendered} agent(s) rendered from team/overlays/ (generated, not hand-written)"
        )

    # Skills reused as subagents (ADR 0009): report the twins, no points either way.
    twins = twin_summary(sr)
    if twins:
        notes.append(
            "Skill/subagent twins: "
            + ", ".join(f"{n} {state}" for state, n in sorted(twins.items()))
        )
        if any(twins.get(k) for k in ("missing", "stale", "invalid", "duplicate")):
            suggestions.append(
                "Fix or regenerate the subagent twins declared by skills — "
                "`opsward maintain` lists them under [subagent_twin]"
            )

    # Hooks (30) — score validity, not mere presence (issue #6).
    if sr.hooks_config:
        violations = _validate_hooks_config(sr.hooks_config)
        if not violations:
            total += _SETUP_HOOKS_MAX
        else:
            total += _SETUP_HOOKS_MAX // 3  # partial: configured but won't fire
            notes.append(f"Hooks config invalid: {violations[0]}")
            suggestions.append(
                f"Fix the hooks config in .claude/{_hooks_file_name(sr)} — "
                f"{violations[0]} (an invalid hook silently never fires)"
            )
    else:
        notes.append("No hooks configured")
        suggestions.append(
            "Add hooks in .claude/settings.json — run `opsward generate --hooks` "
            "for starter templates (auto-format on PostToolUse, session context on SessionStart)"
        )

    return ComponentScore(
        name="Setup (rules/agents/hooks)", score=min(total, 100), notes=notes
    )


# ---------------------------------------------------------------------------
# Publication layout (0-100), publication projects only (opsward#114)
# ---------------------------------------------------------------------------


def _score_publication(
    pub: PublicationInfo, *, suggestions: list[str]
) -> ComponentScore:
    """Score a publication project's layout: map, rendered files, coverage, verifier.

    When the publication tool's own checks ran (``pub.checker_findings``), they decide
    staleness, hand edits and unlisted folders; otherwise the scanned files do.

    >>> s = _score_publication(PublicationInfo(), suggestions=[])
    >>> s.name, s.score
    ('Publication', 25)
    """
    notes: list[str] = []
    total = 0
    found = pub.checker_findings
    rules_hit = {f.get("rule") for f in found or ()}
    # A check that failed decides nothing: its part falls back to the scanned files.
    failed = {f.get("check") for f in found or () if f.get("rule") == CHECK_FAILED}
    map_checked = found is not None and "map" not in failed

    # 1. The generated map region of AGENTS.md: there, and current.
    if not pub.has_map_markers:
        notes.append("AGENTS.md has no generated map region")
        suggestions.append(
            "Render the map into AGENTS.md: `quiresmith map` (map.yaml is its source)"
        )
    elif "map-stale" in rules_hit:
        total += _PUB_MAP_STALE
        notes.append("The map region of AGENTS.md is stale")
        suggestions.append("Regenerate the map region of AGENTS.md: `quiresmith map`")
    else:
        total += _PUB_MAP_MAX
        if not map_checked:
            notes.append(
                "Map region present; currency not verified (quiresmith's `map --check` did not run)"
            )

    # 2. Rendered files: generated, not edited by hand. The checker's `hand-edit` also
    # names files with no stamp where a rendered file belongs ("foreign"): they count
    # against the share as well, and are named apart.
    reported = {
        f.get("file", "") for f in found or () if f.get("rule") == "hand-edit"
    } - {""}
    edited = sorted(
        {p for p, status in pub.generated.items() if status == "hand-edited"}
        | (reported & set(pub.generated))
    )
    foreign = sorted(reported - set(pub.generated))
    expected = len(pub.generated) + len(foreign)
    if not expected:
        notes.append("No rendered agent or skill files")
        suggestions.append(
            "Render the team's agents and skills: `quiresmith team render`"
        )
    else:
        ok = len(pub.generated) - len(edited)
        total += round(_PUB_RENDERED_MAX * ok / expected)
        notes.append(
            f"{len(pub.generated)} rendered file(s), generated not hand-written"
        )
        if edited:
            notes.append(f"Edited by hand: {', '.join(edited[:5])}")
        if foreign:
            notes.append(
                f"Hand-written where a rendered file belongs: {', '.join(foreign[:5])}"
            )
        if edited or foreign:
            suggestions.append(
                "Move hand edits of rendered files into team/overlays/, then "
                "`quiresmith team render`"
            )

    # 3. Map coverage: every top-level folder listed, every named rule file present.
    listed = {a.rstrip("/") for a in pub.areas}
    if map_checked:
        unlisted = sorted(
            f.get("message", "") for f in found if f.get("rule") == "map-unlisted"
        )
        n_unlisted = len(unlisted)
    else:
        unlisted = sorted(d for d in pub.top_level_dirs if d not in listed)
        n_unlisted = len(unlisted)
    n_dirs = max(len(pub.top_level_dirs), 1)
    total += round(_PUB_LISTED_MAX * max(n_dirs - n_unlisted, 0) / n_dirs)
    if n_unlisted:
        notes.append(f"{n_unlisted} top-level folder(s) not in map.yaml")
        suggestions.append("List every top-level folder in map.yaml")
    named = {r for r in pub.areas.values() if r}
    if named:
        total += round(
            _PUB_RULES_MAX * (len(named) - len(pub.missing_rules)) / len(named)
        )
        if pub.missing_rules:
            notes.append(
                f"Rule files named in map.yaml but missing: {', '.join(pub.missing_rules)}"
            )
            suggestions.append(
                "Create the rule files map.yaml names, or drop the names"
            )
    else:
        total += _PUB_RULES_MAX  # none named, none owed

    # 4. The verifier and its write guard.
    if pub.verifier:
        total += _PUB_VERIFIER_MAX
        if pub.verifier_guarded:
            total += _PUB_GUARD_MAX
        else:
            notes.append(f"{pub.verifier} has no PreToolUse write guard")
            suggestions.append(
                "Guard the verifier's writes to claims/ with a PreToolUse hook"
            )
    else:
        notes.append("No verifier agent: claims are checked by nobody independent")
        suggestions.append("Add a verifier role: `quiresmith team render`")

    # Reported, never scored: the roster, the ledgers, the tool's other warnings.
    if not pub.has_team_roster:
        notes.append("No team/team.yaml roster")
    notes.append(f"{len(pub.claim_ledgers)} claim ledger(s) under claims/")
    others = [
        f"{f.get('rule')}: {f.get('message')}"
        for f in found or ()
        if f.get("rule") not in {"map-stale", "hand-edit", "map-unlisted"}
    ]
    if others:
        notes.append(
            f"quiresmith check: {len(others)} other finding(s): "
            + "; ".join(others[:_PUB_NOTE_FINDINGS])
        )

    return ComponentScore(name="Publication", score=min(total, 100), notes=notes)


# ---------------------------------------------------------------------------
# Cross-reference integrity (0-100)
# ---------------------------------------------------------------------------


def _score_cross_references(
    sr: ScanResult, *, suggestions: list[str]
) -> ComponentScore:
    notes: list[str] = []

    if not sr.claude_md_content:
        return ComponentScore(name="Cross-references", score=0, notes=["No CLAUDE.md"])

    paths = _extract_paths(sr.claude_md_content)
    if not paths:
        notes.append("No file paths found in CLAUDE.md to validate")
        return ComponentScore(name="Cross-references", score=50, notes=notes)

    existing = 0
    broken = []
    for p in paths:
        if (sr.project_root / p).exists():
            existing += 1
        else:
            broken.append(p)

    if broken:
        notes.append(f"Broken references: {', '.join(broken[:5])}")
        suggestions.append("Fix broken path references in CLAUDE.md")

    ratio = existing / len(paths)
    score = round(100 * ratio)
    return ComponentScore(name="Cross-references", score=score, notes=notes)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _score_portability(
    report: "PortabilityReport", *, applies: bool = True
) -> ComponentScore:
    """100 minus a fixed penalty per drift finding.

    A repo is never scored on how many hosts it covers. Without an AGENTS.md
    (``applies=False``) nothing can drift: the component shows 100 and ``diagnose``
    moves its weight to ``_PORTABILITY_FALLBACK``, so a Claude-only repo is neither
    penalised nor rewarded (ADR 0012).

    >>> from opsward.portability import DriftFinding, PortabilityReport
    >>> _score_portability(PortabilityReport()).score
    100
    >>> drift = [DriftFinding("stale", "CLAUDE.md", s) for s in "abc"]
    >>> s = _score_portability(PortabilityReport(findings=drift))
    >>> s.score, s.notes
    (70, ['CLAUDE.md: 3 section(s) drift from AGENTS.md (stale 3) → run `opsward portability` for the list'])
    """
    from opsward.portability import DRIFT_KINDS

    if not applies:
        return ComponentScore(
            name="Portability",
            score=100,
            notes=[
                f"No AGENTS.md: not scored, its weight counts towards {_PORTABILITY_FALLBACK}"
            ],
        )
    by_path: dict[str, list[str]] = {}
    for f in report.findings:
        if f.kind in DRIFT_KINDS:
            by_path.setdefault(f.path, []).append(f.kind)
    notes = [
        f"{path}: {len(kinds)} section(s) drift from AGENTS.md ("
        + ", ".join(
            f"{k.replace('_', '-')} {kinds.count(k)}" for k in DRIFT_KINDS if k in kinds
        )
        + ") → run `opsward portability` for the list"
        for path, kinds in by_path.items()
    ]
    drift = [f for f in report.findings if f.kind in DRIFT_KINDS]
    score = max(0, 100 - _PORTABILITY_DRIFT_PENALTY * len(drift))
    return ComponentScore(name="Portability", score=score, notes=notes)


def _check_agents_md(
    sr: ScanResult, report: "PortabilityReport", *, suggestions: list[str]
) -> None:
    """Advisory check for AGENTS.md (cross-platform agent instructions)."""
    from opsward.portability import has_canonical

    if not has_canonical(sr.agents_md_content):
        if sr.claude_md_content:
            suggestions.append(
                "No AGENTS.md found — run `opsward generate --agents-md` to create "
                "cross-platform agent instructions (supported by 60,000+ projects)"
            )
        return

    # Canonical↔render drift across every host's file (opsward#15)
    from opsward.portability import canonical_import, claude_md_relpath, summarize

    claude_path = claude_md_relpath(sr)
    claude = sr.host_files.get(claude_path)
    if claude is not None and claude.relation == "copy":
        shim = canonical_import(claude_path)
        suggestions.append(
            f"{claude_path} does not import AGENTS.md — make it a thin shim "
            f"(`{shim}` plus Claude-only deltas) so the two cannot drift"
        )
    suggestions.extend(summarize(report))


_HEADING = re.compile(r"(#{1,6})(?:\s+(.*?))?\s*$")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")


def _headings(lines: Sequence[str]) -> Iterator[tuple[int, int, str]]:
    """``(line index, level, text)`` of every markdown heading outside code fences."""
    fence, fence_indent = "", 0  # the marker that opened the current code block
    for i, line in enumerate(lines):
        marker = _FENCE.match(line)
        if fence:
            # It may close a little deeper than it opened (in a list item); a fence
            # further in is part of the code.
            closing = line.strip()
            indent = len(line) - len(line.lstrip())
            is_marker = closing.startswith(fence) and not closing.strip(fence[0])
            if is_marker and indent <= fence_indent + 3:
                fence = ""
        elif marker and not (marker[1][0] == "`" and "`" in marker[2]):
            fence, fence_indent = marker[1], marker.start(1)
        elif heading := _HEADING.match(line):
            yield i, len(heading[1]), heading[2] or ""


def _find_section(content: str, heading_keywords: Sequence[str]) -> str:
    """The text of the sections whose heading matches any keyword.

    A section runs to the next heading of the same or a higher level, so its
    sub-headings are part of it. A ``#`` line in a code fence is not a heading. The document's
    title stands above every section: it counts only when no other heading matches,
    and then for the text before the first section.

    >>> _find_section("# My app\\n## Structure\\n### Core\\n`a/b.py`\\n## Next", ["structure"])
    '### Core\\n`a/b.py`'
    """
    lines = content.splitlines()
    headings = list(_headings(lines))
    top_level = [h for h in headings if h[1] == 1]
    title = headings[0] if headings and top_level == headings[:1] else None

    def matches(heading) -> bool:
        return any(kw in heading[2].lower() for kw in heading_keywords)

    def end_of(heading) -> int:
        start, level, _ = heading
        later = (h for h in headings if h[0] > start)
        ends = (i for i, lv, _ in later if heading == title or lv <= level)
        return next(ends, len(lines))

    found = [h for h in headings if h != title and matches(h)]
    if not found and title and matches(title):
        found = [title]
    texts, end = [], 0
    for heading in found:
        if heading[0] >= end:  # else a sub-heading of the one before
            end = end_of(heading)
            texts.append("\n".join(lines[heading[0] + 1 : end]))
    return "\n".join(texts)


def _extract_paths(content: str) -> list[str]:
    """The shared path extractor (honours ``opsward: ignore-path``); see ``util.extract_paths``."""
    from opsward.util import extract_paths

    return extract_paths(content)
