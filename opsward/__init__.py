"""Diagnose, generate, and maintain the AI agent setup of your projects."""

from opsward.base import (
    AgentInfo,
    ComponentScore,
    DiagnosisReport,
    DocSpec,
    GeneratedFile,
    MaintenanceSuggestion,
    ProjectType,
    PublicationInfo,
    RuleInfo,
    ScanResult,
    SkillInfo,
)
from opsward.scan import scan
from opsward.score import diagnose, validate_hooks_config, validate_skill_spec
from opsward.generate import generate, generate_skills
from opsward.maintain import maintain
from opsward.recommend import recommend_skills, SkillRecommendation
from opsward.discover import find_assets
from opsward.fleet import FleetReport, fleet, git_roots_under
from opsward.portability import AGENT_HOSTS, PortabilityReport, check_portability
