# 0013 — Primitive cards: a JSON spec beside the primitive, a committed SVG, a fingerprint check

## Status

Accepted (2026-12-04).

## Context

A setup with many skills, subagents and hooks is hard for its owner to read: each primitive's own file is written for an agent, and long. The need is a concise, visual summary per primitive (what it does, what fires it, its steps, what it reads and returns, what calls it and what it hands off to), readable on a phone, reused in several places (the primitive's README or `SKILL.md`, a document reader, any page that mentions the primitive), with one source of truth, and a way to notice when the summary no longer matches the primitive.

opsward already generates artifacts from a project's primitives and reports drift between a generated file and its source (`subagents.py`: a source-hash marker, `twin_status`, `maintain`). A card is a new artifact of the same kind.

## Decision

1. **Source:** a small JSON file beside the primitive (`card.json` in a skill's directory, `<name>.card.json` beside an agent or hook file), against `opsward/data/card.schema.json`. JSON rather than YAML: opsward has no YAML dependency, and the file must be readable by stdlib-only tools such as hooks. The schema's length limits are part of the design: they keep a card concise.
2. **Render:** `opsward.svgcard.render_card` draws one self-contained SVG (drawn 420 wide with `width`, `height` and `viewBox`, system fonts, a `prefers-color-scheme` block, no script, no `foreignObject`, no external images, every CSS rule scoped under the root class `pc` and ids derived from the name, so several cards inline in one page do not interfere). The generic part (colours, scoped style, text measuring and wrapping from a committed per-character width table, icons, chips) is `opsward.svgkit`, which knows nothing about cards, so other drawings of the same family build on it. The SVG is committed beside the JSON, so a relative link shows it on any Git host. One look ships; a second (a warm serif "specimen") was drawn and reviewed, and dropped because no consumer needs it.
3. **Sync:** the card lists its primitive's files (`sources`, inside its repository). Their *fingerprint*, algorithm `fp1`, hashes in order each source's path and the part that says what the primitive does: a Markdown file's frontmatter `description` (block-scalar indicator and quotes removed, whitespace collapsed) and its ATX and setext headings outside code fences; a Python module's docstring; any other file whole. `opsward cards ack` records it after a review, validating first and writing atomically, and redraws the SVG (its footer shows the review date). The SVG carries a stamp (the hash of the JSON it was drawn from and a render version), so the check compares stamps, never bytes. `opsward cards check` fails on `stale`, `unreviewed`, `unrendered`, `missing-source`, `duplicate-name` and `invalid`; `re-render` (a newer renderer exists) and `re-ack` (a newer fingerprint algorithm) are advice, so upgrading opsward never turns another repository's check red.
4. **No publishing in opsward.** Every function works on files; a caller that publishes cards somewhere (a document reader, a wiki) iterates `iter_cards` and owns that adapter.

## Consequences

- A primitive and its card change in the same diff, and a reviewer sees both.
- A typo fixed in a skill's prose does not flag its card; a new step, a renamed heading, a changed trigger in the description or a hook's new docstring does. A card can still go wrong without its fingerprint changing (a behaviour change described only in a paragraph); the check narrows the risk, it does not remove it.
- The width table is measured, not exact: a device with a wider system face than the ones measured could overflow a line. Text has margins of about 5% in every column.
- A tool that cannot import opsward (a hook under an older Python) asks it instead: `opsward cards check <repo> --source <file> --format json` lists the cards that file feeds and their states, so there is one implementation of the check.
- A card's `name` is its id (for `ack`, for anything that publishes or links cards), so duplicate names fail the check.

## Evidence

The home was chosen by a new-package gate (record: [`../research/primitive-cards-home.md`](../research/primitive-cards-home.md)); the look was drawn as three directions and reviewed at phone width in both themes before one was chosen.
