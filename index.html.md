# opsward

Diagnose, generate, and maintain the AI agent setup of your projects —
CLAUDE.md, skills, subagents, rules, and supporting docs.

Opsward works in two modes:

- **CLI mode** — deterministic, pure-code analysis you run directly. No AI involved.
- **Claude Code mode** — install opsward as Claude Code skills so that Claude runs the
  CLI tools, interprets results intelligently, and acts on suggestions. No API keys
  needed — Claude Code is the AI engine.

## Install

```bash
pip install opsward
```

---

## CLI Mode (no AI)

These commands are deterministic Python code — regex scoring, filesystem checks,
template substitution. Same input always gives the same output.

### Diagnose

Score your project’s AI setup health:

```bash
opsward diagnose .
```

```default
Diagnosis Report: myproject
Project type: python
Overall score: 72/100  (Grade: C)

Components:
  CLAUDE.md quality         [################....] 81/100
  Documentation             [##############......] 70/100
  Skills                    [############........] 60/100
  Setup (rules/agents/hooks) [##########..........] 50/100
  Cross-references          [####################] 100/100

Missing:
  [ ] docs_guide.md
  [ ] docs/known_issues.md

Suggestions:
  1. Create a docs_guide.md to index your documentation
  2. Consider adding hooks in .claude/settings.json
```

### Generate

Create missing artifacts (dry run by default):

```bash
opsward generate .
opsward generate . --write   # actually create files
```

Generates CLAUDE.md, docs (architecture, conventions, known_issues, etc.),
skill templates, and agents — only what’s missing, never overwrites existing files.

### Maintain

Find stale references and drift:

```bash
opsward maintain .
```

```default
myproject: 3 issue(s)

  [stale_path → align] CLAUDE.md references `src/old_module.py` but it does not exist
  [sync_issue → align] `new_doc.md` exists in docs/ but is not listed in docs_guide.md
  [empty_doc → align] `conventions.md` appears to be an empty stub (12 bytes)
```

Each finding carries a recommended triage: **align** (the code is right, update the config), **revert** (the config is right, restore the code) or **ignore** (the reference is legitimately volatile). To ignore one, put `<!-- opsward: ignore-path -->` at the end of its line, or alone on the line before it; every path check (stale paths, the currency score, cross-references, ADR drift) then skips it.

