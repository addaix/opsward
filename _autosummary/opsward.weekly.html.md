# opsward.weekly

The weekly look: the agent setup’s five numbers, against last week, and one proposed change.

The `setup-self-improvement` loop asks for one improvement a week, chosen from five numbers
and passed through a human gate. This module prints the numbers; the user picks the change.
It only reads, and the only thing it writes is its own history (one JSON file per run).

The five numbers, over the last `days` (30 by default), each a share whose good side is up:

1. **Search before write**: of the new source files an agent wrote, the share written after
   the session had searched what the fleet already has (an Explore or prior-art agent, a search skill
   such as `fleet-protocol`, or `ir`/`projreg`/`priv find`/`gh search` in Bash).
   Local greps are counted beside it as context: agents run them in nearly every session.
   A file counts as new when the session writes it without having read or edited it first.
2. **Installed skills used**: the share of installed skills a session loaded, by the Skill
   tool or by reading its SKILL.md (with the count per skill and per way). Never-invoked skills are candidates for name-only or
   deletion, not for a longer description.
3. **CLAUDE.md before edit**: of the packages a session edited, the share whose nearest
   `CLAUDE.md` the session had loaded first (it started or sits in the package, read the
   file, or opened another file there from a folder above: [`package_first_edits()`](#opsward.weekly.package_first_edits)).
4. **Component issues resolved**: of the issues titled `Component: ...` the owner filed in the
   window and at least a week old, the share since closed. How many are filed a week is its guard,
   not the number: more of them can mean more gaps or better reporting. Beside it,
   [`components_reused()`](#opsward.weekly.components_reused): of those closed as completed, for how many a later use could
   > be checked, and how many of these a later session used.
5. **Corrections that held**: of the folders with a write-back at least a week old, the share where
   no correction was prompted again ([`corrections_held()`](#opsward.weekly.corrections_held)), from the fix-at-source hook’s event
   log. The share of corrections written back ([`corrections()`](#opsward.weekly.corrections): `writeback-seen` events over
   the triggers that can be written back, [`resolvable()`](#opsward.weekly.resolvable)) is its guard.

Each number is paired with a **guard**: the figure that moves when the number is gamed
(`GUARDS`). The page shows them beside the numbers, and the scheduled job
([`opsward.scheduled`](opsward.scheduled.html.md#module-opsward.scheduled)) reports them in the standing issue.

Only metadata is read: tool names, file paths, skill names, timestamps, and Bash command text,
matched and never stored. Never prompt or file text. Every source is a keyword argument (`sessions`, `skills_dirs`, `search`,
`events`, `history`), so a caller or a test can point it elsewhere.

```pycon
>>> NUMBERS[0].key, {n.better for n in NUMBERS}
('search_before_write', {'higher'})
```

### Module Attributes

| [`SEARCH_AGENTS`](#opsward.weekly.SEARCH_AGENTS)         | an Explore agent, a search skill, or a fleet search command at the start of a Bash command (not after a pipe).                                                      |
|------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`LOCAL_SEARCH_TOOLS`](#opsward.weekly.LOCAL_SEARCH_TOOLS)    | Grep and Glob, or rg/grep/find/fd starting a Bash command.                                                                                                          |
| [`WEAK`](#opsward.weekly.WEAK)                  | The `strength` the fix-at-source hook gives a `trigger-prompt` that never arms its Stop check (a standing-instruction phrasing): no `writeback-seen` can follow it. |
| [`STRONG`](#opsward.weekly.STRONG)                | a write-back can follow it.                                                                                                                                         |
| [`CORRECTIONS_BASIS`](#opsward.weekly.CORRECTIONS_BASIS)     | How [`corrections()`](#opsward.weekly.corrections) counts its triggers.                                                                             |
| [`MIXED_BASIS`](#opsward.weekly.MIXED_BASIS)           | some of them were weak, so its ratio is compared with no other window's (#126).                                                                                     |
| [`Session`](#opsward.weekly.Session)               | `(session_id, records)`.                                                                                                                                            |
| [`ASK_NOTHING`](#opsward.weekly.ASK_NOTHING)           | Commands that set up a session and ask nothing of it.                                                                                                               |
| [`MAX_PAGES`](#opsward.weekly.MAX_PAGES)             | past it, the list says it was cut.                                                                                                                                  |
| [`SCRATCH`](#opsward.weekly.SCRATCH)               | A file under one of these folders is thrown away, not kept.                                                                                                         |
| [`CENSUS_THRESHOLD`](#opsward.weekly.CENSUS_THRESHOLD)      | A session that reads this many distinct SKILL.md files is an audit or census, not a use.                                                                            |
| [`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) | a recent one has had no time to recur.                                                                                                                              |
| [`BUILDER_SPAN`](#opsward.weekly.BUILDER_SPAN)          | its calls before then are not a reuse, its later ones are.                                                                                                          |
| [`MIN_TRACEABLE`](#opsward.weekly.MIN_TRACEABLE)         | Under this many components that can be traced, [`components_reused()`](#opsward.weekly.components_reused) gives no ratio.                                 |
| [`OPENING_SECONDS`](#opsward.weekly.OPENING_SECONDS)       | How far a prompt's time in the hook's log may be from its time in the transcript.                                                                                   |
| [`Call`](#opsward.weekly.Call)                  | One tool call, parsed once: `(moment, cwd, name, args, segments, code)`.                                                                                            |

### Functions

| [`all_homes`](#opsward.weekly.all_homes)()                                        | Every Claude home astern knows on this machine (its accounts, and the mirrors of other machines'), through astern, an optional dependency imported only here.                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`astern_counts`](#opsward.weekly.astern_counts)([store, lens])                       | A counts provider that reads astern's `tooling` findings instead of the transcripts.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| [`claude_md_before_edit`](#opsward.weekly.claude_md_before_edit)(sessions, \*[, ...])         | Number 3: (session, package) pairs whose nearest `CLAUDE.md` was loaded before the first edit.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| [`comparable`](#opsward.weekly.comparable)(previous[, current])                    | `previous` (a stored result) without what it counted on another basis (#117, #126).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`component_handles`](#opsward.weekly.component_handles)(added)                           | How a later call would show it uses a component, from the files its pull request added (tests and hidden folders left out, but for `.claude/skills`), in two kinds.                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`component_issues`](#opsward.weekly.component_issues)(\*, days, now[, search])          | `Component:` issues filed in the window, and per week: the guard of number 4.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| [`component_issues_acted_on`](#opsward.weekly.component_issues_acted_on)(\*, days, now[, search]) | Number 4: of the `Component:` issues filed in the window and at least [`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share since closed (completed, or closed as a duplicate or not planned because the component already existed).                                                                                                                                                                                                                                                                                                                                                                      |
| [`components_reused`](#opsward.weekly.components_reused)(\*, days, now, sessions[, ...])  | Beside number 4: of the `Component:` issues closed as completed between `days` and [`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) ago, how many a later session used: a tool call made after the close, in a session (with its subagents) ran or imported what the closing pull request added, or loaded the skill it added ([`component_handles()`](#opsward.weekly.component_handles); a script only from its own repository, a SKILL.md only through it or an installed skills folder, and only read; read from Bash commands, Skill calls and SKILL.md reads in the transcripts of the homes read). |
| [`corrections`](#opsward.weekly.corrections)(events, \*, days, now)                 | Guard of number 5: corrections written back (`writeback-seen`) over the triggers a write-back can resolve ([`resolvable()`](#opsward.weekly.resolvable)), in the window.                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| [`corrections_basis`](#opsward.weekly.corrections_basis)(result)                          | The basis `result`'s corrections were counted on; a window with unrated prompts is [`MIXED_BASIS`](#opsward.weekly.MIXED_BASIS) whatever its label says (#121's records said `resolvable` for it).                                                                                                                                                                                                                                                                                                                                                                                                                        |
| [`corrections_held`](#opsward.weekly.corrections_held)(events, \*, days, now[, opened])  | Number 5: of the folders with a write-back at least [`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share where no correction was prompted again ([`corrections_recurred()`](#opsward.weekly.corrections_recurred)).                                                                                                                                                                                                                                                                                                                                                                               |
| [`corrections_recurred`](#opsward.weekly.corrections_recurred)(events, \*, days, now)        | What number 5 counts: of the folders (`cwd`) whose first write-back in the window is at least [`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share where the user *prompted a correction* (a `trigger-prompt` that [`resolvable()`](#opsward.weekly.resolvable) counts) again afterwards.                                                                                                                                                                                                                                                                                               |
| [`gh_closed_components`](#opsward.weekly.gh_closed_components)(\*, since, until[, ...])      | The `gh` user's `title` issues closed as completed between `since` and `until` (dates): `{url, closed_at, added}`, where `added` lists the files the closing pull request added, or is `None` when no pull request closed it (a commit, or by hand).                                                                                                                                                                                                                                                                                                                                                                                      |
| [`gh_component_issues`](#opsward.weekly.gh_component_issues)(\*, since[, title, ...])       | How many issues the `gh` user filed since `since` (a date) whose title has `title`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`guard_values`](#opsward.weekly.guard_values)(result[, previous])                   | Each guard's value in `result` (`None` when it cannot be computed), by guard key.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| [`installed_skills`](#opsward.weekly.installed_skills)(dirs)                             | Skill names: the folders holding a `SKILL.md` directly under each of `dirs`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| [`is_headless`](#opsward.weekly.is_headless)(records)                               | Whether a program started the session (`claude -p`, the SDK), not a person or another session: an exam, an eval or a job that starts hundreds of short runs would otherwise decide the week's numbers.                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| [`new_source_files`](#opsward.weekly.new_source_files)(records, \*[, suffixes, kind_of]) | Each new source file one session writes: `(the Write, after a fleet search, after any search)`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| [`opened_at`](#opsward.weekly.opened_at)(sessions)                                | When each session's first prompt came (UTC), for the sessions of [`transcripts()`](#opsward.weekly.transcripts), whose reader marks it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| [`package_first_edits`](#opsward.weekly.package_first_edits)(records, \*, root_of)          | The first edit one session makes in each package: `(the edit, the package's folder, its CLAUDE.md was loaded before)`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| [`propose`](#opsward.weekly.propose)(result, previous)                          | One target condition: the number that got worse the most since last time.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| [`read_events`](#opsward.weekly.read_events)([path])                                | The fix-at-source hook's events (`$FIX_AT_SOURCE_LOG`, else its default path).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| [`render`](#opsward.weekly.render)(result)                                     | The weekly look as a markdown page: the numbers, the change since last time, one proposal.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| [`resolvable`](#opsward.weekly.resolvable)(event)                                  | Whether a fix-at-source event is a trigger a write-back can resolve: a fix commit, or a prompt that armed the hook's Stop check.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| [`search_before_write`](#opsward.weekly.search_before_write)(sessions, \*[, suffixes])      | Number 1: new source files written after a fleet search, over all new source files.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`skill_use`](#opsward.weekly.skill_use)(sessions, \*, installed[, ...])          | Number 2: how each skill was loaded, and the installed skills no session loaded at all.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| [`subagent_transcripts`](#opsward.weekly.subagent_transcripts)([home, days])                 | The subagents' transcripts under `home` (`projects/<project>/<session>/subagents/*.jsonl`) modified within `days`, each as `(parent session id, records)`; read apart from [`transcripts()`](#opsward.weekly.transcripts), so the other numbers keep counting the main transcripts alone.                                                                                                                                                                                                                                                                                                                                 |
| [`timed_tool_uses`](#opsward.weekly.timed_tool_uses)(records)                           | Every tool call in a transcript, in order, with its time and id (`""` when absent).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`tool_uses`](#opsward.weekly.tool_uses)(records)                                 | `(cwd, tool name, input)` for every tool call in a transcript, in order.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| [`transcript_counts`](#opsward.weekly.transcript_counts)(sessions, \*[, ...])             | The default counts provider: one pass over the transcripts' tool calls.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| [`transcripts`](#opsward.weekly.transcripts)([home, days])                          | Top-level Claude Code transcripts under `home` (default `~/.claude`) modified within `days`, as `(session_id, records)`; a session found twice is read once.                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| [`weekly`](#opsward.weekly.weekly)(\*[, days, home, homes, sessions, ...])     | The five numbers over the last `days`, last time's values, and one proposed change.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |

### Classes

| [`Guard`](#opsward.weekly.Guard)(number, key, label, field, better, ...)   | The figure that catches one number being gamed: where it is in the result, which way is healthy.              |
|--------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------|
| [`Listed`](#opsward.weekly.Listed)([iterable])                              | A list that says whether its source cut it short (more issues, or a pull request's files, than were read).    |
| [`Number`](#opsward.weekly.Number)(key, label, field, better, target)       | One of the five: where its value is in the result, which way is better, and the change it suggests.           |
| [`SkillCounts`](#opsward.weekly.SkillCounts)(invoked, read[, census_sessions])   | What a counts provider returns: Skill-tool calls per skill, sessions that read each SKILL.md, audit sessions. |
| [`Use`](#opsward.weekly.Use)(ts, id, cwd, name, args)                    | One tool call: when (ISO, UTC), its id, the session's cwd, the tool, its input.                               |

### opsward.weekly.ASK_NOTHING *= frozenset({'clear', 'compact', 'config', 'context', 'cost', 'effort', 'exit', 'fast', 'help', 'hooks', 'ide', 'login', 'logout', 'mcp', 'memory', 'model', 'permissions', 'plugin', 'remote-control', 'rename', 'resume', 'status', 'statusline', 'theme', 'usage', 'vim'})*

Commands that set up a session and ask nothing of it. Any other command is a prompt.

### opsward.weekly.BUILDER_SPAN *= datetime.timedelta(days=1)*

its calls before
then are not a reuse, its later ones are.

* **Type:**
  How long after the close the session that built a component is still finishing it

### opsward.weekly.CENSUS_THRESHOLD *= 20*

A session that reads this many distinct SKILL.md files is an audit or census, not a use.

### opsward.weekly.CORRECTIONS_BASIS *= 'resolvable'*

How [`corrections()`](#opsward.weekly.corrections) counts its triggers. A past result without it counted every prompt,
so its values are not compared with this one ([`comparable()`](#opsward.weekly.comparable)).

### opsward.weekly.Call

One tool call, parsed once: `(moment, cwd, name, args, segments, code)`.

### *class* opsward.weekly.Guard(number, key, label, field, better, gamed_by)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The figure that catches one number being gamed: where it is in the result, which way is healthy.

### opsward.weekly.LOCAL_SEARCH_TOOLS *= ('Grep', 'Glob')*

Grep and Glob, or rg/grep/find/fd starting a Bash command. Agents do this
in nearly every session, so it is reported as context, not as the number.

* **Type:**
  A local search

### *class* opsward.weekly.Listed(iterable=(), `/`)

Bases: [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

A list that says whether its source cut it short (more issues, or a pull request’s files, than were read).

### opsward.weekly.MAX_PAGES *= 20*

past it, the list says it was cut.

* **Type:**
  The most pages read for one search or one pull request’s files

### opsward.weekly.MIN_TRACEABLE *= 5*

Under this many components that can be traced, [`components_reused()`](#opsward.weekly.components_reused) gives no ratio.

### opsward.weekly.MIXED_BASIS *= 'mixed'*

some
of them were weak, so its ratio is compared with no other window’s (#126).

* **Type:**
  The basis of a window that still holds prompts logged before the hook rated strength

### *class* opsward.weekly.Number(key, label, field, better, target)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One of the five: where its value is in the result, which way is better, and the change it suggests.

### opsward.weekly.OPENING_SECONDS *= 5*

How far a prompt’s time in the hook’s log may be from its time in the transcript.

### opsward.weekly.RECURRENCE_AFTER_DAYS *= 7*

a recent one has had no time to recur.

* **Type:**
  A write-back is judged only when it is this old

### opsward.weekly.SCRATCH *= re.compile('(^|[\\\\\\\\/])(tmp|temp|scratch|scratchpad)[\\\\\\\\/]|[\\\\\\\\/]var[\\\\\\\\/]folders[\\\\\\\\/]', re.IGNORECASE)*

A file under one of these folders is thrown away, not kept.

### opsward.weekly.SEARCH_AGENTS *= ('Explore', 'prior-art', 'pkg-gate', 'fleet-navigator', 'navigator')*

an Explore agent, a
search skill, or a fleet search command at the start of a Bash command (not after a pipe).

* **Type:**
  A search of what the fleet already has (the fleet-protocol meaning)

### opsward.weekly.STRONG *= 'strong'*

a write-back can follow it.

* **Type:**
  The `strength` of a `trigger-prompt` that arms the hook’s Stop check

### opsward.weekly.Session

`(session_id, records)`.

* **Type:**
  One transcript

alias of [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### *class* opsward.weekly.SkillCounts(invoked, read, census_sessions=0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a counts provider returns: Skill-tool calls per skill, sessions that read each SKILL.md, audit sessions.

### *class* opsward.weekly.Use(ts, id, cwd, name, args)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One tool call: when (ISO, UTC), its id, the session’s cwd, the tool, its input.

### opsward.weekly.WEAK *= 'weak'*

The `strength` the fix-at-source hook gives a `trigger-prompt` that never arms its Stop
check (a standing-instruction phrasing): no `writeback-seen` can follow it.

### opsward.weekly.all_homes()

Every Claude home astern knows on this machine (its accounts, and the mirrors of other machines’),
through astern, an optional dependency imported only here.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### opsward.weekly.astern_counts(store=None, `*`, lens='tooling')

A counts provider that reads astern’s `tooling` findings instead of the transcripts.

Only the sessions in the window are counted (astern keys findings `<lens>/<session id>`).
astern’s `tooling` lens counts Skill-tool calls; it does not see a SKILL.md opened with
Read or `cat`, so `read` is empty and a setup that reads skills by path looks less used
than the transcript pass says (compare before switching the default, #100). `store` is an
astern store, a directory, or None for astern’s default; astern is imported only here, so
opsward does not depend on it.

```pycon
>>> class S:  # a stand-in store
...     findings = {"tooling/s1": [{"evidence": {"skills": {"p:a": 2}}}]}
>>> c = astern_counts(S())([("s1", []), ("s2", [])])
>>> dict(c.invoked), dict(c.read)
({'a': 2}, {})
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]], [`SkillCounts`](#opsward.weekly.SkillCounts)]

### opsward.weekly.claude_md_before_edit(sessions, `*`, is_file=None, stop='~')

Number 3: (session, package) pairs whose nearest `CLAUDE.md` was loaded before the first edit.

Loaded as [`package_first_edits()`](#opsward.weekly.package_first_edits) says. `stop` is where the search for a `CLAUDE.md`
ends (default: home).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.comparable(previous, current=None)

`previous` (a stored result) without what it counted on another basis (#117, #126).

The two corrections shares ([`corrections_held()`](#opsward.weekly.corrections_held) and its guard) are compared only between two
windows on [`CORRECTIONS_BASIS`](#opsward.weekly.CORRECTIONS_BASIS): they are left out when `previous` is not (an older version,
or a [`MIXED_BASIS`](#opsward.weekly.MIXED_BASIS) window), or `current` (this run’s result) is not. The value
the scheduled job last reported is kept whenever `previous` says its basis (resolvable
or mixed), so the same ratio is not posted again each week a window stays mixed, nor when
it turns resolvable (for the same events, unrated prompts only add to the denominator,
so a mixed ratio is never above the resolvable one); a basis that flips back and forth
is posted again only below what the last run held it to. It is left out only for a record from before the
basis was recorded. `current` `None` stands for a
run on [`CORRECTIONS_BASIS`](#opsward.weekly.CORRECTIONS_BASIS). A record of a version whose skill number was the share
*never* invoked, whose component number was a count per week, whose search number counted scratch files,
or whose CLAUDE.md number did not count a nested one loaded by a file call, loses that number too.

```pycon
>>> comparable({"numbers": {"corrections": 0.2, "x": 1}, "reported": {"corrections": 0.2}})
{'numbers': {'x': 1}, 'reported': {}}
>>> clean = {"corrections": {"basis": CORRECTIONS_BASIS}, "numbers": {"corrections": 0.2}}
>>> comparable(clean)["numbers"]
{'corrections': 0.2}
>>> comparable(clean, {"corrections": {"basis": MIXED_BASIS}})["numbers"]
{}
>>> mixed = {"corrections": {"basis": MIXED_BASIS}, "numbers": {"corrections": 0.2},
...          "reported": {"corrections": 0.2}}
>>> kept = comparable(mixed, {"corrections": {"basis": MIXED_BASIS}})
>>> kept["numbers"], kept["reported"]
({}, {'corrections': 0.2})
>>> comparable(mixed)["reported"]  # then a resolvable run: same 0.2, not news again
{'corrections': 0.2}
```

* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### opsward.weekly.component_handles(added)

How a later call would show it uses a component, from the files its pull request added
(tests and hidden folders left out, but for `.claude/skills`), in two kinds.

`commands` and `skills`: what is only used by a command or a skill load, so a miss means unused:
a script in a top-level `scripts/`, `bin/` or `tools/` folder, or any `.sh` in a folder, run
by its interpreter or directly, always named with its folder (`scripts/run.sh`; a bare `run.sh`
only after `cd` into that folder, or from a call made in it); a new `skills/<name>/SKILL.md`.
`words`: plain names one of which a command must hold to use any of them (a cheap look first).
`imports`: what is mostly used from code, so a match means used and a miss says nothing: a new
Python module or package imported or run with `-m` in a command’s code (`python -c`, a Python
heredoc), or its package’s CLI verb `<package> <module>`.

```pycon
>>> h = component_handles(["src/pkg/tool.py", "tests/test_tool.py", "skills/use-it/SKILL.md", "scripts/go.sh"])
>>> h["skills"], len(h["commands"]), len(h["imports"]) > 0
(['use-it'], 1, True)
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### opsward.weekly.component_issues(\*, days, now, search=<function gh_component_issues>)

`Component:` issues filed in the window, and per week: the guard of number 4.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.component_issues_acted_on(\*, days, now, search=<function gh_component_issues>)

Number 4: of the `Component:` issues filed in the window and at least
[`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share since closed (completed, or closed as a
duplicate or not planned because the component already existed).

`search` must take `state` and `until` as [`gh_component_issues()`](#opsward.weekly.gh_component_issues) does.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.components_reused(\*, days, now, sessions, closed=<function gh_closed_components>, builder_span=datetime.timedelta(days=1), min_traceable=5)

Beside number 4: of the `Component:` issues closed as completed between `days` and
[`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) ago, how many a later session used: a tool call made after the close, in
a session (with its subagents) ran or imported what the closing pull request added, or loaded the skill
it added ([`component_handles()`](#opsward.weekly.component_handles); a script only from its own repository, a SKILL.md only through it or
an installed skills folder, and only read; read from Bash commands, Skill calls and SKILL.md reads in the
transcripts of the homes read). The session that wrote the component’s files before the close built it:
its calls count only from `builder_span` after the close. `sessions` may be a function of no argument, called only when
some component closed.

A component counts as unused only when all it added is used by commands or skill loads (scripts,
skills, no module) and no call used it. So an unused one may have been used where the look does not
read. The rest cannot be told: closed by a commit or by hand, adding nothing a command names, or adding
a module no command showed in use (its imports are written in files, which are not read). Each
traceable component carries `days_since_close`, and `untraced` lists the others.

`ratio` is `reused / traceable`, `None` under `min_traceable` of them, and `traced_share` is
`traceable / closed_completed`. The ratio can read high: a component that adds a module is traceable only
once a use was seen, so an unused one lowers `traced_share` and not the ratio.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.corrections(events, `*`, days, now)

Guard of number 5: corrections written back (`writeback-seen`) over the triggers a write-back
can resolve ([`resolvable()`](#opsward.weekly.resolvable)), in the window. `weak` counts the prompts left out,
`unknown_strength` the others left out (a strength the hook does not write, or one it
says did not arm its Stop check), `unrated` the prompts with neither a strength nor
`armed` (logged before the hook rated strength: counted, which makes `basis`
[`MIXED_BASIS`](#opsward.weekly.MIXED_BASIS)), and
`surplus` the write-backs beyond the triggers, which the ratio leaves out.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.corrections_basis(result)

The basis `result`’s corrections were counted on; a window with unrated prompts is
[`MIXED_BASIS`](#opsward.weekly.MIXED_BASIS) whatever its label says (#121’s records said `resolvable` for it).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### opsward.weekly.corrections_held(events, `*`, days, now, opened=None)

Number 5: of the folders with a write-back at least [`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the
share where no correction was prompted again ([`corrections_recurred()`](#opsward.weekly.corrections_recurred)).

A prompt that opens its session is not a correction given again: it is the task, most often
a brief that says “fix it at the source”. It is left out when `opened` ([`opened_at()`](#opsward.weekly.opened_at))
knows when the session’s first prompt came; `opening_prompts` counts those that came after a write-back. The price: a
session opened with a repeated correction is not seen either, and a session of a Claude home
that is not read keeps its opening prompt. `again_for_certain` leaves out the
prompts logged before the hook rated strength, which may be weak ones: in a
[`MIXED_BASIS`](#opsward.weekly.MIXED_BASIS) window the true share is between the two.

**This is the measure of repeated corrections** (opsward#118), because it needs the log alone and
has a value for every week with enough folders. It is approximate: a folder is not a rule, so two unrelated corrections
in one folder count as one that came again. `astern corrections` is the reading behind it: it
groups the typed prompts by subject and dates the rule that covers each, so it says *which*
rule came back, not how often that happens. When they disagree, this number says that
something moved and that one says what.

```pycon
>>> ev = [{"ts": "2026-11-01T10:00:00", "event": "writeback-seen", "cwd": "/a", "session": "s1"},
...       {"ts": "2026-11-10T11:00:00", "event": "trigger-prompt", "cwd": "/a", "session": "s2"}]
>>> at = {"days": 30, "now": datetime(2026, 11, 22)}
>>> corrections_held(ev, **at)["ratio"]
0.0
>>> corrections_held(ev, **at, opened={"s2": "2026-11-10T10:00:00Z"})["ratio"]
1.0
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.corrections_recurred(events, `*`, days, now)

What number 5 counts: of the folders (`cwd`) whose first write-back in the window is at
least [`RECURRENCE_AFTER_DAYS`](#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share where the user *prompted a correction*
(a `trigger-prompt` that [`resolvable()`](#opsward.weekly.resolvable) counts) again afterwards.

A write-back that holds does not bring the same trigger back; padding the count of
write-backs with notes that fix nothing does. Fix commits are not counted: they are routine.
`None` as the ratio when no write-back is old enough.

```pycon
>>> ev = [{"ts": "2026-11-01T10:00:00", "event": "writeback-seen", "cwd": "/a"},
...       {"ts": "2026-11-10T10:00:00", "event": "trigger-prompt", "cwd": "/a"},
...       {"ts": "2026-11-01T11:00:00", "event": "writeback-seen", "cwd": "/b"},
...       {"ts": "2026-11-21T11:00:00", "event": "writeback-seen", "cwd": "/new"}]
>>> corrections_recurred(ev, days=30, now=datetime(2026, 11, 22))["ratio"]
0.5
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.gh_closed_components(`*`, since, until, title='Component:', limit=100, run=None)

The `gh` user’s `title` issues closed as completed between `since` and `until` (dates):
`{url, closed_at, added}`, where `added` lists the files the closing pull request added, or is
`None` when no pull request closed it (a commit, or by hand). Issues are read `limit` a page and a
pull request’s files 100 a page, up to [`MAX_PAGES`](#opsward.weekly.MAX_PAGES) pages each; `truncated` is set when some
were left unread. A partial answer (an issue whose closing pull request the token cannot read) keeps
what came back; `run` is injectable.

* **Return type:**
  [`Listed`](#opsward.weekly.Listed)

### opsward.weekly.gh_component_issues(`*`, since, title='Component:', limit=500, state=None, until=None)

How many issues the `gh` user filed since `since` (a date) whose title has `title`.

`state="closed"` counts only those closed, however (completed, a duplicate, not planned);
`until` ends the window at that date.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### opsward.weekly.guard_values(result, previous=None)

Each guard’s value in `result` (`None` when it cannot be computed), by guard key.

`local_only_share` is the share of new source files written after a search that was not a
fleet search (`local_first` counts every search, `searched_first` the fleet ones). The
installed-skills change is only compared with a previous run over the same homes.

```pycon
>>> r = {"homes": ["/h"], "search_before_write": {"new_source_files": 8, "searched_first": 3, "local_first": 5},
...      "skill_use": {"installed": 8}, "claude_md_before_edit": {"packages_edited": 4},
...      "component_issues": {"per_week": 3}, "corrections": {"ratio": 0.5}}
>>> guard_values(r, {"homes": ["/h"], "skill_use": {"installed": 10}})
{'local_only_share': 0.25, 'skills_installed_change': -2, 'packages_edited': 4, 'component_issues_per_week': 3, 'corrections': 0.5}
>>> guard_values(r, {"homes": ["/other"], "skill_use": {"installed": 10}})["skills_installed_change"] is None
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.installed_skills(dirs)

Skill names: the folders holding a `SKILL.md` directly under each of `dirs`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.weekly.is_headless(records)

Whether a program started the session (`claude -p`, the SDK), not a person or another
session: an exam, an eval or a job that starts hundreds of short runs would otherwise decide
the week’s numbers.

```pycon
>>> is_headless([{"type": "mode"}, {"type": "user", "entrypoint": "sdk-cli"}]), is_headless([{}])
(True, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.weekly.new_source_files(records, \*, suffixes=('.py', '.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.rs', '.swift', '.go', '.kt', '.java', '.rb', '.sh', '.c', '.cc', '.cpp', '.h'), kind_of=<function \_search_kind>)

Each new source file one session writes: `(the Write, after a fleet search, after any
search)`. New: the session had not read or edited it. A scratch file ([`SCRATCH`](#opsward.weekly.SCRATCH)) is not
counted: it is thrown away, and needs no search. `kind_of` says which calls are a
search.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Use`](#opsward.weekly.Use), [`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]]

### opsward.weekly.opened_at(sessions)

When each session’s first prompt came (UTC), for the sessions of [`transcripts()`](#opsward.weekly.transcripts), whose
reader marks it.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.weekly.package_first_edits(records, `*`, root_of)

The first edit one session makes in each package: `(the edit, the package's folder,
its CLAUDE.md was loaded before)`. `root_of` says which folder holds a file’s nearest
`CLAUDE.md` (`None`: none does).

Loaded: the session started in the package or its cwd is inside it, the session read the file, or it had made
a file call in the package, below the folder it started in or its cwd: Claude Code then loads
the CLAUDE.md of each folder on the way down. The read of a file before its edit is such a
call. Not seen here: a file read through Bash (`cat`), which loads it too, and a compaction,
after which it is gone until the next file call there.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Use`](#opsward.weekly.Use), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]]

### opsward.weekly.propose(result, previous)

One target condition: the number that got worse the most since last time. When none did,
the weakest share, if `previous` holds no value of it (one counted on another basis,
[`comparable()`](#opsward.weekly.comparable), or new), and with no history the weakest of all the shares: a share’s
weakness is its distance from its best value.

```pycon
>>> r = {"search_before_write": {"ratio": 0.9}, "corrections_held": {"ratio": 0.4}}
>>> propose(r, None)["key"]
'corrections_held'
>>> propose(r, {"numbers": {"search_before_write": 1.0, "corrections_held": 0.4}})["key"]
'search_before_write'
>>> out = propose(r, {"numbers": {"search_before_write": 0.9}})
>>> out["key"], out["text"].startswith("No number that can be compared got worse.")
('corrections_held', True)
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.read_events(path=None)

The fix-at-source hook’s events (`$FIX_AT_SOURCE_LOG`, else its default path).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### opsward.weekly.render(result)

The weekly look as a markdown page: the numbers, the change since last time, one proposal.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.weekly.resolvable(event)

Whether a fix-at-source event is a trigger a write-back can resolve: a fix commit, or a
prompt that armed the hook’s Stop check. The event says so itself (`armed`); one logged
before the hook wrote that is judged by its `strength`: [`STRONG`](#opsward.weekly.STRONG) arms it.

A prompt logged before the hook rated strength (no `strength` key) counts, as all
prompts did, and makes the window’s basis [`MIXED_BASIS`](#opsward.weekly.MIXED_BASIS) ([`corrections()`](#opsward.weekly.corrections)). Any
other strength (`weak`, a misspelling, a value a later hook adds) does not count: an
allow-list, so a strength that does not arm the Stop check never returns to the
denominator. `unknown_strength` in [`corrections()`](#opsward.weekly.corrections) counts the unrecognised ones.

```pycon
>>> [resolvable({"event": "trigger-prompt", "strength": s}) for s in ("strong", "weak", None, "WEAK")]
[True, False, False, False]
>>> resolvable({"event": "trigger-prompt"}), resolvable({"event": "trigger-fix-commit"})
(True, True)
>>> resolvable({"event": "stop-block"})
False
>>> resolvable({"event": "trigger-prompt", "strength": "firm", "armed": True})
True
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.weekly.search_before_write(sessions, `*`, suffixes=('.py', '.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.rs', '.swift', '.go', '.kt', '.java', '.rb', '.sh', '.c', '.cc', '.cpp', '.h'))

Number 1: new source files written after a fleet search, over all new source files.

`local_first` (after at least a Grep, a Glob or an `rg`) is context.

```pycon
>>> def use(name, **args):
...     return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": args}]}}
>>> s = [use("Write", file_path="/a.py"), use("Grep", pattern="x"), use("Write", file_path="/b.py"),
...      use("Bash", command="projreg find x"), use("Write", file_path="/c.py"), use("Write", file_path="/c.py")]
>>> search_before_write([("s", s)])
{'new_source_files': 3, 'searched_first': 1, 'ratio': 0.333, 'local_first': 2, 'scratch': 'left out'}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.skill_use(sessions, `*`, installed, census_threshold=20, counts=None)

Number 2: how each skill was loaded, and the installed skills no session loaded at all.

A skill is loaded when the Skill tool names it (`invoked`: calls) or a session reads
its SKILL.md with Read or `cat` (`read`: sessions). Setups that tell sessions to
read a skill by path would otherwise look unused. A session that reads
`census_threshold` or more distinct SKILL.md files is an audit, counted in
`census_sessions` and left out of `read`. `never_invoked` lists the installed
skills with neither; `never_by_skill_tool` those the Skill tool never named.

`counts` is the seam for where the counts come from: a callable from the sessions to
[`SkillCounts`](#opsward.weekly.SkillCounts). The default is [`transcript_counts()`](#opsward.weekly.transcript_counts); [`astern_counts()`](#opsward.weekly.astern_counts)
reads astern’s lens findings instead. The default is not switched (see #100).

```pycon
>>> def use(tool, **args):
...     return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": tool, "input": args}]}}
>>> r = skill_use([("s", [use("Read", file_path="/h/skills/a/SKILL.md"), use("Skill", skill="b")])], installed=["a", "b", "c"])
>>> r["never_invoked"], r["never_by_skill_tool"], r["read"]
(['c'], ['a', 'c'], {'a': 1})
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.subagent_transcripts(home=None, `*`, days=30)

The subagents’ transcripts under `home` (`projects/<project>/<session>/subagents/*.jsonl`) modified
within `days`, each as `(parent session id, records)`; read apart from [`transcripts()`](#opsward.weekly.transcripts), so the
other numbers keep counting the main transcripts alone.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]

### opsward.weekly.timed_tool_uses(records)

Every tool call in a transcript, in order, with its time and id (`""` when absent).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Use`](#opsward.weekly.Use)]

### opsward.weekly.tool_uses(records)

`(cwd, tool name, input)` for every tool call in a transcript, in order.

```pycon
>>> rec = {"type": "assistant", "cwd": "/w", "message": {"content": [
...     {"type": "tool_use", "name": "Grep", "input": {"pattern": "x"}}]}}
>>> list(tool_uses([rec]))
[('/w', 'Grep', {'pattern': 'x'})]
```

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)]]

### opsward.weekly.transcript_counts(sessions, `*`, census_threshold=20)

The default counts provider: one pass over the transcripts’ tool calls.

```pycon
>>> def use(tool, **args):
...     return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": tool, "input": args}]}}
>>> c = transcript_counts([("s", [use("Skill", skill="p:b"), use("Read", file_path="/h/skills/a/SKILL.md")])])
>>> dict(c.invoked), dict(c.read)
({'b': 1}, {'a': 1})
```

* **Return type:**
  [`SkillCounts`](#opsward.weekly.SkillCounts)

### opsward.weekly.transcripts(home=None, `*`, days=30)

Top-level Claude Code transcripts under `home` (default `~/.claude`) modified within
`days`, as `(session_id, records)`; a session found twice is read once. Of the records,
only the tool calls are kept (`_tool_records()`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]

### opsward.weekly.weekly(\*, days=30, home=None, homes=None, sessions=None, skills_dirs=None, search=<function gh_component_issues>, closed_components=None, events=None, history=None, save=True, now=None)

The five numbers over the last `days`, last time’s values, and one proposed change.

Saves this run’s numbers to `history` (`$OPSWARD_WEEKLY_DIR`, else
`~/.local/share/opsward/weekly`) as `YYYY-MM-DD.json` unless `save=False`.

Sessions a program started ([`is_headless()`](#opsward.weekly.is_headless)) are counted apart and left out of the numbers.

`homes` reads several Claude homes at once (transcripts and skills of each; a session
found in two is read once), `"all"` every home astern knows ([`all_homes()`](#opsward.weekly.all_homes)); `home` is the
single-home form and `homes` wins. The reuse look also reads the homes’ subagent transcripts.

`closed_components` is the source of [`components_reused()`](#opsward.weekly.components_reused). Left out, it is
[`gh_closed_components()`](#opsward.weekly.gh_closed_components) when `search` is the `gh` one too, and nothing otherwise: a caller
that replaced the GitHub source is never sent to `gh` behind its back.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
