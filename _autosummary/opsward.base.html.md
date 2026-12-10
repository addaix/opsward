# opsward.base

All dataclasses and type definitions for opsward.

### Classes

| [`AgentInfo`](#opsward.base.AgentInfo)(name, path[, description])            | An agent found in .claude/agents/.                                         |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`ComponentScore`](#opsward.base.ComponentScore)(name, score[, max_score, notes]) | Score for a single component (0–100) with optional notes.                  |
| [`DiagnosisReport`](#opsward.base.DiagnosisReport)(project_root, project_type)     | Report card produced by scoring a ScanResult.                              |
| [`DocSpec`](#opsward.base.DocSpec)(name, path[, size_bytes])               | A document found in the docs directory.                                    |
| [`GeneratedFile`](#opsward.base.GeneratedFile)(target_path, content[, ...])      | A file to be written by the generate step.                                 |
| [`MaintenanceSuggestion`](#opsward.base.MaintenanceSuggestion)(category, description)    | A single maintenance action proposed by maintain.py.                       |
| [`ProjectType`](#opsward.base.ProjectType)(\*values)                           | Detected project type.                                                     |
| [`PublicationInfo`](#opsward.base.PublicationInfo)([areas, missing_rules, ...])    | The layout of a publication project (a book or report repo run by agents). |
| [`RuleInfo`](#opsward.base.RuleInfo)(name, path[, content])                 | A rule found in .claude/rules/.                                            |
| [`ScanResult`](#opsward.base.ScanResult)(project_root[, project_type, ...])   | Everything we learned by reading (never writing) a target project.         |
| [`SkillInfo`](#opsward.base.SkillInfo)(name, path[, has_skill_md, ...])      | A skill found in .claude/skills/.                                          |

### *class* opsward.base.AgentInfo(name, path, description='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An agent found in .claude/agents/.

### *class* opsward.base.ComponentScore(name, score, max_score=100, notes=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Score for a single component (0–100) with optional notes.

### *class* opsward.base.DiagnosisReport(project_root, project_type, scores=list(), missing_items=list(), suggestions=list(), weighted_score=None, advisories=list(), portability=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Report card produced by scoring a ScanResult.

#### *property* grade *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

A (90-100), B (80-89), C (70-79), D (60-69), F (<60).

* **Type:**
  Letter grade

#### *property* overall_score *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Weighted score if set (0.0 included), else simple average.

### *class* opsward.base.DocSpec(name, path, size_bytes=0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A document found in the docs directory.

### *class* opsward.base.GeneratedFile(target_path, content, overwrite_policy='skip')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A file to be written by the generate step.

### *class* opsward.base.MaintenanceSuggestion(category, description, diff='', triage='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A single maintenance action proposed by maintain.py.

### *class* opsward.base.ProjectType(\*values)

Bases: [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

Detected project type.

### *class* opsward.base.PublicationInfo(areas=dict(), missing_rules=(), top_level_dirs=(), has_map_markers=False, has_team_roster=False, has_team_ledger=False, claim_ledgers=(), generated=dict(), verifier='', verifier_guarded=False, checker_findings=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The layout of a publication project (a book or report repo run by agents).

Read by [`opsward.publication.read_publication()`](opsward.publication.html.md#opsward.publication.read_publication); see that module for the
layout. Paths are root-relative POSIX strings.

### *class* opsward.base.RuleInfo(name, path, content='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A rule found in .claude/rules/.

### *class* opsward.base.ScanResult(project_root, project_type=ProjectType.unknown, claude_md_path=None, claude_md_content='', skills=list(), agents=list(), rules=list(), hooks_path=None, hooks_config=None, docs=list(), has_docs_guide=False, docs_guide_path=None, agents_md_path=None, agents_md_content='', host_files=dict(), is_monorepo=False, monorepo_packages=list(), decisions=list(), global_skills=list(), global_skills_dir=None, fleet_relations=list(), publication=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Everything we learned by reading (never writing) a target project.

### *class* opsward.base.SkillInfo(name, path, has_skill_md=False, description='', frontmatter=dict(), line_count=0, is_link=False, real_path=None, canonical_path=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A skill found in .claude/skills/.
