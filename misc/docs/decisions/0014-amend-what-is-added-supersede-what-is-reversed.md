# 0014 — Amend what is added, supersede what is reversed, and check the links in CI

## Status

Accepted (2026-12-29). Changes one clause of [0010](0010-two-tier-decision-capture.md): "never edited once accepted". The rest of 0010 stands.

## Context

0010 made an accepted record immutable: any change is a new record. In practice records are amended in place. In a sample of about 100 amendments over eleven repositories, some four in five added something or narrowed the decision, and the original still read true; a new record for each would scatter one decision over many files. The other 23 reversed what was decided, and 11 of those carried no warning where a reader looks (the status, or beside the sentence), so a reader of the title and the Decision alone would act on what no longer holds.

Two more gaps showed up. The template asked for the options considered inside a comment under Decision, and few records had them; none had a place for an option left for later. And `maintain` reports rot by a heuristic, which cannot be a build gate.

## Decision

1. **An accepted Decision is not rewritten.** What is added or narrowed is a dated amendment at the end, named in Status, with a note beside each sentence it changes. When the decision itself changed, it is a new record, and each names the other. The test: would a reader of the title and the Decision alone now act wrongly?
2. **The template has "Options considered" and "Kept open".** Kept open holds the options somebody could want later: where each would enter, or that it has no seam, and the sign that it is time. A dated line may be added there after acceptance.
3. **Code points to a record by id and path in the same repository**, never by a permalink to a commit, a heading or a line number; the record names the code it governs by file and function.
4. **`opsward decision check` fails a build on what is certain**: two records with one id, a supersession told on one side, a Markdown link that leads nowhere, a path in code to a record gone from its folder (`opsward/decision_check.py`). What another repository's record may explain is a note.

## Options considered

- Keep 0010's rule and enforce it: the records would lose the four in five amendments that serve the reader.
- `adrs` and `adrscope` (Rust command-line tools that lint record folders): they check numbering, status and links between records. Neither was seen to check references from code, and each would be a second binary in every CI run, beside an opsward that already parses the records.
- Fail on an unknown id in code (`ADR-0042`): most of those found named another repository's record.

## Kept open

- A check that a reversing amendment is warned about at the top: no seam, it needs a reader's judgement (a model). The time: misleading records are still found by the next sample.
- Records named by date instead of a number: only their links are not checked today; `record_id` is where they would enter. The time: such a repository wants the check in CI.

## Consequences

- One more command, read-only, with its exit code as the answer: 0 sound, 1 broken, 2 not a git repository.
- Old records are not rewritten in bulk. One that misleads gets its note when it is found.

## Evidence

- The research report [`../research/adr_and_home_finding.md`](../research/adr_and_home_finding.md), and the pull request that added this record.
