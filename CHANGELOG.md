# Changelog

All notable changes to this project are documented in this file.

The format is inspired by [Keep a Changelog](https://keepachangelog.com/);
each section corresponds to a git version tag (which is also the release
published to PyPI). Entries are commit subjects and PR titles, verbatim.

## [0.0.92] - 2026-12-29

- decision check: a CI gate for links between records and code, and a place for options kept open ([#162](https://github.com/addaix/opsward/pull/162))

## [0.0.91] - 2026-12-27

### Added

- feat(evals): a judge on a Claude subscription, without an API key ([#58](https://github.com/addaix/opsward/issues/58)) ([#161](https://github.com/addaix/opsward/pull/161))

## [0.0.90] - 2026-12-27

- opsward-maintain: refresh this repository's copy, and test that the copies match ([#160](https://github.com/addaix/opsward/pull/160))

## [0.0.89] - 2026-12-26

### Added

- feat(weekly): say for how many closed components a later use could be checked, and give a reuse ratio only from five up ([#159](https://github.com/addaix/opsward/pull/159))

## [0.0.88] - 2026-12-24

### Fixed

- fix(recommend): match declared dependencies, not words anywhere in a manifest ([#158](https://github.com/addaix/opsward/pull/158))

## [0.0.87] - 2026-12-24

### Fixed

- fix(weekly): a package's CLAUDE.md counts as loaded once a file in it was opened ([#157](https://github.com/addaix/opsward/pull/157))

## [0.0.86] - 2026-12-24

### Fixed

- fix(maintain): find stale paths in an AGENTS.md that CLAUDE.md imports ([#156](https://github.com/addaix/opsward/pull/156))

## [0.0.85] - 2026-12-24

### Added

- feat(trend): a cache write kept an hour is weighed at 2 ([#155](https://github.com/addaix/opsward/pull/155))

## [0.0.84] - 2026-12-24

### Added

- feat(repairs): which merged pull requests were repaired, from the local history ([#153](https://github.com/addaix/opsward/pull/153))

## [0.0.83] - 2026-12-24

### Added

- feat(trend): what the weeks cost, and what set the work off ([#154](https://github.com/addaix/opsward/pull/154))

## [0.0.82] - 2026-12-24

### Added

- feat(weekly): the fifth number is the corrections that held ([#152](https://github.com/addaix/opsward/pull/152))

## [0.0.81] - 2026-12-24

### Fixed

- fix(trend): a rolling count says up or down, never better; clearer labels ([#151](https://github.com/addaix/opsward/pull/151))

## [0.0.80] - 2026-12-24

### Added

- feat(trend): the numbers week by week, and a page the weekly job republishes ([#147](https://github.com/addaix/opsward/pull/147))

## [0.0.79] - 2026-12-23

- generate --hooks writes .claude/settings.json ([#144](https://github.com/addaix/opsward/pull/144))

## [0.0.78] - 2026-12-23

- Today's hooks, sections with sub-headings, and docs in the folder the project has ([#143](https://github.com/addaix/opsward/pull/143))

## [0.0.77] - 2026-12-22

- memory-audit finds a rule's owner, and the line that perhaps says it, as triage does ([#133](https://github.com/addaix/opsward/issues/133)) ([#142](https://github.com/addaix/opsward/pull/142))

## [0.0.76] - 2026-12-22

- eval --trigger: does a skill load when it should, and stay unloaded when it should not ([#130](https://github.com/addaix/opsward/issues/130)) ([#141](https://github.com/addaix/opsward/pull/141))

## [0.0.75] - 2026-12-22

- reach: which user-level skills a session can get to ([#131](https://github.com/addaix/opsward/issues/131)) ([#140](https://github.com/addaix/opsward/pull/140))

## [0.0.74] - 2026-12-22

- weekly corrections: reported basis, a fallback for propose(), armed triggers ([#127](https://github.com/addaix/opsward/issues/127)) ([#139](https://github.com/addaix/opsward/pull/139))

## [0.0.73] - 2026-12-22

- eval: --owner-team for the exam line, equerry's team pattern, AGENTS.md only when it is read ([#138](https://github.com/addaix/opsward/pull/138))

## [0.0.72] - 2026-12-21

- eval --exam-line: one machine-readable result line per run ([#136](https://github.com/addaix/opsward/pull/136))

## [0.0.71] - 2026-12-21

- cli goldens: record on CI's patch release, and say so when a replay runs on another ([#135](https://github.com/addaix/opsward/pull/135))

## [0.0.70] - 2026-12-19

- triage: which skill should have caught a noted problem, and what to propose ([#132](https://github.com/addaix/opsward/pull/132))

## [0.0.8] - 2026-03-16

### Added

- feat: add skill recommendation and validation features, enhance AGENTS.md generation, and improve CI integration

## [0.0.7] - 2026-03-16

### Docs

- docs: enhance architecture and roadmap documentation with skill validation and AGENTS.md integration details

## [0.0.6] - 2026-03-16

### Changed

- refactor: remove -cmd suffix from CLI commands

## [0.0.5] - 2026-03-12

### Docs

- docs: enhance SKILL.md files with deeper analysis and customization instructions

## [0.0.4] - 2026-03-12

### Docs

- docs: enhance README with detailed CLI and Claude Code mode explanations

## [0.0.3] - 2026-03-11

### Added

- feat: add AI-enhanced Claude Code skills and install-skills command

## [0.0.2] - 2026-03-11

- Add complete opsward package: scan, score, generate, maintain
- Initial commit
