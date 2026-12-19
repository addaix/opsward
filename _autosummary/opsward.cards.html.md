# opsward.cards

Primitive cards: a visual one-page summary of one agent primitive, kept in sync with it.

A *primitive* is a skill, a subagent, a hook, or a named group of them. Its card says, for
a human, what it does and how it fits: the job, what fires it, its steps, what it reads
and returns, what calls it and what it hands off to. The card’s source is a small JSON
file kept **next to the primitive**, so the two change in the same diff:

- `card.json` in a skill’s directory (beside `SKILL.md`);
- `<name>.card.json` beside an agent or hook file (`agents/x.md`, `hooks/x.py`).

The SVG drawn from it ([`opsward.svgcard`](opsward.svgcard.html.md#module-opsward.svgcard)) sits beside it (`card.svg` /
`<name>.card.svg`) and is committed, so a README or `SKILL.md` links it by relative
path and it shows on any Git host. The JSON is the single source of truth; never edit
the SVG. Schema: `opsward/data/card.schema.json`. A card’s `name` is its id, so names
must be unique across every card a check sees.

**Staying in sync.** The card lists its primitive’s files (`sources`, relative to the
card, inside its repository). Their *fingerprint* (algorithm `fp1`) is a hash, in
order, of each source’s path and the part of it that says what the primitive does:

- a Markdown file: its frontmatter `description` (block-scalar indicators and quotes
  removed, whitespace collapsed), then every heading outside code fences (ATX `#`
  headings and setext headings), each stripped;
- a Python file: its module docstring;
- anything else: the whole text.

`ack` records the fingerprint after someone has checked that the card still holds (and
redraws the SVG, whose footer shows the date). `check` classifies every card:

| state            | fails   | meaning                                               |
|------------------|---------|-------------------------------------------------------|
| `fresh`          | no      | in step with its primitive and its SVG                |
| `re-render`      | no      | the SVG was drawn by an older renderer: run `render`  |
| `re-ack`         | no      | acknowledged under an older fingerprint algorithm     |
| `stale`          | yes     | the primitive changed since the card was acknowledged |
| `unreviewed`     | yes     | never acknowledged                                    |
| `unrendered`     | yes     | the SVG is missing or was drawn from other JSON       |
| `missing-source` | yes     | a source is gone, or points outside the repository    |
| `duplicate-name` | yes     | another card has the same name                        |
| `invalid`        | yes     | not JSON, or breaks the schema                        |

Publishing a card elsewhere is the caller’s business: [`iter_cards()`](#opsward.cards.iter_cards) and
[`svg_path()`](#opsward.cards.svg_path) give a publisher what it needs. Decision record:
`misc/docs/decisions/0013-primitive-cards.md`.

### Module Attributes

| [`CARD_GLOBS`](#opsward.cards.CARD_GLOBS)      | the root itself, skill directories one level down, and the usual layouts of a repository.   |
|------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| [`SCHEMA_KEYWORDS`](#opsward.cards.SCHEMA_KEYWORDS) | The JSON Schema keywords the built-in validator implements; the schema may use no other.    |

### Functions

| [`ack_card`](#opsward.cards.ack_card)(card, \*[, today, render])   | Record that the card holds for its primitive as it is now, write the JSON back, and redraw the SVG (its footer shows the date).                              |
|----------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`card_files`](#opsward.cards.card_files)(\*roots)                   | Every card file under `roots`: card files themselves, or directories searched in the layouts of [`CARD_GLOBS`](#opsward.cards.CARD_GLOBS). |
| [`card_status`](#opsward.cards.card_status)(card)                     | Classify one card against its primitive and its SVG.                                                                                                         |
| [`cards_for_source`](#opsward.cards.cards_for_source)(source, \*roots)     | The cards that list `source` among their sources.                                                                                                            |
| [`find_card`](#opsward.cards.find_card)(name, \*roots)              | The card file of the primitive called `name`.                                                                                                                |
| [`fingerprint`](#opsward.cards.fingerprint)(card)                     | `fp1:` and a short hash over the fingerprints of the card's `sources`.                                                                                       |
| [`installed_roots`](#opsward.cards.installed_roots)([config_dir])         | Where an agent home's installed primitives really live: each skill's directory, and the card file beside each installed agent or hook file.                  |
| [`iter_cards`](#opsward.cards.iter_cards)(\*roots)                   | Load every card under `roots` (default: this machine's installed primitives).                                                                                |
| [`load_card`](#opsward.cards.load_card)(path)                       | The card's JSON with `_path` set; a file that is not a JSON object loads as `{"_path": ..., "_error": ...}`, which every status reports as `invalid`.        |
| [`render_card_file`](#opsward.cards.render_card_file)(card, \*[, render])  | Write the card's SVG beside its JSON and return its path.                                                                                                    |
| [`source_fingerprint`](#opsward.cards.source_fingerprint)(path, text)        | The part of a primitive's file that says what the primitive does.                                                                                            |
| [`statuses`](#opsward.cards.statuses)(cards)                       | [`card_status()`](#opsward.cards.card_status) over many cards, plus `duplicate-name` across them.                                           |
| [`svg_path`](#opsward.cards.svg_path)(card_path)                   | `card.json` -> `card.svg`; `x.card.json` -> `x.card.svg`.                                                                                                    |
| [`validate_card`](#opsward.cards.validate_card)(card)                   | Problems with a card, as sentences; empty when it is valid.                                                                                                  |

### Classes

| [`CardStatus`](#opsward.cards.CardStatus)(name, path, state[, note])   | Where one card stands against its primitive.   |
|------------------------------------------------------------------------------------------|------------------------------------------------|

### opsward.cards.CARD_GLOBS *= ('card.json', '\*.card.json', '\*/card.json', 'skills/\*/card.json', 'agents/\*.card.json', 'hooks/\*.card.json', '.claude/skills/\*/card.json', '.claude/agents/\*.card.json', '\*/data/skills/\*/card.json')*

the root itself, skill directories
one level down, and the usual layouts of a repository.

* **Type:**
  Where cards sit under a directory given as a root

### *class* opsward.cards.CardStatus(name, path, state, note='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Where one card stands against its primitive.

### opsward.cards.SCHEMA_KEYWORDS *= frozenset({'$id', '$schema', 'additionalProperties', 'anyOf', 'const', 'description', 'enum', 'items', 'maxItems', 'maxLength', 'minItems', 'pattern', 'properties', 'required', 'title', 'type'})*

The JSON Schema keywords the built-in validator implements; the schema may use no other.

### opsward.cards.ack_card(card, `*`, today=None, render=None)

Record that the card holds for its primitive as it is now, write the JSON back,
and redraw the SVG (its footer shows the date). Raises `ValueError` on an invalid
card, before writing anything.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.cards.card_files(\*roots)

Every card file under `roots`: card files themselves, or directories searched
in the layouts of [`CARD_GLOBS`](#opsward.cards.CARD_GLOBS).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### opsward.cards.card_status(card)

Classify one card against its primitive and its SVG.

* **Return type:**
  [`CardStatus`](#opsward.cards.CardStatus)

### opsward.cards.cards_for_source(source, \*roots)

The cards that list `source` among their sources.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### opsward.cards.find_card(name, \*roots)

The card file of the primitive called `name`.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### opsward.cards.fingerprint(card)

`fp1:` and a short hash over the fingerprints of the card’s `sources`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.cards.installed_roots(config_dir=None)

Where an agent home’s installed primitives really live: each skill’s directory,
and the card file beside each installed agent or hook file.

Installed entries are often symlinks into the repositories that own them, so this is
how to find every card on a machine without knowing where each repository is.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### opsward.cards.iter_cards(\*roots)

Load every card under `roots` (default: this machine’s installed primitives).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### opsward.cards.load_card(path)

The card’s JSON with `_path` set; a file that is not a JSON object loads as
`{"_path": ..., "_error": ...}`, which every status reports as `invalid`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.cards.render_card_file(card, `*`, render=None)

Write the card’s SVG beside its JSON and return its path.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### opsward.cards.source_fingerprint(path, text)

The part of a primitive’s file that says what the primitive does.

```pycon
>>> source_fingerprint("SKILL.md", "---\ndescription: >-\n  Do X.\n---\n# T\nprose\n## Step")
'Do X.\n# T\n## Step'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.cards.statuses(cards)

[`card_status()`](#opsward.cards.card_status) over many cards, plus `duplicate-name` across them.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`CardStatus`](#opsward.cards.CardStatus)]

### opsward.cards.svg_path(card_path)

`card.json` -> `card.svg`; `x.card.json` -> `x.card.svg`.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### opsward.cards.validate_card(card)

Problems with a card, as sentences; empty when it is valid.

```pycon
>>> validate_card({"card": 1})[:1]
["card: missing 'kind'"]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
