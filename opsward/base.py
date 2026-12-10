"""All dataclasses and type definitions for opsward."""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class ProjectType(Enum):
    """Detected project type."""

    python = "python"
    jsts = "jsts"
    mixed = "mixed"
    unknown = "unknown"


# ---------------------------------------------------------------------------
# Inventory items
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SkillInfo:
    """A skill found in .claude/skills/."""

    name: str
    path: Path
    has_skill_md: bool = False
    description: str = ""
    frontmatter: dict = field(default_factory=dict)
    line_count: int = 0
    is_link: bool = (
        False  # the .claude/skills entry is a symlink (the canonical bridge)
    )
    real_path: Optional[Path] = None  # where the entry resolves to
    canonical_path: Optional[Path] = (
        None  # a `skills/<name>` or `<pkg>/data/skills/<name>` twin, if the entry is a real dir
    )


@dataclass(frozen=True)
class AgentInfo:
    """An agent found in .claude/agents/."""

    name: str
    path: Path
    description: str = ""


@dataclass(frozen=True)
class RuleInfo:
    """A rule found in .claude/rules/."""

    name: str
    path: Path
    content: str = ""


@dataclass(frozen=True)
class PublicationInfo:
    """The layout of a publication project (a book or report repo run by agents).

    Read by :func:`opsward.publication.read_publication`; see that module for the
    layout. Paths are root-relative POSIX strings.
    """

    areas: dict = field(
        default_factory=dict
    )  # map.yaml area path -> rule file named, or ""
    missing_rules: tuple = ()  # rule files map.yaml names that do not exist
    top_level_dirs: tuple = ()  # non-hidden top-level folders
    has_map_markers: bool = False  # AGENTS.md carries both map markers
    has_team_roster: bool = False  # team/team.yaml
    has_team_ledger: bool = False  # team/ledger.jsonl
    claim_ledgers: tuple = ()  # claims/*.jsonl
    generated: dict = field(
        default_factory=dict
    )  # stamped file -> "generated" | "hand-edited"
    verifier: str = ""  # the verifier agent's file, "" when there is none
    verifier_guarded: bool = False  # a PreToolUse write guard covers it
    # The publication tool's own read-only checks (quiresmith ``map --check`` and
    # ``team check``), each a dict with level, rule, message; None when not run.
    checker_findings: Optional[tuple] = None


@dataclass(frozen=True)
class DocSpec:
    """A document found in the docs directory."""

    name: str
    path: Path
    size_bytes: int = 0  # content size, line endings normalized to LF


# ---------------------------------------------------------------------------
# Scan output
# ---------------------------------------------------------------------------


@dataclass
class ScanResult:
    """Everything we learned by reading (never writing) a target project."""

    project_root: Path
    project_type: ProjectType = ProjectType.unknown

    # CLAUDE.md
    claude_md_path: Optional[Path] = None
    claude_md_content: str = ""

    # .claude/ inventories
    skills: list[SkillInfo] = field(default_factory=list)
    agents: list[AgentInfo] = field(default_factory=list)
    rules: list[RuleInfo] = field(default_factory=list)

    # Hooks
    hooks_path: Optional[Path] = None
    hooks_config: Optional[dict] = None

    # Docs
    docs: list[DocSpec] = field(default_factory=list)
    has_docs_guide: bool = False
    docs_guide_path: Optional[Path] = None

    # AGENTS.md
    agents_md_path: Optional[Path] = None
    agents_md_content: str = ""

    # Other hosts' instruction files and rule folders, keyed by root-relative path
    # (``opsward.portability.HostFile``); compared against AGENTS.md (opsward#15)
    host_files: dict = field(default_factory=dict)

    # Monorepo detection
    is_monorepo: bool = False
    monorepo_packages: list[str] = field(default_factory=list)

    # Decision records: ``<docs>/decisions/*.md`` (ADRs, the log, the template)
    decisions: list[DocSpec] = field(default_factory=list)

    # The user's global skill scope (``$CLAUDE_CONFIG_DIR/skills`` or ``~/.claude/skills``),
    # read so that shadowing and the listing budget can be judged; empty when disabled.
    global_skills: list[SkillInfo] = field(default_factory=list)
    global_skills_dir: Optional[Path] = None

    # The fleet integration map: the relations in which this project is the consumer,
    # each a dict with id, provider, pattern, contract_status and tests. Read through
    # the optional ``portulan`` package when it is installed; empty otherwise.
    fleet_relations: list[dict] = field(default_factory=list)

    # A publication project's layout (map.yaml, team/, claims/, rendered agent files);
    # None for any other project (opsward#114)
    publication: Optional[PublicationInfo] = None


