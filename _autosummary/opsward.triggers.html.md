# opsward.triggers

Trigger eval (opsward#130): does a skill load when it should, and stay unloaded otherwise?

The golden tasks of [`opsward.evals`](opsward.evals.html.md#module-opsward.evals) ask whether work is better *with* a skill than
without it. This asks the question before that one: when a session gets a request the skill
was written for, does it load the skill at all? Each [`TriggerCase`](#opsward.triggers.TriggerCase) is a request and
whether the skill should load; [`run_triggers()`](#opsward.triggers.run_triggers) gives it to a *runner*, once per run, and
counts each direction on its own, since a description that fires on everything passes every
“should load” case.

The runner is injected. [`claude_runner()`](#opsward.triggers.claude_runner) starts one fresh headless Claude Code session
per run in the directory where the skill is installed (each is a paid model session) and reads
the answer from the session’s own events: a program decides, not a model
([`skill_loaded()`](#opsward.triggers.skill_loaded)). A loaded skill ends the session there and then, so a case costs only
what it takes to decide it.

```pycon
>>> cases = [TriggerCase("t1", "Name my package", True), TriggerCase("t2", "Fix a typo", False)]
>>> eager = lambda case, names: Observed(loaded=True)
>>> report = run_triggers(cases, skill="naming", runner=eager)
>>> report.rate(True), report.rate(False)
(1.0, 0.0)
```

### Module Attributes

| [`READ_ONLY_TOOLS`](#opsward.triggers.READ_ONLY_TOOLS)     | it has to pick a skill, not do the work.                                                                                                                                                                                                                                              |
|----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`PARENT_SESSION_VARS`](#opsward.triggers.PARENT_SESSION_VARS) | with them a session started from inside another one would take itself for part of it, or take over its effort.                                                                                                                                                                        |
| [`Runner`](#opsward.triggers.Runner)              | A runner gives one case to a fresh session and says what it did with the skill, given every name it answers to; it raises when the session says nothing about the skill (it failed, was stopped, or was not offered it: [`NotOffered`](#opsward.triggers.NotOffered)). |

### Functions

| [`claude_runner`](#opsward.triggers.claude_runner)([cwd, command, max_turns, ...])      | A runner that starts a fresh headless Claude Code session in *cwd* for every run.                                                                                                                                                                                        |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`exam_line`](#opsward.triggers.exam_line)(report, \*, subject, exam[, model, ...]) | One machine-readable result of a trigger run, in the fields of equerry's `ExamLine` (as [`opsward.evals.exam_line()`](opsward.evals.html.md#opsward.evals.exam_line)): both directions together as the result, each on its own under `directions`. |
| [`load_trigger_cases`](#opsward.triggers.load_trigger_cases)(path)                           | Cases from `{"triggers": [{"id", "prompt", "should_load", "why"}]}`.                                                                                                                                                                                                     |
| [`observe`](#opsward.triggers.observe)(lines, names)                              | What a session did with the skill called one of *names*, from its `stream-json` *lines*, read no further than the first load.                                                                                                                                            |
| [`run_triggers`](#opsward.triggers.run_triggers)(cases, \*, skill, runner[, ...])      | Give every case to *runner* `runs` times (at most *workers* at once) and count.                                                                                                                                                                                          |
| [`skill_loaded`](#opsward.triggers.skill_loaded)(event, names, \*[, any_scope])        | How a stream-json *event* loads the skill called one of *names*: `'Skill'` (a call to the skill tool), `'Read'` (a read of the `SKILL.md` in its folder), or `''`.                                                                                                       |

### Classes

| [`CaseResult`](#opsward.triggers.CaseResult)(case[, loaded, not_loaded, errors])   | The runs of one case: how many loaded the skill, how many did not, and the errors.   |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`Observed`](#opsward.triggers.Observed)(loaded[, by, listed, model])            | What one session did.                                                                |
| [`TriggerCase`](#opsward.triggers.TriggerCase)(id, prompt, should_load[, why])      | A request, and whether the skill should load for it (`why`: which neighbour has it). |
| [`TriggerReport`](#opsward.triggers.TriggerReport)(skill, runs[, results, ...])       | Every case's runs, counted per direction.                                            |

### Exceptions

| [`NotOffered`](#opsward.triggers.NotOffered)(names, listed[, model])   | The session was never offered the skill, so that it did not load says nothing.   |
|---------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|

### *class* opsward.triggers.CaseResult(case, loaded=0, not_loaded=0, errors=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The runs of one case: how many loaded the skill, how many did not, and the errors.

#### *property* passed *: [int](https://docs.python.org/3/builtins/functions.html#int)*

The runs that did what the case asks for.

### *exception* opsward.triggers.NotOffered(names, listed, model='')

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

The session was never offered the skill, so that it did not load says nothing.

### *class* opsward.triggers.Observed(loaded, by='', listed=None, model='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What one session did. `listed` is the skill names it was offered, when it said.

### opsward.triggers.PARENT_SESSION_VARS *= ('CLAUDECODE', 'CLAUDE_EFFORT', 'CLAUDE_PID', 'CLAUDE_CODE_BRIDGE_SESSION_ID', 'CLAUDE_CODE_CHILD_NOTES_DIR', 'CLAUDE_CODE_CHILD_SESSION', 'CLAUDE_CODE_ENTRYPOINT', 'CLAUDE_CODE_MESSAGING_SOCKET', 'CLAUDE_CODE_MESSAGING_TOKEN', 'CLAUDE_CODE_SESSION_ATTENDED', 'CLAUDE_CODE_SESSION_ID', 'CLAUDE_CODE_SSE_PORT', 'CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS')*

with them a session started from inside another
one would take itself for part of it, or take over its effort.

* **Type:**
  Variables a session sets for its children

### opsward.triggers.READ_ONLY_TOOLS *= ('Skill', 'Read', 'Glob', 'Grep')*

it has to pick a skill, not do the work.

* **Type:**
  The only built-in tools a trigger session gets

### opsward.triggers.Runner

A runner gives one case to a fresh session and says what it did with the skill, given every
name it answers to; it raises when the session says nothing about the skill (it failed, was
stopped, or was not offered it: [`NotOffered`](#opsward.triggers.NotOffered)). One that has a `stop()` is told to
end its sessions when the run is interrupted.

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`TriggerCase`](#opsward.triggers.TriggerCase), [`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]], [`Observed`](#opsward.triggers.Observed)]

### *class* opsward.triggers.TriggerCase(id, prompt, should_load, why='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A request, and whether the skill should load for it (`why`: which neighbour has it).

### *class* opsward.triggers.TriggerReport(skill, runs, results=list(), models=(), skills_listed=None, was_listed=None, stopped='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Every case’s runs, counted per direction. A run whose session failed is left out of
the rates and listed: it says nothing about the skill’s description.

#### rate(should_load=None)

Passed over completed runs of one direction (`None`: both), or `None` when no
run of it completed.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### skills_listed *: [int](https://docs.python.org/3/builtins/functions.html#int) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

how many skills the sessions were offered (the result depends on the neighbours), and
whether each was offered this one; `None` when no session said

#### stopped *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= ''*

why the run ended before every case had its runs, if it did

### opsward.triggers.claude_runner(cwd='.', `*`, command=('claude',), max_turns=10, timeout=300.0, tools=('Skill', 'Read', 'Glob', 'Grep'), extra_args=())

A runner that starts a fresh headless Claude Code session in *cwd* for every run.

Each run is a paid model session, billed as `claude -p` is in this environment (an
`ANTHROPIC_API_KEY` that is set is used). The prompt is the case’s request and nothing
else. The session gets only the built-in *tools* and no MCP server; the user’s and the
project’s hooks run in it as in any session. It is ended, with what it started, as soon as
the skill loads or after *timeout* seconds, and by the runner’s `stop()`.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`TriggerCase`](#opsward.triggers.TriggerCase), [`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]], [`Observed`](#opsward.triggers.Observed)]

### opsward.triggers.exam_line(report, `*`, subject, exam, model='', subject_version=None, when=None, \*\*extra)

One machine-readable result of a trigger run, in the fields of equerry’s `ExamLine`
(as [`opsward.evals.exam_line()`](opsward.evals.html.md#opsward.evals.exam_line)): both directions together as the result, each on its
own under `directions`. `None` when the run says nothing about the skill: a direction
that has cases completed no run, or a session was not offered the skill.

```pycon
>>> cases = [TriggerCase("t1", "a", True), TriggerCase("t2", "b", False)]
>>> r = run_triggers(cases, skill="x", runner=lambda c, s: Observed(True, model="m"))
>>> line = exam_line(r, subject="skill:x", exam="cases.json", when="2026-12-22")
>>> line["kind"], line["pass"], line["total"], line["model"]
('trigger', 1, 2, 'm')
>>> line["directions"]
{'should_load': {'pass': 1, 'total': 1}, 'should_not_load': {'pass': 0, 'total': 1}}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### opsward.triggers.load_trigger_cases(path)

Cases from `{"triggers": [{"id", "prompt", "should_load", "why"}]}`.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – when the file is not that, naming the file and the case.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TriggerCase`](#opsward.triggers.TriggerCase)]

### opsward.triggers.observe(lines, names)

What a session did with the skill called one of *names*, from its `stream-json`
*lines*, read no further than the first load.

“Not loaded” is an answer only from a session that started and then finished or ran out
of turns.

* **Raises:**
  * [**NotOffered**](#opsward.triggers.NotOffered) – the session listed its skills, and this one is not among them. Said
    as soon as it is known: the session need not go on.
  * [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – the session ended in any other way, or its lines stop before it did.
* **Return type:**
  [`Observed`](#opsward.triggers.Observed)

### opsward.triggers.run_triggers(cases, `*`, skill, runner, aliases=(), runs=1, workers=2)

Give every case to *runner* `runs` times (at most *workers* at once) and count.

*aliases* are the other names the skill answers to (its folder’s, when its frontmatter
names it otherwise). A run that raises is recorded, never raised. A session that is not
offered the skill stops the run: the others would say as little and cost as much. An
interrupt ends the sessions under way (the runner’s `stop()`) before it is raised.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – no case, a case [`load_trigger_cases()`](#opsward.triggers.load_trigger_cases) would refuse, or a count
  below 1.
* **Return type:**
  [`TriggerReport`](#opsward.triggers.TriggerReport)

### opsward.triggers.skill_loaded(event, names, `*`, any_scope=False)

How a stream-json *event* loads the skill called one of *names*: `'Skill'` (a call to
the skill tool), `'Read'` (a read of the `SKILL.md` in its folder), or `''`.
*any_scope* takes `scope:name` for `name` (a session that did not list its skills).

```pycon
>>> call = lambda name, **given: {"type": "assistant", "message": {"content": [
...     {"type": "tool_use", "name": name, "input": given}]}}
>>> skill_loaded(call("Skill", skill="naming"), ["naming"])
'Skill'
>>> skill_loaded(call("Read", file_path="/x/naming/SKILL.md"), ["naming"])
'Read'
>>> skill_loaded(call("Skill", skill="renaming"), ["naming"])
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
