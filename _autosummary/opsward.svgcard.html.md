# opsward.svgcard

Draw a primitive card as one self-contained SVG, with [`opsward.svgkit`](opsward.svgkit.html.md#module-opsward.svgkit).

The composition, top to bottom: a header tinted in the kind’s colour (a group’s header
carries a stripe in its members’ colours) with the kind, the name and the job; a group’s
parts as tiles; *how it fits*, a funnel from what calls it, into the name, out to what it
hands off to; what fires it; its steps as numbered nodes on a line (a conditional step
dashed); what it reads and returns; what it does not do; where it lives, and the date the
card was last checked against its primitive.

Drawn 420 units wide (`width`/`height` set, so a page without CSS shows it at that
size; `viewBox` scales it to a column). Five text sizes, none under 13 units (10.6 px
at phone width). Every class sits under the root class `pc`, and the ids derive from
the name, so several cards inline in one page do not interfere.

The SVG carries a *stamp*, `<!-- opsward card <hash> render <n> -->`: the hash of the
card JSON it was drawn from, and [`RENDER_VERSION`](#opsward.svgcard.RENDER_VERSION). A check compares stamps, never
bytes, so a newer renderer reads as “re-render” (advice), not as a broken card.

### Module Attributes

| [`RENDER_VERSION`](#opsward.svgcard.RENDER_VERSION)   | Bump when the drawing changes, so committed cards read as "re-render" (not failing).   |
|-------------------------------------------------------------------|----------------------------------------------------------------------------------------|

### Functions

| [`card_hash`](#opsward.svgcard.card_hash)(card)                | A short hash of the card's content (keys starting with `_` left out).             |
|---------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| [`read_stamp`](#opsward.svgcard.read_stamp)(svg)                | `(card hash, render version)` from an SVG drawn here, else `None`.                |
| [`render_card`](#opsward.svgcard.render_card)(card)              | The SVG of one valid card (its JSON as a mapping).                                |
| [`render_thumb`](#opsward.svgcard.render_thumb)(card, \*[, size]) | The square thumbnail of one valid card: its kind, name and (for a group) members. |

### opsward.svgcard.RENDER_VERSION *= 2*

Bump when the drawing changes, so committed cards read as “re-render” (not failing).

### opsward.svgcard.card_hash(card)

A short hash of the card’s content (keys starting with `_` left out).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.svgcard.read_stamp(svg)

`(card hash, render version)` from an SVG drawn here, else `None`.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]]

### opsward.svgcard.render_card(card)

The SVG of one valid card (its JSON as a mapping). Pure and deterministic.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.svgcard.render_thumb(card, `*`, size=120)

The square thumbnail of one valid card: its kind, name and (for a group) members.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
