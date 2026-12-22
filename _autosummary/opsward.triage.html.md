# opsward.triage

Skill triage: which skill should have caught a noted problem, and what to propose.

A skill-based agent system improves when each problem someone notes (a person’s “that’s
wrong”, a failed check, a review finding) is traced to the instruction that should have
prevented it. This module does the deterministic half of that trace, over any set of
instruction roots (skill folders, `CLAUDE.md` / `AGENTS.md` files), each labelled with
its **layer** (`core`, a client’s name, `project`…):

* [`find_rules()`](#opsward.triage.find_rules) answers “do we have a rule about X?”: the units of guidance inside the
  instruction files (list items, paragraphs, table rows, via `toolery.rules`), ranked by
  BM25, each with its owner, layer and `file:line`. A client skill that declares
  `metadata: {specialises: <core>}` and says `Overrides TR-3: ...` is linked to the core
  rule it replaces, and the other way round.
* [`triage()`](#opsward.triage.triage) places one noted problem on the **verdict ladder**: `coverage` (no skill
  owns the subject), `content` (the owner holds no rule about it), `routing` (the owner
  holds the rule but the session did not load it), `adherence` (loaded, held the rule,
  not followed: move it up a rung, never repeat it louder), or `unknown-routing` (the rule
  exists; no evidence whether it was loaded). Whether the problem is about instructions at
  all (rather than a code bug) is the caller’s judgement, made first.
* [`coverage()`](#opsward.triage.coverage) runs [`triage()`](#opsward.triage.triage) over many notes and counts the verdicts, the owners
  hit and the notes nothing covers; [`overlap()`](#opsward.triage.overlap) lists skill pairs whose descriptions
  share most of their subject words (candidates for routing confusion).
* [`Proposal`](#opsward.triage.Proposal) and [`ProposalStore`](#opsward.triage.ProposalStore) keep the proposed changes and the human
  decision on each, as append-only JSON lines. Nothing here applies a change: a person
  approves, and the host’s own write-back route applies it.

Matching is lexical by default (BM25 with stemming and stopwords) and the `search=`
keyword takes any `toolery` search backend (`toolery.IrBackend` for semantic search).
Scores are reported as the **matched share**: the IDF-weighted share of the note’s subject
words that a rule or a skill contains, between 0 and 1, so thresholds mean the same in a
small client corpus and a large fleet.

```pycon
>>> share({"a": 1.0, "b": 3.0}, {"b", "c"})
0.75
```

### Module Attributes

| [`DFLT_OWNER_SHARE`](#opsward.triage.DFLT_OWNER_SHARE)   | A skill owns a note's subject when it holds at least this IDF-weighted share of its words.                                                                                                  |
|---------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_RULE_SHARE`](#opsward.triage.DFLT_RULE_SHARE)    | A rule speaks to a note when it holds at least this IDF-weighted share of its words.                                                                                                        |
| [`DFLT_UNSEEN`](#opsward.triage.DFLT_UNSEEN)        | A note word found in no instruction weighs this fraction of the rarest seen word.                                                                                                           |
| [`PROPOSAL_KINDS`](#opsward.triage.PROPOSAL_KINDS)     | a skill's content or routing, a new skill, a rule moved up a rung, or a pattern kept as data ([`opsward.datarules`](opsward.datarules.html.md#module-opsward.datarules)). |

### Functions

| [`coverage`](#opsward.triage.coverage)(notes, \*[, roots])                      | Triage every note and summarise: verdict counts, owners hit, the notes nothing covers.                                                                                                                                                                            |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`default_roots`](#opsward.triage.default_roots)()                                   | The user's skills and `CLAUDE.md` (layer `core`), the project's (layer `project`).                                                                                                                                                                                |
| [`file_owner`](#opsward.triage.file_owner)(path)                                  | The owner name `toolery.rules` gives an instruction file that is not a skill: `parent/name`.                                                                                                                                                                      |
| [`find_rules`](#opsward.triage.find_rules)(query, \*[, roots, cards, limit, ...]) | The rules about `query` across `roots` (or prebuilt rule `cards`), best first.                                                                                                                                                                                    |
| [`idf_table`](#opsward.triage.idf_table)(cards, \*[, tokenize, unseen])          | An IDF function over `cards`' texts.                                                                                                                                                                                                                              |
| [`layer_of`](#opsward.triage.layer_of)(target, roots)                           | The layer of the root that holds skill or file `target` (None when no root holds it).                                                                                                                                                                             |
| [`load_settings`](#opsward.triage.load_settings)([path])                             | A host's triage settings (YAML or JSON): `roots` (`[{path, layer}]` or `"path:layer"`), `approvers` (layer -> who decides; `*` for the rest), `proposals` (the store's path), `thresholds` (`owner`, `rule`), `notes` (feedback sources, for the host's own use). |
| [`loaded_skills`](#opsward.triage.loaded_skills)(records)                            | The skills a Claude Code transcript loaded: by the Skill tool, or by reading a SKILL.md.                                                                                                                                                                          |
| [`overlap`](#opsward.triage.overlap)(\*[, roots, skills, min_share])           | Skill pairs whose descriptions share at least `min_share` of their subject words (IDF-weighted, the smaller description's view): candidates for routing confusion.                                                                                                |
| [`owner_ranker`](#opsward.triage.owner_ranker)(rules, skills, \*[, key])            | A function of a note giving `(*owner, share)` per owner, best first, for many notes over the same cards.                                                                                                                                                          |
| [`read_notes`](#opsward.triage.read_notes)(path, \*[, text_field, recursive])     | Notes from a JSON-lines file (one object per line, its text under `text_field`), a JSON file (one object, or a list of them), or a folder of such files (`*.jsonl`, `*.json`; `recursive` for subfolders).                                                        |
| [`read_transcript`](#opsward.triage.read_transcript)(path)                             | The JSON records of a Claude Code transcript file (bad lines skipped).                                                                                                                                                                                            |
| [`roots_from_settings`](#opsward.triage.roots_from_settings)(settings)                     | The settings' `roots` as [`Root`](#opsward.triage.Root) s (default roots when there are none).                                                                                                                                             |
| [`roots_of`](#opsward.triage.roots_of)(specs, \*[, missing])                    | Parse root specs.                                                                                                                                                                                                                                                 |
| [`rule_cards`](#opsward.triage.rule_cards)(roots)                                 | The rule cards of every root (`toolery.rules`), each tagged with its root's layer.                                                                                                                                                                                |
| [`share`](#opsward.triage.share)(weights, present)                           | The weighted share of `weights`' words found in `present`.                                                                                                                                                                                                        |
| [`skill_cards`](#opsward.triage.skill_cards)(roots)                                | One description-level card per skill (folder roots) or per file (file roots), with layer.                                                                                                                                                                         |
| [`triage`](#opsward.triage.triage)(note, \*[, roots, rules, skills, ...])     | Place one noted problem on the verdict ladder (see the module docstring).                                                                                                                                                                                         |

### Classes

| [`Proposal`](#opsward.triage.Proposal)(kind, target, layer, text[, ...])        | A proposed change to the instructions, waiting on (or carrying) a person's decision.      |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`ProposalStore`](#opsward.triage.ProposalStore)(path, \*[, approvers, ...])         | Proposals as append-only JSON lines: each line a full snapshot; the last one per id wins. |
| [`Root`](#opsward.triage.Root)(path[, layer])                               | An instruction root: a folder of skills or one instruction file, and its layer.           |
| [`RuleHit`](#opsward.triage.RuleHit)(owner, layer, text, source, share, score) | A rule found for a query: where it is, how much of the query it holds, its layer links.   |
| [`Verdict`](#opsward.triage.Verdict)(verdict, owner, layer, owner_share, ...)  | Where a noted problem sits on the ladder, the evidence, and what to propose.              |

### opsward.triage.DFLT_OWNER_SHARE *= 0.4*

A skill owns a note’s subject when it holds at least this IDF-weighted share of its words.

### opsward.triage.DFLT_RULE_SHARE *= 0.5*

A rule speaks to a note when it holds at least this IDF-weighted share of its words.

### opsward.triage.DFLT_UNSEEN *= 0.5*

A note word found in no instruction weighs this fraction of the rarest seen word.

### opsward.triage.PROPOSAL_KINDS *= frozenset({'content', 'new-skill', 'pattern', 'routing', 'rung-up'})*

a skill’s content or routing, a new skill, a rule moved up a rung,
or a pattern kept as data ([`opsward.datarules`](opsward.datarules.html.md#module-opsward.datarules)). A host may pass its own `kinds`.

* **Type:**
  What a proposal may change

### *class* opsward.triage.Proposal(kind, target, layer, text, evidence=list(), approver='', id='', status='proposed', created='', decided_by='', decided_at='', reason='', applied_in='', extra=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A proposed change to the instructions, waiting on (or carrying) a person’s decision.

`kind`: `content` | `routing` | `new-skill` | `rung-up` | `pattern`; `target`:
the skill, file, or pattern set; `layer`: where the change belongs (`core` when it can
be stated without naming the client, else the client’s layer); `text`: the proposed rule
or change, with invented examples (a `pattern` proposal may quote the host’s own lines
when the store sits with the host’s data); `evidence`: note ids, transcript ids, links
(never a note’s text); `approver`: who was asked, recorded from the store’s approvers
when the proposal was added (deciding checks the store’s map again, not this field);
`extra`: fields a host adds, kept as they are.

#### *classmethod* from_dict(d)

A proposal from a stored line; fields this version does not know go to `extra`.

* **Return type:**
  [`Proposal`](#opsward.triage.Proposal)

### *class* opsward.triage.ProposalStore(path, `*`, approvers=None, overriders=(), may_decide=None, kinds=frozenset({'content', 'new-skill', 'pattern', 'routing', 'rung-up'}))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Proposals as append-only JSON lines: each line a full snapshot; the last one per id wins.

Safe for several writers on one machine: each add or decision reads, checks and appends
under an exclusive lock, and ids are random. The gate fails closed: approving or rejecting
needs a person the store’s `approvers` map names for the proposal’s layer (`*` for the
rest; one name or a list; names compared without case or extra spaces), or `may_decide`
when a host injects its own rule (`may_decide(by, proposal, status) -> bool`).
`overriders` may decide in an approver’s place, with a reason that is kept.

```pycon
>>> import tempfile, os
>>> store = ProposalStore(os.path.join(tempfile.mkdtemp(), "p.jsonl"), approvers={"*": "Ana"})
>>> p = store.add(Proposal("content", "dates", "core", "Check every date against the trip's span."))
>>> store.decide(p.id, "approved", by=" ana ").status
'approved'
>>> store.pending()
[]
```

#### MOVES *= {'approved': {'applied', 'withdrawn'}, 'proposed': {'approved', 'rejected', 'withdrawn'}}*

a person decides a proposal; only an approved one is applied.

* **Type:**
  The moves a decision may make

#### add(p)

Record a new proposal (status `proposed`), asked of its layer’s approvers.

* **Return type:**
  [`Proposal`](#opsward.triage.Proposal)

#### approvers_for(layer)

The people the map names for `layer` (else for `*`).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### decide(pid, status, `*`, by, reason='', applied_in='', override=False)

Record a person’s decision (or that an approved change was applied, and where).

Only the moves in [`MOVES`](#opsward.triage.ProposalStore.MOVES) are allowed. Approving or rejecting needs `by` to be
one of the layer’s approvers (or allowed by `may_decide`); with `override`, one of
`overriders`, with a `reason` that is kept. With no approver for the layer, nobody
may approve: the gate fails closed. `applied` needs `applied_in` (a PR, a commit, a
version); anyone who applied it may record it.

* **Return type:**
  [`Proposal`](#opsward.triage.Proposal)

#### pending()

Proposals waiting on a decision.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Proposal`](#opsward.triage.Proposal)]

#### skipped

unreadable lines met by the last read

### *class* opsward.triage.Root(path, layer='core')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An instruction root: a folder of skills or one instruction file, and its layer.

#### *classmethod* parse(spec)

`"path"` or `"path:layer"` (or a Root, returned as is).

```pycon
>>> Root.parse("~/skills:acme").layer
'acme'
>>> Root.parse("/a/b").layer
'core'
```

* **Return type:**
  [`Root`](#opsward.triage.Root)

### *class* opsward.triage.RuleHit(owner, layer, text, source, share, score, rule_id=None, overrides=(), overridden_by=list(), core=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A rule found for a query: where it is, how much of the query it holds, its layer links.

### *class* opsward.triage.Verdict(verdict, owner, layer, owner_share, rule, loaded, candidates, proposal_kind, proposal)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Where a noted problem sits on the ladder, the evidence, and what to propose.

### opsward.triage.coverage(notes, `*`, roots=None, \*\*triage_kwargs)

Triage every note and summarise: verdict counts, owners hit, the notes nothing covers.

The summary carries note ids, never note text: a note may quote a client.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.triage.default_roots()

The user’s skills and `CLAUDE.md` (layer `core`), the project’s (layer `project`).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Root`](#opsward.triage.Root)]

### opsward.triage.file_owner(path)

The owner name `toolery.rules` gives an instruction file that is not a skill: `parent/name`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.triage.find_rules(query, `*`, roots=None, cards=None, limit=5, search=None, min_share=0.0, idf=None, link_cards=None)

The rules about `query` across `roots` (or prebuilt rule `cards`), best first.

Each hit carries its owner, layer, `file:line`, matched share and, across layers,
the specialisations that override it (`overridden_by`) or the core it specialises
(`core`, with the overridden `overrides` rule ID). `idf` weighs the query’s words
(default: over `cards`); pass a wider corpus’s to compare shares across calls, and
`link_cards` (default `cards`) to find the overrides among more cards than are searched.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`RuleHit`](#opsward.triage.RuleHit)]

### opsward.triage.idf_table(cards, `*`, tokenize=None, unseen=0.5)

An IDF function over `cards`’ texts.

A word no card contains gets `unseen` times the IDF of a word only one card contains:
it still counts (a subject the instructions never mention is a coverage signal), but
less than a word that tells the instructions apart.

```pycon
>>> from toolery import Card
>>> idf = idf_table([Card("a", "rule", "x", "dates"), Card("b", "rule", "y", "maps")])
>>> idf("dat") == idf("map") > idf("zebra") > 0
True
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`float`](https://docs.python.org/3/builtins/functions.html#float)]

### opsward.triage.layer_of(target, roots)

The layer of the root that holds skill or file `target` (None when no root holds it).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### opsward.triage.load_settings(path=None)

A host’s triage settings (YAML or JSON): `roots` (`[{path, layer}]` or `"path:layer"`),
`approvers` (layer -> who decides; `*` for the rest), `proposals` (the store’s path),
`thresholds` (`owner`, `rule`), `notes` (feedback sources, for the host’s own use).

Default file: `$OPSWARD_TRIAGE_SETTINGS`, else `~/.config/opsward/triage.yaml`; none is fine.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.triage.loaded_skills(records)

The skills a Claude Code transcript loaded: by the Skill tool, or by reading a SKILL.md.

```pycon
>>> rec = {"type": "assistant", "message": {"content": [
...     {"type": "tool_use", "name": "Skill", "input": {"skill": "plugin:dates"}},
...     {"type": "tool_use", "name": "Read", "input": {"file_path": "/s/skills/maps/SKILL.md"}}]}}
>>> sorted(loaded_skills([rec]))
['dates', 'maps', 'plugin:dates']
```

* **Return type:**
  [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.triage.overlap(`*`, roots=None, skills=None, min_share=0.5)

Skill pairs whose descriptions share at least `min_share` of their subject words
(IDF-weighted, the smaller description’s view): candidates for routing confusion.

A specialisation and the core it declares are expected to overlap and are skipped.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### opsward.triage.owner_ranker(rules, skills, \*, key=<function \_named>)

A function of a note giving `(*owner, share)` per owner, best first, for many notes
over the same cards. `key(card)` is the owner a card belongs to (default `(name, layer)`).

An owner’s share is the larger of its description’s share of the note’s words and its
best single rule’s share: never the share of its whole body, which a long file wins on
any subject. Ties go to the owner whose description and best rule together hold more,
then to the core layer: a note that does not name the client is a core subject first.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)]]

### opsward.triage.read_notes(path, `*`, text_field='text', recursive=False)

Notes from a JSON-lines file (one object per line, its text under `text_field`), a
JSON file (one object, or a list of them), or a folder of such files (`*.jsonl`,
`*.json`; `recursive` for subfolders). Each note keeps its fields; `id` defaults to
the file and line. Lines that are not JSON objects with text are skipped.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### opsward.triage.read_transcript(path)

The JSON records of a Claude Code transcript file (bad lines skipped).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### opsward.triage.roots_from_settings(settings)

The settings’ `roots` as [`Root`](#opsward.triage.Root) s (default roots when there are none).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Root`](#opsward.triage.Root)]

### opsward.triage.roots_of(specs, `*`, missing='raise')

Parse root specs. A root that does not exist raises (`missing="raise"`): a moved
skills folder must not quietly turn every verdict into `coverage`. `"drop"` skips it.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Root`](#opsward.triage.Root)]

### opsward.triage.rule_cards(roots)

The rule cards of every root (`toolery.rules`), each tagged with its root’s layer.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### opsward.triage.share(weights, present)

The weighted share of `weights`’ words found in `present`.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### opsward.triage.skill_cards(roots)

One description-level card per skill (folder roots) or per file (file roots), with layer.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### opsward.triage.triage(note, `*`, roots=None, rules=None, skills=None, loaded=None, owner_share=0.4, rule_share=0.5, search=None, candidates=5)

Place one noted problem on the verdict ladder (see the module docstring).

`loaded` is the set of skill names the session that made the mistake had loaded (from
its transcript: [`loaded_skills()`](#opsward.triage.loaded_skills)), or `None` when unknown; a file root (a
`CLAUDE.md`) counts as loaded whenever `loaded` is given, since it is always in context. Owners are ranked by the
matched share of the note’s words held by its description or by its best single rule;
the rule is the best rule of the top owner by the same measure.

* **Return type:**
  [`Verdict`](#opsward.triage.Verdict)
