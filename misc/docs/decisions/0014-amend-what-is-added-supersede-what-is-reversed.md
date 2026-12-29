# 0014 — Amend what is added, supersede what is reversed, and check the links in CI

## Status

Accepted (2026-12-29). Changes one clause of [0010](0010-two-tier-decision-capture.md): "never edited once accepted". The rest of 0010 stands.

## Context

0010 made an accepted record immutable: any change is a new record. In practice records are amended in place. Most amendments add something or narrow the decision, and the original still reads true; a new record for each would scatter one decision over many files. Some reverse what was decided, and when nothing warns where a reader looks (the status, or beside the sentence), a reader of the title and the Decision alone acts on what no longer holds.

Two more gaps showed up. The template asked for the options considered inside a comment under Decision, and few records had them; none had a place for an option left for later. And `maintain` reports rot by a heuristic, which cannot be a build gate.

## Decision

1. **An accepted Decision is not rewritten.** What is added or narrowed is a dated amendment at the end, named in Status, with a note beside each sentence it changes. When the decision itself changed, it is a new record, and each names the other. The test: would a reader of the title and the Decision alone now act wrongly?
2. **The template has "Options considered" and "Kept open".** Kept open holds the options somebody could want later: where each would enter, or that it has no seam, and the sign that it is time. A dated line may be added there after acceptance.
3. **Code points to a record by id and path in the same repository**, never by a permalink to a commit, a heading or a line number; the record names the code it governs by file and function.
4. **`opsward decision check` fails a build only on what the repository itself proves**: two records with one id, a supersession told on one side, a Markdown link to a missing file in a record or to a missing record, and a path in code to a record that git's history shows was once here (`check` in `opsward/decision_check.py`). What another repository's record may explain is a note.

## Options considered

- Keep 0010's rule and enforce it: the records would lose the amendments that serve the reader, which are most of them.
- `adrs` and `adrscope` (Rust command-line tools that lint record folders): they check numbering, status and links between records. Neither was seen to check references from code, and each would be a second binary in every CI run, beside an opsward that already parses the records.
- Fail on every record's path or id in code that is not here: in trials, what it failed on was another repository's record, cited properly.

## Kept open

- A check that a reversing amendment is warned about at the top: no seam, it needs a reader's judgement (a model). The time: reversing amendments without a warning keep turning up.
- Reference-style links (`[a][r]`): not looked at. `_ANY_LINK` is where they would enter. The time: a repository whose records use them.
- Records named by date instead of a number: only their links are not checked today; `record_id` is where they would enter. The time: such a repository wants the check in CI.

## Consequences

- One more command, read-only, with its exit code as the answer: 0 sound, 1 broken, 2 not a git repository.
- Old records are not rewritten in bulk. One that misleads gets its note when it is found.

## Evidence

- The research report [`../research/adr_and_home_finding.md`](../research/adr_and_home_finding.md), and the pull request that added this record.
