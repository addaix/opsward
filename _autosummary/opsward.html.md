# opsward

Diagnose, generate, and maintain the AI agent setup of your projects.

### Modules

| [`base`](opsward.base.html.md#module-opsward.base)                                           | All dataclasses and type definitions for opsward.                                                                                            |
|---------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|
| [`cards`](opsward.cards.html.md#module-opsward.cards)                                         | Primitive cards: a visual one-page summary of one agent primitive, kept in sync with it.                                                     |
| [`cli`](opsward.cli.html.md#module-opsward.cli)                                             | CLI dispatch for opsward.                                                                                                                    |
| [`data`](opsward.data.html.md#module-opsward.data)                                           | Bundled package resources for opsward, accessed via `importlib.resources.files("opsward.data")`.                                             |
| [`decisions`](opsward.decisions.html.md#module-opsward.decisions)                                 | Decision capture: numbered ADRs, the one-line decision log, and their drift.                                                                 |
| [`discover`](opsward.discover.html.md#module-opsward.discover)                                   | Optional cross-repo asset discovery, delegating to the `toolery` package.                                                                    |
| [`evals`](opsward.evals.html.md#module-opsward.evals)                                         | Eval harness (opsward#17, gap 3): opt-in, report-only quality signals beyond the rubric.                                                     |
| [`fleet`](opsward.fleet.html.md#opsward.fleet)(roots, \*[, diagnose_root, check_dirs])        | Diagnose every root and aggregate.                                                                                                           |
| [`generate`](opsward.generate.html.md#opsward.generate)(scan_result, \*[, agents_md, hooks])     | Determine which artifacts are missing, render templates, return files to create.                                                             |
| [`lint`](opsward.lint.html.md#module-opsward.lint)                                           | Schema lint (opsward#17, gap 2): spec and config violations, pass or fail, no score.                                                         |
| [`maintain`](opsward.maintain.html.md#opsward.maintain)(scan_result, \*[, previous_report, ...]) | Detect maintenance issues and return suggestions.                                                                                            |
| [`memory_audit`](opsward.memory_audit.html.md#module-opsward.memory_audit)                           | Memory audit: fleet-wide rules stranded in project-local auto-memory, and who should own them.                                               |
| [`portability`](opsward.portability.html.md#module-opsward.portability)                             | Multi-host portability: which agent hosts a repo satisfies, and canonical↔render drift.                                                      |
| [`recommend`](opsward.recommend.html.md#module-opsward.recommend)                                 | Recommend skills from the ecosystem based on project tech stack.                                                                             |
| [`roster`](opsward.roster.html.md#module-opsward.roster)                                       | A team roster generated from `metadata.equerry` (opsward#82, part 1).                                                                        |
| [`scan`](opsward.scan.html.md#opsward.scan)(project_root, \*[, claude_config_dir, ...])      | Scan *project_root* and return a ScanResult.                                                                                                 |
| [`scheduled`](opsward.scheduled.html.md#module-opsward.scheduled)                                 | `opsward weekly` and `memory-audit` as a scheduled job that speaks only when it must (opsward#95).                                           |
| [`score`](opsward.score.html.md#module-opsward.score)                                         | Pure scoring functions.                                                                                                                      |
| [`security`](opsward.security.html.md#module-opsward.security)                                   | Security advisories (opsward#17, gap 5): "valid" is not "safe to ship".                                                                      |
| [`subagents`](opsward.subagents.html.md#module-opsward.subagents)                                 | Reuse a skill as a subagent: declare it in the skill, generate the twin, check the sync.                                                     |
| [`svgcard`](opsward.svgcard.html.md#module-opsward.svgcard)                                     | Draw a primitive card as one self-contained SVG, with [`opsward.svgkit`](opsward.svgkit.html.md#module-opsward.svgkit). |
| [`svgkit`](opsward.svgkit.html.md#module-opsward.svgkit)                                       | A small kit for self-contained, phone-first SVG infographics, in light and dark.                                                             |
| [`util`](opsward.util.html.md#module-opsward.util)                                           | Shared helpers for opsward.                                                                                                                  |
| [`weekly`](opsward.weekly.html.md#module-opsward.weekly)                                       | The weekly look: the agent setup's five numbers, against last week, and one proposed change.                                                 |
