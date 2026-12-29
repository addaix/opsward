# Decisions

Architectural decision records (MADR-style) for opsward: the load-bearing, expensive-to-reverse choices behind the code, each with the PR or commit it rests on. Read the relevant one before revisiting a choice it covers.

| ADR | Decision | Rests on |
|---|---|---|
| [0001](0001-read-only-scan-side-effects-at-the-cli-edge.md) | `scan.py` is read-only; library stages are side-effect-free; writes happen only in the CLI, behind `--write`, never over an existing file | commit 434917c, PR #5 |
| [0002](0002-hardcoded-scoring-rubric.md) | The scoring rubric is hardcoded constants in `score.py`, with fixed sums; no rubric file, no custom-rubric override | PRs #1, #5, #7, #29 |
| [0003](0003-string-template-not-jinja2.md) | Templates use `string.Template`; no logic in templates; variants are separate files; conditional content is computed in Python | commit 434917c, PRs #5, #11 |
| [0004](0004-shipped-skills-wrap-the-deterministic-cli.md) | Shipped skills run the deterministic CLI and let the agent interpret; opsward makes no model calls | commit 138f95e, PR #1 |
| [0005](0005-actionable-scores.md) | Scores reward validity, not presence; every deduction says how to fix it; every maximum is reachable | PRs #7, #9, #31 |
| [0006](0006-evidence-gated-generation.md) | Generated content asserts only what the scan can back up; absent evidence means omit, not guess | PRs #5, #11 |
| [0007](0007-dependency-light-core-optional-extras.md) | One runtime dependency (`cw`); heavier capabilities are lazily-imported optional extras | PR #25, commit 9d22c4f |
| [0008](0008-cli-surface-pinned-by-goldens.md) | The CLI surface is pinned by per-CPython golden recordings replayed in the test suite | PR #25 |
| [0009](0009-skills-declare-their-subagent-twin.md) | A skill opts into a subagent twin with `metadata: subagent: true`; `generate` renders `.claude/agents/<name>.md` preloading it, `maintain` checks the sync; `context: fork` is the alternative for delegate-only skills | issue #26 |
| [0010](0010-two-tier-decision-capture.md) | Two-tier decision capture: a Y-statement line in `log.md` or a numbered ADR, chosen by reversal cost; superseding (amended by 0014); Evidence links the issue, discussion and PR; `opsward decision new|note` writes, `maintain` reports rot under `stale_adr` | issue #16 |
| [0011](0011-cheap-first-dispatch-no-router-agent.md) | Proposed. No router agent: dispatch is route → listing → calibrated lexical retrieval → LLM adjudication over top-k; whatever routes sees the user's words; the retrieval layer stays off until the corpus is de-duplicated and a floor persisted (ir#111, aw#7); wiring tracked in #44 | issue #14, PR #43 |
| [0012](0012-portability-scores-drift-only.md) | Accepted (2026-10-30). A sixth component, Portability (0.05, taken from CLAUDE.md quality), scores AGENTS.md drift only, 10 points per finding, never hosts covered; without an AGENTS.md its weight returns to CLAUDE.md quality, so those repos score as before | issue #67 |
| [0013](0013-primitive-cards.md) | Accepted (2026-12-04). Primitive cards: a `card.json` beside each skill, agent or hook, rendered to a committed self-contained SVG (`opsward cards render`), kept in step by a fingerprint of the primitive's description, headings and docstrings (`opsward cards check`, `ack`); publishing stays with the caller | this PR |
| [0014](0014-amend-what-is-added-supersede-what-is-reversed.md) | Accepted (2026-12-29). A dated amendment for what is added or narrowed, a new record for what is reversed; "Options considered" and "Kept open" in the template; `opsward decision check` fails a build on a broken link | this PR |

PR and issue numbers refer to [thorwhalen/opsward](https://github.com/thorwhalen/opsward); each ADR links them in full.

## Conventions

- One file per decision, `NNNN-short-title.md`, numbered in order; start from [`0000-template.md`](0000-template.md) (the same template `opsward generate` scaffolds into target projects).
- Sections: Status, Context, Decision, Options considered, Kept open (when there is something to keep), Consequences, plus Evidence linking the PR, commit or issue the decision rests on. Record only decisions with evidence in the history; do not reconstruct ones nobody made.
- An accepted Decision is not rewritten. Something added or narrowed is a dated amendment, named in Status, with a note beside the sentence it changes. A changed decision is a new ADR, and the old one is marked `Superseded by [NNNN](NNNN-title.md)` (ADR 0014).
- `opsward decision check` (exit 1 on a broken link) checks ids, supersessions and references both ways.
- Add a row to the table above for every new ADR. Small decisions go in [`log.md`](log.md) as one Y-statement line (`opsward decision note`); a numbered file is allocated with `opsward decision new "title" --write` (ADR 0010 says which tier).
- The decision-capture workflow these follow (two tiers: one-line Y-statements for small choices, numbered ADRs for load-bearing ones) is tracked in [thorwhalen/opsward#16](https://github.com/thorwhalen/opsward/issues/16) and researched in [`../research/adr_and_home_finding.md`](../research/adr_and_home_finding.md). This backfill is that issue's "dogfood" item and part of [thorwhalen/opsward#18](https://github.com/thorwhalen/opsward/issues/18).
