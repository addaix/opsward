# 0013 — Primitive cards: a JSON spec beside the primitive, a committed SVG, a fingerprint check

## Status

Accepted (2026-12-04).

## Context

A setup with many skills, subagents and hooks is hard for its owner to read: each primitive's own file is written for an agent, and long. The need is a concise, visual summary per primitive (what it does, what fires it, its steps, what it reads and returns, what calls it and what it hands off to), readable on a phone, reused in several places (the primitive's README or `SKILL.md`, a document reader, any page that mentions the primitive), with one source of truth, and a way to notice when the summary no longer matches the primitive.

opsward already generates artifacts from a project's primitives and reports drift between a generated file and its source (`subagents.py`: a source-hash marker, `twin_status`, `maintain`). A card is a new artifact of the same kind.

## Decision

1. **Source:** a small JSON file beside the primitive (`card.json` in a skill's directory, `<name>.card.json` beside an agent or hook file), against `opsward/data/card.schema.json`. JSON rather than YAML: opsward has no YAML dependency, and the file must be readable by stdlib-only tools such as hooks. The schema's length limits are part of the design: they keep a card concise.
2. **Render:** `opsward.svgcard.render_card` draws one self-contained SVG (drawn 420 wide, `viewBox` only, system fonts, a `prefers-color-scheme` block, no script, no `foreignObject`, no external images), wrapping text from a committed per-character width table. The SVG is committed beside the JSON, so a relative link shows it on any Git host. Two looks ship (`fieldcard`, the default; `specimen`); a look is a keyword, not a fork.
3. **Sync:** the card lists its primitive's files (`sources`). Their *fingerprint* is the part that says what the primitive does: a Markdown file's frontmatter `description` and headings (outside code fences), a Python module's docstring, any other file whole. `opsward cards ack` records it after a review (and re-renders, since the footer shows the review date); `opsward cards check` reports `stale`, `unreviewed`, `missing-source`, `unrendered` (the SVG is not what the JSON draws) and `invalid`, exiting 1 on any.
4. **No publishing in opsward.** Every function works on files; a caller that publishes cards somewhere (a document reader, a wiki) iterates `iter_cards` and owns that adapter.

## Consequences

- A primitive and its card change in the same diff, and a reviewer sees both.
- A typo fixed in a skill's prose does not flag its card; a new step, a renamed heading, a changed trigger in the description or a hook's new docstring does. A card can still go wrong without its fingerprint changing (a behaviour change described only in a paragraph); the check narrows the risk, it does not remove it.
- The width table is measured, not exact: a device with a wider system face than the ones measured could overflow a line. Text has margins of about 5% in every column.
- Fingerprints are hashes of text, so a stdlib tool can recompute them without importing opsward (which needs Python 3.10+).

## Evidence

The home was chosen by a new-package gate (record: [`../research/primitive-cards-home.md`](../research/primitive-cards-home.md)); the look was drawn as three directions and reviewed at phone width in both themes before one was chosen.
