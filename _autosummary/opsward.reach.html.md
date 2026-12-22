# opsward.reach

Which user-level skills a session can get to from what it always sees, and which nothing names.

Claude Code lists the installed skills to every session, but a large library does not fit: many
are listed by name only (`skillOverrides` in `settings.json`). Such a skill is used when
something the session reads names it: the user’s `CLAUDE.md`, an agent’s description, or a skill
loaded on the way (a router). One that nothing names is installed and, in practice, unreachable.
[`reach()`](#opsward.reach.reach) follows the mentions and says how far each skill is; [`render()`](#opsward.reach.render) prints it.

- **0 hops**: listed with its description, so a session can choose it by itself.
- **1 hop**: named in what every session sees (the home’s `CLAUDE.md` with its `@imports`,
  its `rules/` that are not bound to some paths), in the definition of an agent, or in the files of a skill at 0 hops.
- **n + 1 hops**: named in the files of a skill at n hops (its `SKILL.md` and other `.md`).
- **Unreachable**: none of these. `unnamed` are the skills that none of the files above
  name, whoever can load them.

What counts as naming a skill is [`mentions()`](#opsward.reach.mentions). A skill that is bound to some `paths` is
counted as any other, though it is listed only once a session works on such a file. What a session is told by hooks, plugins or the
person typing is not seen. **Never loaded** has one definition in opsward,
[`opsward.weekly.skill_use()`](opsward.weekly.html.md#opsward.weekly.skill_use): neither the Skill tool nor a read of its `SKILL.md` loaded it,
in the sessions of the last `days` of this home. `reach(days=30)` and `opsward weekly` give
the same list for the same home and days.

Report-only: nothing is written.

### Module Attributes

| [`LISTED`](#opsward.reach.LISTED)              | How a skill stands in the listing every session gets.                      |
|----------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`NAME_ONLY`](#opsward.reach.NAME_ONLY)           | How a skill stands in the listing every session gets.                      |
| [`HIDDEN`](#opsward.reach.HIDDEN)              | How a skill stands in the listing every session gets.                      |
| [`OFF`](#opsward.reach.OFF)                 | How a skill stands in the listing every session gets.                      |
| [`OVERRIDES`](#opsward.reach.OVERRIDES)           | What a `skillOverrides` value makes of it (Claude Code's own four values). |
| [`HOME_SETTINGS`](#opsward.reach.HOME_SETTINGS)       | Where a home, and a project, set `skillOverrides`; the last one wins.      |
| [`AGENTS_INSTRUCTIONS`](#opsward.reach.AGENTS_INSTRUCTIONS) | What stands in for them in a project that has none.                        |
| [`IMPORT_DEPTH`](#opsward.reach.IMPORT_DEPTH)        | How deep Claude Code follows `@path` imports.                              |

### Functions

| [`mentions`](#opsward.reach.mentions)(names)                           | A function from a text to the skills of *names* it names.                                       |
|--------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| [`reach`](#opsward.reach.reach)(\*projects[, home, days, sessions]) | How far each skill of `<home>/skills` is from what every session sees.                          |
| [`render`](#opsward.reach.render)(result)                            | The report as a short markdown page.                                                            |
| [`skill_overrides`](#opsward.reach.skill_overrides)(folder, \*[, files])      | `{skill: value}` of `skillOverrides` in the settings *files* of a folder, the last one winning. |

### opsward.reach.AGENTS_INSTRUCTIONS *= ('AGENTS.md', '.claude/AGENTS.md')*

What stands in for them in a project that has none.

### opsward.reach.HIDDEN *= 'hidden'*

How a skill stands in the listing every session gets.

### opsward.reach.HOME_SETTINGS *= ('settings.json',)*

Where a home, and a project, set `skillOverrides`; the last one wins.

### opsward.reach.IMPORT_DEPTH *= 4*

How deep Claude Code follows `@path` imports.

### opsward.reach.LISTED *= 'listed'*

How a skill stands in the listing every session gets.

### opsward.reach.NAME_ONLY *= 'name-only'*

How a skill stands in the listing every session gets.

### opsward.reach.OFF *= 'off'*

How a skill stands in the listing every session gets.

### opsward.reach.OVERRIDES *= {'name-only': 'name-only', 'off': 'off', 'on': 'listed', 'user-invocable-only': 'hidden'}*

What a `skillOverrides` value makes of it (Claude Code’s own four values).

### opsward.reach.mentions(names)

A function from a text to the skills of *names* it names.

Always counted: a path (`skills/<name>`, `<name>/SKILL.md`). A name of several words
(`landing-a-branch`) counts wherever it stands alone. A one-word name is often an ordinary
word (`audio`, `run`), so it counts only when written as a name: in backticks, bold or
double brackets, as a command (`/audio`), or beside the word “skill”.

Never counted: a plugin’s skill (`plugin:audio`), and a word of a file name, a URL’s
query or a longer path.

```pycon
>>> named = mentions(["audio", "do-research", "run"])
>>> sorted(named("Read `audio` first, then do-research; the run took an hour."))
['audio', 'do-research']
>>> sorted(named("The run skill; see ~/.claude/skills/audio/SKILL.md."))
['audio', 'run']
>>> sorted(named("my-do-research-notes, src/audio/x.py, /runs, p:audio, do-research.py"))
[]
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### opsward.reach.reach(\*projects, home=None, days=None, sessions=None)

How far each skill of `<home>/skills` is from what every session sees.

`projects`: folders whose own `CLAUDE.md` (else `AGENTS.md`), rules, agents and
settings a session started there gets too;
`by_project` lists what each of them makes `nearer`, or `farther` (`None`:
unreachable there). `days` also reads this
home’s transcripts of that many days, for `never_loaded` (the definition of
[`opsward.weekly.skill_use()`](opsward.weekly.html.md#opsward.weekly.skill_use)); `sessions` gives them instead.

A skill that is off, or only for the user to call (`hidden`), is counted by itself: a
session cannot load it, whoever names it.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.reach.render(result)

The report as a short markdown page.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.reach.skill_overrides(folder, `*`, files=('settings.json',))

`{skill: value}` of `skillOverrides` in the settings *files* of a folder, the last
one winning.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
