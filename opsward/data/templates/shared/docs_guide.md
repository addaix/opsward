# Documentation Guide — ${project_name}

This file indexes all project documentation. Read it first to find the right
doc for your current task.

## Core Documentation

| Document | Purpose | When to read |
|----------|---------|-------------|
| [architecture.md](architecture.md) | System design, component relationships, data flow | Understanding how the project is structured |
| [conventions.md](conventions.md) | Code style, naming patterns, project-specific rules | Before writing or reviewing code |
| [known_issues.md](known_issues.md) | Known bugs, quirks, and workarounds | Before investigating a bug or unexpected behavior |

## Additional Documentation

| Document | Purpose | When to read |
|----------|---------|-------------|
${additional_docs_table}

## How to Use These Docs

- **Starting a new task?** Check `architecture.md` for context, then `conventions.md` for rules.
- **Hit a bug?** Check `known_issues.md` first — it may already be documented.
- **Making a design decision?** Small: one Y-statement line in `decisions/log.md` (`opsward decision note "…" --write`). Load-bearing or expensive to reverse: a numbered ADR (`opsward decision new "title" --write`). An accepted Decision is not rewritten: a dated amendment (named in its Status, with a note beside the sentence it changes) for what is added or narrowed, a new ADR that supersedes it when the decision itself changes. Options left for later go in its "Kept open" section.
