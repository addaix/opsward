# opsward.cli

CLI dispatch for opsward.

### Functions

| [`cards_ack`](#opsward.cli.cards_ack)(\*targets)                              | Record that each card still holds for its primitive as it is now, and redraw it.                                              |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------|
| [`cards_check`](#opsward.cli.cards_check)(\*targets[, source, format])          | Report cards out of step with their primitive; exit 1 if any fails.                                                           |
| [`cards_ls`](#opsward.cli.cards_ls)(\*targets[, format])                     | List primitive cards: state, kind, name and file.                                                                             |
| [`cards_render`](#opsward.cli.cards_render)(\*targets)                           | Write each card's SVG beside its JSON (card.json -> card.svg).                                                                |
| [`decision_check`](#opsward.cli.decision_check)([project_root])                    | Check that decision records are linked soundly: pass or fail, for CI (exit 1 on a broken link).                               |
| [`diagnose`](#opsward.cli.diagnose)(\*project_roots[, format, verbose, ...]) | Diagnose the AI agent setup of one or more projects.                                                                          |
| [`eval_`](#opsward.cli.eval_)(project_root, \*[, judge, samples, ...])    | Report-only evals of a project's agent setup: an LLM judge of CLAUDE.md, and golden tasks.                                    |
| [`find`](#opsward.cli.find)(query, \*project_roots[, kinds, ...])        | Find assets (skills, agents, docs) across one or more projects by QUERY.                                                      |
| [`fleet`](#opsward.cli.fleet)(\*project_roots[, under, depth, ...])       | Diagnose many projects at once and roll the results up into one fleet report.                                                 |
| [`generate`](#opsward.cli.generate)(\*project_roots[, write, format, ...])   | Generate missing AI setup artifacts for one or more projects.                                                                 |
| [`install_skills`](#opsward.cli.install_skills)([target, global_install, ...])     | Install opsward's Claude Code skills (and agents) into a project or globally.                                                 |
| [`lint`](#opsward.cli.lint)(\*project_roots[, validators, format])       | Check skill specs and the hooks config: pass or fail, no score (exit 1 on any finding).                                       |
| [`maintain`](#opsward.cli.maintain)(\*project_roots[, format])               | Check for stale references, out-of-sync docs, and other drift.                                                                |
| [`memory_audit`](#opsward.cli.memory_audit)([kinds, format])                     | List auto-memories that hold fleet-wide rules, and propose who should own each.                                               |
| [`new`](#opsward.cli.new)(title[, write, project_root, status, ...])    | Allocate the next numbered ADR for TITLE (dry run unless --write; never overwrites).                                          |
| [`note`](#opsward.cli.note)(text[, write, project_root])                 | Append TEXT as a dated one-line decision (a Y-statement) to decisions/log.md (dry run unless --write).                        |
| [`overlap`](#opsward.cli.overlap)(\*roots[, min_share, settings])           | Skill pairs whose descriptions share most of their subject words: candidates for routing confusion.                           |
| [`portability`](#opsward.cli.portability)(\*project_roots[, format])            | Show which agent hosts find project instructions, and how renders drift from AGENTS.md.                                       |
| [`proposals_add`](#opsward.cli.proposals_add)(kind, target, text, \*[, ...])      | Record a proposed change (KIND: content, routing, new-skill, rung-up, pattern) to TARGET, for a person to decide.             |
| [`proposals_decide`](#opsward.cli.proposals_decide)(pid, status, \*[, by, ...])      | Record a person's decision on proposal PID: approved, rejected, withdrawn; or applied (with --applied-in).                    |
| [`proposals_ls`](#opsward.cli.proposals_ls)(\*[, all, store, settings, format])  | The proposals waiting on a person's decision (--all: every proposal).                                                         |
| [`reach`](#opsward.cli.reach)(\*projects[, home, days, format])           | Report which user-level skills a session can get to, and which nothing names.                                                 |
| [`recommend`](#opsward.cli.recommend)(\*project_roots[, format])              | Recommend ecosystem skills based on the project's tech stack.                                                                 |
| [`roster`](#opsward.cli.roster)(project[, check, out])                     | Write (or check) roster.yaml from the metadata.equerry of skills and agents.                                                  |
| [`rules`](#opsward.cli.rules)(query, \*roots[, limit, min_share, ...])    | Do we have a rule about QUERY? The rules inside the skills and CLAUDE.md files, with owner, layer and [file:line](file:line). |
| [`triage`](#opsward.cli.triage)(note, \*roots[, loaded, transcript, ...])  | Which skill should have caught NOTE, was it loaded, does it hold the rule; and what to propose.                               |
| [`triage_notes`](#opsward.cli.triage_notes)(notes, \*roots[, text_field, ...])   | Triage every note in NOTES (a JSON-lines file or a folder) and summarise: verdicts, owners hit, notes nothing covers.         |
| [`weekly`](#opsward.cli.weekly)([days, format, no_save])                   | Print the agent setup's five numbers over the last DAYS, and one proposed change.                                             |

### opsward.cli.cards_ack(\*targets)

Record that each card still holds for its primitive as it is now, and redraw it.

Run it after reading the primitive and updating the card if it needed it; the
fingerprint written then is what `opsward cards check` compares. An invalid card is
refused (exit 2) and left untouched.

* **Parameters:**
  **targets** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – card files, directories, or card names

### opsward.cli.cards_check(\*targets, source='', format='text')

Report cards out of step with their primitive; exit 1 if any fails.

Failing states: stale (the primitive’s description, headings or docstring changed
since the card was acknowledged), unreviewed, unrendered (the SVG is missing or was
drawn from other JSON), missing-source, duplicate-name, invalid. Advice only:
re-render (an older renderer drew it), re-ack (an older fingerprint algorithm).

* **Parameters:**
  * **targets** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – card files, directories, or card names
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – only the cards that list this file among their sources
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’

### opsward.cli.cards_ls(\*targets, format='text')

List primitive cards: state, kind, name and file.

A target is a card file, a directory holding cards (a repository, a skills folder),
or a card’s name; none means every card behind this machine’s installed skills,
agents and hooks.

* **Parameters:**
  * **targets** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – card files, directories, or card names
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’

### opsward.cli.cards_render(\*targets)

Write each card’s SVG beside its JSON (card.json -> card.svg).

* **Parameters:**
  **targets** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – card files, directories, or card names

### opsward.cli.decision_check(project_root='.')

Check that decision records are linked soundly: pass or fail, for CI (exit 1 on a broken link).

Fails on two records with one id, a supersession told on one side only, a link in a
record or to a record that leads nowhere, and a path in code to a record that was here
and is gone. A path or id that may belong to another repository is printed as a note and
does not fail. A line marked `opsward: ignore-path` is not checked. Reads tracked files
only, writes nothing.

* **Parameters:**
  **project_root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the repository to check (default: current dir)

### opsward.cli.diagnose(\*project_roots, format='text', verbose=False, min_score=80)

Diagnose the AI agent setup of one or more projects.

* **Parameters:**
  * **project_roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one or more paths to project directories
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – show additional detail in text output
  * **min_score** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – minimum overall score to pass (exit 0); below this exits 1

### opsward.cli.eval_(project_root, `*`, judge='rubric', samples=1, tasks='', runs=1, format='text', primitive='', min_delta=0.0, exam_line='', owner_team='', trigger='')

Report-only evals of a project’s agent setup: an LLM judge of CLAUDE.md, and golden tasks.

The judge scores CLAUDE.md’s subjective dimensions next to the rubric’s own score. The
golden tasks (a JSON list of {name, prompt, expect, forbid}, by default
<docs>/evals/golden_tasks.json) run with and without CLAUDE.md and report the pass-rate
delta. –judge rubric is free and deterministic (the rubric judge and an agent that
quotes the config: it checks the harness, not a model); –judge anthropic makes paid
calls (pip install ‘opsward[eval]’). Exits 0 whenever it ran (a report, never a gate);
2 only on a usage error.

–primitive NAME evaluates one skill or agent instead: the same golden tasks run with
that primitive’s text installed next to CLAUDE.md and without it, and the report gives
both pass rates, the delta, and a FLAG when the delta is below –min-delta (the judge
is skipped; a run in which no call completed is INCONCLUSIVE, not a flag). The arms
measure the primitive’s text as always-on context next to CLAUDE.md, not how Claude Code
loads it. Name a skill and its twin agent as skill:NAME or agent:NAME.

–trigger CASES –primitive NAME asks instead whether a session loads the skill when it
should, and leaves it when it should not: each case ({“triggers”: [{id, prompt,
should_load, why}]}) goes to a fresh headless Claude Code session in PROJECT_ROOT, and a
program reads from its events whether it loaded the skill. With –judge rubric it starts
no session: it checks the cases and says what a run would start. With –judge anthropic
it runs them (one paid session per case and run, through the claude command). The
counts are given per direction.

* **Parameters:**
  * **project_root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the project directory
  * **judge** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – ‘rubric’ (free) or ‘anthropic’ (paid model calls)
  * **samples** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – judge samples per dimension (the median is reported)
  * **tasks** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – golden-tasks JSON file (default: <docs>/evals/golden_tasks.json, if present)
  * **runs** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – runs per golden task and arm
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’
  * **primitive** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one skill or agent to evaluate (NAME, skill:NAME or agent:NAME)
  * **min_delta** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – with –primitive, flag a with-minus-without pass-rate delta below this
  * **exam_line** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – append one JSON line with the golden-task result to this file, for a
    results registry (equerry’s ExamLine fields: the primitive as its roster entry or
    path, the exam, the model, pass and total of the cases or a rate over several
    trials, the without arm as baseline); nothing is written when an arm completed no
    run
  * **owner_team** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – with –exam-line, the team the line belongs to (equerry requires one),
    for CLAUDE.md or a primitive that declares none; a declared team is kept
  * **trigger** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – with –primitive, a JSON file of trigger cases to run instead of the
    golden tasks

### opsward.cli.find(query, \*project_roots, kinds='skill,agent', semantic=False, limit=10)

Find assets (skills, agents, docs) across one or more projects by QUERY.

Cross-repo asset discovery via the toolery package
(install with: pip install ‘opsward[discovery]’).

* **Parameters:**
  * **query** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – search query
  * **project_roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one or more project directories (default: current dir)
  * **kinds** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – comma-separated asset kinds — skill, agent, doc
  * **semantic** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – use toolery’s ir semantic backend (needs toolery[ir])
  * **limit** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – max results to show

### opsward.cli.fleet(\*project_roots, under='', depth=1, format='text', manifest='')

Diagnose many projects at once and roll the results up into one fleet report.

The fleet is the given roots, plus the git repos found under –under. With –manifest
the fleet is remembered: the roots and the latest summary are written to that JSON
file, and a later run with only –manifest re-diagnoses the same roots (given roots or
–under replace them). The manifest holds this machine’s absolute paths, so keep it
out of version control. Exits 1 when any root could not be diagnosed.

* **Parameters:**
  * **project_roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – project directories to diagnose
  * **under** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – also diagnose every git repo found under this directory
  * **depth** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – how many levels below –under to look for git repos
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’ (the name-keyed summary)
  * **manifest** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – JSON file that remembers the fleet’s roots and its latest summary

### opsward.cli.generate(\*project_roots, write=False, format='text', agents_md=False, hooks=False)

Generate missing AI setup artifacts for one or more projects.

By default, shows what would be created (dry run). Use –write to
actually write files. Existing files are never overwritten.

* **Parameters:**
  * **project_roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one or more paths to project directories
  * **write** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – actually write files (default: dry run)
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’
  * **agents_md** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – also generate AGENTS.md (cross-platform agent instructions)
  * **hooks** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – also generate starter hook scripts

### opsward.cli.install_skills(target='.', `*`, global_install=False, agents=True, write=False)

Install opsward’s Claude Code skills (and agents) into a project or globally.

By default, shows what would be created (dry run). Use –write to
actually write files. Existing files are never overwritten.

* **Parameters:**
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – project directory (ignored when –global is set)
  * **global_install** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – install into ~/.claude/ instead of the project
  * **agents** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – also install agent definitions (default: True)
  * **write** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – actually write files (default: dry run)

### opsward.cli.lint(\*project_roots, validators='auto', format='text')

Check skill specs and the hooks config: pass or fail, no score (exit 1 on any finding).

The strict counterpart of `diagnose --min-score`, for CI and pre-commit. Validators:
opsward (its own agentskills.io check, always there), skill (the skill package’s
validate(); pip install ‘opsward[lint]’), and the external agnix and skillcheck
linters (opt-in by name). auto runs opsward and skill, each when installed.

* **Parameters:**
  * **project_roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one or more project directories (default: current dir)
  * **validators** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – ‘auto’, or a comma list of: opsward, skill, agnix, skillcheck
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’

### opsward.cli.maintain(\*project_roots, format='text')

Check for stale references, out-of-sync docs, and other drift.

Each finding carries a recommended triage: align (update the config to match the
code), revert (restore the code the config describes) or ignore (a legitimately
volatile reference: put `opsward: ignore-path` on its line).

* **Parameters:**
  * **project_roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one or more paths to project directories
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’

### opsward.cli.memory_audit(kinds='feedback', format='text')

List auto-memories that hold fleet-wide rules, and propose who should own each.

Reads this machine’s Claude Code auto-memory (~/.claude/projects/ */memory/*.md). For
each memory: project or fleet scope (with the reason), near-duplicates in other folders,
for a fleet-wide one the skill or ~/.claude/CLAUDE.md that should hold it and whether it
already does, and stubs that only point elsewhere. Report-only: nothing is changed.

* **Parameters:**
  * **kinds** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – comma-separated memory kinds (user, feedback, project, reference)
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ (a markdown page) or ‘json’

### opsward.cli.new(title, write=False, project_root='.', status='Proposed', evidence='')

Allocate the next numbered ADR for TITLE (dry run unless –write; never overwrites).

* **Parameters:**
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the decision’s title; the file name is derived from it
  * **write** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – actually write the file (default: dry run)
  * **project_root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the project directory (default: current dir)
  * **status** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – initial status — Proposed (default), or Accepted when the human has accepted it
  * **evidence** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the issue, discussion or PR this rests on (a URL or #N)

### opsward.cli.note(text, write=False, project_root='.')

Append TEXT as a dated one-line decision (a Y-statement) to decisions/log.md (dry run unless –write).

* **Parameters:**
  * **text** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the decision: “In the context of …, facing …, we decided for …, because …”
  * **write** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – actually append (default: dry run); the log is created from its template when missing
  * **project_root** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the project directory (default: current dir)

### opsward.cli.overlap(\*roots, min_share=0.35, settings='')

Skill pairs whose descriptions share most of their subject words: candidates for routing confusion.

* **Parameters:**
  * **roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – skill folders, each `path` or `path:layer`
  * **min_share** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – the smallest IDF-weighted share to report
  * **settings** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a triage settings file

### opsward.cli.portability(\*project_roots, format='text')

Show which agent hosts find project instructions, and how renders drift from AGENTS.md.

One row per host (claude, codex, copilot, cursor, …) with how it is covered:
symlink, import (an @AGENTS.md shim), native (reads AGENTS.md itself), copy, rules,
or none. Then every section where a render differs from AGENTS.md, and (with
opsward[lint]) every project skill whose render drops fields. Report-only.

* **Parameters:**
  * **project_roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one or more project directories (default: current dir)
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’

### opsward.cli.proposals_add(kind, target, text, `*`, layer='', evidence='', store='', settings='')

Record a proposed change (KIND: content, routing, new-skill, rung-up, pattern) to TARGET, for a person to decide.

* **Parameters:**
  * **kind** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – content, routing, new-skill, rung-up, or pattern (a rule kept as data)
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the skill or file to change
  * **text** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the proposed rule or change (invented examples only)
  * **layer** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – where it belongs: core when statable without naming the client, else the client’s layer (default: the layer of the root holding TARGET, else core)
  * **evidence** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – comma-separated note ids, transcript ids or links (never a note’s text)
  * **store** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the proposals file
  * **settings** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a triage settings file

### opsward.cli.proposals_decide(pid, status, `*`, by='', reason='', applied_in='', override=False, store='', settings='')

Record a person’s decision on proposal PID: approved, rejected, withdrawn; or applied (with –applied-in).

Approving or rejecting is the recorded approver’s: –by must name them, or –override with a –reason.

* **Parameters:**
  * **pid** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the proposal’s id
  * **status** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – approved, rejected, withdrawn or applied
  * **by** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – who decided (required)
  * **reason** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – why, in a line
  * **applied_in** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – where an approved change landed (a PR, a commit, a version)
  * **override** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – decide in the approver’s place (needs –reason; kept in the record)
  * **store** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the proposals file
  * **settings** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a triage settings file

### opsward.cli.proposals_ls(`*`, all=False, store='', settings='', format='text')

The proposals waiting on a person’s decision (–all: every proposal).

* **Parameters:**
  * **all** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – include decided ones
  * **store** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the proposals file (default: the settings’ `proposals`, else ~/.local/share/opsward/proposals.jsonl)
  * **settings** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a triage settings file
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – text or json

### opsward.cli.reach(\*projects, home='~/.claude', days=0, format='text')

Report which user-level skills a session can get to, and which nothing names.

A skill is within reach when it is listed with its description, or named by the home’s
CLAUDE.md, an agent, or a skill within reach. Report-only.

* **Parameters:**
  * **projects** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – project folders whose own instructions, agents and settings count too
  * **home** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the Claude home whose skills folder is read
  * **days** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – also say which skills no session loaded in that many days (0: not read)
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ (a markdown page) or ‘json’

### opsward.cli.recommend(\*project_roots, format='text')

Recommend ecosystem skills based on the project’s tech stack.

Analyzes dependencies and suggests skills from the community catalog.

* **Parameters:**
  * **project_roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one or more paths to project directories
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ or ‘json’

### opsward.cli.roster(project, check=False, out='')

Write (or check) roster.yaml from the metadata.equerry of skills and agents.

Reads .claude/skills/ */SKILL.md and .claude/agents/*.md of PROJECT; a primitive that
declares `metadata: equerry: {team: ..., class: ..., origin: ..., version: ...,
status: ...}` is one roster entry (id team/name). Exits 2, writing nothing, when a
declaration is malformed. With –check nothing is written: exit 1 when the file on
disk is not what the primitives declare.

* **Parameters:**
  * **project** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the project directory
  * **check** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – compare roster.yaml with the primitives instead of writing it
  * **out** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the roster file (default: PROJECT/roster.yaml)

### opsward.cli.rules(query, \*roots, limit=5, min_share=-1.0, settings='', format='text')

Do we have a rule about QUERY? The rules inside the skills and CLAUDE.md files, with owner, layer and [file:line](file:line).

* **Parameters:**
  * **query** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the subject, in a few words
  * **roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – skill folders or instruction files, each `path` or `path:layer` (default: the settings’ roots, else the user’s and the project’s skills and CLAUDE.md)
  * **limit** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – how many rules to show
  * **min_share** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – the share of QUERY’s words a line must hold to count as a rule about it (default: the settings’ rule threshold, else 0.5); a weaker hit is not a rule
  * **settings** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a triage settings file (default: $OPSWARD_TRIAGE_SETTINGS, else ~/.config/opsward/triage.yaml)
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – text or json

### opsward.cli.triage(note, \*roots, loaded='', transcript='', settings='', format='text')

Which skill should have caught NOTE, was it loaded, does it hold the rule; and what to propose.

The verdict: coverage (no skill owns it), content (the owner has no rule), routing (the rule
exists, its skill was not loaded), adherence (loaded, not followed: a higher rung), or
unknown-routing (no evidence of what was loaded). Suggests only: record a proposal with
`opsward proposals add`, and a person decides.

* **Parameters:**
  * **note** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the problem, as noted
  * **roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – skill folders or instruction files, each `path` or `path:layer`
  * **loaded** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – comma-separated skills the session had loaded (routing evidence)
  * **transcript** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a Claude Code transcript (.jsonl) to read the loaded skills from
  * **settings** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a triage settings file
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – text or json

### opsward.cli.triage_notes(notes, \*roots, text_field='text', loaded='', settings='', format='text')

Triage every note in NOTES (a JSON-lines file or a folder) and summarise: verdicts, owners hit, notes nothing covers.

Prints note ids, never note text (a note may quote a client).

* **Parameters:**
  * **notes** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a JSON-lines file, or a folder of .jsonl / .json notes
  * **roots** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – skill folders or instruction files, each `path` or `path:layer`
  * **text_field** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the field holding each note’s text
  * **loaded** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – comma-separated skills loaded in every session (rarely known; leave empty)
  * **settings** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a triage settings file
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – text or json

### opsward.cli.weekly(days=30, format='text', no_save=False)

Print the agent setup’s five numbers over the last DAYS, and one proposed change.

Search before write, installed skills used, package CLAUDE.md loaded before edit,
component issues resolved, corrections that held: read from this machine’s Claude
Code transcripts, its skills folder, `gh` and the fix-at-source event log, compared
with the last run (kept in ~/.local/share/opsward/weekly). Report-only: the change is
yours to pick.

* **Parameters:**
  * **days** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – the window, in days
  * **format** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – output format — ‘text’ (a markdown page) or ‘json’
  * **no_save** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – do not record this run as the next one’s “last time”