**Contradictions are not judged here.** `opsward maintain` finds stale references deterministically across projects; for instructions that contradict each other, run Claude Code’s [`/doctor prompt-audit`](https://code.claude.com/docs/en/memory#audit-your-instruction-files) (v2.1.283 or later), which reports findings and changes nothing until asked.

**Config changelog** (opt-in): create `config_changelog.md` in the docs folder and give every change to the agent config (CLAUDE.md, AGENTS.md, `.claude/`) one dated line, newest first, saying what changed and why, e.g. `- 2026-10-20: moved the CLI-golden procedure out of CLAUDE.md (over budget); align`. Once the file exists, `opsward maintain` reports a `config_changelog` finding whenever a config commit is newer than the last changelog commit.

### Fleet

Diagnose many repos at once and roll the results up (grades, what is missing where, the weakest components, the worst repos):

```bash
opsward fleet ~/proj/a ~/proj/b            # explicit roots
opsward fleet --under ~/proj --depth 2     # every git repo under a folder
opsward fleet --under ~/proj --manifest ~/.local/share/opsward/fleet.json
opsward fleet --manifest ~/.local/share/opsward/fleet.json   # re-run the remembered fleet
```

`--manifest` remembers the fleet: it writes the roots and the latest name-keyed summary to that JSON file. The roots are this machine’s paths, so keep the manifest out of version control (opsward warns when it sits in a git work tree unignored).

### Weekly look

Where `diagnose` scores a package’s static setup, `opsward weekly` reads how agents actually behaved, from this machine’s Claude Code transcripts, and prints five numbers over the last 30 days with last run’s values beside them, each a share that is better higher: new source files written after a fleet search, installed skills used, package CLAUDE.md loaded before edit, `Component:` issues a week old or more since resolved (through `gh`; beside it, how many are filed a week, and of those closed as completed, for how many a later use could be checked, how many of these a later session imported, ran or loaded as a skill (as a ratio from five cases up), and how many cannot be told), and corrections that held: of the folders where a correction was written back at least a week ago, those where none was prompted again (the fix-at-source hook’s event log; a prompt that opens a session is a task and does not count; beside it, the share of corrections written back). It ends with one proposed target condition, the number that got worse the most. Report-only: you pick the change.

```bash
opsward weekly                  # a markdown page; records this run under ~/.local/share/opsward/weekly
opsward weekly --days 7 --format json --no-save
```

Only metadata is read (tool names, paths, skill names, times), never prompt or file text. In Python, `opsward.weekly.weekly(...)` takes every source as a keyword argument.

Sessions a program started (`claude -p`, the SDK) are counted apart and left out of the numbers, so one batch of evals does not decide a week.

**Week by week.** `opsward.trend` computes the same numbers for every past week, as far back as the transcripts go, and says of each whether it is better, worse, or cannot be told: a difference counts only when it is larger than the weeks differ among themselves. `refresh_page` draws the page (one chart per number, a letter where the setup changed) and hands it to your publisher. It reads [astern](https://github.com/addaix/astern)’s metadata-only index, so months of transcripts take seconds after the first scan (`pip install "opsward[trend]"`).

```python
from opsward import trend

result = trend.trend(trend.load_sources(), since="2026-07-06")
html = trend.render_page(
    result, marks=[{"date": "2026-10-03", "letter": "A", "label": "a new rule"}]
)
```

More sessions use more skills whatever the setup, so skill use is also counted at a fixed number of sessions, and is called better only when that rises too.

Under a heading of its own the page says what the weeks cost (`opsward.trend_cost`): token units weighted by price, their share by model family and by effort, what set the main sessions’ work off (the person, a finished background task, another session, a schedule), and the longest run of messages from other sessions with no person in between. None of these has a good side, and each says what can mislead in it.

**A team roster from the primitives.** `opsward roster PROJECT` writes `roster.yaml` from the `metadata.equerry` of the skills and agents under `.claude/` (a flow map: `equerry: {team: legal, class: mechanic, origin: agent, version: "2", status: active}`, plus optional `origin_ask`, `author_model`, `sources`), one entry per primitive with id `team/name`, so the roster is derived and never hand-kept. It writes nothing and exits 2 when a declaration is malformed; `--check` writes nothing either and exits 1 when the file on disk is not what the primitives declare. Part 2 of [#82](https://github.com/addaix/opsward/issues/82) (a with/without eval of one primitive) is not built.

**As a scheduled job.** `python -m opsward.scheduled` is the quiet form: it reads every Claude home [astern](https://github.com/thorwhalen/astern) knows (else `~/.claude`), always saves the run to its own history (`scheduled/` under the weekly folder, only after the report went out), adds the memory audit’s count of stranded rules, and prints nothing unless a number newly crossed a threshold; then it updates one standing issue in the configured repository (found by a hidden marker and its author, never duplicated; a comment carries the news, since an edit notifies nobody) and says all clear once when every number is back, or prints the report when none is configured. The whenthen intent `opsward-weekly` ships as package data (`opsward/data/intents/opsward-weekly.json`; `python -m opsward.scheduled --print-intent` prints its path; register it with `whenthen intent-add --from <that path>` and `whenthen add opsward-weekly --intent opsward-weekly --every 7d`). Thresholds, homes and the repository come from `~/.config/opsward/weekly.json` (or `$OPSWARD_WEEKLY_CONFIG`):

```json
{"repo": "owner/name", "days": 30, "homes": ["~/.claude"],
 "thresholds": {"search_before_write": {"min": 0.6}, "stranded_rules": {"max": 3}}}
```

With a `page` section the job also republishes the week-by-week page: `{"page": {"since": "2026-07-06", "publish": ["my-publisher", "{file}"], "marks": [...], "notes": {...}, "worry": {...}, "own_packages": ["my-lib", "~/my_packages.pth"], "appendix": "~/more.html"}}`, every key optional. `notes` says what can mislead in a number, `worry` how much it matters; with `own_packages` the page also shows how many new source files import a package of yours (not counting tests, scratch files and folders named in `leave_out`). `fixes` (beside `page`) maps a number to what to do about it, and the issue says it when that number crosses its line. Every threshold but `stranded_rules` is a `min`.

In Python, `opsward.scheduled.run(update_issue=...)` takes the issue update as a seam, so a test or another tracker can stand in for `gh`.

### Reach: which skills a session can get to

A large library does not fit in the skill listing, so many skills are listed by name only, and one that nothing names is installed but in practice never used. `opsward reach` reads the user-level skills (`~/.claude/skills`) and says how many hops each is from what every session sees: 0 when it is listed with its description, 1 when the home’s `CLAUDE.md`, its rules or an agent names it, one more for each skill on the way. It then lists the skills nothing leads to. Report-only.

```bash
opsward reach                   # a markdown page
opsward reach my-project        # and what that project's instructions, agents and settings bring nearer, or put out of reach
opsward reach --days 30         # and which skills no session loaded, counted as `opsward weekly` counts them
```

A skill’s name counts when it is written as a name: a path, a name of several words, or a one-word name in backticks or bold, or beside the word “skill”. What hooks, plugins or the person typing tell a session is not seen.

### Decision records

`opsward decision new "title"` allocates the next numbered record (ADR) and `opsward decision note "…"` adds one line to the decision log; both are dry runs unless `--write`. `opsward decision check` is a gate for CI: it exits 1 when two records share an id, when “Superseded by 0012” is not answered in 0012, when a Markdown link in or to a record leads nowhere, or when code names a record that git’s history shows was once here. It reads folders named `decisions`, `adr` or `adrs`, with ids of three or four digits. What may be another repository’s record is printed as a note and never fails; `opsward: ignore-path` on a line leaves that line out.

### Memory audit

Claude Code’s auto-memory is kept per working directory, so a correction that holds for every project, once saved as a `feedback` memory in one folder, loads only there. `opsward memory-audit` lists those memories and, for each one, says whether it reads as project-specific or fleet-wide (and why), which memories in other folders say nearly the same thing, which skill (or `~/.claude/CLAUDE.md`) should own a fleet-wide one, found as `opsward triage` finds an owner, and the line that perhaps says it already (a match of words, for you to compare), and which memories are stubs that only point elsewhere. Report-only: it never moves or deletes a memory.

```bash
opsward memory-audit                          # feedback memories, as a markdown table
opsward memory-audit --kinds feedback,user --format json
```

The scope test is a heuristic (it looks for habit wording and for the project’s own name). In Python, `opsward.memory_audit.audit(classify=...)` takes a judge instead, and `similarity=` takes another duplicate measure.

### Skill triage: which skill should have caught it

When someone notes a problem (a person’s “that’s wrong”, a failed check, a review finding), `opsward triage` traces it to the instruction that should have prevented it, over any set of instruction roots (skill folders, `CLAUDE.md` / `AGENTS.md` files), each labelled with a layer (`core`, a client’s name). It answers with a verdict: `coverage` (no skill owns the subject), `content` (the owner holds no rule about it), `routing` (the rule exists, its skill was not loaded), `adherence` (loaded, held the rule, not followed: move it up a rung, to a check or a hook, rather than repeat it), or `unknown-routing` (no evidence of what was loaded). It suggests only; a person decides, and the decision is recorded.

```bash
opsward rules "opening hours" ~/.claude/skills:core ./client-skills:acme   # do we have a rule about X?
opsward triage "the plan put a museum visit at 2 a.m." --transcript session.jsonl
opsward triage-notes notes.jsonl --format json      # verdicts over many notes: ids only, never their text
opsward overlap ~/.claude/skills                    # descriptions that share most words: routing confusion
opsward proposals add content temporal-reasoning "Opening hours bound every visit." --layer core
opsward proposals decide P0001 approved --by <who>  # then ls, applied --applied-in <PR or version>
```

Rules are the list items, paragraphs and table rows inside the files (toolery’s `rules` harvester), matched by BM25; scores are the IDF-weighted share of the note’s subject words a rule or a skill holds. A client skill that declares `metadata: {specialises: <core>}` and says `Overrides TR-3: ...` is linked to the core rule it replaces. The same proposals store governs rules kept as data: `opsward.datarules` keeps a parser’s patterns as a plain-words description with positive and negative examples (the regex stored, never shown), checks them, and diffs two rule sets over a corpus (what would now be read, what would no longer be), so an approver decides from sentences and examples (proposal kind `pattern`). Settings (roots by layer, `approvers` by layer, one name or a list, `*` for the rest; `overriders`; the proposals file; thresholds) are read from `~/.config/opsward/triage.yaml` or `$OPSWARD_TRIAGE_SETTINGS`. The gate fails closed: a layer with no approver cannot have a proposal approved, the proposer cannot name the approver, and an override is recorded with its reason. The store is safe for several writers on one machine (each write is locked; ids are random); a host with its own sign-in passes `ProposalStore(..., may_decide=)`. In Python, `opsward.triage.triage(..., search=)` takes any toolery search backend (`toolery.IrBackend` for semantic search).

### Skills as subagents

A skill that does bulky or read-heavy work can also run in its own context, through a thin twin agent file under `.claude/agents/` that preloads the skill. A skill opts in to a subagent twin with a `coact:` block (`tools`, `model`) in its frontmatter; the older `metadata: subagent: "true"` is a deprecated alias that `opsward maintain` reports for one more release. coact turns the skill into an agent definition and writes the file (`coact.complete`, `coact.emit_agent`); opsward decides which skills get a twin and checks that each stays in sync. `opsward generate --write` creates the twins (never overwriting), `opsward maintain` reports a missing, stale or hand-written one, and the shipped `opsward-subagents` skill applies the criterion to a repo.

### Primitive cards

A card is a one-page visual summary of one skill, subagent, hook or group of them, for the person who owns the setup: what it does, what fires it, its steps, what it reads and returns, what calls it and what it hands off to. Its source is a small `card.json` beside the primitive (`<name>.card.json` beside an agent or hook file); the SVG drawn from it sits beside it and is committed, so a README or `SKILL.md` links it by relative path and it shows on any Git host, light or dark, at phone width.

```bash
opsward cards render skills/my-skill          # card.json -> card.svg
opsward cards ack my-skill                    # "this card holds for the primitive as it is now"
opsward cards check                           # every card behind ~/.claude's skills, agents, hooks
opsward cards ls --format json
```

`check` exits 1 when a card fails: `stale` (the primitive’s description, headings or docstring changed since the last `ack`), `unreviewed`, `unrendered` (the SVG is missing or was drawn from other JSON), `missing-source`, `duplicate-name` or `invalid` (the JSON breaks `opsward/data/card.schema.json`); `re-render` (an older renderer drew it) and `re-ack` (an older fingerprint algorithm) are advice. Prose edits do not flag a card. `--source FILE` limits the check to the cards that list FILE, which is what an editor hook asks after an edit. In Python, `opsward.svgcard.render_card(card)` draws one, and a drawing that should look like the same family builds on `opsward.svgkit` (`KIND_COLOURS`, `TOKENS`, a scoped `style_block`, text measuring and wrapping, icons, chips). Decision record: [0013](misc/docs/decisions/0013-primitive-cards.md).

### Output Formats

All CLI commands support `--format json` for machine-parseable output:

```bash
opsward diagnose . --format json
opsward generate . --format json
opsward maintain . --format json
```

---

## Claude Code Mode (AI-enhanced)

Install opsward’s skills into Claude Code, and Claude becomes an intelligent
layer on top of the deterministic tools. It doesn’t just run opsward — it goes
beyond the heuristic scores by reading actual source code, reasoning about
accuracy, and making intelligent edits.

### Install Skills

```bash
opsward install-skills --write                    # into ./.claude/ (project-level)
opsward install-skills --global-install --write   # into ~/.claude/ (all projects)
```

### What the Skills Do

Once installed, these skills activate automatically in Claude Code when you ask
the right thing:

| Skill              | Trigger                     | What it does                                                                           |
|--------------------|-----------------------------|----------------------------------------------------------------------------------------|
| `opsward`          | “check my setup”, “opsward” | Diagnose → decide next step → generate or maintain → re-diagnose                       |
| `opsward-diagnose` | “audit my AI config”        | Run `opsward diagnose`, then read code to assess semantic quality, offer fixes         |
| `opsward-generate` | “scaffold AI setup”         | Run `opsward generate`, then read the codebase and replace templates with real content |
| `opsward-maintain` | “check for staleness”       | Run `opsward maintain`, then check for semantic drift (docs that no longer match code) |

### How It Works

1. **Opsward CLI** runs deterministic checks (regex scoring, path validation, template substitution) — fast, reproducible, no AI
2. **Claude reads the output** and adds deeper analysis: reads actual source code, checks if docs match reality, verifies commands are correct
3. **Claude proposes fixes** — not just what opsward suggests, but what it discovers by understanding the code
4. **Claude applies fixes** with user approval, then re-runs opsward to show improvement

The CLI provides the structural analysis. Claude provides the semantic understanding and action.

### Permissions

The skills use Claude Code’s standard permission model — no special permissions are
assumed or required:

- **Read-only operations** (reading files, searching code, running `opsward diagnose`): always safe, used freely
- **Write operations** (creating docs, editing CLAUDE.md): Claude Code prompts the user for each action per their permission settings
- **Destructive operations** (deleting files, removing content): always ask for explicit confirmation

If you want faster workflows (e.g., auto-approve file creation during generation),
you can configure that in your Claude Code permission settings — but opsward skills
never assume it.

---

## What It Checks

**CLAUDE.md quality** (6 dimensions):

- Commands & workflows — are build/test/lint commands documented?
- Architecture clarity — is there a module map with role descriptions?
- Conventions — are project-specific style rules present?
- Conciseness — is the file scannable, not bloated?
- Currency — do referenced paths actually exist?
- Actionability — are instructions specific enough to act on?

**Documentation completeness**: docs_guide.md, architecture.md, conventions.md,
known_issues.md, and content quality.

**Skills & agents**: SKILL.md presence, descriptions, setup-auditor agent.

**Cross-references**: paths in CLAUDE.md validated against the filesystem.

**Portability**: sections where a render (CLAUDE.md, GEMINI.md, …) drifts from AGENTS.md, 10 points each; never how many hosts a repo covers. Without an AGENTS.md it is not scored and its weight goes to CLAUDE.md quality (ADR 0012).

**Overall health**: weighted score (A–F grade) combining all components.

**Security advisories** (reported, never scored; modelled on the OWASP Top 10 for agentic applications): unrestricted Bash in a skill’s `allowed-tools` or in `permissions.allow`, `bypassPermissions`, a download piped into a shell, `eval` of a built string, unpinned `npx`/`uvx` packages in hooks and MCP servers, text that tries to override the agent’s other instructions, and committed credentials. They are heuristics, so they never move the grade or fail `--min-score`.

## Python API

```python
from pathlib import Path
from opsward import scan, diagnose, generate, generate_skills, maintain
from opsward import recommend_skills, validate_skill_spec

sr = scan(".")
report = diagnose(sr)
print(report)  # human-readable report card
print(report.grade)  # 'A', 'B', 'C', 'D', or 'F'

files = generate(sr)  # list[GeneratedFile]
issues = maintain(sr)  # list[MaintenanceSuggestion]

# Recommend ecosystem skills based on tech stack
recs = recommend_skills(sr)  # list[SkillRecommendation]

# Validate skills against agentskills.io spec
for skill in sr.skills:
    violations = validate_skill_spec(skill)

# Install skills programmatically
skill_files = generate_skills(Path.home() / ".claude")
```

### Evals (opt-in, report-only)

The rubric scores form; evals ask whether a config actually helps. They make model calls, so they never gate and never run by default:

```python
from pathlib import Path
from opsward.evals import (
    judge_claude_md,
    anthropic_judge,
    run_golden_tasks,
    GoldenTask,
    anthropic_agent,
)

# LLM-as-judge for the subjective dimensions (actionability, conciseness), next to the rubric's score
print(
    judge_claude_md(Path("CLAUDE.md").read_text(), judge=anthropic_judge(), samples=3)
)

# Golden tasks: does the agent honour a convention with the config, and not without it?
tasks = [GoldenTask("kw-only", "Write a function f(a, b, c).", expect=[r"\*,"])]
print(
    run_golden_tasks(
        tasks, agent=anthropic_agent(), config=Path("CLAUDE.md").read_text(), runs=3
    )
)
```

`pip install 'opsward[eval]'` for the paid judge and agent. Without them, `judge_claude_md` defaults to `rubric_judge` (opsward’s own rubric, free) and `echo_agent` exercises the golden-task harness without a model.

From the shell, `opsward eval` runs both and exits 0 whenever it ran (a report, never a gate; 2 on a usage error). It finds a repo’s golden tasks at `<docs>/evals/golden_tasks.json` (`misc/docs/` for Python, `docs/` for JS/TS) unless `--tasks` names a file:

**One skill or agent.** `opsward eval PROJECT --primitive NAME` runs the same golden tasks with that primitive’s text installed next to CLAUDE.md and without it, and reports both pass rates, the delta, and a `FLAG` when the delta is below `--min-delta` (default 0: the primitive does worse than none). Name a skill and its twin agent as `skill:NAME` or `agent:NAME`. Still a report (exit 0); the free default runs only the harness, and a real model run is `--judge anthropic`, which costs money. In Python: `run_primitive_eval(tasks, agent=..., config=..., primitive=find_primitive(scan_result, name))`.

**Does the skill load at all?** `opsward eval PROJECT --primitive NAME --trigger cases.json` checks a skill’s description rather than its text. Each case is a request and whether the skill should load for it, near-misses included:

```json
{"triggers": [
  {"id": "t1", "prompt": "What should I call this package?", "should_load": true},
  {"id": "t2", "prompt": "Rename this variable", "should_load": false, "why": "plain editing"}
]}
```

By default no session starts: the cases are checked and the number of sessions is given. With `--judge anthropic` every case runs `--runs` times as a fresh headless Claude Code session in PROJECT (paid, and billed to `ANTHROPIC_API_KEY` when that is set; needs the `claude` command), and a program reads from the session’s events whether it called the skill or read its `SKILL.md`. Passes are counted per direction, because a description that fires on everything passes every “should load” case. The report also says how many skills the session was offered, since a neighbour can take the request; a session that was not offered the skill stops the run. A session has four tools (`Skill`, `Read`, `Glob`, `Grep`) and no MCP server, but your hooks and the project’s run in it as in any session. In Python: `opsward.triggers.run_triggers(cases, skill=..., runner=claude_runner(project))`, where the runner is yours to replace.

```bash
opsward eval .                                   # free: the rubric judge and the echo agent
opsward eval . --judge anthropic --samples 3     # paid model calls (pip install 'opsward[eval]')
opsward eval . --tasks evals.json --runs 5 --format json
```

From Python, `judge=claude_cli_judge()` asks the judge’s questions through the Claude Code CLI on a Claude subscription, without an API key (`pip install 'opsward[claude-cli]'`). It first checks that the CLI is signed in to a subscription.

## CI Integration

Use opsward in CI to enforce AI setup quality:

```bash
# Fail if overall score drops below 60
opsward diagnose . --min-score 60

# Machine-parseable output for CI tooling
opsward diagnose . --format json --min-score 60
```

```yaml
# .github/workflows/ai-setup-check.yml
name: AI Setup Check
on: [pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install opsward
      - run: opsward diagnose . --min-score 60
```

Two gates, for two jobs: `diagnose --min-score` is the cheap scored gate, and `lint` is the strict one, pass or fail with no score. `lint` checks every project skill against the agentskills.io spec and the hooks config for shapes Claude Code silently ignores, and exits 1 on any finding:

```bash
opsward lint .                          # opsward's own spec check, plus skill.validate() when installed
opsward lint . --validators opsward     # only opsward's check
pip install 'opsward[lint]'             # adds the `skill` package's validate()
# external linters, opt-in by name (opsward does not install them; `auto` never runs them):
npm install -g agnix                    # --validators agnix
pip install skillcheck                  # --validators skillcheck
pip install skillsaw                    # --validators skillsaw (adds a skill-description token budget)
```

One brief for every agent host: `AGENTS.md` is the canonical, and each host’s own file (`CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, …) is a symlink, an `@AGENTS.md` import, or a copy that can drift. `portability` shows which hosts find instructions and every section where a render differs from `AGENTS.md`; `fleet` rolls the same counts up across repos. With `opsward[lint]` installed, `portability` also lists project skills rendered for a host whose format drops some of their fields (`allowed-tools`, `license`, bundled resources): the `lossy` kind, reported and never scored. A `CLAUDE.md` that is `@AGENTS.md` plus Claude-only deltas is scored as Claude reads it, with the import inlined.

```bash
opsward portability .                   # host coverage table + drift findings (report-only)
opsward portability . --format json
```

The repo ships a reusable GitHub Action and pre-commit hooks:

```yaml
# a workflow step, after actions/checkout
- uses: addaix/opsward@<a release tag>
  with:
    min-score: "70"   # "" skips the scored gate
    lint: "true"
```

```yaml
# .pre-commit-config.yaml
- repo: https://github.com/addaix/opsward
  rev: <a release tag>
  hooks:
    - id: opsward-lint
    - id: opsward-diagnose
      args: [--min-score, "70"]
```

## Related Work

| Project                                                                                  | Relationship                                                                     |
|------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [spec-kit](https://github.com/github/spec-kit) (GitHub)                                  | Template-based scaffolding for 20+ AI agents. No diagnosis/scoring/maintenance.  |
| [claude-code-skill-factory](https://github.com/alirezarezvani/claude-code-skill-factory) | Inside-agent builders for skills, agents, hooks. Good for interactive authoring. |
| [ccexp](https://github.com/nyatinte/ccexp)                                               | Interactive TUI for browsing Claude Code config files. Complements opsward.      |
| [npx skills](https://github.com/vercel-labs/skills) (Vercel)                             | Cross-platform skill package manager. Opsward-generated skills are compatible.   |
| [awesome-agent-skills](https://github.com/VoltAgent/awesome-agent-skills)                | 549+ community skills from official dev teams.                                   |
| [awesome-claude-code](https://github.com/hesreallyhim/awesome-claude-code)               | Best single index of the Claude Code ecosystem.                                  |
| [wshobson/agents](https://github.com/wshobson/agents)                                    | Pre-built plugin monorepo (72 plugins, 112 agents, 146 skills).                  |
| [Mintlify skill.md](https://www.mintlify.com/blog/skill-md)                              | Auto-generates skill.md from docs sites. Same philosophy, different input.       |
