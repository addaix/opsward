# opsward.roster

A team roster generated from `metadata.equerry` (opsward#82, part 1).

A skill or an agent that belongs to a team says so in its own frontmatter, with the facts the
roster needs, so the roster is derived and never hand-kept (equerry `docs/teams.md`):

```default
---
name: ip-chain-check
description: ...
metadata:
  equerry: {team: legal, class: mechanic, origin: agent, version: "2", status: active}
---
```

`team`, `class`, `origin`, `version` and `status` are required; `origin_ask`,
`author_model` and `sources` are optional. The value may be a flow map (a string, which
is all the Agent Skills spec allows under `metadata`) or a nested map. [`entries()`](#opsward.roster.entries)
reads `.claude/skills/*/SKILL.md` and `.claude/agents/*.md` and returns the roster
entries sorted by id, and the problems found in malformed declarations; [`render()`](#opsward.roster.render)
writes them as YAML; [`check()`](#opsward.roster.check) says whether a `roster.yaml` on disk is current.

The generated file has no dates: the same primitives give the same bytes, so a committed
roster can be checked. `created` and `last_validated` stay with whoever validates.

```pycon
>>> parse_declaration("{team: legal, class: mechanic, origin: human, version: 1, status: active}")["team"]
'legal'
```

### Module Attributes

| [`TEAM_NAME`](#opsward.roster.TEAM_NAME)   | A team's name, as equerry's schema takes it (used with `fullmatch`).   |
|--------------------------------------------------------------|------------------------------------------------------------------------|

### Functions

| [`check`](#opsward.roster.check)(project, \*[, path])   | `(is the roster file current, what is wrong)`; a missing file is not current.                                                                                     |
|-------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`entries`](#opsward.roster.entries)(project)             | `(roster entries sorted by id, problems)` for the primitives of *project* that declare `metadata.equerry`; one without the key is not on a roster and is skipped. |
| [`parse_declaration`](#opsward.roster.parse_declaration)(value)     | The `metadata.equerry` declaration as a dict, from a mapping or a flow-map string (`{team: legal, sources: [a, b]}`); `ValueError` when it is neither.            |
| [`problems_of`](#opsward.roster.problems_of)(decl)            | What is wrong with a parsed declaration (empty when it is well-formed).                                                                                           |
| [`render`](#opsward.roster.render)(items)                | The roster as YAML (every scalar JSON-quoted, which YAML reads), one block per entry.                                                                             |

### opsward.roster.TEAM_NAME *= re.compile('[a-z][a-z0-9-]\*')*

A team’s name, as equerry’s schema takes it (used with `fullmatch`).

### opsward.roster.check(project, `*`, path=None)

`(is the roster file current, what is wrong)`; a missing file is not current.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.roster.entries(project)

`(roster entries sorted by id, problems)` for the primitives of *project* that
declare `metadata.equerry`; one without the key is not on a roster and is skipped.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### opsward.roster.parse_declaration(value)

The `metadata.equerry` declaration as a dict, from a mapping or a flow-map string
(`{team: legal, sources: [a, b]}`); `ValueError` when it is neither.

```pycon
>>> parse_declaration("{team: legal, sources: [a, b], origin_ask: 'x, y'}")
{'team': 'legal', 'sources': ['a', 'b'], 'origin_ask': 'x, y'}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.roster.problems_of(decl)

What is wrong with a parsed declaration (empty when it is well-formed).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.roster.render(items)

The roster as YAML (every scalar JSON-quoted, which YAML reads), one block per entry.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