# ---------------------------------------------------------------------------
# Scoring / diagnosis output
# ---------------------------------------------------------------------------


@dataclass
class ComponentScore:
    """Score for a single component (0–100) with optional notes."""

    name: str
    score: int
    max_score: int = 100
    notes: list[str] = field(default_factory=list)


@dataclass
class DiagnosisReport:
    """Report card produced by scoring a ScanResult."""

    project_root: Path
    project_type: ProjectType
    scores: list[ComponentScore] = field(default_factory=list)
    missing_items: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)

    # Weighted overall score (0–100), set by score.py; None when not computed
    weighted_score: Optional[float] = None

    # Security advisories (opsward.security.Advisory): reported, never scored
    advisories: list = field(default_factory=list)

    # Host coverage and AGENTS.md drift (opsward.portability.PortabilityReport):
    # reported, never scored (opsward#15)
    portability: Optional[object] = None

    @property
    def overall_score(self) -> float:
        """Weighted score if set (0.0 included), else simple average."""
        if self.weighted_score is not None:
            return self.weighted_score
        if not self.scores:
            return 0.0
        return sum(s.score for s in self.scores) / len(self.scores)

    @property
    def grade(self) -> str:
        """Letter grade: A (90-100), B (80-89), C (70-79), D (60-69), F (<60)."""
        s = self.overall_score
        if s >= 90:
            return "A"
        if s >= 80:
            return "B"
        if s >= 70:
            return "C"
        if s >= 60:
            return "D"
        return "F"

    def __str__(self) -> str:
        lines = [
            f"Diagnosis Report: {self.project_root.name}",
            f"Project type: {self.project_type.value}",
            f"Overall score: {self.overall_score:.0f}/100  (Grade: {self.grade})",
            "",
        ]

        if self.scores:
            lines.append("Components:")
            for cs in self.scores:
                bar = _score_bar(cs.score, cs.max_score)
                lines.append(f"  {cs.name:<25s} {bar} {cs.score}/{cs.max_score}")
                for note in cs.notes:
                    lines.append(f"    - {note}")
            lines.append("")

        if self.missing_items:
            lines.append("Missing:")
            for item in self.missing_items:
                lines.append(f"  [ ] {item}")
            lines.append("")

        if self.suggestions:
            lines.append("Suggestions:")
            for i, sug in enumerate(self.suggestions, 1):
                lines.append(f"  {i}. {sug}")

        if self.advisories:
            lines.append("")
            lines.append("Security advisories (not scored):")
            lines += [f"  ! {a}" for a in self.advisories]

        return "\n".join(lines)


def _score_bar(score: int, max_score: int, *, width: int = 20) -> str:
    """Return a simple ASCII progress bar."""
    filled = round(width * score / max_score) if max_score else 0
    return "[" + "#" * filled + "." * (width - filled) + "]"


# ---------------------------------------------------------------------------
# Generation output
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GeneratedFile:
    """A file to be written by the generate step."""

    target_path: Path
    content: str
    overwrite_policy: str = "skip"  # 'skip' | 'overwrite' | 'merge'


# ---------------------------------------------------------------------------
# Maintenance output
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MaintenanceSuggestion:
    """A single maintenance action proposed by maintain.py."""

    category: str  # e.g. 'stale_path', 'outdated_doc', 'sync_issue', 'claude_md_size', 'subagent_twin', 'contract_test'
    description: str
    diff: str = ""
    triage: str = ""  # recommended action: 'align' | 'revert' | 'ignore' (maintain.TRIAGE_ACTIONS)
