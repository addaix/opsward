# Scoring Rubric

## CLAUDE.md Quality Score (0-100)

Six dimensions, each scored independently. Inspired by community best practices
(particularly the giuseppe-trisciuoglio claude-md-management skill and GitHub's
analysis of 2,500+ AGENTS.md files).

### 1. Commands & Workflows (0-20)

| Score | Criteria |
|-------|----------|
| 0-5 | No commands documented |
| 6-10 | Only install/build documented |
| 11-15 | Build, test, and run documented |
| 16-20 | Build, test, run, lint, and common workflows all documented with copy-pasteable commands |

**Detection:** Look for code blocks containing shell commands. Check if `test`, `build`, `dev`/`start`, `lint` commands are present.

### 2. Architecture Clarity (0-20)

| Score | Criteria |
|-------|----------|
| 0-5 | No module map or structure description |
| 6-10 | Basic directory listing without role annotations |
| 11-15 | Module map with role descriptions |
| 16-20 | Module map with roles, relationships, and data flow hints |

**Detection:** Look for a "Module Map", "Architecture", "Structure", "Project layout" or "Where things go" (a publication project's map) section. Check if entries have descriptions (not just bare paths).

### 3. Conventions (0-15)

| Score | Criteria |
|-------|----------|
| 0-3 | No conventions section |
| 4-7 | Generic advice ("write clean code") |
| 8-11 | Project-specific conventions that differ from defaults |
| 12-15 | Specific, actionable conventions with examples or references to linter configs |

**Detection:** Look for a "Conventions" or "Style" or "Patterns" section. Check for specificity (mentions concrete tools, patterns, file names).

### 4. Conciseness (0-15)

| Score | Criteria |
|-------|----------|
| 0-3 | Over 500 lines, or mostly boilerplate |
| 4-7 | 200-500 lines, some bloat |
| 8-11 | 80-200 lines, mostly signal |
| 12-15 | Under 80 lines, dense and scannable |

**Size signal:** a CLAUDE.md over 10,000 chars (`_CONCISENESS_MAX_CHARS`; `diagnose(..., claude_md_max_chars=)` / `maintain(..., claude_md_max_chars=)`) loses up to 6 further points, proportional to the overrun (full at 2x). The note names the three longest H2 sections with their sizes and the docs path to move each to; `maintain` reports the same finding as a `claude_md_size` suggestion.

**Detection:** Line count. Ratio of headings to content. Presence of long prose paragraphs (bad) vs. bullet points and code blocks (good).

### 5. Currency (0-15)

| Score | Criteria |
|-------|----------|
| 0-3 | Multiple referenced paths don't exist |
| 4-7 | Some stale references |
| 8-11 | All referenced paths exist, but some sections feel dated |
| 12-15 | All references valid, content matches current project state |

**Detection:** Extract all file paths from CLAUDE.md. Check each one exists in the project. Flag broken references.

### 6. Actionability (0-15)

| Score | Criteria |
|-------|----------|
| 0-3 | Vague instructions, agent would have to guess |
| 4-7 | Some actionable instructions mixed with vague ones |
| 8-11 | Most instructions are actionable |
| 12-15 | Every instruction is specific enough to act on without further context |

**Detection:** Heuristic — look for imperative verbs, code blocks, specific file references. Flag sentences that contain "appropriate", "as needed", "consider" without specifics.

## Skill Quality Score (0-100, overall — averaged across a project's skills)

Implemented in `score.py::_score_skills`. Each skill earns a quality fraction
in `[0, 1]`, and the score is the average across skills scaled to 100:

| Component | Weight | Criteria |
|-----------|--------|----------|
| Has a SKILL.md | 40% | `skill.has_skill_md` |
| Has a description | 30% | `skill.description` is non-empty |
| agentskills.io spec compliance | 30% | Zero violations from `validate_skill_spec` (name format, frontmatter, size ≤500 lines — see `validate_skill_spec` in `score.py`) |

A project with no skills at all scores 0 for this component (not averaged
over zero skills). There is no per-dimension weighting for "instructions
clarity", "references present" or "tool restrictions" — those were an earlier
proposal that was never implemented; use `validate_skill_spec`'s violation
list for spec-level detail.

## Documentation Completeness Score (0-100)

Based on which docs exist and their quality:

| Dimension | Weight | Criteria |
|-----------|--------|----------|
| `docs_guide.md` exists | 25 | The entry-point document |
| Core docs present | 30 | `architecture.md`, `known_issues.md`, `conventions.md` |
| Docs have content | 20 | Not just empty templates — have actual project-specific info |
| Cross-references work | 15 | CLAUDE.md points to docs_guide, docs_guide lists all docs accurately |
| Freshness | 10 | Docs updated within last 90 days (if project has recent commits) |

In a publication project (below), the map region of `AGENTS.md` stands for `docs_guide.md` and `architecture.md`, and a `CLAUDE.md` that imports it counts as pointing at the docs index.

## Overall Setup Health Score

Weighted combination:

| Component | Weight |
|-----------|--------|
| CLAUDE.md quality | 30% |
| Documentation completeness | 25% |
| Skills inventory | 20% |
| Rules/agents/hooks | 10% |
| Cross-reference integrity | 10% |
| Portability | 5% |

Portability (ADR 0012) scores drift between `AGENTS.md` and its renders only: 100 minus 10 per stale, diverged or host-only section, floor 0. It never scores how many hosts a repo covers. Without an `AGENTS.md` it does not apply: its 5% counts towards CLAUDE.md quality, which is then 35% as before. A `CLAUDE.md` that imports `@AGENTS.md` is scored with the import inlined.

## Publication Score (0-100, publication projects only)

A publication project is a book or report repository run by agents in the layout quiresmith writes: a `map.yaml` plus a `team/team.yaml` roster or the map markers in `AGENTS.md` (opsward#114; `opsward/publication.py` documents the layout). Only such a project gets this component. When it applies it weighs 10%, and every other weight above is scaled by 0.9, so the weights still sum to 1.0 and the weighting of other projects does not change. Two changes made with it reach every project: a "Where things go" heading now counts as an architecture section, and paths inside a generated region (between `<!-- tool:name:begin -->` and `<!-- tool:name:end -->` markers, such as quiresmith's map tables) are no longer checked by Currency, Cross-references or the stale-path finding, since the generator keeps them.

| Check | Points | Criteria |
|-------|--------|----------|
| Map region | 25 | `AGENTS.md` carries the generated map region (10 if quiresmith reports it stale, 0 if absent) |
| Rendered files | 25 | Share of stamped `.claude/` files (`GENERATED by quiresmith ... sha256=`) whose hash still matches, i.e. not edited by hand |
| Map coverage | 15 | Share of top-level folders listed in `map.yaml` |
| Rule files | 10 | Share of the rule files `map.yaml` names that exist (full marks when it names none) |
| Verifier | 10 | A `.claude/agents/verifier.md` exists |
| Write guard | 15 | A `PreToolUse` hook on Write/Edit in its front matter, or a project hooks file guarding `claims/` |

When the optional `quiresmith` package is installed, its own read-only checks (`map --check`, `team check`) decide staleness, hand edits and unlisted folders, and its other findings are named in the notes; otherwise the scanned files decide and the notes say the map's currency was not verified. Rendered agents and skills are also named as generated in the Skills and Setup notes, and `opsward generate` leaves `AGENTS.md` to the tool; once `AGENTS.md` shows the map it skips `docs_guide.md` and `architecture.md`, offers a missing `CLAUDE.md` as the one line `@AGENTS.md`, and puts other docs in the folder the map already lists.

Letter grades: A (90-100), B (80-89), C (70-79), D (60-69), F (<60).
