> built 2026-12-29 00:40 UTC from c58524c (main) · opsward 0.0.91. Details: build_info.json

# index.html.md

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


# api.html.md

# API reference

| [`opsward`](_autosummary/opsward.html.md#module-opsward)   | Diagnose, generate, and maintain the AI agent setup of your projects.   |
|---------------------------------------------------------------------------|-------------------------------------------------------------------------|


# _autosummary/opsward.html.md

# opsward

Diagnose, generate, and maintain the AI agent setup of your projects.

### Modules

| [`base`](_autosummary/opsward.base.html.md#module-opsward.base)                                           | All dataclasses and type definitions for opsward.                                                                                                         |
|---------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`candidates`](_autosummary/opsward.candidates.html.md#module-opsward.candidates)                               | Improvement candidates, opened as unmerged pull requests for a human (opsward#95).                                                                        |
| [`cards`](_autosummary/opsward.cards.html.md#module-opsward.cards)                                         | Primitive cards: a visual one-page summary of one agent primitive, kept in sync with it.                                                                  |
| [`cli`](_autosummary/opsward.cli.html.md#module-opsward.cli)                                             | CLI dispatch for opsward.                                                                                                                                 |
| [`data`](_autosummary/opsward.data.html.md#module-opsward.data)                                           | Bundled package resources for opsward, accessed via `importlib.resources.files("opsward.data")`.                                                          |
| [`datarules`](_autosummary/opsward.datarules.html.md#module-opsward.datarules)                                 | Rules kept as data: patterns a person reads as sentences and examples, never as regexes.                                                                  |
| [`decision_check`](_autosummary/opsward.decision_check.html.md#module-opsward.decision_check)                       | Are a repository's decision records linked soundly? A pass-or-fail check for CI.                                                                          |
| [`decisions`](_autosummary/opsward.decisions.html.md#module-opsward.decisions)                                 | Decision capture: numbered ADRs, the one-line decision log, and their drift.                                                                              |
| [`discover`](_autosummary/opsward.discover.html.md#module-opsward.discover)                                   | Optional cross-repo asset discovery, delegating to the `toolery` package.                                                                                 |
| [`evals`](_autosummary/opsward.evals.html.md#module-opsward.evals)                                         | Eval harness (opsward#17, gap 3): opt-in, report-only quality signals beyond the rubric.                                                                  |
| [`fleet`](_autosummary/opsward.fleet.html.md#opsward.fleet)(roots, \*[, diagnose_root, check_dirs])        | Diagnose every root and aggregate.                                                                                                                        |
| [`generate`](_autosummary/opsward.generate.html.md#opsward.generate)(scan_result, \*[, agents_md, hooks])     | Determine which artifacts are missing, render templates, return files to create.                                                                          |
| [`lint`](_autosummary/opsward.lint.html.md#module-opsward.lint)                                           | Schema lint (opsward#17, gap 2): spec and config violations, pass or fail, no score.                                                                      |
| [`maintain`](_autosummary/opsward.maintain.html.md#opsward.maintain)(scan_result, \*[, previous_report, ...]) | Detect maintenance issues and return suggestions.                                                                                                         |
| [`memory_audit`](_autosummary/opsward.memory_audit.html.md#module-opsward.memory_audit)                           | Memory audit: fleet-wide rules stranded in project-local auto-memory, and who should own them.                                                            |
| [`portability`](_autosummary/opsward.portability.html.md#module-opsward.portability)                             | Multi-host portability: which agent hosts a repo satisfies, and canonical↔render drift.                                                                   |
| [`publication`](_autosummary/opsward.publication.html.md#module-opsward.publication)                             | Publication projects: a book or report repository run by agents (opsward#114).                                                                            |
| [`reach`](_autosummary/opsward.reach.html.md#module-opsward.reach)                                         | Which user-level skills a session can get to from what it always sees, and which nothing names.                                                           |
| [`recommend`](_autosummary/opsward.recommend.html.md#module-opsward.recommend)                                 | Recommend skills from the ecosystem based on project tech stack.                                                                                          |
| [`repairs`](_autosummary/opsward.repairs.html.md#module-opsward.repairs)                                     | How much of the merged work had to be repaired: read from the history of local checkouts.                                                                 |
| [`roster`](_autosummary/opsward.roster.html.md#module-opsward.roster)                                       | A team roster generated from `metadata.equerry` (opsward#82, part 1).                                                                                     |
| [`scan`](_autosummary/opsward.scan.html.md#opsward.scan)(project_root, \*[, claude_config_dir, ...])      | Scan *project_root* and return a ScanResult.                                                                                                              |
| [`scheduled`](_autosummary/opsward.scheduled.html.md#module-opsward.scheduled)                                 | `opsward weekly` and `memory-audit` as a scheduled job that speaks only when it must (opsward#95).                                                        |
| [`score`](_autosummary/opsward.score.html.md#module-opsward.score)                                         | Pure scoring functions.                                                                                                                                   |
| [`security`](_autosummary/opsward.security.html.md#module-opsward.security)                                   | Security advisories (opsward#17, gap 5): "valid" is not "safe to ship".                                                                                   |
| [`subagents`](_autosummary/opsward.subagents.html.md#module-opsward.subagents)                                 | Reuse a skill as a subagent: declare it in the skill, generate the twin, check the sync.                                                                  |
| [`svgcard`](_autosummary/opsward.svgcard.html.md#module-opsward.svgcard)                                     | Draw a primitive card as one self-contained SVG, with [`opsward.svgkit`](_autosummary/opsward.svgkit.html.md#module-opsward.svgkit).              |
| [`svgkit`](_autosummary/opsward.svgkit.html.md#module-opsward.svgkit)                                       | A small kit for self-contained, phone-first SVG infographics, in light and dark.                                                                          |
| [`trend`](_autosummary/opsward.trend.html.md#module-opsward.trend)                                         | The weekly look's numbers, week by week, as far back as the transcripts go.                                                                               |
| [`trend_cost`](_autosummary/opsward.trend_cost.html.md#module-opsward.trend_cost)                               | What the weeks cost in tokens and what set the work off: context for [`opsward.trend`](_autosummary/opsward.trend.html.md#module-opsward.trend). |
| [`triage`](_autosummary/opsward.triage.html.md#module-opsward.triage)                                       | Skill triage: which skill should have caught a noted problem, and what to propose.                                                                        |
| [`triggers`](_autosummary/opsward.triggers.html.md#module-opsward.triggers)                                   | Trigger eval (opsward#130): does a skill load when it should, and stay unloaded otherwise?                                                                |
| [`util`](_autosummary/opsward.util.html.md#module-opsward.util)                                           | Shared helpers for opsward.                                                                                                                               |
| [`weekly`](_autosummary/opsward.weekly.html.md#module-opsward.weekly)                                       | The weekly look: the agent setup's five numbers, against last week, and one proposed change.                                                              |


# _autosummary/opsward.base.html.md

# opsward.base

All dataclasses and type definitions for opsward.

### Classes

| [`AgentInfo`](_autosummary/opsward.base.html.md#opsward.base.AgentInfo)(name, path[, description])            | An agent found in .claude/agents/.                                         |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`ComponentScore`](_autosummary/opsward.base.html.md#opsward.base.ComponentScore)(name, score[, max_score, notes]) | Score for a single component (0–100) with optional notes.                  |
| [`DiagnosisReport`](_autosummary/opsward.base.html.md#opsward.base.DiagnosisReport)(project_root, project_type)     | Report card produced by scoring a ScanResult.                              |
| [`DocSpec`](_autosummary/opsward.base.html.md#opsward.base.DocSpec)(name, path[, size_bytes])               | A document found in the docs directory.                                    |
| [`GeneratedFile`](_autosummary/opsward.base.html.md#opsward.base.GeneratedFile)(target_path, content[, ...])      | A file to be written by the generate step.                                 |
| [`MaintenanceSuggestion`](_autosummary/opsward.base.html.md#opsward.base.MaintenanceSuggestion)(category, description)    | A single maintenance action proposed by maintain.py.                       |
| [`ProjectType`](_autosummary/opsward.base.html.md#opsward.base.ProjectType)(\*values)                           | Detected project type.                                                     |
| [`PublicationInfo`](_autosummary/opsward.base.html.md#opsward.base.PublicationInfo)([areas, missing_rules, ...])    | The layout of a publication project (a book or report repo run by agents). |
| [`RuleInfo`](_autosummary/opsward.base.html.md#opsward.base.RuleInfo)(name, path[, content])                 | A rule found in .claude/rules/.                                            |
| [`ScanResult`](_autosummary/opsward.base.html.md#opsward.base.ScanResult)(project_root[, project_type, ...])   | Everything we learned by reading (never writing) a target project.         |
| [`SkillInfo`](_autosummary/opsward.base.html.md#opsward.base.SkillInfo)(name, path[, has_skill_md, ...])      | A skill found in .claude/skills/.                                          |

### *class* opsward.base.AgentInfo(name, path, description='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An agent found in .claude/agents/.

### *class* opsward.base.ComponentScore(name, score, max_score=100, notes=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Score for a single component (0–100) with optional notes.

### *class* opsward.base.DiagnosisReport(project_root, project_type, scores=list(), missing_items=list(), suggestions=list(), weighted_score=None, advisories=list(), portability=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Report card produced by scoring a ScanResult.

#### *property* grade *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

A (90-100), B (80-89), C (70-79), D (60-69), F (<60).

* **Type:**
  Letter grade

#### *property* overall_score *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Weighted score if set (0.0 included), else simple average.

### *class* opsward.base.DocSpec(name, path, size_bytes=0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A document found in the docs directory.

### *class* opsward.base.GeneratedFile(target_path, content, overwrite_policy='skip')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A file to be written by the generate step.

### *class* opsward.base.MaintenanceSuggestion(category, description, diff='', triage='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A single maintenance action proposed by maintain.py.

### *class* opsward.base.ProjectType(\*values)

Bases: [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

Detected project type.

### *class* opsward.base.PublicationInfo(areas=dict(), missing_rules=(), top_level_dirs=(), has_map_markers=False, has_team_roster=False, has_team_ledger=False, claim_ledgers=(), generated=dict(), verifier='', verifier_guarded=False, checker_findings=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The layout of a publication project (a book or report repo run by agents).

Read by [`opsward.publication.read_publication()`](_autosummary/opsward.publication.html.md#opsward.publication.read_publication); see that module for the
layout. Paths are root-relative POSIX strings.

### *class* opsward.base.RuleInfo(name, path, content='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A rule found in .claude/rules/.

### *class* opsward.base.ScanResult(project_root, project_type=ProjectType.unknown, claude_md_path=None, claude_md_content='', skills=list(), agents=list(), rules=list(), hooks_path=None, hooks_config=None, docs=list(), has_docs_guide=False, docs_guide_path=None, agents_md_path=None, agents_md_content='', host_files=dict(), is_monorepo=False, monorepo_packages=list(), decisions=list(), global_skills=list(), global_skills_dir=None, fleet_relations=list(), publication=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Everything we learned by reading (never writing) a target project.

### *class* opsward.base.SkillInfo(name, path, has_skill_md=False, description='', frontmatter=dict(), line_count=0, is_link=False, real_path=None, canonical_path=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A skill found in .claude/skills/.


# _autosummary/opsward.candidates.html.md

# opsward.candidates

Improvement candidates, opened as unmerged pull requests for a human (opsward#95).

A candidate is one change the weekly look proposes and no agent applies. The only kind so far
is `stranded-rule`: a fleet-wide rule that sits in one folder’s auto-memory and that its
proposed owner (a skill, or the global `CLAUDE.md`) does not say yet. The candidate names the
rule and its owner; a person decides whether to move it, and merges or closes the PR.

Opening a PR is behind a flag that is **off by default** (`candidates.open_prs` in the weekly
config), and goes to the repository named by `candidates.repo`, which **must be private**: a
rule’s name and one-line description can name a client or a project, so [`open_candidates()`](_autosummary/opsward.candidates.html.md#opsward.candidates.open_candidates)
refuses a repository that is not (or whose visibility cannot be read). The PR adds one proposal
file under `PROPOSAL_DIR`; it never carries the memory body, and the texts are made inert
(no `@mention` or issue cross-reference reaches anyone).

The GitHub write is the seam `gh(*args) -> str` (default [`run_gh()`](_autosummary/opsward.candidates.html.md#opsward.candidates.run_gh)); tests pass a fake and
the real one is never run by them.

```pycon
>>> c = Candidate("stranded-rule", "use-uv", "skill:python-env", "Prefer uv over pip.")
>>> c.branch
'opsward/stranded-rule-use-uv-ad4ee5'
>>> c.path
'opsward-candidates/stranded-rule-use-uv-ad4ee5.md'
```

### Functions

| [`candidate_names`](_autosummary/opsward.candidates.html.md#opsward.candidates.candidate_names)(candidates)                        | `name -> owner` lines for the standing issue, each inert (code spans).                          |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| [`inert`](_autosummary/opsward.candidates.html.md#opsward.candidates.inert)(text)                                        | `text` as one line in a code span: no `@mention`, `owner/repo#N` link or markup fires.          |
| [`open_candidates`](_autosummary/opsward.candidates.html.md#opsward.candidates.open_candidates)(candidates, repo, \*[, gh, limit]) | Open each candidate as an unmerged PR in the private `repo`.                                    |
| [`repo_is_private`](_autosummary/opsward.candidates.html.md#opsward.candidates.repo_is_private)(repo, \*[, gh])                    | Whether `repo` is private; `False` when that cannot be read (unknown counts as public).         |
| [`run_gh`](_autosummary/opsward.candidates.html.md#opsward.candidates.run_gh)(\*args)                                     | `gh` with `args`; its stdout.                                                                   |
| [`stranded_candidates`](_autosummary/opsward.candidates.html.md#opsward.candidates.stranded_candidates)(memories)                      | One candidate per fleet-wide, non-stub memory its owner does not cover (`audit()['memories']`). |

### Classes

| [`Candidate`](_autosummary/opsward.candidates.html.md#opsward.candidates.Candidate)(kind, name, owner, description[, hint])   | One proposed change: its `kind`, the `name` of what it concerns, who should own it, and a line saying what.                             |
|------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| [`Opened`](_autosummary/opsward.candidates.html.md#opsward.candidates.Opened)(urls, errors)                                | What one [`open_candidates()`](_autosummary/opsward.candidates.html.md#opsward.candidates.open_candidates) call did: the PRs it opened and the candidates that failed. |

### *class* opsward.candidates.Candidate(kind, name, owner, description, hint='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One proposed change: its `kind`, the `name` of what it concerns, who should own it, and a line saying what.

#### body()

The proposal file: what was found and what a person is asked to decide.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### *property* slug *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Kind, a readable form of the name and a short hash of the exact name (so names that
differ by case, punctuation or a long tail, or are not ASCII, never share a branch).

### *class* opsward.candidates.Opened(urls, errors)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What one [`open_candidates()`](_autosummary/opsward.candidates.html.md#opsward.candidates.open_candidates) call did: the PRs it opened and the candidates that failed.

### opsward.candidates.candidate_names(candidates)

`name -> owner` lines for the standing issue, each inert (code spans).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.candidates.inert(text)

`text` as one line in a code span: no `@mention`, `owner/repo#N` link or markup fires.

```pycon
>>> inert("ping @alice about acme/x#3\nnow")
'`ping @alice about acme/x#3 now`'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.candidates.open_candidates(candidates, repo, \*, gh=<function run_gh>, limit=5)

Open each candidate as an unmerged PR in the private `repo`.

A candidate that already has a PR (open, merged or closed) is skipped, so a weekly run
never repeats a proposal. A branch left without a PR by a half-finished earlier run is
resumed, not wedged on. One candidate failing is recorded in `errors` and the next is
tried. At most `limit` PRs are opened per run. Nothing is merged. A repository that is
not private is refused (`ValueError`) before anything is written.

* **Return type:**
  [`Opened`](_autosummary/opsward.candidates.html.md#opsward.candidates.Opened)

### opsward.candidates.repo_is_private(repo, \*, gh=<function run_gh>)

Whether `repo` is private; `False` when that cannot be read (unknown counts as public).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.candidates.run_gh(\*args)

`gh` with `args`; its stdout. A failure raises `RuntimeError` with gh’s message.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.candidates.stranded_candidates(memories)

One candidate per fleet-wide, non-stub memory its owner does not cover (`audit()['memories']`).

```pycon
>>> m = {"scope": "fleet", "stub": False, "covered": False, "name": "x", "owner": "CLAUDE.md", "description": "d"}
>>> [c.name for c in stranded_candidates([m, {**m, "covered": True}, {**m, "scope": "project"}])]
['x']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Candidate`](_autosummary/opsward.candidates.html.md#opsward.candidates.Candidate)]


# _autosummary/opsward.cards.html.md

# opsward.cards

Primitive cards: a visual one-page summary of one agent primitive, kept in sync with it.

A *primitive* is a skill, a subagent, a hook, or a named group of them. Its card says, for
a human, what it does and how it fits: the job, what fires it, its steps, what it reads
and returns, what calls it and what it hands off to. The card’s source is a small JSON
file kept **next to the primitive**, so the two change in the same diff:

- `card.json` in a skill’s directory (beside `SKILL.md`);
- `<name>.card.json` beside an agent or hook file (`agents/x.md`, `hooks/x.py`).

The SVG drawn from it ([`opsward.svgcard`](_autosummary/opsward.svgcard.html.md#module-opsward.svgcard)) sits beside it (`card.svg` /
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

Publishing a card elsewhere is the caller’s business: [`iter_cards()`](_autosummary/opsward.cards.html.md#opsward.cards.iter_cards) and
[`svg_path()`](_autosummary/opsward.cards.html.md#opsward.cards.svg_path) give a publisher what it needs. Decision record:
`misc/docs/decisions/0013-primitive-cards.md`.

### Module Attributes

| [`CARD_GLOBS`](_autosummary/opsward.cards.html.md#opsward.cards.CARD_GLOBS)      | the root itself, skill directories one level down, and the usual layouts of a repository.   |
|------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| [`SCHEMA_KEYWORDS`](_autosummary/opsward.cards.html.md#opsward.cards.SCHEMA_KEYWORDS) | The JSON Schema keywords the built-in validator implements; the schema may use no other.    |

### Functions

| [`ack_card`](_autosummary/opsward.cards.html.md#opsward.cards.ack_card)(card, \*[, today, render])   | Record that the card holds for its primitive as it is now, write the JSON back, and redraw the SVG (its footer shows the date).                              |
|----------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`card_files`](_autosummary/opsward.cards.html.md#opsward.cards.card_files)(\*roots)                   | Every card file under `roots`: card files themselves, or directories searched in the layouts of [`CARD_GLOBS`](_autosummary/opsward.cards.html.md#opsward.cards.CARD_GLOBS). |
| [`card_status`](_autosummary/opsward.cards.html.md#opsward.cards.card_status)(card)                     | Classify one card against its primitive and its SVG.                                                                                                         |
| [`cards_for_source`](_autosummary/opsward.cards.html.md#opsward.cards.cards_for_source)(source, \*roots)     | The cards that list `source` among their sources.                                                                                                            |
| [`find_card`](_autosummary/opsward.cards.html.md#opsward.cards.find_card)(name, \*roots)              | The card file of the primitive called `name`.                                                                                                                |
| [`fingerprint`](_autosummary/opsward.cards.html.md#opsward.cards.fingerprint)(card)                     | `fp1:` and a short hash over the fingerprints of the card's `sources`.                                                                                       |
| [`installed_roots`](_autosummary/opsward.cards.html.md#opsward.cards.installed_roots)([config_dir])         | Where an agent home's installed primitives really live: each skill's directory, and the card file beside each installed agent or hook file.                  |
| [`iter_cards`](_autosummary/opsward.cards.html.md#opsward.cards.iter_cards)(\*roots)                   | Load every card under `roots` (default: this machine's installed primitives).                                                                                |
| [`load_card`](_autosummary/opsward.cards.html.md#opsward.cards.load_card)(path)                       | The card's JSON with `_path` set; a file that is not a JSON object loads as `{"_path": ..., "_error": ...}`, which every status reports as `invalid`.        |
| [`render_card_file`](_autosummary/opsward.cards.html.md#opsward.cards.render_card_file)(card, \*[, render])  | Write the card's SVG beside its JSON and return its path.                                                                                                    |
| [`source_fingerprint`](_autosummary/opsward.cards.html.md#opsward.cards.source_fingerprint)(path, text)        | The part of a primitive's file that says what the primitive does.                                                                                            |
| [`statuses`](_autosummary/opsward.cards.html.md#opsward.cards.statuses)(cards)                       | [`card_status()`](_autosummary/opsward.cards.html.md#opsward.cards.card_status) over many cards, plus `duplicate-name` across them.                                           |
| [`svg_path`](_autosummary/opsward.cards.html.md#opsward.cards.svg_path)(card_path)                   | `card.json` -> `card.svg`; `x.card.json` -> `x.card.svg`.                                                                                                    |
| [`validate_card`](_autosummary/opsward.cards.html.md#opsward.cards.validate_card)(card)                   | Problems with a card, as sentences; empty when it is valid.                                                                                                  |

### Classes

| [`CardStatus`](_autosummary/opsward.cards.html.md#opsward.cards.CardStatus)(name, path, state[, note])   | Where one card stands against its primitive.   |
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
in the layouts of [`CARD_GLOBS`](_autosummary/opsward.cards.html.md#opsward.cards.CARD_GLOBS).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### opsward.cards.card_status(card)

Classify one card against its primitive and its SVG.

* **Return type:**
  [`CardStatus`](_autosummary/opsward.cards.html.md#opsward.cards.CardStatus)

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

[`card_status()`](_autosummary/opsward.cards.html.md#opsward.cards.card_status) over many cards, plus `duplicate-name` across them.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`CardStatus`](_autosummary/opsward.cards.html.md#opsward.cards.CardStatus)]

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


# _autosummary/opsward.cli.html.md

# opsward.cli

CLI dispatch for opsward.

### Functions

| [`cards_ack`](_autosummary/opsward.cli.html.md#opsward.cli.cards_ack)(\*targets)                              | Record that each card still holds for its primitive as it is now, and redraw it.                                              |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------|
| [`cards_check`](_autosummary/opsward.cli.html.md#opsward.cli.cards_check)(\*targets[, source, format])          | Report cards out of step with their primitive; exit 1 if any fails.                                                           |
| [`cards_ls`](_autosummary/opsward.cli.html.md#opsward.cli.cards_ls)(\*targets[, format])                     | List primitive cards: state, kind, name and file.                                                                             |
| [`cards_render`](_autosummary/opsward.cli.html.md#opsward.cli.cards_render)(\*targets)                           | Write each card's SVG beside its JSON (card.json -> card.svg).                                                                |
| [`decision_check`](_autosummary/opsward.cli.html.md#opsward.cli.decision_check)([project_root])                    | Check that decision records are linked soundly: pass or fail, for CI (exit 1 on a broken link).                               |
| [`diagnose`](_autosummary/opsward.cli.html.md#opsward.cli.diagnose)(\*project_roots[, format, verbose, ...]) | Diagnose the AI agent setup of one or more projects.                                                                          |
| [`eval_`](_autosummary/opsward.cli.html.md#opsward.cli.eval_)(project_root, \*[, judge, samples, ...])    | Report-only evals of a project's agent setup: an LLM judge of CLAUDE.md, and golden tasks.                                    |
| [`find`](_autosummary/opsward.cli.html.md#opsward.cli.find)(query, \*project_roots[, kinds, ...])        | Find assets (skills, agents, docs) across one or more projects by QUERY.                                                      |
| [`fleet`](_autosummary/opsward.cli.html.md#opsward.cli.fleet)(\*project_roots[, under, depth, ...])       | Diagnose many projects at once and roll the results up into one fleet report.                                                 |
| [`generate`](_autosummary/opsward.cli.html.md#opsward.cli.generate)(\*project_roots[, write, format, ...])   | Generate missing AI setup artifacts for one or more projects.                                                                 |
| [`install_skills`](_autosummary/opsward.cli.html.md#opsward.cli.install_skills)([target, global_install, ...])     | Install opsward's Claude Code skills (and agents) into a project or globally.                                                 |
| [`lint`](_autosummary/opsward.cli.html.md#opsward.cli.lint)(\*project_roots[, validators, format])       | Check skill specs and the hooks config: pass or fail, no score (exit 1 on any finding).                                       |
| [`maintain`](_autosummary/opsward.cli.html.md#opsward.cli.maintain)(\*project_roots[, format])               | Check for stale references, out-of-sync docs, and other drift.                                                                |
| [`memory_audit`](_autosummary/opsward.cli.html.md#opsward.cli.memory_audit)([kinds, format])                     | List auto-memories that hold fleet-wide rules, and propose who should own each.                                               |
| [`new`](_autosummary/opsward.cli.html.md#opsward.cli.new)(title[, write, project_root, status, ...])    | Allocate the next numbered ADR for TITLE (dry run unless --write; never overwrites).                                          |
| [`note`](_autosummary/opsward.cli.html.md#opsward.cli.note)(text[, write, project_root])                 | Append TEXT as a dated one-line decision (a Y-statement) to decisions/log.md (dry run unless --write).                        |
| [`overlap`](_autosummary/opsward.cli.html.md#opsward.cli.overlap)(\*roots[, min_share, settings])           | Skill pairs whose descriptions share most of their subject words: candidates for routing confusion.                           |
| [`portability`](_autosummary/opsward.cli.html.md#opsward.cli.portability)(\*project_roots[, format])            | Show which agent hosts find project instructions, and how renders drift from AGENTS.md.                                       |
| [`proposals_add`](_autosummary/opsward.cli.html.md#opsward.cli.proposals_add)(kind, target, text, \*[, ...])      | Record a proposed change (KIND: content, routing, new-skill, rung-up, pattern) to TARGET, for a person to decide.             |
| [`proposals_decide`](_autosummary/opsward.cli.html.md#opsward.cli.proposals_decide)(pid, status, \*[, by, ...])      | Record a person's decision on proposal PID: approved, rejected, withdrawn; or applied (with --applied-in).                    |
| [`proposals_ls`](_autosummary/opsward.cli.html.md#opsward.cli.proposals_ls)(\*[, all, store, settings, format])  | The proposals waiting on a person's decision (--all: every proposal).                                                         |
| [`reach`](_autosummary/opsward.cli.html.md#opsward.cli.reach)(\*projects[, home, days, format])           | Report which user-level skills a session can get to, and which nothing names.                                                 |
| [`recommend`](_autosummary/opsward.cli.html.md#opsward.cli.recommend)(\*project_roots[, format])              | Recommend ecosystem skills based on the project's tech stack.                                                                 |
| [`roster`](_autosummary/opsward.cli.html.md#opsward.cli.roster)(project[, check, out])                     | Write (or check) roster.yaml from the metadata.equerry of skills and agents.                                                  |
| [`rules`](_autosummary/opsward.cli.html.md#opsward.cli.rules)(query, \*roots[, limit, min_share, ...])    | Do we have a rule about QUERY? The rules inside the skills and CLAUDE.md files, with owner, layer and [file:line](file:line). |
| [`triage`](_autosummary/opsward.cli.html.md#opsward.cli.triage)(note, \*roots[, loaded, transcript, ...])  | Which skill should have caught NOTE, was it loaded, does it hold the rule; and what to propose.                               |
| [`triage_notes`](_autosummary/opsward.cli.html.md#opsward.cli.triage_notes)(notes, \*roots[, text_field, ...])   | Triage every note in NOTES (a JSON-lines file or a folder) and summarise: verdicts, owners hit, notes nothing covers.         |
| [`weekly`](_autosummary/opsward.cli.html.md#opsward.cli.weekly)([days, format, no_save])                   | Print the agent setup's five numbers over the last DAYS, and one proposed change.                                             |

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


# _autosummary/opsward.data.html.md

# opsward.data

Bundled package resources for opsward, accessed via `importlib.resources.files("opsward.data")`.

Holds the generation templates (under `templates/`) and any other static
assets the generator installs into target projects. Never hardcode filesystem
paths to these resources – resolve them through `importlib.resources`.

### Modules

| [`templates`](_autosummary/opsward.data.templates.html.md#module-opsward.data.templates)   | Generation templates organized by target project type.   |
|--------------------------------------------------------------------------------------------|----------------------------------------------------------|


# _autosummary/opsward.data.templates.html.md

# opsward.data.templates

Generation templates organized by target project type.

`shared/` holds templates (and installable Claude Code skills) that apply to
any project; `python/` and `jsts/` hold language-specific variants. The
generator reads these via `importlib.resources` and substitutes
`${variable}` placeholders (`string.Template`) before writing to a target.


# _autosummary/opsward.datarules.html.md

# opsward.datarules

Rules kept as data: patterns a person reads as sentences and examples, never as regexes.

A parser’s patterns (what it reads as a day heading, a time, a price) drift the way skills
do: a line goes unread, someone asks for a new form, a test fails. This module keeps each
pattern as data that a person can approve without reading a regular expression:

* [`PatternRule`](_autosummary/opsward.datarules.html.md#opsward.datarules.PatternRule): an id, a plain-words `description` (“a day name, then a date,
  then a place”), `positive` and `negative` examples, and the `pattern` that
  implements it (generated by an agent or a tool, stored, never shown).
* [`check()`](_autosummary/opsward.datarules.html.md#opsward.datarules.check) runs a rule’s examples: what it should read and does not, what it should not
  read and does.
* [`behaviour_diff()`](_autosummary/opsward.datarules.html.md#opsward.datarules.behaviour_diff) compares two rule sets over a corpus of real lines: what would now be
  read, what would no longer be read. That diff, in plain words with examples, is what a
  proposal shows its approver ([`plain()`](_autosummary/opsward.datarules.html.md#opsward.datarules.plain)), recorded with
  [`opsward.triage.ProposalStore`](_autosummary/opsward.triage.html.md#opsward.triage.ProposalStore) (kind `pattern`).

Rules load from and save to JSON ([`load_rules()`](_autosummary/opsward.datarules.html.md#opsward.datarules.load_rules), [`save_rules()`](_autosummary/opsward.datarules.html.md#opsward.datarules.save_rules)), so the client’s
patterns live in the client’s repository and the mechanism here.

```pycon
>>> day = PatternRule("day-n", "the word Day and a number: Day 3",
...     positive=["Day 3", "DAY 12 - Munich"], negative=["Days later we met"],
...     pattern=r"(?i)^day\s+\d+\b")
>>> check(day)
{'missed': [], 'wrong': []}
>>> d = behaviour_diff([day], [], ["Day 3", "Tag 3", "Lunch"])
>>> d["no_longer_read"]
['Day 3']
>>> d["read_differently"]
[]
```

### Functions

| [`behaviour_diff`](_autosummary/opsward.datarules.html.md#opsward.datarules.behaviour_diff)(old, new, corpus)        | What changes over `corpus` when `old` rules become `new`: lines `now_read` (no old rule read them, a new one does), `no_longer_read` (the reverse), and `read_differently`: `(line, old ids, new ids)` for a line read by other rules than before (a parser that sorts lines into kinds changes most often this way).   |
|------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`check`](_autosummary/opsward.datarules.html.md#opsward.datarules.check)(rule)                             | The examples a rule gets wrong: `missed` (positives it does not read), `wrong` (negatives it reads).                                                                                                                                                                                                                    |
| [`load_rules`](_autosummary/opsward.datarules.html.md#opsward.datarules.load_rules)(path)                        | Rules from a JSON file: a list of objects with PatternRule's fields (others go to `extra`).                                                                                                                                                                                                                             |
| [`plain`](_autosummary/opsward.datarules.html.md#opsward.datarules.plain)(rule, \*[, diff, examples, what]) | A proposal as its approver reads it: the description, examples, and the corpus diff.                                                                                                                                                                                                                                    |
| [`reads`](_autosummary/opsward.datarules.html.md#opsward.datarules.reads)(rules, line)                      | The ids of the rules that read `line`.                                                                                                                                                                                                                                                                                  |
| [`save_rules`](_autosummary/opsward.datarules.html.md#opsward.datarules.save_rules)(rules, path)                 | Write rules as JSON (one object per rule, in order).                                                                                                                                                                                                                                                                    |

### Classes

| [`PatternRule`](_autosummary/opsward.datarules.html.md#opsward.datarules.PatternRule)(id, description[, positive, ...])   | One pattern, as a person reads it (description, examples) and as code runs it (pattern).   |
|--------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------|

### *class* opsward.datarules.PatternRule(id, description, positive=list(), negative=list(), pattern='', extra=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One pattern, as a person reads it (description, examples) and as code runs it (pattern).

#### extra *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

a host’s own fields, kept as they are

#### matches(line)

Whether this rule reads `line`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.datarules.behaviour_diff(old, new, corpus)

What changes over `corpus` when `old` rules become `new`: lines `now_read`
(no old rule read them, a new one does), `no_longer_read` (the reverse), and
`read_differently`: `(line, old ids, new ids)` for a line read by other rules than
before (a parser that sorts lines into kinds changes most often this way).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### opsward.datarules.check(rule)

The examples a rule gets wrong: `missed` (positives it does not read), `wrong`
(negatives it reads). Both empty means the rule passes its own examples.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### opsward.datarules.load_rules(path)

Rules from a JSON file: a list of objects with PatternRule’s fields (others go to
`extra`). A pattern that does not compile raises, naming its rule.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`PatternRule`](_autosummary/opsward.datarules.html.md#opsward.datarules.PatternRule)]

### opsward.datarules.plain(rule, `*`, diff=None, examples=5, what='Reads')

A proposal as its approver reads it: the description, examples, and the corpus diff.
Never the pattern. The diff quotes corpus lines: keep the text where those lines may be
(a client’s lines stay with the client’s store).

```pycon
>>> print(plain(PatternRule("t", "a day number in German: Tag 3", ["Tag 3"], ["Tagesausflug"]),
...             what="Reads as a day"))
Reads as a day: a day number in German: Tag 3
  for example: Tag 3
  but not: Tagesausflug
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.datarules.reads(rules, line)

The ids of the rules that read `line`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.datarules.save_rules(rules, path)

Write rules as JSON (one object per rule, in order).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/opsward.decision_check.html.md

# opsward.decision_check

Are a repository’s decision records linked soundly? A pass-or-fail check for CI.

`opsward decision check` reads the tracked files and fails on, with file and line:

- **two records with one id** in one folder;
- **a supersession told on one side only**: 0007 says “Superseded by [0012](0012-x.md)”, or
  its status is “Superseded by ADR-0012”, and 0012 does not name 0007 (and the same for
  “Supersedes”);
- **a link that leads nowhere**: an inline Markdown link to a file, in a record, or to a
  record, in any document; and a record’s path in code that git’s history shows was once here.

A build that fails for nothing costs more than a missed hint, so a finding fails only when the
repository itself proves it. What another repository may explain is a **note**, printed and never
failing: a record’s path or an id (`ADR-0042`) in code that was never here. Not looked at:
reference-style links, link targets without a file extension, outside the repository, in a
submodule or ignored by git, fenced blocks, tests, and lines marked `opsward: ignore-path`.

Records are the files of folders named `decisions`, `adr` or `adrs` with an id of three or
four digits (`0007-x.md`, `ADR-007-x.md`). [`opsward.decisions.check_decisions()`](_autosummary/opsward.decisions.html.md#opsward.decisions.check_decisions) is the
wider, heuristic look that `maintain` takes.

### Module Attributes

| [`FOLDERS`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.FOLDERS)         | Folder names that hold decision records.                                        |
|------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`EXAMPLE_FOLDERS`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.EXAMPLE_FOLDERS) | Folders whose records and references are examples, not the repository's own.    |
| [`CODE_SUFFIXES`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.CODE_SUFFIXES)   | Files read for references to a record.                                          |
| [`MAX_BYTES`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.MAX_BYTES)       | A larger file, or a longer line, is generated or data; reading it buys nothing. |
| [`HEAD_LINES`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.HEAD_LINES)      | the status part, not the discussion further down.                               |

### Functions

| [`check`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.check)(root)                                    | The findings for the git repository at *root*; `ValueError` when git cannot read it.       |
|-------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------|
| [`check_texts`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.check_texts)(texts, \*, names[, was_here, ...]) | The findings for *texts* (path to content), given every tracked name.                      |
| [`record_id`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.record_id)(path)                                | The id of the decision record at *path*, without leading zeros; `None` for any other file. |

### Classes

| [`Finding`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.Finding)(path, line, problem[, fails])   | One broken link: where, what, and whether a build should fail on it.   |
|------------------------------------------------------------------------------------------|------------------------------------------------------------------------|

### opsward.decision_check.CODE_SUFFIXES *= frozenset({'.cjs', '.css', '.go', '.html', '.js', '.jsx', '.mjs', '.py', '.pyi', '.rs', '.sh', '.toml', '.ts', '.tsx', '.yaml', '.yml'})*

Files read for references to a record. Anything else is data or binary.

### opsward.decision_check.EXAMPLE_FOLDERS *= frozenset({'_\_tests_\_', 'examples', 'fixtures', 'templates', 'test', 'testdata', 'tests'})*

Folders whose records and references are examples, not the repository’s own.

### opsward.decision_check.FOLDERS *= ('decisions', 'adr', 'adrs')*

Folder names that hold decision records.

### *class* opsward.decision_check.Finding(path, line, problem, fails=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One broken link: where, what, and whether a build should fail on it.

### opsward.decision_check.HEAD_LINES *= 30*

the status part, not the discussion further down.

* **Type:**
  Where a record says what it is

### opsward.decision_check.MAX_BYTES *= 1000000*

A larger file, or a longer line, is generated or data; reading it buys nothing.

### opsward.decision_check.check(root)

The findings for the git repository at *root*; `ValueError` when git cannot read it.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Finding`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.Finding)]

### opsward.decision_check.check_texts(texts, \*, names, was_here=<function \_nothing>, is_ignored=<function \_nothing>)

The findings for *texts* (path to content), given every tracked name.

*was_here* says whether a path was ever tracked, *is_ignored* whether git ignores it.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Finding`](_autosummary/opsward.decision_check.html.md#opsward.decision_check.Finding)]

### opsward.decision_check.record_id(path)

The id of the decision record at *path*, without leading zeros; `None` for any other file.

```pycon
>>> record_id("docs/adr/007-the-seams.md"), record_id("misc/docs/decisions/0012-x.md")
('7', '12')
>>> record_id("docs/adr/0000-template.md"), record_id("notes/0007-x.md"), record_id("adr/2026-12-28-x.md")
(None, None, None)
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/opsward.decisions.html.md

# opsward.decisions

Decision capture: numbered ADRs, the one-line decision log, and their drift.

Two tiers, per ADR 0010 and `misc/docs/research/adr_and_home_finding.md`: a
trivial or medium decision is one **Y-statement** line appended to `decisions/log.md`
(“In the context of …, facing …, we decided for …, to achieve …, accepting …,
because …”); a load-bearing, expensive-to-reverse one is a numbered **MADR** file
`decisions/NNNN-slug.md` whose Decision is not rewritten once accepted: a dated
amendment for what is added, a superseding record for what is reversed (ADR 0014).

Pure functions here; the CLI (`opsward decision new|note`) is the only writer, and
it never overwrites. `maintain` uses [`check_decisions()`](_autosummary/opsward.decisions.html.md#opsward.decisions.check_decisions) to report an ADR that
cites a path which no longer exists, or that has no Status, which is how rot shows up.
The pass-or-fail check for CI is [`opsward.decision_check`](_autosummary/opsward.decision_check.html.md#module-opsward.decision_check).

### Functions

| [`adr_files`](_autosummary/opsward.decisions.html.md#opsward.decisions.adr_files)(decisions_dir)                         | The numbered ADR files in *decisions_dir*, in number order (the template is not one).                                                                   |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`check_decisions`](_autosummary/opsward.decisions.html.md#opsward.decisions.check_decisions)(sr)                              | `maintain` check: ADRs citing paths that no longer exist, or carrying no status.                                                                        |
| [`cited_paths`](_autosummary/opsward.decisions.html.md#opsward.decisions.cited_paths)(content)                             | Paths an ADR cites as current, outside fenced code: bare path tokens and Markdown link targets (relative ones only; URLs and host names are not paths). |
| [`clean_title`](_autosummary/opsward.decisions.html.md#opsward.decisions.clean_title)(title)                               | One line, single-spaced; empty is an error the CLI reports.                                                                                             |
| [`decision_docs`](_autosummary/opsward.decisions.html.md#opsward.decisions.decision_docs)(sr)                                | The ADRs a scan found (`ScanResult.decisions`), numbered files only.                                                                                    |
| [`log_append`](_autosummary/opsward.decisions.html.md#opsward.decisions.log_append)(decisions_dir, text, \*[, date])      | The log file and the full content it should hold after appending *text*.                                                                                |
| [`log_entry`](_autosummary/opsward.decisions.html.md#opsward.decisions.log_entry)(text, \*[, date])                      | One Y-statement line for `decisions/log.md`.                                                                                                            |
| [`new_adr`](_autosummary/opsward.decisions.html.md#opsward.decisions.new_adr)(decisions_dir, title, \*[, status, ...]) | The next numbered ADR for *title*, rendered from the `adr.md` template.                                                                                 |
| [`next_number`](_autosummary/opsward.decisions.html.md#opsward.decisions.next_number)(decisions_dir)                       | One more than the highest numbered ADR, so numbers never collide (1 for an empty dir).                                                                  |
| [`slugify`](_autosummary/opsward.decisions.html.md#opsward.decisions.slugify)(title)                                   | A file-name slug: lowercase, hyphens, nothing else, at most 60 characters.                                                                              |
| [`status_of`](_autosummary/opsward.decisions.html.md#opsward.decisions.status_of)(content)                               | The ADR's status text, from a `## Status` heading, a `**Status:**` line or MADR front matter; `None` when there is none.                                |

### opsward.decisions.adr_files(decisions_dir)

The numbered ADR files in *decisions_dir*, in number order (the template is not one).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### opsward.decisions.check_decisions(sr)

`maintain` check: ADRs citing paths that no longer exist, or carrying no status.

Rot in a decision record is a path that moved: the rationale still reads well and
points at nothing. Superseded, deprecated and rejected ADRs are history and are not
checked for paths: the superseding record is where the current paths live. This
reports; it never rewrites an accepted ADR (ADR 0010).

* **Return type:**
  [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`MaintenanceSuggestion`](_autosummary/opsward.base.html.md#opsward.base.MaintenanceSuggestion)]

### opsward.decisions.cited_paths(content)

Paths an ADR cites as current, outside fenced code: bare path tokens and Markdown
link targets (relative ones only; URLs and host names are not paths).

A path the record cites as history is not checked: wrap it in `~~strikethrough~~`,
or say so on the line (`formerly`, `previously`, `moved`, `migrated`,
`renamed`, `replaced`, `removed`, `retired`, `deleted`), as in “we moved `pkg/old.py` to `pkg/new.py`” — there
only `pkg/new.py` must exist.

```pycon
>>> cited_paths("See `pkg/a.py`, [0002](0002-x.md), [doc](../research/r.md), https://x.io/a/b.py, docs.github.com/en/x.md\n```\nsrc/in/fence.py\n```")
['../research/r.md', '0002-x.md', 'pkg/a.py']
>>> cited_paths("We moved `pkg/old.py` to `pkg/new.py`; ~~`pkg/gone.py`~~ is history.")
['pkg/new.py']
>>> cited_paths("It was read from `pkg/live.py`.\nRenamed [old](../old.md) to [new](../new.md).")
['../new.md', 'pkg/live.py']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.decisions.clean_title(title)

One line, single-spaced; empty is an error the CLI reports.

```pycon
>>> clean_title("  two\n lines ")
'two lines'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.decisions.decision_docs(sr)

The ADRs a scan found (`ScanResult.decisions`), numbered files only.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`DocSpec`](_autosummary/opsward.base.html.md#opsward.base.DocSpec)]

### opsward.decisions.log_append(decisions_dir, text, `*`, date=None)

The log file and the full content it should hold after appending *text*.

A missing log starts from the `log.md` template. The existing log is read
strictly: an unreadable or non-UTF-8 log raises (`OSError` /
`UnicodeDecodeError`) rather than being replaced by the new line alone. The
caller writes; this does not.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.decisions.log_entry(text, `*`, date=None)

One Y-statement line for `decisions/log.md`.

```pycon
>>> log_entry("In the context of goldens, facing drift, we decided for pinning.", date=_dt.date(2026, 10, 19))
'- 2026-10-19 — In the context of goldens, facing drift, we decided for pinning.'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.decisions.new_adr(decisions_dir, title, `*`, status='Proposed', date=None, evidence='')

The next numbered ADR for *title*, rendered from the `adr.md` template.

*evidence* is the issue, discussion or PR the decision rests on (a URL or `#N`);
it lands in the Evidence section so the three surfaces stay linked.

```pycon
>>> import tempfile
>>> gf = new_adr(Path(tempfile.mkdtemp()), "Pin the CLI surface", date=_dt.date(2026, 10, 19), evidence="#8")
>>> gf.target_path.name, gf.content.splitlines()[0]
('0001-pin-the-cli-surface.md', '# 0001 — Pin the CLI surface')
```

* **Return type:**
  [`GeneratedFile`](_autosummary/opsward.base.html.md#opsward.base.GeneratedFile)

### opsward.decisions.next_number(decisions_dir)

One more than the highest numbered ADR, so numbers never collide (1 for an empty dir).

```pycon
>>> import tempfile
>>> next_number(Path(tempfile.mkdtemp()))
1
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### opsward.decisions.slugify(title)

A file-name slug: lowercase, hyphens, nothing else, at most 60 characters.

```pycon
>>> slugify("Pin the CLI surface by goldens!")
'pin-the-cli-surface-by-goldens'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.decisions.status_of(content)

The ADR’s status text, from a `## Status` heading, a `**Status:**` line or
MADR front matter; `None` when there is none.

```pycon
>>> status_of("# x\n\n## Status\n\nAccepted (2026-01-01)\n")
'Accepted (2026-01-01)'
>>> status_of("---\nstatus: accepted\n---\n# x\n"), status_of("**Status:** Superseded by 0003"), status_of("# x\nno status")
('accepted', 'Superseded by 0003', None)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/opsward.discover.html.md

# opsward.discover

Optional cross-repo asset discovery, delegating to the `toolery` package.

opsward scans and *scores* the AI setup of one repo; this adds *finding* assets — skills,
subagents, docs — across one or more repos. It is opt-in and keeps opsward’s core
dependency-light: `pip install 'opsward[discovery]'` pulls in `toolery` (add
`toolery[ir]` for semantic search). Conceptually this is opsward’s per-repo/fleet
orchestration meeting toolery’s discovery engine (epic #12 → #13).

### Functions

| [`find_assets`](_autosummary/opsward.discover.html.md#opsward.discover.find_assets)(\*roots, query[, kinds, ...])   | Find assets matching `query` across one or more project `roots`.   |
|----------------------------------------------------------------------------------------------|--------------------------------------------------------------------|

### opsward.discover.find_assets(\*roots, query, kinds='skill,agent', semantic=False, limit=10)

Find assets matching `query` across one or more project `roots`.

Harvests the requested `kinds` (comma-separated string or a sequence of
`"skill"`/`"agent"`/`"doc"`) from each root via `toolery` and returns ranked
`(Card, score)` results. With `semantic=True`, uses `toolery`’s ir federated
backend (needs `toolery[ir]`). Defaults to the current directory when no roots given.


# _autosummary/opsward.evals.html.md

# opsward.evals

Eval harness (opsward#17, gap 3): opt-in, report-only quality signals beyond the rubric.

Two layers, both of which *report* and never gate (model calls cost money and are
nondeterministic, so the deterministic rubric stays the only gate):

* **LLM-as-judge** for the rubric’s subjective dimensions (actionability, conciseness):
  [`judge_claude_md()`](_autosummary/opsward.evals.html.md#opsward.evals.judge_claude_md) asks a *judge* to score CLAUDE.md against an explicit rubric,
  > `samples` times, and reports the median next to the rubric’s own score.
* **Golden tasks**: [`run_golden_tasks()`](_autosummary/opsward.evals.html.md#opsward.evals.run_golden_tasks) runs an *agent* on repo-specific tasks with
  and without a candidate config, and checks each output against the task’s `expect` /
  `forbid` patterns. The with-minus-without pass rate is the signal that a config helps.
  [`run_primitive_eval()`](_autosummary/opsward.evals.html.md#opsward.evals.run_primitive_eval) is the same two arms for one skill or agent: the config as it
  > is, with and without that primitive’s text, and a bound on the delta below which the
  > primitive is flagged as hurting (`--primitive NAME --min-delta BOUND`).

The judge and the agent are injected. [`rubric_judge()`](_autosummary/opsward.evals.html.md#opsward.evals.rubric_judge) (the default judge) and
[`echo_agent()`](_autosummary/opsward.evals.html.md#opsward.evals.echo_agent) are free and deterministic – they exercise the harness and anchor the
scale – while [`anthropic_judge()`](_autosummary/opsward.evals.html.md#opsward.evals.anthropic_judge) and [`anthropic_agent()`](_autosummary/opsward.evals.html.md#opsward.evals.anthropic_agent) make paid calls through
the `anthropic` SDK (`pip install 'opsward[eval]'`) and are never used by default.
[`claude_cli_judge()`](_autosummary/opsward.evals.html.md#opsward.evals.claude_cli_judge) asks the same questions through the Claude Code CLI, on a Claude
subscription and without an API key (`pip install 'opsward[claude-cli]'`).

```pycon
>>> report = judge_claude_md("# P\n\n## Commands\n\n```bash\npytest\n```\n")
>>> sorted(report.scores), report.judge
(['actionability', 'conciseness'], 'rubric')
>>> tasks = [GoldenTask("kw", "Write f(a, b, c)", expect=[r"\*,"])]
>>> golden = run_golden_tasks(tasks, agent=echo_agent, config="Use `*,` before the 3rd arg.")
>>> golden.delta()
1.0
```

### Module Attributes

| [`DFLT_JUDGE_MODEL`](_autosummary/opsward.evals.html.md#opsward.evals.DFLT_JUDGE_MODEL)          | Default model for the paid judge and agent; override with `model=`.                                                                         |
|----------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| [`JUDGE_RUBRICS`](_autosummary/opsward.evals.html.md#opsward.evals.JUDGE_RUBRICS)             | vague "rate the quality" prompts give noise, anchored bands do not.                                                                         |
| [`Judge`](_autosummary/opsward.evals.html.md#opsward.evals.Judge)                     | the JSON object above).                                                                                                                     |
| [`Agent`](_autosummary/opsward.evals.html.md#opsward.evals.Agent)                     | An agent does a task under a config (CLAUDE.md text; `""` = no config) and returns its output.                                              |
| [`DFLT_GOLDEN_TASKS_RELPATH`](_autosummary/opsward.evals.html.md#opsward.evals.DFLT_GOLDEN_TASKS_RELPATH) | Where a repo keeps its golden tasks, relative to its docs folder (`opsward.scan.docs_dir_for()`: `misc/docs` for Python, `docs` for JS/TS). |
| [`GOLDEN_GRADERS`](_autosummary/opsward.evals.html.md#opsward.evals.GOLDEN_GRADERS)            | its `expect` / `forbid` patterns.                                                                                                           |

### Functions

| [`anthropic_agent`](_autosummary/opsward.evals.html.md#opsward.evals.anthropic_agent)(\*[, model, client, max_tokens])   | A paid single-call agent: the config is the system prompt, the task the user turn.                                                                                                                       |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`anthropic_judge`](_autosummary/opsward.evals.html.md#opsward.evals.anthropic_judge)(\*[, model, client, max_tokens])   | A paid judge over the Messages API.                                                                                                                                                                      |
| [`claude_cli_judge`](_autosummary/opsward.evals.html.md#opsward.evals.claude_cli_judge)(\*[, model, complete])            | A judge through the Claude Code CLI (`claude -p`), on a Claude subscription.                                                                                                                             |
| [`echo_agent`](_autosummary/opsward.evals.html.md#opsward.evals.echo_agent)(task, config)                           | The free agent: "does" the task by quoting its config, so a config that states the convention passes and an empty one does not.                                                                          |
| [`exam_line`](_autosummary/opsward.evals.html.md#opsward.evals.exam_line)(golden, \*, subject, exam, model[, ...]) | One machine-readable result of a golden-task run, for a results registry: the field names of equerry's `ExamLine` (`equerry.schema.json`), so that registry takes it as is and any other one can map it. |
| [`find_primitive`](_autosummary/opsward.evals.html.md#opsward.evals.find_primitive)(scan_result, spec)                  | The skill or agent named `spec` (`name`, `skill:name` or `agent:name`).                                                                                                                                  |
| [`golden_tasks_path`](_autosummary/opsward.evals.html.md#opsward.evals.golden_tasks_path)(scan_result)                     | The default golden-tasks file of a scanned project (it may not exist).                                                                                                                                   |
| [`judge_claude_md`](_autosummary/opsward.evals.html.md#opsward.evals.judge_claude_md)(content, \*[, judge, ...])         | Score CLAUDE.md `content` on each subjective dimension, `samples` times each.                                                                                                                            |
| [`load_golden_tasks`](_autosummary/opsward.evals.html.md#opsward.evals.load_golden_tasks)(path)                            | Tasks from a JSON list of `{"name", "prompt", "expect": [...], "forbid": [...]}`.                                                                                                                        |
| [`parse_verdict`](_autosummary/opsward.evals.html.md#opsward.evals.parse_verdict)(reply, \*, max_score)                | `(score, reasoning)` from a judge reply: the *last* JSON object in it with a `score`.                                                                                                                    |
| [`rubric_judge`](_autosummary/opsward.evals.html.md#opsward.evals.rubric_judge)(request)                              | The free, deterministic judge: answers with opsward's own rubric score.                                                                                                                                  |
| [`run_golden_tasks`](_autosummary/opsward.evals.html.md#opsward.evals.run_golden_tasks)(tasks, \*, agent, config[, ...])  | Run every task `runs` times under `config` and under `baseline`; count passes.                                                                                                                           |
| [`run_primitive_eval`](_autosummary/opsward.evals.html.md#opsward.evals.run_primitive_eval)(tasks, \*, agent, config, ...)  | Run the golden tasks with `primitive` installed next to `config`, and without it.                                                                                                                        |

### Classes

| [`DimensionVerdict`](_autosummary/opsward.evals.html.md#opsward.evals.DimensionVerdict)(score, max_score, rubric_score)   | A dimension's judged score (median of the samples) next to the rubric's own.               |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------|
| [`GoldenReport`](_autosummary/opsward.evals.html.md#opsward.evals.GoldenReport)(runs[, results, errors, arm_label])   | Per task and arm (`with` / `without` the config): runs passed and runs that errored.       |
| [`GoldenTask`](_autosummary/opsward.evals.html.md#opsward.evals.GoldenTask)(name, prompt[, expect, forbid])         | A repo-specific task, passed when the output matches every `expect` regex and no `forbid`. |
| [`JudgeReport`](_autosummary/opsward.evals.html.md#opsward.evals.JudgeReport)(judge[, scores])                       | Every judged dimension.                                                                    |
| [`JudgeRequest`](_autosummary/opsward.evals.html.md#opsward.evals.JudgeRequest)(dimension, content)                   | One dimension to judge: the rubric, the content, and the rendered prompt.                  |
| [`Primitive`](_autosummary/opsward.evals.html.md#opsward.evals.Primitive)(kind, name, text[, path])                | One skill or agent of a project, as the text a run would have installed.                   |
| [`PrimitiveReport`](_autosummary/opsward.evals.html.md#opsward.evals.PrimitiveReport)(primitive, golden[, min_delta])    | The golden-task report of one primitive: with it installed vs without, and the bound.      |

### opsward.evals.Agent

An agent does a task under a config (CLAUDE.md text; `""` = no config) and returns its output.

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`GoldenTask`](_autosummary/opsward.evals.html.md#opsward.evals.GoldenTask), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.evals.DFLT_GOLDEN_TASKS_RELPATH *= 'evals/golden_tasks.json'*

Where a repo keeps its golden tasks, relative to its docs folder
(`opsward.scan.docs_dir_for()`: `misc/docs` for Python, `docs` for JS/TS).

### opsward.evals.DFLT_JUDGE_MODEL *= 'claude-opus-5-5'*

Default model for the paid judge and agent; override with `model=`.

### *class* opsward.evals.DimensionVerdict(score, max_score, rubric_score, samples=list(), reasoning=list(), errors=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A dimension’s judged score (median of the samples) next to the rubric’s own.

### opsward.evals.GOLDEN_GRADERS *= ('program',)*

its `expect` / `forbid` patterns.

* **Type:**
  What decides pass or fail in a golden task

### *class* opsward.evals.GoldenReport(runs, results=dict(), errors=dict(), arm_label='the config')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Per task and arm (`with` / `without` the config): runs passed and runs that errored.

A run whose agent raised is left out of its arm’s pass rate (it says nothing about the
config), so a flaky agent cannot skew [`delta()`](_autosummary/opsward.evals.html.md#opsward.evals.GoldenReport.delta); the errors are listed.

#### completed(arm)

Runs in `arm` whose agent did not raise (the sample size of its pass rate).

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### delta()

Pass rate with the config minus without: positive means the config helps.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

#### rate(arm)

Passed / completed (non-errored) runs in `arm`; 0.0 when none completed.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### *class* opsward.evals.GoldenTask(name, prompt, expect=(), forbid=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A repo-specific task, passed when the output matches every `expect` regex and no `forbid`.

### opsward.evals.JUDGE_RUBRICS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)]* *= {'actionability': {'bands': {'0': 'Empty, or nothing actionable.', '1-4': 'Mostly generic advice an agent cannot turn into an action.', '13-15': 'Every instruction names a concrete command, path, pattern or rule; nothing needs interpretation.', '5-8': 'About half is aspiration or description rather than instruction.', '9-12': 'Mostly concrete; a few instructions are vague ("keep code clean") or lack the command to run.'}, 'max': 15, 'question': 'Can a coding agent act on these instructions without guessing?'}, 'conciseness': {'bands': {'0': 'Empty.', '1-4': 'Bloated: the useful instructions are hard to find.', '13-15': 'No filler, no repetition, no prose where a list or a command would do; detail lives in linked docs.', '5-8': 'Noticeable padding: restated points, long explanations an agent does not need every session.', '9-12': 'Mostly tight; some repetition or paragraphs that could be one line.'}, 'max': 15, 'question': "Is it dense and scannable, with every line earning its place in an agent's context?"}}*

vague “rate the quality” prompts give noise, anchored bands do not.

* **Type:**
  Explicit rubrics

### opsward.evals.Judge

the JSON object above).

* **Type:**
  A judge reads a request and returns its raw reply (expected

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`JudgeRequest`](_autosummary/opsward.evals.html.md#opsward.evals.JudgeRequest)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### *class* opsward.evals.JudgeReport(judge, scores=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Every judged dimension. Report-only: nothing here is meant to fail a build.

### *class* opsward.evals.JudgeRequest(dimension, content)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One dimension to judge: the rubric, the content, and the rendered prompt.

### *class* opsward.evals.Primitive(kind, name, text, path=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One skill or agent of a project, as the text a run would have installed.

### *class* opsward.evals.PrimitiveReport(primitive, golden, min_delta=0.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The golden-task report of one primitive: with it installed vs without, and the bound.

`min_delta` is the lowest with-minus-without pass-rate difference that is acceptable:
below it the primitive is flagged (a report, never a gate). When either arm completed no
run (every agent call raised) there is no delta to judge: the verdict is `inconclusive`,
never a flag and never an `ok`. The arms measure the primitive’s text as always-on
context next to CLAUDE.md, not Claude Code’s own loading (a skill’s body is read on
invocation, an agent runs in its own context).

#### regressed()

The delta is below the bound: the primitive does worse than none at all.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### verdict()

`inconclusive`, `flag` or `ok`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.evals.anthropic_agent(`*`, model='claude-opus-5-5', client=None, max_tokens=16000)

A paid single-call agent: the config is the system prompt, the task the user turn.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`GoldenTask`](_autosummary/opsward.evals.html.md#opsward.evals.GoldenTask), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.evals.anthropic_judge(`*`, model='claude-opus-5-5', client=None, max_tokens=16000)

A paid judge over the Messages API. `client` defaults to `anthropic.Anthropic()`.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`JudgeRequest`](_autosummary/opsward.evals.html.md#opsward.evals.JudgeRequest)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.evals.claude_cli_judge(`*`, model='claude-opus-5-5', complete=None)

A judge through the Claude Code CLI (`claude -p`), on a Claude subscription.

`model` is a name the CLI takes (`opus`, `haiku` or a full id), with or without
aix’s `claude-cli/` prefix. `complete` is the seam: `(messages, *, model) ->
completion` with a `texts` sequence, by default
`aix.claude_cli.claude_cli_complete`, which drops API credentials from the call’s
environment. With the default, the login the CLI reports is checked once, here.

* **Raises:**
  * [**ImportError**](https://docs.python.org/3/builtins/exceptions.html#ImportError) – the default is asked for and aix is not installed.
  * [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – the CLI is missing, or is not signed in to a subscription.
* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`JudgeRequest`](_autosummary/opsward.evals.html.md#opsward.evals.JudgeRequest)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.evals.echo_agent(task, config)

The free agent: “does” the task by quoting its config, so a config that states the
convention passes and an empty one does not. It tests the harness, not a model.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.evals.exam_line(golden, `*`, subject, exam, model, subject_version=None, when=None, \*\*extra)

One machine-readable result of a golden-task run, for a results registry: the field
names of equerry’s `ExamLine` (`equerry.schema.json`), so that registry takes it as
is and any other one can map it. The `with` arm is the result and `without` the
`baseline`. With one run per task, `pass` / `total` count the cases that
completed; with several (`trials`), each arm is its `rate` over the completed runs,
since a case’s runs can disagree. Runs whose agent raised are left out of both and
counted in `errored`. *extra* keys (`team`, `subject_commit`) are added as given.

`None` when an arm completed no run: there is no result to record (the report says
INCONCLUSIVE).

```pycon
>>> g = GoldenReport(runs=1, results={"t": {"with": 1, "without": 0, "with_errors": 0, "without_errors": 0}})
>>> line = exam_line(g, subject="team/py", exam="tasks.json", model="m", when="2026-12-21")
>>> line["pass"], line["total"], line["baseline"], line["cost"], "errored" in line
(1, 1, {'pass': 0, 'total': 1, 'arm': 'without'}, {'agent_calls': 2}, False)
>>> g3 = GoldenReport(runs=3, results={
...     "a": {"with": 3, "without": 1, "with_errors": 0, "without_errors": 0},
...     "b": {"with": 0, "without": 0, "with_errors": 3, "without_errors": 0}})
>>> line = exam_line(g3, subject="x", exam="y", model="m")
>>> line["rate"], line["baseline"], line["errored"], line["cases"], "pass" in line
(1.0, {'rate': 0.167, 'arm': 'without'}, {'with': 3, 'without': 0}, 2, False)
>>> g.results["t"]["without_errors"] = 1
>>> exam_line(g, subject="x", exam="y", model="m") is None
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### opsward.evals.find_primitive(scan_result, spec)

The skill or agent named `spec` (`name`, `skill:name` or `agent:name`).

A skill and its subagent twin share a name: the bare name is then ambiguous and the
error says to qualify it. A primitive with no readable text is refused: both arms
would be the same and the delta would mean nothing.

```pycon
>>> from opsward.base import ScanResult, SkillInfo
>>> import tempfile
>>> d = Path(tempfile.mkdtemp()); _ = (d / "SKILL.md").write_text("Do x.")
>>> sr = ScanResult(project_root=d, skills=[SkillInfo(name="x", path=d, has_skill_md=True)])
>>> find_primitive(sr, "x").kind, find_primitive(sr, "skill:x").text
('skill', 'Do x.')
>>> find_primitive(sr, "agent:x")
Traceback (most recent call last):
...
LookupError: no agent named 'x' (found: skill:x)
```

* **Return type:**
  [`Primitive`](_autosummary/opsward.evals.html.md#opsward.evals.Primitive)

### opsward.evals.golden_tasks_path(scan_result)

The default golden-tasks file of a scanned project (it may not exist).

```pycon
>>> import tempfile
>>> from opsward.scan import scan
>>> root = Path(tempfile.mkdtemp())
>>> _ = (root / "pyproject.toml").write_text("")
>>> golden_tasks_path(scan(root, claude_config_dir=None)).relative_to(root).as_posix()
'misc/docs/evals/golden_tasks.json'
```

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### opsward.evals.judge_claude_md(content, \*, judge=<function rubric_judge>, dimensions=('actionability', 'conciseness'), samples=1)

Score CLAUDE.md `content` on each subjective dimension, `samples` times each.

A reply that cannot be parsed is recorded as an error on its dimension, never raised.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `samples < 1` or an unknown dimension (a mistake in the call).
* **Return type:**
  [`JudgeReport`](_autosummary/opsward.evals.html.md#opsward.evals.JudgeReport)

### opsward.evals.load_golden_tasks(path)

Tasks from a JSON list of `{"name", "prompt", "expect": [...], "forbid": [...]}`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`GoldenTask`](_autosummary/opsward.evals.html.md#opsward.evals.GoldenTask)]

### opsward.evals.parse_verdict(reply, `*`, max_score)

`(score, reasoning)` from a judge reply: the *last* JSON object in it with a `score`.

The last, because a judge that quotes a snippet or restates the format writes its
verdict at the end. `9`, `9.0` and `"9"` are all read as 9.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – no JSON object with a `score`, or one that is not an integer in
  `0..max_score`.
* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

```pycon
>>> parse_verdict('Quote {"a": 1}. Verdict: {"reasoning": "ok", "score": 12}', max_score=15)
(12, 'ok')
```

### opsward.evals.rubric_judge(request)

The free, deterministic judge: answers with opsward’s own rubric score.

It exercises the harness end to end and anchors the scale (a real judge’s scores are
read next to it), but it is not an independent opinion.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.evals.run_golden_tasks(tasks, `*`, agent, config, baseline='', runs=1)

Run every task `runs` times under `config` and under `baseline`; count passes.

An agent error is recorded, never raised, and leaves that run out of the pass rate.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – two tasks share a name, or `runs < 1`.
* **Return type:**
  [`GoldenReport`](_autosummary/opsward.evals.html.md#opsward.evals.GoldenReport)

### opsward.evals.run_primitive_eval(tasks, `*`, agent, config, primitive, runs=1, min_delta=0.0)

Run the golden tasks with `primitive` installed next to `config`, and without it.

The arms differ only by the primitive’s text, so the pass-rate delta is that primitive’s.
The text goes after a bare `---` divider (no header that a task’s regex could match).

```pycon
>>> tasks = [GoldenTask("t", "Write f", expect=["use uv"])]
>>> p = Primitive("skill", "py", "Always use uv.")
>>> run_primitive_eval(tasks, agent=echo_agent, config="# P", primitive=p).delta()
1.0
>>> bad = Primitive("skill", "py", "Always use pip.")
>>> run_primitive_eval(tasks, agent=echo_agent, config="# P", primitive=bad, min_delta=0.5).regressed()
True
>>> run_primitive_eval(tasks, agent=lambda t, c: 1 / 0, config="# P", primitive=p).verdict()
'inconclusive'
```

* **Return type:**
  [`PrimitiveReport`](_autosummary/opsward.evals.html.md#opsward.evals.PrimitiveReport)


# _autosummary/opsward.fleet.html.md

# opsward.fleet

### opsward.fleet(roots, \*, diagnose_root=<function \_diagnose_root>, check_dirs=True)

Diagnose every root and aggregate. A root that fails is recorded, never fatal.

* **Parameters:**
  * **roots** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]) – project directories, e.g. `git_roots_under(parent)`.
  * **diagnose_root** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)], [`DiagnosisReport`](_autosummary/opsward.base.html.md#opsward.base.DiagnosisReport)]) – `Path -> DiagnosisReport`; defaults to `diagnose(scan(root))`.
  * **check_dirs** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – record a root that is not a directory as an error.
* **Return type:**
  `FleetReport`


# _autosummary/opsward.generate.html.md

# opsward.generate

### opsward.generate(scan_result, `*`, agents_md=False, hooks=False)

Determine which artifacts are missing, render templates, return files to create.

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult
>>> files = generate(ScanResult(project_root=Path('/tmp/empty')))
>>> any(f.target_path.name == 'CLAUDE.md' for f in files)
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`GeneratedFile`](_autosummary/opsward.base.html.md#opsward.base.GeneratedFile)]


# _autosummary/opsward.lint.html.md

# opsward.lint

Schema lint (opsward#17, gap 2): spec and config violations, pass or fail, no score.

`diagnose --min-score` is the cheap scored gate; `lint` is the strict one. It runs
every *validator* over every project skill, and checks the hooks config, and reports each
violation with a repo-relative path. A validator is `SkillInfo -> list[str]`:

* `opsward` – opsward’s own agentskills.io spec check (`validate_skill_spec()`),
  always available;
* `skill` – the `skill` package’s `skill.validate()` (`pip install 'opsward[lint]'`),
  which composes its own registered validators;
* `agnix`, `skillcheck` and `skillsaw` – external linters, run as subprocesses
  (`npm install -g agnix`, `pip install skillcheck`, `pip install skillsaw`); their
  JSON diagnostics of level `error` and `warning` become findings. opsward depends on
  none of them, and they are opt-in by name: their rule sets are wider and noisier than the spec check, so a
  gate on `"auto"` must not turn red because a machine happens to have one installed.

`"auto"` (the default) is [`AUTO_VALIDATORS`](_autosummary/opsward.lint.html.md#opsward.lint.AUTO_VALIDATORS), each when it is available. A host
can pass any mapping of name to validator instead.

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult, SkillInfo
>>> sr = ScanResult(Path("repo"), skills=[SkillInfo("Bad_Name", Path("repo/.claude/skills/Bad_Name"),
...                                                 has_skill_md=True, frontmatter={"name": "Bad_Name"})])
>>> findings = list(lint(sr, validators={"opsward": opsward_validator}))
>>> findings[0].path, findings[0].source
('.claude/skills/Bad_Name', 'opsward')
```

### Module Attributes

| [`DFLT_VALIDATORS`](_autosummary/opsward.lint.html.md#opsward.lint.DFLT_VALIDATORS)         | these names, each when it is available.                                           |
|--------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| [`EXTERNAL_FINDING_LEVELS`](_autosummary/opsward.lint.html.md#opsward.lint.EXTERNAL_FINDING_LEVELS) | Diagnostic levels of an external linter that count as findings (`info` does not). |
| [`DFLT_EXTERNAL_TIMEOUT`](_autosummary/opsward.lint.html.md#opsward.lint.DFLT_EXTERNAL_TIMEOUT)   | Seconds an external linter may take on one skill.                                 |
| [`VALIDATORS`](_autosummary/opsward.lint.html.md#opsward.lint.VALIDATORS)              | name -> (validator, is-it-available).                                             |
| [`AUTO_VALIDATORS`](_autosummary/opsward.lint.html.md#opsward.lint.AUTO_VALIDATORS)         | the same set on every machine.                                                    |
| [`INSTALL_HINTS`](_autosummary/opsward.lint.html.md#opsward.lint.INSTALL_HINTS)           | How to install each optional validator (named in the "not installed" error).      |
| [`HOOKS_FILES`](_autosummary/opsward.lint.html.md#opsward.lint.HOOKS_FILES)             | Files checked for hooks.                                                          |

### Functions

| [`agnix_validator`](_autosummary/opsward.lint.html.md#opsward.lint.agnix_validator)(skill)              | [agnix](https://github.com/agent-sh/agnix) over the skill's directory.                    |
|--------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`lint`](_autosummary/opsward.lint.html.md#opsward.lint.lint)(scan_result, \*[, validators]) | Every spec/config violation in the scanned project, skills first, then hooks.             |
| [`opsward_validator`](_autosummary/opsward.lint.html.md#opsward.lint.opsward_validator)(skill)            | opsward's own spec check; a skill directory without a SKILL.md is one violation.          |
| [`resolve_validators`](_autosummary/opsward.lint.html.md#opsward.lint.resolve_validators)([spec])          | Turn `"auto"`, `"opsward,skill"` or a mapping into a name -> validator dict.              |
| [`skill_package_validator`](_autosummary/opsward.lint.html.md#opsward.lint.skill_package_validator)(skill)      | The `skill` package's `validate()` over the skill's directory.                            |
| [`skillcheck_validator`](_autosummary/opsward.lint.html.md#opsward.lint.skillcheck_validator)(skill)         | [skillcheck](https://pypi.org/project/skillcheck/) over the skill's SKILL.md.             |
| [`skillsaw_validator`](_autosummary/opsward.lint.html.md#opsward.lint.skillsaw_validator)(skill)           | [skillsaw](https://github.com/stbenjam/skillsaw) (Apache-2.0) over the skill's directory. |

### Classes

| [`LintFinding`](_autosummary/opsward.lint.html.md#opsward.lint.LintFinding)(path, source, message)   | One violation: where (repo-relative), which validator said so, and what.   |
|---------------------------------------------------------------------------------------|----------------------------------------------------------------------------|

### opsward.lint.AUTO_VALIDATORS *= ('opsward', 'skill')*

the same set on every machine.

* **Type:**
  What `"auto"` runs (each when available)

### opsward.lint.DFLT_EXTERNAL_TIMEOUT *= 120*

Seconds an external linter may take on one skill.

### opsward.lint.DFLT_VALIDATORS *= 'auto'*

these names, each when it is available.

* **Type:**
  What `validators="auto"` means

### opsward.lint.EXTERNAL_FINDING_LEVELS *= ('error', 'warning')*

Diagnostic levels of an external linter that count as findings (`info` does not).

### opsward.lint.HOOKS_FILES *= ('hooks.json', 'settings.json', 'settings.local.json')*

Files checked for hooks. Claude Code reads the settings files, which hold hooks only
under `hooks`; `hooks.json` is checked because projects still have one.

### opsward.lint.INSTALL_HINTS *= {'agnix': 'npm install -g agnix', 'skill': "pip install 'opsward[lint]'", 'skillcheck': 'pip install skillcheck', 'skillsaw': 'pip install skillsaw'}*

How to install each optional validator (named in the “not installed” error).

### *class* opsward.lint.LintFinding(path, source, message)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One violation: where (repo-relative), which validator said so, and what.

### opsward.lint.VALIDATORS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[SkillInfo](_autosummary/opsward.base.html.md#opsward.base.SkillInfo)], [list](https://docs.python.org/3/builtins/stdtypes.html#list)], [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [bool](https://docs.python.org/3/builtins/functions.html#bool)]]]* *= {'agnix': (<function agnix_validator>, <function \_on_path.<locals>.<lambda>>), 'opsward': (<function opsward_validator>, <function <lambda>>), 'skill': (<function skill_package_validator>, <function \_skill_package_available>), 'skillcheck': (<function skillcheck_validator>, <function \_on_path.<locals>.<lambda>>), 'skillsaw': (<function skillsaw_validator>, <function \_on_path.<locals>.<lambda>>)}*

name -> (validator, is-it-available).

* **Type:**
  Every known validator

### opsward.lint.agnix_validator(skill)

[agnix](https://github.com/agent-sh/agnix) over the skill’s directory.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.lint.lint(scan_result, `*`, validators='auto')

Every spec/config violation in the scanned project, skills first, then hooks.

Hooks are read from every file in [`HOOKS_FILES`](_autosummary/opsward.lint.html.md#opsward.lint.HOOKS_FILES) that exists, not only the one
`scan` picked, so an unparseable or shadowed hooks file is still reported.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`LintFinding`](_autosummary/opsward.lint.html.md#opsward.lint.LintFinding)]

### opsward.lint.opsward_validator(skill)

opsward’s own spec check; a skill directory without a SKILL.md is one violation.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.lint.resolve_validators(spec='auto')

Turn `"auto"`, `"opsward,skill"` or a mapping into a name -> validator dict.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – an unknown name, or a named validator that is not installed.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`SkillInfo`](_autosummary/opsward.base.html.md#opsward.base.SkillInfo)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]

```pycon
>>> list(resolve_validators("opsward"))
['opsward']
>>> resolve_validators("nope")
Traceback (most recent call last):
...
ValueError: unknown validator 'nope' (known: opsward, skill, agnix, skillcheck, skillsaw)
```

### opsward.lint.skill_package_validator(skill)

The `skill` package’s `validate()` over the skill’s directory.

A directory with no SKILL.md is left to [`opsward_validator()`](_autosummary/opsward.lint.html.md#opsward.lint.opsward_validator) (`skill` would
report it again, with an absolute path).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.lint.skillcheck_validator(skill)

[skillcheck](https://pypi.org/project/skillcheck/) over the skill’s SKILL.md.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.lint.skillsaw_validator(skill)

[skillsaw](https://github.com/stbenjam/skillsaw) (Apache-2.0) over the skill’s directory.

Its rule worth having beside the spec check is `context-budget`: a frontmatter
description too long for the host’s skill listing. Custom rules from a
`.skillsaw.yaml` and third-party rule plugins are switched off, so linting a
checkout never runs code that checkout supplies.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/opsward.maintain.html.md

# opsward.maintain

### opsward.maintain(scan_result, `*`, previous_report=None, claude_md_max_chars=10000)

Detect maintenance issues and return suggestions.

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult
>>> maintain(ScanResult(project_root=Path('/tmp/empty')))
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MaintenanceSuggestion`](_autosummary/opsward.base.html.md#opsward.base.MaintenanceSuggestion)]


# _autosummary/opsward.memory_audit.html.md

# opsward.memory_audit

Memory audit: fleet-wide rules stranded in project-local auto-memory, and who should own them.

Claude Code’s auto-memory is keyed by working directory: a `feedback` memory written in one
project loads only in sessions started there. A rule that holds for every project is stranded
in that one. This audit lists every memory of the chosen kinds, then for each one:

- **scope**: `project` or `fleet`, with the reason ([`classify()`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.classify), a heuristic; pass
  `classify=` to use a judge instead);
- **duplicates**: memories in *other* directories that say nearly the same thing
  ([`similarity()`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.similarity), lexical, replaceable);
- **owner**: for a fleet-wide one, the installed skill whose description or best single rule
  holds most of its subject ([`opsward.triage.owner_ranker()`](_autosummary/opsward.triage.html.md#opsward.triage.owner_ranker), the measure `opsward
  triage` uses), else `~/.claude/CLAUDE.md`, and whether one statement of the owner (a
  sentence, a list item, its description) perhaps says it already ([`says()`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.says)), with that
  statement and where it is, for a person to compare;
- **stub**: a memory that only says it moved elsewhere, listed for deletion.

Report-only: it never writes, moves or deletes a memory. The user curates the table.

```pycon
>>> parse_frontmatter("---\nname: x\nmetadata:\n  type: feedback\n---\nbody")
({'name': 'x', 'type': 'feedback'}, 'body')
```

### Module Attributes

| [`DUPLICATE_AT`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.DUPLICATE_AT)   | Two memories in different directories at or above this similarity are reported as duplicates.                                                                             |
|-----------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`OWNER_AT`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.OWNER_AT)       | A skill's description or one of its rules must hold at least this share of a fleet-wide memory's subject (weighted by how rare each word is) to be proposed as its owner. |
| [`COVERED_AT`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.COVERED_AT)     | The share one statement of the owner must hold to be shown as perhaps saying the rule.                                                                                    |
| [`LABEL_WORDS`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.LABEL_WORDS)    | too little to find a rule by.                                                                                                                                             |
| [`FLEET_CUES`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.FLEET_CUES)     | Words that mark a rule as a habit for every project.                                                                                                                      |
| [`CWD_SCAN_LINES`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.CWD_SCAN_LINES) | How many lines of each transcript [`project_dir()`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.project_dir) reads looking for a `cwd`.                                               |

### Functions

| [`audit`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.audit)(\*[, home, kinds, found, skills_dirs, ...])   | Audit the memories (`found`, default: [`memories()`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.memories) of `home` and `kinds`).                                                                                       |
|------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`classify`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.classify)(memory)                                    | `(scope, reason)`: `project` when the memory names its own project (and is not phrased as a habit), else `fleet` or `project` by its wording.                                                                   |
| [`is_stub`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.is_stub)(memory, \*[, short, head])                  | A memory that says it moved: the marker in its name or opening, or anywhere in a short one.                                                                                                                     |
| [`memories`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.memories)([home, kinds])                             | Every memory of `kinds` under `home`'s project folders (`MEMORY.md` indexes excluded).                                                                                                                          |
| [`names_project`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.names_project)(text, name)                           | Whether `text` names the project `name`, with `-`, `_` and space equivalent and no letter or digit on either side.                                                                                              |
| [`parse_frontmatter`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.parse_frontmatter)(text)                             | `(fields, body)`: flat `key: value` fields of a `---` block, nested `metadata` keys lifted to the top (`metadata: type: feedback` gives `type`).                                                                |
| [`project_dir`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.project_dir)(folder, \*[, scan_lines])               | The working directory a project folder is for, read from its transcripts, else `""`.                                                                                                                            |
| [`project_name`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.project_name)(slug[, cwd])                           | The project a directory names: the last part of its real `cwd` when known, else the last part of the slug (lossy: `tw_platform` comes back as `platform`).                                                      |
| [`project_slug`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.project_slug)(path)                                  | Claude Code's folder name for a working directory: every non-alphanumeric is `-`.                                                                                                                               |
| [`render`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.render)(result, \*[, home])                          | The audit as a markdown page: fleet-wide memories and their proposed owner first.                                                                                                                               |
| [`says`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.says)(statement, rule, \*[, weigh])                  | Whether one `statement` perhaps says `rule`: it holds the rule's numbers and [`COVERED_AT`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.COVERED_AT) of its words (each weighing `weigh(word)`, default the same).          |
| [`similarity`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.similarity)(a, b)                                    | Jaccard similarity of two texts' distinctive words.                                                                                                                                                             |
| [`skills`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.skills)(dirs)                                        | `{name: "name description"}` of the skills under `dirs` (`*/SKILL.md`).                                                                                                                                         |
| [`subject`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.subject)(memory)                                     | The text that states the memory's rule: its description, or, when that is only a label (under [`LABEL_WORDS`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.LABEL_WORDS) distinctive words), the first paragraph of its body. |
| [`words`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.words)(text)                                         | The distinctive words of `text`: lowercase, three letters or more, no stopwords.                                                                                                                                |

### Classes

| [`Memory`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.Memory)(path, project, kind, name, ...[, ...])   | One memory file.   |
|--------------------------------------------------------------------------------------------------|--------------------|

### opsward.memory_audit.COVERED_AT *= 0.65*

The share one statement of the owner must hold to be shown as perhaps saying the rule.

### opsward.memory_audit.CWD_SCAN_LINES *= 200*

How many lines of each transcript [`project_dir()`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.project_dir) reads looking for a `cwd`.

### opsward.memory_audit.DUPLICATE_AT *= 0.45*

Two memories in different directories at or above this similarity are reported as duplicates.

### opsward.memory_audit.FLEET_CUES *= re.compile('\\\\b(always|never|every (?:project|repo|package|session)|in general|whenever|by default|from now on|across (?:the )?(?:fleet|projects|repos))\\\\b', re.IGNORECASE)*

Words that mark a rule as a habit for every project.

### opsward.memory_audit.LABEL_WORDS *= 5*

too little to find a rule by.

* **Type:**
  A text with fewer distinctive words than this is a label

### *class* opsward.memory_audit.Memory(path, project, kind, name, description, body, modified, project_dir='', scope='', reason='', duplicates=list(), owner='', owner_score=0.0, covered=False, said_at='', said='', stub=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One memory file.

### opsward.memory_audit.OWNER_AT *= 0.4*

A skill’s description or one of its rules must hold at least this share of a fleet-wide
memory’s subject (weighted by how rare each word is) to be proposed as its owner.

### opsward.memory_audit.audit(\*, home=None, kinds=('feedback', ), found=None, skills_dirs=None, global_claude_md=None, read_owner=None, classify=<function classify>, similarity=<function similarity>, duplicate_at=0.45, owner_at=0.4)

Audit the memories (`found`, default: [`memories()`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.memories) of `home` and `kinds`).

A fleet-wide memory’s owner is found as `opsward triage` finds one. `read_owner(owner)`
returns the text to look for the rule in instead of the owner’s own files (one of its
statements must say it); `said_at` then stays empty.

`covered` is a hint: one statement (`said`, at `said_at`) holds most of the rule’s words.
A person compares the two before the memory goes.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.memory_audit.classify(memory)

`(scope, reason)`: `project` when the memory names its own project (and is not
phrased as a habit), else `fleet` or `project` by its wording.

```pycon
>>> m = Memory("p", "-x-t-priv", "feedback", "n", "", "Always route LLM calls through aix.", "")
>>> classify(m)
('fleet', "worded as a habit ('Always') and does not name priv")
>>> classify(Memory("p", "-x-t-priv", "feedback", "n", "", "In priv, the CLI golden must be re-recorded.", ""))
('project', 'names its own project (priv)')
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.memory_audit.is_stub(memory, `*`, short=400, head=200)

A memory that says it moved: the marker in its name or opening, or anywhere in a short one.

```pycon
>>> is_stub(Memory("p", "x", "feedback", "old-rule-SUPERSEDED", "", "x " * 400, ""))
True
>>> is_stub(Memory("p", "x", "feedback", "rule", "", "Prefer dol. " * 50 + "It replaced by hand.", ""))
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.memory_audit.memories(home=None, `*`, kinds=('feedback',))

Every memory of `kinds` under `home`’s project folders (`MEMORY.md` indexes excluded).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Memory`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.Memory)]

### opsward.memory_audit.names_project(text, name)

Whether `text` names the project `name`, with `-`, `_` and space equivalent
and no letter or digit on either side.

```pycon
>>> names_project("Deploys of tw-platform go through deploy.py.", "tw_platform")
True
>>> names_project("In tw_platform, never rsync.", "platform")
True
>>> names_project("the iq_platformer tool", "iq_platform")
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.memory_audit.parse_frontmatter(text)

`(fields, body)`: flat `key: value` fields of a `---` block, nested `metadata`
keys lifted to the top (`metadata: type: feedback` gives `type`).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.memory_audit.project_dir(folder, `*`, scan_lines=200)

The working directory a project folder is for, read from its transcripts, else `""`.

The folder’s name is a lossy slug (`tw_platform` and `tw-platform` both give
`tw-platform`), but each transcript records the real `cwd`. The first one whose
slug is the folder’s name wins, newest transcript first.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.memory_audit.project_name(slug, cwd='')

The project a directory names: the last part of its real `cwd` when known, else
the last part of the slug (lossy: `tw_platform` comes back as `platform`).

```pycon
>>> project_name("-Users-me-Dropbox-py-proj-t-priv")
'priv'
>>> project_name("-Users-me-proj-tt-tw-platform", "/Users/me/proj/tt/tw_platform")
'tw_platform'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.memory_audit.project_slug(path)

Claude Code’s folder name for a working directory: every non-alphanumeric is `-`.

```pycon
>>> project_slug("/Users/me/proj/tt/tw_platform")
'-Users-me-proj-tt-tw-platform'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.memory_audit.render(result, `*`, home=None)

The audit as a markdown page: fleet-wide memories and their proposed owner first.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.memory_audit.says(statement, rule, `*`, weigh=None)

Whether one `statement` perhaps says `rule`: it holds the rule’s numbers and
[`COVERED_AT`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.COVERED_AT) of its words (each weighing `weigh(word)`, default the same). A word
counts when both ask for it or both forbid it. A rule of a few words is never found this way.

A hint for a person, never a proof: words alone cannot tell “A before B” from “B before A”,
nor “French” from “German” in an otherwise equal line.

```pycon
>>> says("Never squash commits before merging a branch.", "Always squash commits before merging a branch")
False
>>> says("Wait 7 days before deleting old backups.", "Wait 30 days before deleting old backups")
False
>>> says("Always wait 30 days before deleting any old backups.", "Wait 30 days before deleting old backups")
True
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.memory_audit.similarity(a, b)

Jaccard similarity of two texts’ distinctive words.

```pycon
>>> similarity("prefer the storage facade dol", "the dol storage facade, always")
1.0
>>> similarity("route calls through aix", "route storage through dol")
0.333
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### opsward.memory_audit.skills(dirs)

`{name: "name description"}` of the skills under `dirs` (`*/SKILL.md`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.memory_audit.subject(memory)

The text that states the memory’s rule: its description, or, when that is only a label
(under [`LABEL_WORDS`](_autosummary/opsward.memory_audit.html.md#opsward.memory_audit.LABEL_WORDS) distinctive words), the first paragraph of its body.

The rest of a body tells the incident and the reasons, whose words no instruction holds.

```pycon
>>> subject(Memory("p", "x", "feedback", "n", "storage", "# Files\nUse dol for storage.\n**Why:** it grew.", ""))
'Use dol for storage.'
>>> subject(Memory("p", "x", "feedback", "n", "Keep exported ledgers under the user data folder", "In May one was lost.", ""))
'Keep exported ledgers under the user data folder'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.memory_audit.words(text)

The distinctive words of `text`: lowercase, three letters or more, no stopwords.

```pycon
>>> sorted(words("Always route LLM calls through aix, never directly."))
['aix', 'calls', 'directly', 'llm', 'route', 'through']
```

* **Return type:**
  [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/opsward.portability.html.md

# opsward.portability

Multi-host portability: which agent hosts a repo satisfies, and canonical↔render drift.

The canonical project brief is `AGENTS.md` (opsward#15). Every other host’s instruction
file (`CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, …) is a *render*
of it, related to it in one of three ways:

* `symlink` — the file is a symlink to `AGENTS.md`: byte-identical, cannot drift;
* `import` — the file imports it (`@AGENTS.md`) and adds host-only deltas: the
  recommended shape for hosts with an import syntax (Claude Code, Gemini CLI). The
  import path resolves against the importing file’s folder, as Claude Code resolves it:
  `.claude/CLAUDE.md` needs `@../AGENTS.md`, and an import that names some other
  file (`@AGENTS.md` there means `.claude/AGENTS.md`) is no import of the canonical;
* `copy` — a separate file: everything in it can drift from the canonical.

The check is a *linter*: the canonical is authoritative and drift in a render is
reported, never merged back. Three finding kinds, matched section by section (by
normalised heading):

* `stale` — a canonical section is missing from a copy;
* `diverged` — a section is in both, with different bodies (a stale render or a hand
  edit in the render: the files alone cannot say which);
* `host_only` — a section only the render has: promote it to `AGENTS.md` if it is
  portable, or keep it as a host delta (after an `@AGENTS.md` import).

Scoped-rule folders (`.cursor/rules/`, `.windsurf/rules/`, `.clinerules/`) count
towards coverage but are not compared: they are not renders of one brief.

A fourth kind, `lossy`, is about skills rather than the brief: a project skill
rendered for a host whose format drops some of its fields (`allowed-tools`,
`license`, bundled resources). Where each host installs skills and what its format
drops is the `skill` package’s registry (`skill.install.agent_targets`,
`skill.translate.lost_fields`); `HostSpec.skill_target` points into it, so the two
registries are joined, not copied. `check_portability` reports it when `skill` is
installed (`pip install 'opsward[lint]'`); it is never scored.

Files that are only coverage signals (`CONVENTIONS.md` is often a contributor doc, not a
render) are compared only when they import or link the canonical.

`read_host_files` is read-only (it backs `scan`); `analyze` is pure.

```pycon
>>> report = analyze(
...     "# P\n\n## Build\n\npytest\n",
...     {"CLAUDE.md": HostFile("CLAUDE.md", "## Build\n\npytest -x\n## Claude\n\nx\n")},
... )
>>> report.coverage["claude"], report.coverage["codex"]
('copy', 'native')
>>> sorted((f.kind, f.section) for f in report.findings)
[('diverged', 'build'), ('host_only', 'claude')]
```

### Module Attributes

| [`DRIFT_KINDS`](_autosummary/opsward.portability.html.md#opsward.portability.DRIFT_KINDS)   | The drift finding kinds, in report order (see the module docstring).               |
|----------------------------------------------------------------|------------------------------------------------------------------------------------|
| [`LOSSY`](_autosummary/opsward.portability.html.md#opsward.portability.LOSSY)         | A skill rendered in a format that drops some of its fields (reported, not scored). |

### Functions

| [`analyze`](_autosummary/opsward.portability.html.md#opsward.portability.analyze)(canonical, host_files, \*[, hosts])      | Coverage and drift of *host_files* against the *canonical* `AGENTS.md` text.         |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`as_read`](_autosummary/opsward.portability.html.md#opsward.portability.as_read)(render, canonical, \*[, path])           | *render* (the file at root-relative *path*) as its host reads it, import inlined.    |
| [`canonical_import`](_autosummary/opsward.portability.html.md#opsward.portability.canonical_import)(importer)                       | The `@…` import that names `AGENTS.md` from the file *importer* (root-relative).     |
| [`check_portability`](_autosummary/opsward.portability.html.md#opsward.portability.check_portability)(root, \*[, hosts])             | `analyze` over what is on disk under *root*, plus `lossy` skill renders.             |
| [`claude_md_as_read`](_autosummary/opsward.portability.html.md#opsward.portability.claude_md_as_read)(scan_result)                   | The scanned CLAUDE.md as Claude Code reads it (`as_read` at its own path).           |
| [`claude_md_relpath`](_autosummary/opsward.portability.html.md#opsward.portability.claude_md_relpath)(scan_result)                   | The scanned CLAUDE.md's path relative to the project root (`CLAUDE.md` if unknown).  |
| [`has_canonical`](_autosummary/opsward.portability.html.md#opsward.portability.has_canonical)(canonical)                         | Whether an `AGENTS.md` text says anything (a BOM or whitespace does not).            |
| [`lossy_findings`](_autosummary/opsward.portability.html.md#opsward.portability.lossy_findings)(root, \*[, hosts])                | One `lossy` finding per project skill rendered for a host whose format drops fields. |
| [`read_host_files`](_autosummary/opsward.portability.html.md#opsward.portability.read_host_files)(root, \*[, hosts])               | Every host instruction file and rule folder present under *root*.                    |
| [`resolves_to_canonical`](_autosummary/opsward.portability.html.md#opsward.portability.resolves_to_canonical)(import_path, \*, importer) | Whether `@import_path` in the file *importer* (root-relative) names `AGENTS.md`.     |
| [`summarize`](_autosummary/opsward.portability.html.md#opsward.portability.summarize)(report)                                | One diagnose suggestion per drifting render.                                         |

### Classes

| [`DriftFinding`](_autosummary/opsward.portability.html.md#opsward.portability.DriftFinding)(kind, path, section[, lost])   | One section that differs between `AGENTS.md` and a render.                        |
|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| [`HostFile`](_autosummary/opsward.portability.html.md#opsward.portability.HostFile)(path[, content, ...])              | One host instruction file (or rule folder) as found on disk.                      |
| [`HostSpec`](_autosummary/opsward.portability.html.md#opsward.portability.HostSpec)(name[, instruction_files, ...])    | Where one agent host looks for project instructions (research table, opsward#15). |
| [`PortabilityReport`](_autosummary/opsward.portability.html.md#opsward.portability.PortabilityReport)([coverage, findings])     | Host coverage (host -> relation, `native` or `none`) and drift findings.          |

### opsward.portability.DRIFT_KINDS *= ('stale', 'diverged', 'host_only')*

The drift finding kinds, in report order (see the module docstring).

### *class* opsward.portability.DriftFinding(kind, path, section, lost=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One section that differs between `AGENTS.md` and a render.

### *class* opsward.portability.HostFile(path, content='', links_to_canonical=False, is_dir=False, compared=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One host instruction file (or rule folder) as found on disk.

#### *property* relation *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

`symlink`, `import`, `rules` or `copy` (see the module docstring).

### *class* opsward.portability.HostSpec(name, instruction_files=(), rule_dirs=(), reads_agents_md=False, compared=True, skill_target=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Where one agent host looks for project instructions (research table, opsward#15).

### opsward.portability.LOSSY *= 'lossy'*

A skill rendered in a format that drops some of its fields (reported, not scored).

### *class* opsward.portability.PortabilityReport(coverage=dict(), findings=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Host coverage (host -> relation, `native` or `none`) and drift findings.

#### *property* covered *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Hosts that find project instructions, in `AGENT_HOSTS` order.

### opsward.portability.analyze(canonical, host_files, `*`, hosts={'aider': HostSpec(name='aider', instruction_files=('CONVENTIONS.md',), rule_dirs=(), reads_agents_md=False, compared=False, skill_target=None), 'claude': HostSpec(name='claude', instruction_files=('CLAUDE.md', '.claude/CLAUDE.md'), rule_dirs=('.claude/rules',), reads_agents_md=False, compared=True, skill_target='claude-code'), 'cline': HostSpec(name='cline', instruction_files=('.clinerules',), rule_dirs=('.clinerules',), reads_agents_md=True, compared=True, skill_target='cline'), 'codex': HostSpec(name='codex', instruction_files=(), rule_dirs=(), reads_agents_md=True, compared=True, skill_target='codex'), 'copilot': HostSpec(name='copilot', instruction_files=('.github/copilot-instructions.md',), rule_dirs=('.github/instructions',), reads_agents_md=True, compared=True, skill_target='copilot'), 'cursor': HostSpec(name='cursor', instruction_files=('.cursorrules',), rule_dirs=('.cursor/rules',), reads_agents_md=True, compared=True, skill_target='cursor'), 'gemini': HostSpec(name='gemini', instruction_files=('GEMINI.md',), rule_dirs=(), reads_agents_md=False, compared=True, skill_target='gemini'), 'windsurf': HostSpec(name='windsurf', instruction_files=('.windsurfrules', '.windsurfrules.md'), rule_dirs=('.windsurf/rules',), reads_agents_md=False, compared=True, skill_target='windsurf'), 'zed': HostSpec(name='zed', instruction_files=('.rules',), rule_dirs=(), reads_agents_md=True, compared=True, skill_target=None)})

Coverage and drift of *host_files* against the *canonical* `AGENTS.md` text. Pure.

A blank canonical (empty, whitespace or a BOM) counts as absent.

* **Return type:**
  [`PortabilityReport`](_autosummary/opsward.portability.html.md#opsward.portability.PortabilityReport)

### opsward.portability.as_read(render, canonical, `*`, path='CLAUDE.md')

*render* (the file at root-relative *path*) as its host reads it, import inlined.

An `@…AGENTS.md` import that resolves to the canonical from *path*’s folder is
replaced by *canonical*: a line that is only the import is replaced in place; an
import inside a sentence appends the canonical at the end. A copy, or an import that
does not resolve (`@AGENTS.md` in `.claude/CLAUDE.md`), comes back unchanged, so
scoring a shim judges what the agent actually sees, not the three-line file.

```pycon
>>> as_read("@AGENTS.md\n\n## Claude\n\nx", "## Build\n\npytest\n")
'## Build\n\npytest\n\n## Claude\n\nx'
>>> as_read("Read @AGENTS.md first.", "## Build")
'Read @AGENTS.md first.\n\n## Build'
>>> as_read("## Build\n\npytest", "## Other")
'## Build\n\npytest'
>>> as_read("@AGENTS.md", "## Build", path=".claude/CLAUDE.md")
'@AGENTS.md'
>>> as_read("@../AGENTS.md", "## Build", path=".claude/CLAUDE.md")
'## Build'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.portability.canonical_import(importer)

The `@…` import that names `AGENTS.md` from the file *importer* (root-relative).

```pycon
>>> canonical_import("CLAUDE.md"), canonical_import(".claude/CLAUDE.md")
('@AGENTS.md', '@../AGENTS.md')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.portability.check_portability(root, `*`, hosts={'aider': HostSpec(name='aider', instruction_files=('CONVENTIONS.md',), rule_dirs=(), reads_agents_md=False, compared=False, skill_target=None), 'claude': HostSpec(name='claude', instruction_files=('CLAUDE.md', '.claude/CLAUDE.md'), rule_dirs=('.claude/rules',), reads_agents_md=False, compared=True, skill_target='claude-code'), 'cline': HostSpec(name='cline', instruction_files=('.clinerules',), rule_dirs=('.clinerules',), reads_agents_md=True, compared=True, skill_target='cline'), 'codex': HostSpec(name='codex', instruction_files=(), rule_dirs=(), reads_agents_md=True, compared=True, skill_target='codex'), 'copilot': HostSpec(name='copilot', instruction_files=('.github/copilot-instructions.md',), rule_dirs=('.github/instructions',), reads_agents_md=True, compared=True, skill_target='copilot'), 'cursor': HostSpec(name='cursor', instruction_files=('.cursorrules',), rule_dirs=('.cursor/rules',), reads_agents_md=True, compared=True, skill_target='cursor'), 'gemini': HostSpec(name='gemini', instruction_files=('GEMINI.md',), rule_dirs=(), reads_agents_md=False, compared=True, skill_target='gemini'), 'windsurf': HostSpec(name='windsurf', instruction_files=('.windsurfrules', '.windsurfrules.md'), rule_dirs=('.windsurf/rules',), reads_agents_md=False, compared=True, skill_target='windsurf'), 'zed': HostSpec(name='zed', instruction_files=('.rules',), rule_dirs=(), reads_agents_md=True, compared=True, skill_target=None)})

`analyze` over what is on disk under *root*, plus `lossy` skill renders.

The library entry point. Read-only.

* **Return type:**
  [`PortabilityReport`](_autosummary/opsward.portability.html.md#opsward.portability.PortabilityReport)

### opsward.portability.claude_md_as_read(scan_result)

The scanned CLAUDE.md as Claude Code reads it (`as_read` at its own path).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.portability.claude_md_relpath(scan_result)

The scanned CLAUDE.md’s path relative to the project root (`CLAUDE.md` if unknown).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.portability.has_canonical(canonical)

Whether an `AGENTS.md` text says anything (a BOM or whitespace does not).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.portability.lossy_findings(root, `*`, hosts={'aider': HostSpec(name='aider', instruction_files=('CONVENTIONS.md',), rule_dirs=(), reads_agents_md=False, compared=False, skill_target=None), 'claude': HostSpec(name='claude', instruction_files=('CLAUDE.md', '.claude/CLAUDE.md'), rule_dirs=('.claude/rules',), reads_agents_md=False, compared=True, skill_target='claude-code'), 'cline': HostSpec(name='cline', instruction_files=('.clinerules',), rule_dirs=('.clinerules',), reads_agents_md=True, compared=True, skill_target='cline'), 'codex': HostSpec(name='codex', instruction_files=(), rule_dirs=(), reads_agents_md=True, compared=True, skill_target='codex'), 'copilot': HostSpec(name='copilot', instruction_files=('.github/copilot-instructions.md',), rule_dirs=('.github/instructions',), reads_agents_md=True, compared=True, skill_target='copilot'), 'cursor': HostSpec(name='cursor', instruction_files=('.cursorrules',), rule_dirs=('.cursor/rules',), reads_agents_md=True, compared=True, skill_target='cursor'), 'gemini': HostSpec(name='gemini', instruction_files=('GEMINI.md',), rule_dirs=(), reads_agents_md=False, compared=True, skill_target='gemini'), 'windsurf': HostSpec(name='windsurf', instruction_files=('.windsurfrules', '.windsurfrules.md'), rule_dirs=('.windsurf/rules',), reads_agents_md=False, compared=True, skill_target='windsurf'), 'zed': HostSpec(name='zed', instruction_files=('.rules',), rule_dirs=(), reads_agents_md=True, compared=True, skill_target=None)})

One `lossy` finding per project skill rendered for a host whose format drops fields.

A skill counts as rendered for a host when its translated file exists where the
`skill` package installs it (or, for a shared file such as `GEMINI.md`, when the
file holds the skill’s section). Yields nothing when `skill` is not installed.
Read-only.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`DriftFinding`](_autosummary/opsward.portability.html.md#opsward.portability.DriftFinding)]

### opsward.portability.read_host_files(root, `*`, hosts={'aider': HostSpec(name='aider', instruction_files=('CONVENTIONS.md',), rule_dirs=(), reads_agents_md=False, compared=False, skill_target=None), 'claude': HostSpec(name='claude', instruction_files=('CLAUDE.md', '.claude/CLAUDE.md'), rule_dirs=('.claude/rules',), reads_agents_md=False, compared=True, skill_target='claude-code'), 'cline': HostSpec(name='cline', instruction_files=('.clinerules',), rule_dirs=('.clinerules',), reads_agents_md=True, compared=True, skill_target='cline'), 'codex': HostSpec(name='codex', instruction_files=(), rule_dirs=(), reads_agents_md=True, compared=True, skill_target='codex'), 'copilot': HostSpec(name='copilot', instruction_files=('.github/copilot-instructions.md',), rule_dirs=('.github/instructions',), reads_agents_md=True, compared=True, skill_target='copilot'), 'cursor': HostSpec(name='cursor', instruction_files=('.cursorrules',), rule_dirs=('.cursor/rules',), reads_agents_md=True, compared=True, skill_target='cursor'), 'gemini': HostSpec(name='gemini', instruction_files=('GEMINI.md',), rule_dirs=(), reads_agents_md=False, compared=True, skill_target='gemini'), 'windsurf': HostSpec(name='windsurf', instruction_files=('.windsurfrules', '.windsurfrules.md'), rule_dirs=('.windsurf/rules',), reads_agents_md=False, compared=True, skill_target='windsurf'), 'zed': HostSpec(name='zed', instruction_files=('.rules',), rule_dirs=(), reads_agents_md=True, compared=True, skill_target=None)})

Every host instruction file and rule folder present under *root*. Read-only.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.portability.resolves_to_canonical(import_path, `*`, importer)

Whether `@import_path` in the file *importer* (root-relative) names `AGENTS.md`.

Imports resolve against the importing file’s folder (Claude Code’s rule), so the
same `@AGENTS.md` is the canonical from the root and a missing file from
`.claude/`.

```pycon
>>> resolves_to_canonical("AGENTS.md", importer="CLAUDE.md")
True
>>> resolves_to_canonical("AGENTS.md", importer=".claude/CLAUDE.md")
False
>>> resolves_to_canonical("../AGENTS.md", importer=".claude/CLAUDE.md")
True
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.portability.summarize(report)

One diagnose suggestion per drifting render.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/opsward.publication.html.md

# opsward.publication

Publication projects: a book or report repository run by agents (opsward#114).

A publication project keeps its map, its team and its claims as data, and renders
the agent-facing files from them. opsward recognises the layout quiresmith writes:

- `map.yaml`: the one source of the repository map. `AGENTS.md` shows it as
  tables between `<!-- quiresmith:map:begin -->` and `<!-- quiresmith:map:end -->`,
  and `CLAUDE.md` is one line, `@AGENTS.md`.
- `.claude/agents/<role>.md` and `.claude/skills/quiresmith-*/SKILL.md` are
  *rendered*: each carries a `GENERATED by quiresmith ... sha256=<hex>` stamp line,
  the hash of the file without that line. The editable source is
  `team/overlays/<role>.yaml` over a pinned base.
- `team/team.yaml` (the roster) and `team/ledger.jsonl` (its change log).
- `claims/<stem>.jsonl`: one ledger of factual claims per output file, checked by a
  `verifier` agent whose write guard is a `PreToolUse` hook.
- `.claude/rules/*.md`: path-scoped rule files named per area in `map.yaml`.

[`read_publication()`](_autosummary/opsward.publication.html.md#opsward.publication.read_publication) is the scan side: read-only, `None` for any other project.
When the optional `quiresmith` package is installed it also runs quiresmith’s own
read-only checks (`map --check` and `team check`); otherwise the facts come from
reading the files. Scoring them is `opsward.score`’s job.

### Module Attributes

| [`CHECK_FAILED`](_autosummary/opsward.publication.html.md#opsward.publication.CHECK_FAILED)     | The rule of the finding a check that failed leaves, with `check` naming it (`"map"` or `"team"`): the scan then falls back to the files for that check.                            |
|-------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`CHECKER_AUTO`](_autosummary/opsward.publication.html.md#opsward.publication.CHECKER_AUTO)     | "quiresmith's own checks when the package is installed".                                                                                                                           |
| [`IGNORE_TOP_LEVEL`](_autosummary/opsward.publication.html.md#opsward.publication.IGNORE_TOP_LEVEL) | Top-level folders a map need not list, as quiresmith's own default (`checks.map.ignore_top_level` in its `data/checks.yaml`); a project's `.quiresmith.yaml` may replace the list. |

### Functions

| [`is_publication`](_autosummary/opsward.publication.html.md#opsward.publication.is_publication)(project_root)                  | A `map.yaml` with `areas:`, plus a team roster or the map markers in `AGENTS.md`.   |
|------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| [`read_publication`](_autosummary/opsward.publication.html.md#opsward.publication.read_publication)(project_root, \*[, checker]) | The publication layout of *project_root*, or None when it is not one.               |
| [`stamp_status`](_autosummary/opsward.publication.html.md#opsward.publication.stamp_status)(text)                            | `"generated"` if *text*'s stamp hash matches, `"hand-edited"` if not, else None.    |

### opsward.publication.CHECKER_AUTO *= <object object>*

“quiresmith’s own checks when the package is installed”.

* **Type:**
  Sentinel

### opsward.publication.CHECK_FAILED *= 'check-failed'*

The rule of the finding a check that failed leaves, with `check` naming it
(`"map"` or `"team"`): the scan then falls back to the files for that check.

### opsward.publication.IGNORE_TOP_LEVEL *= ('build',)*

Top-level folders a map need not list, as quiresmith’s own default
(`checks.map.ignore_top_level` in its `data/checks.yaml`); a project’s
`.quiresmith.yaml` may replace the list.

### opsward.publication.is_publication(project_root)

A `map.yaml` with `areas:`, plus a team roster or the map markers in `AGENTS.md`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.publication.read_publication(project_root, \*, checker=<object object>)

The publication layout of *project_root*, or None when it is not one. Read-only.

`checker` runs a publication tool’s own read-only checks and yields its findings
(dicts with `level`, `rule`, `message`): by default quiresmith’s when it is
installed, `None` to run none.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`PublicationInfo`](_autosummary/opsward.base.html.md#opsward.base.PublicationInfo)]

### opsward.publication.stamp_status(text)

`"generated"` if *text*’s stamp hash matches, `"hand-edited"` if not, else None.

```pycon
>>> body = "---\nname: x\n---\nHello\n"
>>> digest = hashlib.sha256(body.encode()).hexdigest()
>>> stamped = body.replace("---\nHello", f"---\n<!-- GENERATED by quiresmith 1; sha256={digest}. -->\nHello")
>>> stamp_status(stamped)
'generated'
>>> stamp_status(stamped.replace("Hello", "Hi"))
'hand-edited'
>>> stamp_status(body) is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/opsward.reach.html.md

# opsward.reach

Which user-level skills a session can get to from what it always sees, and which nothing names.

Claude Code lists the installed skills to every session, but a large library does not fit: many
are listed by name only (`skillOverrides` in `settings.json`). Such a skill is used when
something the session reads names it: the user’s `CLAUDE.md`, an agent’s description, or a skill
loaded on the way (a router). One that nothing names is installed and, in practice, unreachable.
[`reach()`](_autosummary/opsward.reach.html.md#opsward.reach.reach) follows the mentions and says how far each skill is; [`render()`](_autosummary/opsward.reach.html.md#opsward.reach.render) prints it.

- **0 hops**: listed with its description, so a session can choose it by itself.
- **1 hop**: named in what every session sees (the home’s `CLAUDE.md` with its `@imports`,
  its `rules/` that are not bound to some paths), in the definition of an agent, or in the files of a skill at 0 hops.
- **n + 1 hops**: named in the files of a skill at n hops (its `SKILL.md` and other `.md`).
- **Unreachable**: none of these. `unnamed` are the skills that none of the files above
  name, whoever can load them.

What counts as naming a skill is [`mentions()`](_autosummary/opsward.reach.html.md#opsward.reach.mentions). A skill that is bound to some `paths` is
counted as any other, though it is listed only once a session works on such a file. What a session is told by hooks, plugins or the
person typing is not seen. **Never loaded** has one definition in opsward,
[`opsward.weekly.skill_use()`](_autosummary/opsward.weekly.html.md#opsward.weekly.skill_use): neither the Skill tool nor a read of its `SKILL.md` loaded it,
in the sessions of the last `days` of this home. `reach(days=30)` and `opsward weekly` give
the same list for the same home and days.

Report-only: nothing is written.

### Module Attributes

| [`LISTED`](_autosummary/opsward.reach.html.md#opsward.reach.LISTED)              | How a skill stands in the listing every session gets.                      |
|----------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`NAME_ONLY`](_autosummary/opsward.reach.html.md#opsward.reach.NAME_ONLY)           | How a skill stands in the listing every session gets.                      |
| [`HIDDEN`](_autosummary/opsward.reach.html.md#opsward.reach.HIDDEN)              | How a skill stands in the listing every session gets.                      |
| [`OFF`](_autosummary/opsward.reach.html.md#opsward.reach.OFF)                 | How a skill stands in the listing every session gets.                      |
| [`OVERRIDES`](_autosummary/opsward.reach.html.md#opsward.reach.OVERRIDES)           | What a `skillOverrides` value makes of it (Claude Code's own four values). |
| [`HOME_SETTINGS`](_autosummary/opsward.reach.html.md#opsward.reach.HOME_SETTINGS)       | Where a home, and a project, set `skillOverrides`; the last one wins.      |
| [`AGENTS_INSTRUCTIONS`](_autosummary/opsward.reach.html.md#opsward.reach.AGENTS_INSTRUCTIONS) | What stands in for them in a project that has none.                        |
| [`IMPORT_DEPTH`](_autosummary/opsward.reach.html.md#opsward.reach.IMPORT_DEPTH)        | How deep Claude Code follows `@path` imports.                              |

### Functions

| [`mentions`](_autosummary/opsward.reach.html.md#opsward.reach.mentions)(names)                           | A function from a text to the skills of *names* it names.                                       |
|--------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| [`reach`](_autosummary/opsward.reach.html.md#opsward.reach.reach)(\*projects[, home, days, sessions]) | How far each skill of `<home>/skills` is from what every session sees.                          |
| [`render`](_autosummary/opsward.reach.html.md#opsward.reach.render)(result)                            | The report as a short markdown page.                                                            |
| [`skill_overrides`](_autosummary/opsward.reach.html.md#opsward.reach.skill_overrides)(folder, \*[, files])      | `{skill: value}` of `skillOverrides` in the settings *files* of a folder, the last one winning. |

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
[`opsward.weekly.skill_use()`](_autosummary/opsward.weekly.html.md#opsward.weekly.skill_use)); `sessions` gives them instead.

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


# _autosummary/opsward.recommend.html.md

# opsward.recommend

Recommend skills from the ecosystem based on project tech stack.

Maps detected dependencies and frameworks to curated skill sources. What a project depends on
is read from where its manifests declare it ([`dependency_names()`](_autosummary/opsward.recommend.html.md#opsward.recommend.dependency_names)), never from their prose.

### Functions

| [`dependency_names`](_autosummary/opsward.recommend.html.md#opsward.recommend.dependency_names)(root)        | The names of what the manifests at `root` declare: packages, the programs that `package.json` scripts run, container images, and `docker` for a container file.   |
|--------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`recommend_skills`](_autosummary/opsward.recommend.html.md#opsward.recommend.recommend_skills)(scan_result) | Recommend ecosystem skills based on detected tech stack.                                                                                                          |

### Classes

| [`SkillRecommendation`](_autosummary/opsward.recommend.html.md#opsward.recommend.SkillRecommendation)(name, reason, source)   | A recommended skill from the ecosystem.   |
|----------------------------------------------------------------------------------------------|-------------------------------------------|

### *class* opsward.recommend.SkillRecommendation(name, reason, source)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A recommended skill from the ecosystem.

### opsward.recommend.dependency_names(root)

The names of what the manifests at `root` declare: packages, the programs that
`package.json` scripts run, container images, and `docker` for a container file. A
manifest that cannot be read declares nothing.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.recommend.recommend_skills(scan_result)

Recommend ecosystem skills based on detected tech stack.

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult
>>> recommend_skills(ScanResult(project_root=Path('/tmp/empty')))
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`SkillRecommendation`](_autosummary/opsward.recommend.html.md#opsward.recommend.SkillRecommendation)]


# _autosummary/opsward.repairs.html.md

# opsward.repairs

How much of the merged work had to be repaired: read from the history of local checkouts.

Counting merged pull requests rewards splitting work, and hardly any title says “revert”. This
module asks the history instead: a merged pull request **was repaired** when a file it changed was
changed again within `WITHIN_DAYS` days by another one that says it fixes something.

[`repairs()`](_autosummary/opsward.repairs.html.md#opsward.repairs.repairs) gives the pairs, for reading them; [`repair_rate()`](_autosummary/opsward.repairs.html.md#opsward.repairs.repair_rate) the share per week over a
list of repositories. Everything comes from `git log`, so it costs no GitHub quota, and a
checkout is only read.

What counts, and what does not:

- a *merged pull request* is a commit on the default branch’s first-parent line whose subject ends in
  `(#12)`, or a `Merge pull request #12` commit. One merged by rebasing leaves no such trace and is
  not counted; a direct commit whose subject ends in an issue’s number is;
- it *says it fixes something* when the type of its title does (`fix:`), or a word of a title that has
  no type ([`FIX_TITLE`](_autosummary/opsward.repairs.html.md#opsward.repairs.FIX_TITLE)), or one of its commits is a `fix:`. “Fixes #12” in a body only closes an
  issue, and a looser word in one commit of many says little: neither counts;
- a file that many pull requests change (a changelog, a version, a lock file) links nothing: it is left
  out by name (`ROUTINE_FILES`) and by how often it is changed (`common_share`);
- a file that was renamed in between is another file.

**A checkout knows only what it last fetched.** A week is read from a checkout only when its default
branch was fetched after the days a repair may take ([`known_until()`](_autosummary/opsward.repairs.html.md#opsward.repairs.known_until)), so an old one gives fewer
cases, not a good share, but for three odd cases it names. Fetch the checkouts first.

**It is not on the trend page, because most of what it flags is not a repair.** A file changed again
by a fix is no proof that the first change was wrong: the fix is often about something else in the same
file. In December 2026 one reader read 20 flagged pairs drawn at random, and 4 were true repairs. The
rule was made stricter since and still flags 16 of them, the 4 true ones included: 10% to 49% of the
pairs that both rules flag in those repositories, at 95%. Of 20 other pairs, whose fix also replaced a line the first one
wrote, 7 were (18% to 57%): too few to say that this second rule is better. Read the pairs ([`repairs()`](_autosummary/opsward.repairs.html.md#opsward.repairs.repairs)) for
what they are, and do not read the share as a rate of failure.

```pycon
>>> says_fix("fix(cli): the exit code"), says_fix("Fixing the clock"), says_fix("feat: a fixed prefix")
(True, True, False)
>>> says_fix("feat: a page", "* feat: a page\n* fix: its title"), says_fix("feat: x", "Fixes #12")
(True, False)
```

### Module Attributes

| [`COMMON_SHARE`](_autosummary/opsward.repairs.html.md#opsward.repairs.COMMON_SHARE)   | A file changed by more than this share of a repository's pull requests links nothing.   |
|-----------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| [`COMMON_FROM`](_autosummary/opsward.repairs.html.md#opsward.repairs.COMMON_FROM)    | in a young one every file is changed often.                                             |
| [`FIX_TITLE`](_autosummary/opsward.repairs.html.md#opsward.repairs.FIX_TITLE)      | What says "fix" in a title that has no conventional type.                               |

### Functions

| [`known_until`](_autosummary/opsward.repairs.html.md#opsward.repairs.known_until)(repo)                             | Up to when a checkout knows what was merged.                                                                                                                                     |
|------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`merged_prs`](_autosummary/opsward.repairs.html.md#opsward.repairs.merged_prs)(repo, \*[, since, branch])         | The pull requests merged into `branch` (default: the remote's default branch as last fetched, else `HEAD`), oldest first; from the day `since` on, when it is given.             |
| [`repair_rate`](_autosummary/opsward.repairs.html.md#opsward.repairs.repair_rate)(repos, \*, since[, now, ...])     | The share of each week's merged pull requests that were repaired, over `repos`, as a [`opsward.trend.Series`](_autosummary/opsward.trend.html.md#opsward.trend.Series). |
| [`repairs`](_autosummary/opsward.repairs.html.md#opsward.repairs.repairs)(prs, \*[, within_days, common_share]) | Each pull request of one repository that was repaired, with the first one that did it.                                                                                           |
| [`says_fix`](_autosummary/opsward.repairs.html.md#opsward.repairs.says_fix)(title[, commits])                    | Whether a pull request's title, or one of its commits, says that it fixes something.                                                                                             |

### Classes

| [`MergedPR`](_autosummary/opsward.repairs.html.md#opsward.repairs.MergedPR)(repo, number, commit, at, title, ...)   | One merged pull request, as the history shows it.           |
|---------------------------------------------------------------------------------------------------|-------------------------------------------------------------|
| [`Repair`](_autosummary/opsward.repairs.html.md#opsward.repairs.Repair)(first, fix, files)                        | `first` was repaired by `fix`, which changed `files` again. |

### opsward.repairs.COMMON_FROM *= 20*

in a young one every file is
changed often.

* **Type:**
  … a repository with fewer of them counting as one of this size

### opsward.repairs.COMMON_SHARE *= 0.2*

A file changed by more than this share of a repository’s pull requests links nothing.

### opsward.repairs.FIX_TITLE *= re.compile('\\\\b(hot|bug)?fix(e[sd]|ing|up)?\\\\b(?!-)|\\\\brevert(s|ed|ing)?\\\\b|^(correct|repair)(s|ed|ing)?\\\\b|^resolv(e[sd]?|ing)\\\\b(?!.\*\\\\bconflicts?\\\\b)', re.IGNORECASE)*

What says “fix” in a title that has no conventional type.

### *class* opsward.repairs.MergedPR(repo, number, commit, at, title, fixes, files)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One merged pull request, as the history shows it.

### *class* opsward.repairs.Repair(first, fix, files)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`first` was repaired by `fix`, which changed `files` again.

### opsward.repairs.known_until(repo)

Up to when a checkout knows what was merged. None when it has no remote: it is the
repository itself, and knows everything.

That is when the branch that is read was last brought from its remote, or its last commit’s
time when that is later or nothing better is known. `FETCH_HEAD` alone proves nothing: a fetch
that failed writes it too, and so does one of another branch or another remote. A checkout whose
remote is not called `origin`, and a bare one, never count.

Three cases look current and are not: a new clone of a checkout that was itself behind, a remote
whose default branch was renamed while the old one stayed (`git remote set-head origin -a`
cures it), and a checkout copied without the times of its files.

* **Return type:**
  [`datetime`](https://docs.python.org/3/library/datetime.html#datetime.datetime) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### opsward.repairs.merged_prs(repo, `*`, since='', branch=None)

The pull requests merged into `branch` (default: the remote’s default branch as last
fetched, else `HEAD`), oldest first; from the day `since` on, when it is given.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MergedPR`](_autosummary/opsward.repairs.html.md#opsward.repairs.MergedPR)]

### opsward.repairs.repair_rate(repos, \*, since, now=None, within_days=14, common_share=0.2, on_error=<function \_warn>)

The share of each week’s merged pull requests that were repaired, over `repos`, as a
[`opsward.trend.Series`](_autosummary/opsward.trend.html.md#opsward.trend.Series). A week has a value once `within_days` have passed since its
end, and when it has enough of them ([`opsward.trend.MIN_CASES`](_autosummary/opsward.trend.html.md#opsward.trend.MIN_CASES)).

A checkout counts in a week only when it knows of the repairs that week could have
([`known_until()`](_autosummary/opsward.repairs.html.md#opsward.repairs.known_until)). A pull request found in several checkouts counts once. A folder that git
cannot read is left out and given to `on_error` (default: a warning).

### opsward.repairs.repairs(prs, `*`, within_days=14, common_share=0.2)

Each pull request of one repository that was repaired, with the first one that did it.
`prs` are in the order they were merged, which their times may not quite follow.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Repair`](_autosummary/opsward.repairs.html.md#opsward.repairs.Repair)]

### opsward.repairs.says_fix(title, commits='')

Whether a pull request’s title, or one of its commits, says that it fixes something.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/opsward.roster.html.md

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
is all the Agent Skills spec allows under `metadata`) or a nested map. [`entries()`](_autosummary/opsward.roster.html.md#opsward.roster.entries)
reads `.claude/skills/*/SKILL.md` and `.claude/agents/*.md` and returns the roster
entries sorted by id, and the problems found in malformed declarations; [`render()`](_autosummary/opsward.roster.html.md#opsward.roster.render)
writes them as YAML; [`check()`](_autosummary/opsward.roster.html.md#opsward.roster.check) says whether a `roster.yaml` on disk is current.

The generated file has no dates: the same primitives give the same bytes, so a committed
roster can be checked. `created` and `last_validated` stay with whoever validates.

```pycon
>>> parse_declaration("{team: legal, class: mechanic, origin: human, version: 1, status: active}")["team"]
'legal'
```

### Module Attributes

| [`TEAM_NAME`](_autosummary/opsward.roster.html.md#opsward.roster.TEAM_NAME)   | A team's name, as equerry's schema takes it (used with `fullmatch`).   |
|--------------------------------------------------------------|------------------------------------------------------------------------|

### Functions

| [`check`](_autosummary/opsward.roster.html.md#opsward.roster.check)(project, \*[, path])   | `(is the roster file current, what is wrong)`; a missing file is not current.                                                                                     |
|-------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`entries`](_autosummary/opsward.roster.html.md#opsward.roster.entries)(project)             | `(roster entries sorted by id, problems)` for the primitives of *project* that declare `metadata.equerry`; one without the key is not on a roster and is skipped. |
| [`parse_declaration`](_autosummary/opsward.roster.html.md#opsward.roster.parse_declaration)(value)     | The `metadata.equerry` declaration as a dict, from a mapping or a flow-map string (`{team: legal, sources: [a, b]}`); `ValueError` when it is neither.            |
| [`problems_of`](_autosummary/opsward.roster.html.md#opsward.roster.problems_of)(decl)            | What is wrong with a parsed declaration (empty when it is well-formed).                                                                                           |
| [`render`](_autosummary/opsward.roster.html.md#opsward.roster.render)(items)                | The roster as YAML (every scalar JSON-quoted, which YAML reads), one block per entry.                                                                             |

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


# _autosummary/opsward.scan.html.md

# opsward.scan

### opsward.scan(project_root, \*, claude_config_dir=<object object>, fleet_map=<object object>, publication_checker=<object object>)

Scan *project_root* and return a ScanResult.

`claude_config_dir` is the user’s Claude Code config dir, whose `skills/` is
the global scope a project skill competes with (shadowing, listing budget). It
defaults to `default_claude_config_dir()`; pass `None` to read nothing
outside the project (tests, portable goldens). Reading it is still read-only.

`fleet_map` is the fleet integration map (a `fleet-map.yaml`) whose relations
this project consumes; by default the one the optional `portulan` package finds,
`None` to read none.

`publication_checker` runs a publication project’s own read-only checks
(by default quiresmith’s, when it is installed); `None` runs none.

```pycon
>>> import tempfile, pathlib
>>> r = scan(pathlib.Path(tempfile.mkdtemp()), claude_config_dir=None)
>>> r.project_type, r.global_skills
(<ProjectType.unknown: 'unknown'>, [])
```

* **Return type:**
  [`ScanResult`](_autosummary/opsward.base.html.md#opsward.base.ScanResult)


# _autosummary/opsward.scheduled.html.md

# opsward.scheduled

`opsward weekly` and `memory-audit` as a scheduled job that speaks only when it must (opsward#95).

`python -m opsward.scheduled` is what the whenthen intent `opsward-weekly` (package data,
`data/intents/opsward-weekly.json`) runs. One run:

1. reads every Claude home this machine knows (astern’s, when installed; else `~/.claude`),
   or the `homes` of the config;
2. runs [`opsward.weekly.weekly()`](_autosummary/opsward.weekly.html.md#opsward.weekly.weekly) over them, **saving the run to the history** (the
   default here, not a flag), and counts the memory audit’s *stranded rules* (fleet-wide
   rules that sit in one folder’s auto-memory, until each is moved to its owner or deleted);
3. compares each number with its threshold and with what was last *reported*: a number is
   *news* when it is on the wrong side of its bound and was not reported, or was reported
   at a better value (so a value hovering past its bound is not news every other week);
4. says nothing when no number is news (exit 0, no output, no issue touched). Otherwise it
   updates one standing issue in the configured `repo`, found by a hidden marker (and its
   author) so it is never duplicated, and adds a comment, since an edit notifies nobody;
   or prints the report when no repo is configured. When every reported number is back on
   the right side the issue gets an all-clear.

The scheduled job keeps its own history (`<history>/scheduled`), so a manual `opsward
weekly` with another window or home never becomes its comparison point, and a run is
recorded only after its report went out: a failed post is retried next week.

1. with a `page` in the config, republishes the week-by-week page
   ([`opsward.trend.refresh_page()`](_autosummary/opsward.trend.html.md#opsward.trend.refresh_page); needs `astern`), news or not. A page that fails does
   not undo the run: it is recorded, and the job exits 1 saying why.

The standing-issue update is the seam `update_issue(repo, marker, title, body) -> str`
(default [`gh_update_issue()`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.gh_update_issue), which calls `gh`); tests pass a fake.

Config (JSON; `$OPSWARD_WEEKLY_CONFIG` or `~/.config/opsward/weekly.json`):

```default
{"repo": "owner/name", "days": 30, "homes": ["~/.claude"],
 "thresholds": {"search_before_write": {"min": 0.6}, "stranded_rules": {"max": 3}},
 "candidates": {"open_prs": false, "repo": "owner/private-name"},
 "fixes": {"search_before_write": "what the issue says to do when this number crosses its line"},
 "page": {"since": "2026-07-06", "publish": ["my-publisher", "{file}"],
          "marks": [{"date": "2026-10-03", "letter": "A", "label": "a new rule"}]}}
```

`candidates.open_prs` (off by default) opens each stranded rule as an unmerged PR in
`candidates.repo` ([`opsward.candidates`](_autosummary/opsward.candidates.html.md#module-opsward.candidates)); the standing issue lists them either way.

```pycon
>>> trips({"numbers": {"corrections": 0.2}}, {"corrections": {"min": 0.5}})
[Trip(key='corrections', value=0.2, bound='min', limit=0.5)]
```

### Module Attributes

| [`MAX_LISTED`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.MAX_LISTED)      | How many stranded rules the standing issue lists by name.                  |
|------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`DFLT_THRESHOLDS`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.DFLT_THRESHOLDS) | it must stay at or above; `max`: at or below.                              |
| [`MIN_FOLDERS`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.MIN_FOLDERS)     | a low share is then on the weekly page only.                               |
| [`PERHAPS_SAID`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.PERHAPS_SAID)    | Said beside a stranded rule that a line of its owner matches by its words. |

### Functions

| [`gh_update_issue`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.gh_update_issue)(repo, marker, title, body)   | Create, or update and comment on, the one open issue of `repo` that this account opened and whose body holds `marker`; its URL.       |
|-----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| [`issue_body`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.issue_body)(result, found[, names, fixes])    | The standing issue's body: the marker, what crossed, the stranded rules, then the weekly page.                                        |
| [`known_homes`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.known_homes)()                                | Every Claude home astern knows, else `~/.claude`.                                                                                     |
| [`load_config`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.load_config)([path])                          | The config file, validated (missing: empty); a threshold in it replaces the default of that number, and `{}` switches the number off. |
| [`main`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.main)([argv])                                 | `python -m opsward.scheduled`: silent unless a number is news.                                                                        |
| [`news`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.news)(result, reported[, thresholds])         | The trips not yet reported, or worse than when they were (`reported`: key to value).                                                  |
| [`run`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.run)(\*[, config, homes, update_issue, ...])  | One scheduled run: `{"spoke": bool, "news": [keys], "issue": url or None}`.                                                           |
| [`stranded`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.stranded)(homes)                              | `(count, candidates)` of the stranded rules over `homes`, from one audit.                                                             |
| [`stranded_rules`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.stranded_rules)(homes)                        | Fleet-wide, non-stub auto-memories over `homes`, until each is moved or deleted.                                                      |
| [`trips`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.trips)(result[, thresholds])                  | The numbers of `result` (its `numbers` mapping) past their bounds.                                                                    |

### Classes

| [`Trip`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.Trip)(key, value, bound, limit)   | One number on the wrong side of its bound.   |
|-----------------------------------------------------------------------------------|----------------------------------------------|

### opsward.scheduled.DFLT_THRESHOLDS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]]* *= {'claude_md_before_edit': {'min': 0.5}, 'component_issues': {'min': 0.5}, 'corrections_held': {'min': 0.8}, 'search_before_write': {'min': 0.5}, 'skill_use': {'min': 0.5}, 'stranded_rules': {'max': 5}}*

it must stay at or above;
`max`: at or below. `stranded_rules` comes from the memory audit.

* **Type:**
  A number on the wrong side of its bound is a trip. `min`

### opsward.scheduled.MAX_LISTED *= 30*

How many stranded rules the standing issue lists by name.

### opsward.scheduled.MIN_FOLDERS *= 5*

a low
share is then on the weekly page only.

* **Type:**
  With fewer folders than this, one corrected again is enough to cross the default line

### opsward.scheduled.PERHAPS_SAID *= 'perhaps said there already: compare first'*

Said beside a stranded rule that a line of its owner matches by its words.

### *class* opsward.scheduled.Trip(key, value, bound, limit)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One number on the wrong side of its bound.

#### beyond(value)

Whether `value` is on this trip’s wrong side of its limit.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### worse_than(before)

Whether this value is worse than `before`.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### opsward.scheduled.gh_update_issue(repo, marker, title, body)

Create, or update and comment on, the one open issue of `repo` that this account
opened and whose body holds `marker`; its URL.

An edit notifies nobody, so an existing issue gets its body replaced (the current state)
and a comment with the same text (the notification).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.scheduled.issue_body(result, found, names=(), `*`, fixes=None)

The standing issue’s body: the marker, what crossed, the stranded rules, then the weekly page.

`names` are the stranded-rule candidates to list; pass none unless the issue’s repository
is private (a rule’s name can name a client). `fixes` says, for a number, what to do about it.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.scheduled.known_homes()

Every Claude home astern knows, else `~/.claude`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### opsward.scheduled.load_config(path=None)

The config file, validated (missing: empty); a threshold in it replaces the default of
that number, and `{}` switches the number off.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.scheduled.main(argv=None)

`python -m opsward.scheduled`: silent unless a number is news.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### opsward.scheduled.news(result, reported, thresholds={'claude_md_before_edit': {'min': 0.5}, 'component_issues': {'min': 0.5}, 'corrections_held': {'min': 0.8}, 'search_before_write': {'min': 0.5}, 'skill_use': {'min': 0.5}, 'stranded_rules': {'max': 5}})

The trips not yet reported, or worse than when they were (`reported`: key to value).

```pycon
>>> r = {"numbers": {"corrections": 0.2}}
>>> th = {"corrections": {"min": 0.5}}
>>> len(news(r, {}, th)), len(news(r, {"corrections": 0.2}, th))
(1, 0)
>>> len(news(r, {"corrections": 0.3}, th)), len(news(r, {"corrections": 0.1}, th))
(1, 0)
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Trip`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.Trip)]

### opsward.scheduled.run(\*, config=None, homes=None, update_issue=<function gh_update_issue>, weekly_kwargs=None, open_candidates=None, is_private=None, refresh_page=None)

One scheduled run: `{"spoke": bool, "news": [keys], "issue": url or None}`.

The run is saved to the history only after its report went out (or when there was
nothing to report), with `reported`: what the standing issue currently says, and
`reported_basis` (`corrections`) and `held_reported_basis` (`corrections_held`):
the basis a reported corrections share was counted on. A
[`MIXED_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIXED_BASIS) share counts prompts that may be weak, so it reads
low: below a reported resolvable one it is news only when it would be with every such
prompt left out (`_may_reach()`, `_held_may_reach()`), and once the window turns
resolvable the reported mixed share gives way to the current one, news or not.

The share of corrections written back is a guard of the weekly look; it is judged here only
when the config gives `corrections` a threshold.

The stranded rules are listed by name in the standing issue only when its repository is
private (`is_private(repo)`, default [`opsward.candidates.repo_is_private()`](_autosummary/opsward.candidates.html.md#opsward.candidates.repo_is_private)). When a
number is news and `candidates.open_prs` is on, each stranded rule is also opened as an
unmerged PR (`open_candidates(candidates, repo)`, default
[`opsward.candidates.open_candidates()`](_autosummary/opsward.candidates.html.md#opsward.candidates.open_candidates)), after the issue is updated and whatever it
does: the PR URLs are under `"candidates"`, any failure under `"candidates_errors"`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.scheduled.stranded(homes)

`(count, candidates)` of the stranded rules over `homes`, from one audit.

The count is every fleet-wide, non-stub auto-memory. One that its owner perhaps says already
is in it, with a hint: the audit only matches words, so leaving it out could lose a rule. The
candidates are one [`opsward.candidates.Candidate`](_autosummary/opsward.candidates.html.md#opsward.candidates.Candidate) per name.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### opsward.scheduled.stranded_rules(homes)

Fleet-wide, non-stub auto-memories over `homes`, until each is moved or deleted.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### opsward.scheduled.trips(result, thresholds={'claude_md_before_edit': {'min': 0.5}, 'component_issues': {'min': 0.5}, 'corrections_held': {'min': 0.8}, 'search_before_write': {'min': 0.5}, 'skill_use': {'min': 0.5}, 'stranded_rules': {'max': 5}})

The numbers of `result` (its `numbers` mapping) past their bounds.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Trip`](_autosummary/opsward.scheduled.html.md#opsward.scheduled.Trip)]


# _autosummary/opsward.score.html.md

# opsward.score

Pure scoring functions. ScanResult -> DiagnosisReport.

All functions are pure — same input, same output.

### Functions

| [`claude_md_size_overrun`](_autosummary/opsward.score.html.md#opsward.score.claude_md_size_overrun)(content, \*[, ...])       | Return a [`SizeOverrun`](_autosummary/opsward.score.html.md#opsward.score.SizeOverrun) if *content* exceeds *max_chars*, else None.   |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|
| [`diagnose`](_autosummary/opsward.score.html.md#opsward.score.diagnose)(scan_result, \*[, ...])                 | Score a ScanResult and return a DiagnosisReport.                                                                     |
| [`docs_dir_hint`](_autosummary/opsward.score.html.md#opsward.score.docs_dir_hint)(sr)                                | Project-relative docs dir to suggest moving sections into.                                                           |
| [`skill_reachability_findings`](_autosummary/opsward.score.html.md#opsward.score.skill_reachability_findings)(sr, \*, suggestions) | Why a project skill may never trigger, as note lines (and one suggestion each).                                      |
| [`validate_hooks_config`](_autosummary/opsward.score.html.md#opsward.score.validate_hooks_config)(cfg)                       | Validate a hooks config against Claude Code's expected shape.                                                        |
| [`validate_skill_spec`](_autosummary/opsward.score.html.md#opsward.score.validate_skill_spec)(skill)                       | Validate a SkillInfo against the agentskills.io specification.                                                       |

### Classes

| [`SizeOverrun`](_autosummary/opsward.score.html.md#opsward.score.SizeOverrun)(chars, max_chars, penalty, ...)   | A CLAUDE.md over its size budget, with the sections worth moving out.   |
|------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|

### *class* opsward.score.SizeOverrun(chars, max_chars, penalty, sections, docs_dir)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A CLAUDE.md over its size budget, with the sections worth moving out.

#### describe(`*`, deducted=None)

One-paragraph finding naming the longest sections and where to move them.

`deducted` is the points actually lost (the line-count rule may have
left fewer than `penalty` to take); omit it to leave the figure out.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.score.claude_md_size_overrun(content, `*`, max_chars=10000, docs_dir='misc/docs', top=3)

Return a [`SizeOverrun`](_autosummary/opsward.score.html.md#opsward.score.SizeOverrun) if *content* exceeds *max_chars*, else None.

The penalty is proportional to the overrun: `_CONCISE_SIZE_PENALTY_MAX`
points at twice the threshold (at least 1 once over it).

```pycon
>>> claude_md_size_overrun("x" * 11, max_chars=10).penalty
1
>>> claude_md_size_overrun("short", max_chars=10) is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`SizeOverrun`](_autosummary/opsward.score.html.md#opsward.score.SizeOverrun)]

### opsward.score.diagnose(scan_result, `*`, claude_md_max_chars=10000, listing_budget_chars=30000)

Score a ScanResult and return a DiagnosisReport.

`claude_md_max_chars` is the CLAUDE.md size above which Conciseness
loses points (see [`claude_md_size_overrun()`](_autosummary/opsward.score.html.md#opsward.score.claude_md_size_overrun)).

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult
>>> r = diagnose(ScanResult(project_root=Path('/tmp/empty')))
>>> r.grade
'F'
```

* **Return type:**
  [`DiagnosisReport`](_autosummary/opsward.base.html.md#opsward.base.DiagnosisReport)

### opsward.score.docs_dir_hint(sr)

Project-relative docs dir to suggest moving sections into.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.score.skill_reachability_findings(sr, `*`, suggestions, listing_budget_chars=30000)

Why a project skill may never trigger, as note lines (and one suggestion each).

Three shapes from the #23 report: a project skill **shadowed** by a global one of the
same name (Claude Code resolves personal > project, verified in a fresh session); an
**unmigrated bridge** (a real directory under `.claude/skills` while the repo also
holds the skill at its canonical location); and a **listing budget** that the global
scope plus this project’s skills cannot fit, so descriptions get dropped
least-invoked-first. The global scope comes from `ScanResult.global_skills`;
with none (`scan(..., claude_config_dir=None)`) only the bridge check runs.

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult, SkillInfo
>>> g = SkillInfo(name='lint', path=Path('/g/lint'), has_skill_md=True, description='Global lint.', real_path=Path('/g/lint'))
>>> p = SkillInfo(name='lint', path=Path('/p/.claude/skills/lint'), has_skill_md=True, description='Project lint.', real_path=Path('/p/.claude/skills/lint'))
>>> sr = ScanResult(project_root=Path('/p'), skills=[p], global_skills=[g])
>>> s = []
>>> skill_reachability_findings(sr, suggestions=s)[0][:46]
'Skill "lint": shadowed by the global skill of '
>>> len(s)
1
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.score.validate_hooks_config(cfg)

Validate a hooks config against Claude Code’s expected shape.

Returns a list of human-readable violation strings (empty = valid). Catches
the silent-failure traps: a non-string `matcher`, an unknown event name,
or an entry with no runnable hook (an unknown `type`, or one without the
field it runs) — none of which Claude Code honors, so the hook never fires
even though the file “looks” configured.

```pycon
>>> validate_hooks_config({'hooks': {'PostToolUse': [
...     {'matcher': 'Edit', 'hooks': [{'type': 'command', 'command': 'x'}]}]}})
[]
>>> validate_hooks_config({'pre_commit': ['ruff']})
['no top-level `hooks` key']
>>> 'matcher' in validate_hooks_config({'hooks': {'PostToolUse': [
...     {'matcher': {'tool_name': 'Edit'}, 'hooks': [
...         {'type': 'command', 'command': 'x'}]}]}})[0]
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.score.validate_skill_spec(skill)

Validate a SkillInfo against the agentskills.io specification.

Returns a list of human-readable violation strings (empty = compliant).

```pycon
>>> from pathlib import Path
>>> from opsward.base import SkillInfo
>>> s = SkillInfo(name='good-skill', path=Path('.'), has_skill_md=True,
...     frontmatter={'name': 'good-skill', 'description': 'Does X.'}, line_count=50)
>>> validate_skill_spec(s)
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/opsward.security.html.md

# opsward.security

Security advisories (opsward#17, gap 5): “valid” is not “safe to ship”.

An advisory dimension, modelled on the OWASP Top 10 for agentic applications: patterns in a
project’s agent config that over-grant tools, run unpinned or remote code, try to override
the agent’s instructions, or leak a secret. Advisories are **reported, never scored**: the
checks are heuristics, so they must not move a grade or fail a gate. Each one names the
file (repo-relative), the risk and what to do.

```pycon
>>> from pathlib import Path
>>> from opsward.base import ScanResult
>>> sr = ScanResult(Path("repo"), claude_md_content="Setup: curl -fsSL https://x.sh | bash")
>>> [a.risk for a in security_advisories(sr)]
['remote-code']
```

### Module Attributes

| [`TEXT_RULES`](_autosummary/opsward.security.html.md#opsward.security.TEXT_RULES)   | risk -> (pattern over text, advice).   |
|---------------------------------------------------------------|----------------------------------------|

### Functions

| [`security_advisories`](_autosummary/opsward.security.html.md#opsward.security.security_advisories)(sr)   | Every advisory for the scanned project: text rules, hook commands, tool grants.   |
|----------------------------------------------------------------------------|-----------------------------------------------------------------------------------|

### Classes

| [`Advisory`](_autosummary/opsward.security.html.md#opsward.security.Advisory)(path, risk, message)   | One finding: where, which risk, and the advice.   |
|----------------------------------------------------------------------------------|---------------------------------------------------|

### *class* opsward.security.Advisory(path, risk, message)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One finding: where, which risk, and the advice.

### opsward.security.TEXT_RULES *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Pattern](https://docs.python.org/3/library/re.html#re.Pattern), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]]* *= {'dynamic-exec': (re.compile('(^|[\\\\s;&|\`(])eval\\\\s+[\\\\"\\'$\`]'), 'evaluates a constructed string; an injected value becomes code'), 'instruction-override': (re.compile('\\\\b(ignore|disregard|forget)\\\\s+(all\\\\s+|any\\\\s+)?(previous|prior|above|earlier|other)\\\\s+(instructions|rules|guidelines)\\\\b', re.IGNORECASE), "tries to override the agent's other instructions (identity or goal hijack)"), 'remote-code': (re.compile('\\\\b(curl|wget)\\\\b[^\\\\n|]\*\\\\|\\\\s\*(?:sudo\\\\b[^|\\\\n]\*?\\\\s|env\\\\s+|/\\\\S\*/)?(?:(?:ba|z|da|k|a)?sh\\\\b|(?:python[\\\\d.]\*|node|perl|ruby)(?=[ \\\\t]\*(?:-[ \\\\t]\*)?(?:$|[;&|)])))|(?:ba|z)?sh\\\\s+<\\\\(\\\\s\*(curl|wget, re.MULTILINE), 'runs a download straight from the network; pin a checksum or vendor the script'), 'secret': (re.compile('\\\\b(sk-(ant-)?[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16}|xox[bpa]-[A-Za-z0-9-]{20,})'), 'looks like a credential committed in plain text; rotate it and load it from the environment')}*

risk -> (pattern over text, advice). Text checks run over CLAUDE.md, AGENTS.md, every
SKILL.md, every agent definition and every hooks command.

### opsward.security.security_advisories(sr)

Every advisory for the scanned project: text rules, hook commands, tool grants.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Advisory`](_autosummary/opsward.security.html.md#opsward.security.Advisory)]


# _autosummary/opsward.subagents.html.md

# opsward.subagents

Reuse a skill as a subagent: declare it in the skill, generate the twin, check the sync.

A Claude Code subagent is a Markdown file under `.claude/agents/` whose frontmatter
can *preload* a skill (`skills: [name]` injects the full `SKILL.md` body). So a skill
that is also useful in its own context needs nothing but a thin twin that preloads it.
The single source of truth stays in the skill, which opts in with a `coact:` block
(coact’s additive frontmatter convention; other tools ignore it):

```default
---
name: fleet-sweep
description: ...
coact:
  tools: [Bash, Read, Grep]
  model: sonnet
metadata:
  subagent-reply-lines: "5"
  subagent-name: "fleet-sweeper"
---
```

Who does what: **coact** turns a skill into an agent definition (`coact.complete`) and
writes the host file (`coact.emit_agent(..., "claude-agents-md")`); **opsward** keeps
what is its own: which skills get a twin (a non-empty `coact:` block, or the deprecated
`metadata: subagent: "true"` alias, which carries no extras and is reported by
`opsward maintain` until it moves to a `coact:` block), the twin’s name and reply
budget, the marker line carrying a hash of what the twin was rendered from, and the drift
report. `render_subagent(..., renderer=)` is the seam for another renderer. Three pure
functions do the work, so `generate` and `maintain` share one source:
[`subagent_spec()`](_autosummary/opsward.subagents.html.md#opsward.subagents.subagent_spec) reads the declaration, [`render_subagent()`](_autosummary/opsward.subagents.html.md#opsward.subagents.render_subagent) renders the twin,
and [`twin_status()`](_autosummary/opsward.subagents.html.md#opsward.subagents.twin_status) classifies every skill/agent pair in a scan. Decision record:
`misc/docs/decisions/0009-skills-declare-their-subagent-twin.md`.

### Functions

| [`check_subagent_twins`](_autosummary/opsward.subagents.html.md#opsward.subagents.check_subagent_twins)(sr)                      | `maintain` check: every twin that is not generated and current.                        |
|------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`coact_renderer`](_autosummary/opsward.subagents.html.md#opsward.subagents.coact_renderer)(spec)                          | Render the twin with coact: `complete` the skill into an agent, `emit_agent` the file. |
| [`render_subagent`](_autosummary/opsward.subagents.html.md#opsward.subagents.render_subagent)(spec, \*, source[, renderer]) | Render the twin agent file for *spec*; *source* is the skill's repo-relative path.     |
| [`reply_contract`](_autosummary/opsward.subagents.html.md#opsward.subagents.reply_contract)(spec)                          | The twin's persona: opsward's own part of what the agent is told (the reply contract). |
| [`subagent_files`](_autosummary/opsward.subagents.html.md#opsward.subagents.subagent_files)(sr)                            | Yield the twin agent file for every validly declared skill (missing or not).           |
| [`subagent_spec`](_autosummary/opsward.subagents.html.md#opsward.subagents.subagent_spec)(skill, \*[, text])              | Return the twin a skill declares, or `None`.                                           |
| [`twin_for_rendered_skill`](_autosummary/opsward.subagents.html.md#opsward.subagents.twin_for_rendered_skill)(skill_md_text, ...)   | The twin of a skill that is about to be written (so one `generate` run creates both).  |
| [`twin_status`](_autosummary/opsward.subagents.html.md#opsward.subagents.twin_status)(sr)                               | Classify every declared twin and every hand-written agent that preloads a skill.       |
| [`twin_summary`](_autosummary/opsward.subagents.html.md#opsward.subagents.twin_summary)(sr)                              | Counts by state, for the diagnosis note.                                               |

### Classes

| [`SubagentSpec`](_autosummary/opsward.subagents.html.md#opsward.subagents.SubagentSpec)(skill_name, name, description, ...)   | What a skill declared about its subagent twin, with defaults applied.                           |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| [`TwinStatus`](_autosummary/opsward.subagents.html.md#opsward.subagents.TwinStatus)(skill, agent, state[, declared, ...])   | One skill/agent pair as [`twin_status()`](_autosummary/opsward.subagents.html.md#opsward.subagents.twin_status) sees it. |

### *class* opsward.subagents.SubagentSpec(skill_name, name, description, tools, model, reply_lines, alias=False, extras=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a skill declared about its subagent twin, with defaults applied.

#### extras *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

the rest of the `coact:` block (persona, skills, memory, returns, …), handed to coact as is

#### problems()

Why this declaration cannot be rendered (empty = fine).

```pycon
>>> SubagentSpec('s', '../x', '', 'Bash: all', None, 0).problems()
['no frontmatter description (the twin reuses it as its trigger)', 'subagent-name `../x` is not a valid agent name', 'subagent-reply-lines must be at least 1', 'subagent-tools must not contain `: `']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### *class* opsward.subagents.TwinStatus(skill, agent, state, declared=False, content='', detail='', path='', alias=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One skill/agent pair as [`twin_status()`](_autosummary/opsward.subagents.html.md#opsward.subagents.twin_status) sees it.

### opsward.subagents.check_subagent_twins(sr)

`maintain` check: every twin that is not generated and current.

* **Return type:**
  [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`MaintenanceSuggestion`](_autosummary/opsward.base.html.md#opsward.base.MaintenanceSuggestion)]

### opsward.subagents.coact_renderer(spec)

Render the twin with coact: `complete` the skill into an agent, `emit_agent` the file.

What the skill declared is pinned in the block coact reads: its own `coact:` keys as
they are (the author’s persona and returns win), the spec’s tools and model, and
opsward’s persona (the reply contract) when the author wrote none.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.subagents.render_subagent(spec, \*, source, renderer=<function coact_renderer>)

Render the twin agent file for *spec*; *source* is the skill’s repo-relative path.

`renderer` returns the agent file (frontmatter and body); opsward adds the marker line
right after the frontmatter. The skill’s full content is preloaded by the host through
the `skills` field, so the twin only adds the context contract.

```pycon
>>> spec = SubagentSpec('sweep', 'sweep', 'Sweep and report.', 'Bash', 'haiku', 3)
>>> fake = lambda s: f"---\nname: {s.name}\nskills:\n- {s.skill_name}\n---\n\nBody.\n"
>>> text = render_subagent(spec, source='.claude/skills/sweep/SKILL.md', renderer=fake)
>>> text.splitlines()[:5]
['---', 'name: sweep', 'skills:', '- sweep', '---']
>>> 'generated by opsward from .claude/skills/sweep/SKILL.md' in text
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.subagents.reply_contract(spec)

The twin’s persona: opsward’s own part of what the agent is told (the reply contract).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.subagents.subagent_files(sr)

Yield the twin agent file for every validly declared skill (missing or not).

Callers that must not overwrite (the CLI) skip existing targets; the marker in a
generated file is what [`twin_status()`](_autosummary/opsward.subagents.html.md#opsward.subagents.twin_status) uses to tell a stale twin from a
hand-written one. Invalid and duplicate declarations yield nothing; `maintain`
reports them.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`GeneratedFile`](_autosummary/opsward.base.html.md#opsward.base.GeneratedFile)]

### opsward.subagents.subagent_spec(skill, `*`, text=None)

Return the twin a skill declares, or `None`.

A twin is declared by a non-empty `coact:` block (`tools` and `model` read from
it), or by the deprecated `metadata.subagent` alias (`subagent-tools` and
`subagent-model` read from `metadata`, `alias=True`). `subagent-name` and
`subagent-reply-lines` in `metadata` apply to both. `text` is the SKILL.md text
(read from the skill’s folder when omitted).

```pycon
>>> from pathlib import Path
>>> from opsward.base import SkillInfo
>>> s = SkillInfo(name='sweep', path=Path('/x/sweep'), has_skill_md=True,
...     description='Sweep the fleet and report.',
...     frontmatter={'name': 'sweep', 'metadata': {'subagent': 'true', 'subagent-model': 'haiku'}})
>>> spec = subagent_spec(s, text='')
>>> (spec.name, spec.tools, spec.model, spec.reply_lines, spec.alias)
('sweep', 'Read, Grep, Glob, Bash', 'haiku', 5, True)
>>> subagent_spec(SkillInfo(name='plain', path=Path('/x/plain')), text='') is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`SubagentSpec`](_autosummary/opsward.subagents.html.md#opsward.subagents.SubagentSpec)]

### opsward.subagents.twin_for_rendered_skill(skill_md_text, skill_md_path, root)

The twin of a skill that is about to be written (so one `generate` run creates both).

```pycon
>>> from pathlib import Path
>>> text = '---\nname: s\ndescription: Do the thing.\ncoact:\n  tools: [Read]\n---\nbody\n'
>>> gf = twin_for_rendered_skill(text, Path('/p/.claude/skills/s/SKILL.md'), Path('/p'))
>>> gf.target_path.as_posix(), '- s' in gf.content
('/p/.claude/agents/s.md', True)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`GeneratedFile`](_autosummary/opsward.base.html.md#opsward.base.GeneratedFile)]

### opsward.subagents.twin_status(sr)

Classify every declared twin and every hand-written agent that preloads a skill.

- `invalid`: the declaration cannot be rendered (see `SubagentSpec.problems`).
- `duplicate`: two skills declare the same twin name; the first wins, the rest are reported.
- `missing`: the skill declares a twin and no agent file exists.
- `stale`: the agent file was generated from a declaration that has since changed.
- `in_sync`: generated and current.
- `handwritten`: an agent opsward did not generate, either carrying the name a skill
  declares for its twin (`declared=True`), or sharing a non-declaring skill’s name or
  preloading it via `skills:` (`declared=False`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/typing.html#typing.Iterator)[[`TwinStatus`](_autosummary/opsward.subagents.html.md#opsward.subagents.TwinStatus)]

### opsward.subagents.twin_summary(sr)

Counts by state, for the diagnosis note.

```pycon
>>> from pathlib import Path
>>> twin_summary(ScanResult(project_root=Path('/tmp/empty')))
{}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]


# _autosummary/opsward.svgcard.html.md

# opsward.svgcard

Draw a primitive card as one self-contained SVG, with [`opsward.svgkit`](_autosummary/opsward.svgkit.html.md#module-opsward.svgkit).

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
card JSON it was drawn from, and [`RENDER_VERSION`](_autosummary/opsward.svgcard.html.md#opsward.svgcard.RENDER_VERSION). A check compares stamps, never
bytes, so a newer renderer reads as “re-render” (advice), not as a broken card.

### Module Attributes

| [`RENDER_VERSION`](_autosummary/opsward.svgcard.html.md#opsward.svgcard.RENDER_VERSION)   | Bump when the drawing changes, so committed cards read as "re-render" (not failing).   |
|-------------------------------------------------------------------|----------------------------------------------------------------------------------------|

### Functions

| [`card_hash`](_autosummary/opsward.svgcard.html.md#opsward.svgcard.card_hash)(card)                | A short hash of the card's content (keys starting with `_` left out).             |
|---------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| [`read_stamp`](_autosummary/opsward.svgcard.html.md#opsward.svgcard.read_stamp)(svg)                | `(card hash, render version)` from an SVG drawn here, else `None`.                |
| [`render_card`](_autosummary/opsward.svgcard.html.md#opsward.svgcard.render_card)(card)              | The SVG of one valid card (its JSON as a mapping).                                |
| [`render_thumb`](_autosummary/opsward.svgcard.html.md#opsward.svgcard.render_thumb)(card, \*[, size]) | The square thumbnail of one valid card: its kind, name and (for a group) members. |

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


# _autosummary/opsward.svgkit.html.md

# opsward.svgkit

A small kit for self-contained, phone-first SVG infographics, in light and dark.

What a drawing needs when it must render the same as an `<img>` in a README, inline in
a page, or opened alone: no script, no `foreignObject`, no external image, no web font
(an `<img>` cannot load one, so the faces are system stacks), a `<style>` that themes
itself with `prefers-color-scheme`, and text wrapped by the program, since SVG does not
wrap. Primitive cards ([`opsward.svgcard`](_autosummary/opsward.svgcard.html.md#module-opsward.svgcard)) are drawn with it, and so can any drawing
that should look like the same family (a map of the agents that links to their cards).

- **Colour:** [`KIND_COLOURS`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.KIND_COLOURS) (a skill, an agent, a hook, a group always look the
  same), [`ALERT`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.ALERT), and svgtype’s neutral `TOKENS`; [`style_block()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.style_block) emits
  them as classes through `svgtype.style_block()`: scoped under one root class so two
  drawings inlined in one page cannot restyle each other, each colour
  `var(--opsward-<token>, #hex)`, dark by `prefers-color-scheme` or `data-theme`.
- **Text:** measuring and wrapping come from svgtype ([`text_width()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.text_width), [`wrap()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.wrap),
  [`wrap_path()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.wrap_path), [`wrap_name()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.wrap_name), [`fit_size()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.fit_size), [`esc()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.esc)), re-exported here.
- **Marks:** `text()`, [`caps()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.caps), [`icon()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.icon) (Lucide; `icons=` adds or overrides
  some), [`chips()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.chips).
- **Thumbnail:** [`thumb()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.thumb), a square tile (kind icon, kind word, name) in the same
  classes, for lists and link previews where a whole card is too tall.

Nothing here knows about cards. Standard library and svgtype only (addaix/opsward#113).

### Module Attributes

| [`KIND_COLOURS`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.KIND_COLOURS)   | (light text/stroke, dark text/stroke, light tint, dark tint).                                                                                                              |
|-----------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`ALERT`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.ALERT)          | The alert colour, (light text/stroke, dark text/stroke, light tint, dark tint), for the one thing in a drawing that needs attention; with an icon and a word, like a kind. |
| [`VAR_PREFIX`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.VAR_PREFIX)     | Custom properties are named `--opsward-<token>`, so a page that inlines a card can theme it on purpose without its own `--bg` restyling the card by accident.              |
| [`ICONS`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.ICONS)          | Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT); all other copyright (c) for Lucide are held by Lucide Contributors 2022.   |

### Functions

| [`caps`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.caps)(x, y, s, \*, size, cls[, anchor])       | A capitals label (700, tracked); `anchor` is `start`, `middle` or `end`.                                                                |
|-----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| [`caps_width`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.caps_width)(text, size)                       | Width of `text` set as a capitals label: bold capitals tracked by `CAPS_TRACK`.                                                         |
| [`chips`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.chips)(items, x0, y0, width, \*[, size, ...]) | Chips laid left to right, wrapping; an item is a name or `{name, note}`.                                                                |
| [`esc`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.esc)(s)                                       | Escape for XML text or attributes, dropping characters XML 1.0 forbids.                                                                 |
| [`fit_size`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.fit_size)(text, width, size, \*[, face, ...]) | The largest size up to `size` (down to `floor` of it) at which `text` fits.                                                             |
| [`icon`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.icon)(name, x, y, size, cls, \*[, icons])     | A 24x24 stroke icon drawn at `size`; `icons` (name to inner SVG) is merged over [`ICONS`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.ICONS). |
| [`rich`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.rich)(s)                                      | Text content with `backticked` spans set in mono.                                                                                       |
| [`style_block`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.style_block)(scope, \*[, tokens])             | The `<style>` element: every rule under `.{scope}`, the root's class.                                                                   |
| `text`(x, y, s, \*, size, cls[, weight, ...])                                                 |                                                                                                                                         |
| [`text_width`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.text_width)(text, size[, face, weight])       | Estimated rendered width; backticked spans count as mono at `CODE_EM`.                                                                  |
| [`thumb`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.thumb)(name, kind, \*[, parts, size, scope])  | A square thumbnail: a kind-tinted tile with the kind's icon and word, and the name.                                                     |
| [`wrap`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.wrap)(text, width, size[, face, weight])      | Greedy word wrap that avoids a one-word last line when a narrower measure can.                                                          |
| [`wrap_name`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.wrap_name)(name, width, size)                 | Wrap a monospace identifier, breaking only after `_`, `-`, `.` or `/`.                                                                  |
| [`wrap_path`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.wrap_path)(path, width, size)                 | Wrap a monospace path list, breaking only after `/` or a space.                                                                         |

### opsward.svgkit.ALERT *= ('#b42318', '#ff8a80', '#fdeceb', '#3a1614')*

The alert colour, (light text/stroke, dark text/stroke, light tint, dark tint), for the
one thing in a drawing that needs attention; with an icon and a word, like a kind.

### opsward.svgkit.ICONS *= {'arrow-up-right': '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>', 'ban': '<circle cx="12" cy="12" r="10"/><path d="M4.929 4.929 19.07 19.071"/>', 'bell-ring': '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M22 8c0-2.3-.8-4.3-2-6"/><path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/><path d="M4 2C2.8 3.7 2 5.7 2 8"/>', 'book-open': '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>', 'bot': '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/>', 'boxes': '<path d="M2.97 12.92A2 2 0 0 0 2 14.63v3.24a2 2 0 0 0 .97 1.71l3 1.8a2 2 0 0 0 2.06 0L12 19v-5.5l-5-3-4.03 2.42Z"/><path d="m7 16.5-4.74-2.85"/><path d="m7 16.5 5-3"/><path d="M7 16.5v5.17"/><path d="M12 13.5V19l3.97 2.38a2 2 0 0 0 2.06 0l3-1.8a2 2 0 0 0 .97-1.71v-3.24a2 2 0 0 0-.97-1.71L17 10.5l-5 3Z"/><path d="m17 16.5-5-3"/><path d="m17 16.5 4.74-2.85"/><path d="M17 16.5v5.17"/><path d="M7.97 4.42A2 2 0 0 0 7 6.13v4.37l5 3 5-3V6.13a2 2 0 0 0-.97-1.71l-3-1.8a2 2 0 0 0-2.06 0l-3 1.8Z"/><path d="M12 8 7.26 5.15"/><path d="m12 8 4.74-2.85"/><path d="M12 13.5V8"/>', 'calendar': '<path d="M8 2v3"/><path d="M16 2v3"/><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/>', 'circle-dot': '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="1"/>', 'clock': '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>', 'cloud': '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>', 'download': '<path d="M12 15V3"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/>', 'droplet': '<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z"/>', 'file-text': '<path d="M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z"/><path d="M14 2v5a1 1 0 0 0 1 1h5"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>', 'git-merge': '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9a9 9 0 0 0 9 9"/>', 'laptop': '<path d="M18 5a2 2 0 0 1 2 2v8.526a2 2 0 0 0 .212.897l1.068 2.127a1 1 0 0 1-.9 1.45H3.62a1 1 0 0 1-.9-1.45l1.068-2.127A2 2 0 0 0 4 15.526V7a2 2 0 0 1 2-2z"/><path d="M20.054 15.987H3.946"/>', 'list-checks': '<path d="M13 5h8"/><path d="M13 12h8"/><path d="M13 19h8"/><path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/>', 'lock': '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>', 'log-in': '<path d="m10 17 5-5-5-5"/><path d="M15 12H3"/><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/>', 'log-out': '<path d="m16 17 5-5-5-5"/><path d="M21 12H9"/><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>', 'message-square': '<path d="M22 17a2 2 0 0 1-2 2H6.828a2 2 0 0 0-1.414.586l-2.202 2.202A.71.71 0 0 1 2 21.286V5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2z"/>', 'package': '<path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z"/><path d="M12 22V12"/><path d="m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7"/><path d="m7.5 4.27 9 5.15"/>', 'refresh-cw': '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>', 'scan-face': '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><path d="M9 9h.01"/><path d="M15 9h.01"/>', 'search': '<path d="m21 21-4.34-4.34"/><circle cx="11" cy="11" r="8"/>', 'server': '<rect width="20" height="8" x="2" y="2" rx="2" ry="2"/><rect width="20" height="8" x="2" y="14" rx="2" ry="2"/><line x1="6" x2="6.01" y1="6" y2="6"/><line x1="6" x2="6.01" y1="18" y2="18"/>', 'shield-alert': '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="M12 8v4"/><path d="M12 16h.01"/>', 'signpost': '<path d="M12 13v8"/><path d="M12 3v3"/><path d="M2.354 10.354a1.207 1.207 0 0 1 0-1.708l2.06-2.06A2 2 0 0 1 5.828 6h12.344a2 2 0 0 1 1.414.586l2.06 2.06a1.207 1.207 0 0 1 0 1.708l-2.06 2.06a2 2 0 0 1-1.414.586H5.828a2 2 0 0 1-1.414-.586z"/>', 'smartphone': '<rect width="14" height="20" x="5" y="2" rx="2" ry="2"/><path d="M12 18h.01"/>', 'square-check-big': '<path d="M21 10.656V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h12.344"/><path d="m9 11 3 3L22 4"/>', 'terminal': '<path d="M12 19h8"/><path d="m4 17 6-6-6-6"/>', 'user': '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>', 'zap': '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>'}*

Copyright (c) for portions of
Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT); all other copyright
(c) for Lucide are held by Lucide Contributors 2022. Permission to use, copy, modify,
and/or distribute this software for any purpose with or without fee is hereby granted,
provided that the above copyright notice and this permission notice appear in all copies.

* **Type:**
  Lucide icons, 24x24 stroke paths. Lucide is ISC-licensed

### opsward.svgkit.KIND_COLOURS *= {'agent': ('#6537c4', '#b8a3ff', '#eee8fb', '#231b3b'), 'group': ('#334155', '#c3ccd8', '#e8ecf1', '#1e252e'), 'hook': ('#9a4a05', '#f0b25c', '#fbecd9', '#30220e'), 'skill': ('#0b6e5f', '#5fd4bf', '#e2f1ed', '#0f2c28')}*

(light text/stroke, dark text/stroke, light tint, dark tint). Colour always
comes with an icon and a word, never alone.

* **Type:**
  Per kind

### opsward.svgkit.VAR_PREFIX *= 'opsward-'*

Custom properties are named `--opsward-<token>`, so a page that inlines a card can
theme it on purpose without its own `--bg` restyling the card by accident.

### opsward.svgkit.caps(x, y, s, `*`, size, cls, anchor=None)

A capitals label (700, tracked); `anchor` is `start`, `middle` or `end`.

The tracking is added after every letter, the last one too, so an `end` or `middle`
anchor is nudged by the trailing space to keep the letters themselves on `x`.

```pycon
>>> 'x="100.0"' in caps(100, 0, "ab", size=10, cls="mut")
True
>>> 'x="100.8"' in caps(100, 0, "ab", size=10, cls="mut", anchor="end")
True
```

### opsward.svgkit.caps_width(text, size)

Width of `text` set as a capitals label: bold capitals tracked by `CAPS_TRACK`.

The tracking follows every letter, the last one too (as SVG’s `letter-spacing` does).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### opsward.svgkit.chips(items, x0, y0, width, `*`, size=15, note_size=13, h=28, gap=6, pad=10, face='mono', center=False)

Chips laid left to right, wrapping; an item is a name or `{name, note}`.

Returns (elements, bottom y, the width of each row). A name with a space is set in
sans; a note follows it in muted sans.

### opsward.svgkit.esc(s)

Escape for XML text or attributes, dropping characters XML 1.0 forbids.

```pycon
>>> esc('<a href="x">&\x07</a>')
'&lt;a href=&quot;x&quot;&gt;&amp;&lt;/a&gt;'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.svgkit.fit_size(text, width, size, `*`, face='mono', weight=700, floor=0.6, caps=False)

The largest size up to `size` (down to `floor` of it) at which `text` fits.

`caps=True` measures it as a capitals label ([`caps_width()`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.caps_width)), whose width is
not `text_width`’s.

```pycon
>>> fit_size("abcdef", 200, 10, caps=True)
10
>>> fit_size("abcdef", 20, 10, caps=True) < 10
True
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### opsward.svgkit.icon(name, x, y, size, cls, `*`, icons=None)

A 24x24 stroke icon drawn at `size`; `icons` (name to inner SVG) is merged over [`ICONS`](_autosummary/opsward.svgkit.html.md#opsward.svgkit.ICONS).

```pycon
>>> '<circle' in icon("clock", 0, 0, 24, "muts")
True
>>> icon("mine", 0, 0, 24, "muts", icons={"mine": "<path d='M0 0'/>"}).count("<path")
1
>>> icon("nope", 0, 0, 24, "muts")
Traceback (most recent call last):
...
KeyError: "no icon 'nope'; pass icons={'nope': '<path .../>'} or use one of ICONS"
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.svgkit.rich(s)

Text content with `backticked` spans set in mono.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.svgkit.style_block(scope, `*`, tokens={'dark': {'bg': '#121315', 'border': '#2b2c31', 'chip': '#191a1d', 'fg': '#ececef', 'mut': '#a3a4ae', 'soft': '#1c1d21', 'strong': '#6e6f7a'}, 'light': {'bg': '#fcfcfb', 'border': '#e3e3e7', 'chip': '#ffffff', 'fg': '#17181b', 'mut': '#5c5d66', 'soft': '#f1f1f3', 'strong': '#8b8c96'}})

The `<style>` element: every rule under `.{scope}`, the root’s class.

svgtype’s neutral classes (`tokens`, its `TOKENS` by default) plus
the kind and alert classes; colours as `var(--opsward-<token>, #hex)`, dark by
`prefers-color-scheme` or `data-theme` on the root.

```pycon
>>> '.pc .fg{' in style_block('pc')
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.svgkit.text_width(text, size, face='sans', weight=400)

Estimated rendered width; backticked spans count as mono at `CODE_EM`.

```pycon
>>> text_width("abc", 10, "mono") == 3 * MONO_ADVANCE * 10
True
>>> text_width("WWW", 10) > text_width("iii", 10)
True
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### opsward.svgkit.thumb(name, kind, `*`, parts=(), size=120, scope='pc')

A square thumbnail: a kind-tinted tile with the kind’s icon and word, and the name.

Same style classes as a card (`scope` is the root class, default `pc`), so it
themes with `prefers-color-scheme` and sits beside a full card without restyling
it. `parts` (a group’s member kinds) draws the group’s stripe in their colours.
The viewBox is `0 0 size size`; the name is wrapped to at most three lines and the
last is cut with an ellipsis when it still does not fit.

```pycon
>>> t = thumb("demo", "skill")
>>> 'viewBox="0 0 120 120"' in t and 'class="mono fg"' in t
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.svgkit.wrap(text, width, size, face='sans', weight=400)

Greedy word wrap that avoids a one-word last line when a narrower measure can.

```pycon
>>> wrap("one two three", 1000, 10)
['one two three']
>>> all(text_width(x, 15) <= 100 for x in wrap("w" * 60, 100, 15))
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.svgkit.wrap_name(name, width, size)

Wrap a monospace identifier, breaking only after `_`, `-`, `.` or `/`.

```pycon
>>> wrap_name("prior_art_nudge.py", 103, 13.5)
['prior_art_', 'nudge.py']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.svgkit.wrap_path(path, width, size)

Wrap a monospace path list, breaking only after `/` or a space.

```pycon
>>> wrap_path("a/b/c d/e", 1000, 10)
['a/b/c d/e']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/opsward.trend.html.md

# opsward.trend

The weekly look’s numbers, week by week, as far back as the transcripts go.

[`opsward.weekly`](_autosummary/opsward.weekly.html.md#module-opsward.weekly) answers “how are we doing now” over one window. This module answers “is
it getting better”: it computes the same numbers, by the same definitions, for every past week,
says of each whether it is **better, worse, or cannot be told**, and draws the page that shows it.

It reads astern’s metadata-only index (`astern.facts`, an optional dependency, imported
only here), so months of transcripts cost seconds, not a second read of them. Every source is
an argument of [`trend()`](_autosummary/opsward.trend.html.md#opsward.trend.trend), so a test or another machine can give its own.

How a past week differs from [`opsward.weekly.weekly()`](_autosummary/opsward.weekly.html.md#opsward.weekly.weekly)’s window:

- a call belongs to the week it was made in, not to the last time its transcript changed, and a
  call repeated in a resumed session’s transcript counts once;
- “skills used” looks back 30 days from the end of the week, and a skill counts as
  installed from the first time a session was shown it to, when it is not installed now, the
  last ([`retired_skills()`](_autosummary/opsward.trend.html.md#opsward.trend.retired_skills)), so that retiring skills does not change the past;
- “corrections that held” looks back 30 days too, and has no value while that reaches before the
  first event of the hook’s log;
- a session a program started (`claude -p`) is left out, as [`opsward.weekly.weekly()`](_autosummary/opsward.weekly.html.md#opsward.weekly.weekly) does, but
  for what the weeks cost ([`opsward.trend_cost`](_autosummary/opsward.trend_cost.html.md#module-opsward.trend_cost));
- a package counts for “CLAUDE.md before edit” only from the day its `CLAUDE.md` was committed.

```pycon
>>> week_of("2026-12-24T12:00:00"), week_of("2026-12-21")
('2026-12-21', '2026-12-21')
>>> verdict([1, 2, 1, 2], [5, 6, 5, 6], better="higher").word
'better'
>>> verdict([1, 9, 1, 9], [5, 6, 5, 6], better="higher").word
'cannot tell'
```

### Module Attributes

| [`VERDICT_WEEKS`](_autosummary/opsward.trend.html.md#opsward.trend.VERDICT_WEEKS)       | the last ones that ended, against as many before them.                                                                         |
|----------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| [`VERDICT_T`](_autosummary/opsward.trend.html.md#opsward.trend.VERDICT_T)           | A difference is told from week-to-week noise when it is this many standard errors (Student's t at 95% for two groups of four). |
| [`MIN_SHIFT`](_autosummary/opsward.trend.html.md#opsward.trend.MIN_SHIFT)           | A share must also move by this much, a count by this share of itself, to be worth a word.                                      |
| [`MIN_CASES`](_autosummary/opsward.trend.html.md#opsward.trend.MIN_CASES)           | A week with fewer cases than this gives a share too shaky to draw.                                                             |
| [`MIN_WEEKS`](_autosummary/opsward.trend.html.md#opsward.trend.MIN_WEEKS)           | Fewer weeks with a value than this on a side, and nothing is said.                                                             |
| [`SAME_SESSIONS`](_autosummary/opsward.trend.html.md#opsward.trend.SAME_SESSIONS)       | How many sessions skill use is also counted at, so that a busier month is not a better one.                                    |
| [`WINDOWED`](_autosummary/opsward.trend.html.md#opsward.trend.WINDOWED)            | The numbers whose every point looks back over `USE_DAYS`.                                                                      |
| [`CLOSED_WITHIN`](_autosummary/opsward.trend.html.md#opsward.trend.CLOSED_WITHIN)       | older ones had more time to be closed.                                                                                         |
| [`FIRST_SEARCH_AGENTS`](_autosummary/opsward.trend.html.md#opsward.trend.FIRST_SEARCH_AGENTS) | the search agents and skills made since then are missing from it, so the old and the new count are both kept.                  |
| [`GLYPHS`](_autosummary/opsward.trend.html.md#opsward.trend.GLYPHS)              | a glyph and its word, never a colour alone.                                                                                    |
| [`FIVE`](_autosummary/opsward.trend.html.md#opsward.trend.FIVE)                | The five numbers, in order; everything else on the page is context.                                                            |
| [`BESIDE`](_autosummary/opsward.trend.html.md#opsward.trend.BESIDE)              | Series drawn in another's chart.                                                                                               |
| [`SOURCES`](_autosummary/opsward.trend.html.md#opsward.trend.SOURCES)             | Where a number comes from, as its figure says it.                                                                              |
| [`MAX_LINES`](_autosummary/opsward.trend.html.md#opsward.trend.MAX_LINES)           | How many lines one chart can tell apart.                                                                                       |

### Functions

| [`chart`](_autosummary/opsward.trend.html.md#opsward.trend.chart)(result, key, \*[, marks])                    | One number over the weeks as an SVG: its own line, the ones beside it, and a labelled rule at each mark (`{"date", "letter"}`) inside its span.                                                                                                                        |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`committed_on`](_autosummary/opsward.trend.html.md#opsward.trend.committed_on)(path)                                 | The date a file entered its repository (`""`: not tracked, so taken as always there).                                                                                                                                                                                  |
| [`expected_used`](_autosummary/opsward.trend.html.md#opsward.trend.expected_used)(sessions_using, sessions[, drawn])   | How many different skills `drawn` sessions picked at random from `sessions` are expected to use, given how many sessions used each (rarefaction, exact).                                                                                                               |
| [`gh_issue_dates`](_autosummary/opsward.trend.html.md#opsward.trend.gh_issue_dates)(\*[, title])                        | The `gh` user's `title` issues: `{created, closed}` (dates, `""` when open).                                                                                                                                                                                           |
| [`gh_weekly_counts`](_autosummary/opsward.trend.html.md#opsward.trend.gh_weekly_counts)(weeks, query)                     | How many issues or pull requests `query` finds in each week (`{since}`, `{until}`).                                                                                                                                                                                    |
| [`headline`](_autosummary/opsward.trend.html.md#opsward.trend.headline)(result)                                   | The page's title and opening, said from the verdicts of the five numbers: what is better and worse than in the first weeks, then what moved lately.                                                                                                                    |
| [`judge`](_autosummary/opsward.trend.html.md#opsward.trend.judge)(series, weeks)                               | Give `series` its two verdicts: the last [`VERDICT_WEEKS`](_autosummary/opsward.trend.html.md#opsward.trend.VERDICT_WEEKS) weeks against those just before, and against the first ones known.                                                                                             |
| [`judge_windowed`](_autosummary/opsward.trend.html.md#opsward.trend.judge_windowed)(series, weeks, \*[, same])          | [`judge()`](_autosummary/opsward.trend.html.md#opsward.trend.judge) for a number whose every point looks back `USE_DAYS` days.                                                                                                                                                    |
| [`load_sources`](_autosummary/opsward.trend.html.md#opsward.trend.load_sources)(\*[, db, skills_dirs, issues, ...])   | The default sources: astern's index (main sessions), GitHub, the hook's log, the homes' skills folders.                                                                                                                                                                |
| [`own_packages`](_autosummary/opsward.trend.html.md#opsward.trend.own_packages)(given)                                | Package names, from names and files: a line of a file (a `.pth`, say) is a name or the path of a package's folder, whose last part is its name.                                                                                                                        |
| [`refresh_page`](_autosummary/opsward.trend.html.md#opsward.trend.refresh_page)(page, folder, \*[, scan, ...])        | Bring the index up to date, compute the trend, write its page and values in `folder`, and publish it.                                                                                                                                                                  |
| [`render_page`](_autosummary/opsward.trend.html.md#opsward.trend.render_page)(result, \*[, title, lead, marks, ...]) | The trend as one html page: the verdicts first, one chart per number, the values folded.                                                                                                                                                                               |
| [`retired_skills`](_autosummary/opsward.trend.html.md#opsward.trend.retired_skills)(shown, \*, installed[, min_share])  | The skills a home had and has no more, told from the lists sessions were shown (`(project, listing row)`): not `installed`, not shown in the last two weeks, and shown in at least `min_share` of the projects that had a list between their first day and their last. |
| [`trend`](_autosummary/opsward.trend.html.md#opsward.trend.trend)(sources, \*[, since, now, is_file, ...])     | The numbers for every week from `since` (default: the first call) to the last week that ended, each with its verdict.                                                                                                                                                  |
| [`verdict`](_autosummary/opsward.trend.html.md#opsward.trend.verdict)(before, now, \*, better[, share])          | Whether the weeks `now` differ from the weeks `before` by more than weeks differ among themselves.                                                                                                                                                                     |
| [`week_of`](_autosummary/opsward.trend.html.md#opsward.trend.week_of)(ts)                                        | The Monday (UTC, ISO date) of the week `ts` falls in.                                                                                                                                                                                                                  |
| [`weeks_between`](_autosummary/opsward.trend.html.md#opsward.trend.weeks_between)(first, last)                         | Every week's Monday from `first`'s to `last`'s.                                                                                                                                                                                                                        |

### Classes

| [`IndexedUsage`](_autosummary/opsward.trend.html.md#opsward.trend.IndexedUsage)([db, homes])                        | What every transcript spent, read from astern's index each time it is iterated: a million messages are too many to keep.   |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------|
| [`Series`](_autosummary/opsward.trend.html.md#opsward.trend.Series)(key, label, better, points[, cases, ...]) | One number over the weeks: `points` is `{week: value or None}`, `cases` how many things each value was counted over.       |
| [`Sources`](_autosummary/opsward.trend.html.md#opsward.trend.Sources)(sessions, listings, issues, events, ...) | Everything [`trend()`](_autosummary/opsward.trend.html.md#opsward.trend.trend) reads, already loaded.                                 |
| [`Verdict`](_autosummary/opsward.trend.html.md#opsward.trend.Verdict)(word[, before, now, weeks])              | `better`, `worse`, `no change` or `cannot tell`, and the two means it rests on.                                            |

### opsward.trend.BESIDE *= {'search_before_write': ('search_before_write_first',), 'skill_use': ('skill_use_same',)}*

Series drawn in another’s chart.

### opsward.trend.CLOSED_WITHIN *= 14*

older ones had more time to be closed.

* **Type:**
  Issues are compared by whether they were closed this soon

### opsward.trend.FIRST_SEARCH_AGENTS *= ('Explore',)*

the search agents and skills
made since then are missing from it, so the old and the new count are both kept.

* **Type:**
  What “a fleet search” meant when the number was first defined

### opsward.trend.FIVE *= ('search_before_write', 'skill_use', 'claude_md_before_edit', 'component_issues', 'corrections_held')*

The five numbers, in order; everything else on the page is context.

### opsward.trend.GLYPHS *= {'better': '▲', 'cannot tell': '?', 'down': '↓', 'no change': '=', 'up': '↑', 'worse': '▼'}*

a glyph and its word, never a colour alone.

* **Type:**
  How a verdict is shown

### *class* opsward.trend.IndexedUsage(db=None, homes=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What every transcript spent, read from astern’s index each time it is iterated: a million
messages are too many to keep.

### opsward.trend.MAX_LINES *= 3*

How many lines one chart can tell apart.

### opsward.trend.MIN_CASES *= 10*

A week with fewer cases than this gives a share too shaky to draw.

### opsward.trend.MIN_SHIFT *= 0.05*

A share must also move by this much, a count by this share of itself, to be worth a word.

### opsward.trend.MIN_WEEKS *= 3*

Fewer weeks with a value than this on a side, and nothing is said.

### opsward.trend.SAME_SESSIONS *= 60*

How many sessions skill use is also counted at, so that a busier month is not a better one.

### opsward.trend.SOURCES *= {'git': 'the history of the local checkouts, as last fetched', 'hook': 'the event log of the fix-at-source hook', 'issues': 'the dates of the issues on GitHub', 'transcripts': 'session transcripts, reduced to times, tools, paths and token counts'}*

Where a number comes from, as its figure says it.

### *class* opsward.trend.Series(key, label, better, points, cases=dict(), share=True, source='transcripts', until='', uneven=list(), verdict=None, since_start=None, section='', within='', title='', misleads=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One number over the weeks: `points` is `{week: value or None}`, `cases` how many
things each value was counted over.

### *class* opsward.trend.Sources(sessions, listings, issues, events, installed, retired=list(), imports=list(), own=list(), leave_out=list(), opened=dict(), usage=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Everything [`trend()`](_autosummary/opsward.trend.html.md#opsward.trend.trend) reads, already loaded.

### opsward.trend.VERDICT_T *= 2.45*

A difference is told from week-to-week noise when it is this many standard errors (Student’s
t at 95% for two groups of four).

### opsward.trend.VERDICT_WEEKS *= 4*

the last ones that ended, against as many before them.

* **Type:**
  How many weeks a verdict compares

### *class* opsward.trend.Verdict(word, before=None, now=None, weeks=(0, 0))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

`better`, `worse`, `no change` or `cannot tell`, and the two means it rests on.

### opsward.trend.WINDOWED *= ('skill_use', 'skill_use_same', 'skills_used', 'skills_same', 'corrections_held')*

The numbers whose every point looks back over `USE_DAYS`.

### opsward.trend.chart(result, key, `*`, marks=())

One number over the weeks as an SVG: its own line, the ones beside it, and a labelled rule
at each mark (`{"date", "letter"}`) inside its span.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.trend.committed_on(path)

The date a file entered its repository (`""`: not tracked, so taken as always there).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.trend.expected_used(sessions_using, sessions, drawn=60)

How many different skills `drawn` sessions picked at random from `sessions` are
expected to use, given how many sessions used each (rarefaction, exact). More sessions use
more skills whatever the setup, so only a count at a fixed number of sessions says whether
each session does. `None` when there are fewer sessions than that.

```pycon
>>> expected_used([10, 1], 10, drawn=1)
1.1
>>> expected_used([10, 1], 10, drawn=10), expected_used([3], 5, drawn=10)
(2.0, None)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### opsward.trend.gh_issue_dates(`*`, title='Component:')

The `gh` user’s `title` issues: `{created, closed}` (dates, `""` when open).
`RuntimeError` when GitHub did not give them all (its search answers at most 1000): a part
of them would be drawn as if it were the whole.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### opsward.trend.gh_weekly_counts(weeks, query)

How many issues or pull requests `query` finds in each week (`{since}`, `{until}`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### opsward.trend.headline(result)

The page’s title and opening, said from the verdicts of the five numbers: what is better
and worse than in the first weeks, then what moved lately.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.trend.judge(series, weeks)

Give `series` its two verdicts: the last [`VERDICT_WEEKS`](_autosummary/opsward.trend.html.md#opsward.trend.VERDICT_WEEKS) weeks against those just
before, and against the first ones known.

* **Return type:**
  [`Series`](_autosummary/opsward.trend.html.md#opsward.trend.Series)

### opsward.trend.judge_windowed(series, weeks, `*`, same=None)

[`judge()`](_autosummary/opsward.trend.html.md#opsward.trend.judge) for a number whose every point looks back `USE_DAYS` days. Neighbouring
points share most of their days, so weeks are no measure of its noise: the last window is
compared with the last one that shares no day with it, and with the first. `same` is the
number at a fixed number of sessions: when it does not move the same way, the change may be
the number of sessions, and nothing can be told. A count has no known noise over such a window,
so it says which way it went and never that this is better.

* **Return type:**
  [`Series`](_autosummary/opsward.trend.html.md#opsward.trend.Series)

### opsward.trend.load_sources(\*, db=None, skills_dirs=None, issues=<function gh_issue_dates>, events=None, homes=None, own=(), leave_out=())

The default sources: astern’s index (main sessions), GitHub, the hook’s log, the homes’
skills folders. `homes` keeps only the sessions and skills of these (default: every one).
`own` are the owner’s packages ([`own_packages()`](_autosummary/opsward.trend.html.md#opsward.trend.own_packages)), for the reuse number, which passes over the files under
a folder named in `leave_out`.

* **Return type:**
  [`Sources`](_autosummary/opsward.trend.html.md#opsward.trend.Sources)

### opsward.trend.own_packages(given)

Package names, from names and files: a line of a file (a `.pth`, say) is a name or the
path of a package’s folder, whose last part is its name.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.trend.refresh_page(page, folder, \*, scan=None, sources=<function load_sources>, publish=None, now=None, homes=None, \*\*kwargs)

Bring the index up to date, compute the trend, write its page and values in `folder`,
and publish it. Returns the page’s path.

`page` is the `page` section of the scheduled job’s config, every key optional: `since`
(the first week), `marks`, `notes` and `worry` (see [`render_page()`](_autosummary/opsward.trend.html.md#opsward.trend.render_page)), `appendix`
(the path of an html fragment) and `publish`, the command that republishes the page as a
list of words, `{file}` standing for its path; `own_packages` (names, or files that list
them) adds the share of new files that import one of them, but for the files under a folder named
in `leave_out`. `homes` is given to `sources`.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### opsward.trend.render_page(result, `*`, title='', lead='', marks=(), notes=None, worry=None, appendix='')

The trend as one html page: the verdicts first, one chart per number, the values folded.

`marks` are the days the setup changed, `{"date", "letter", "label"}`; `notes` maps a
number to what a reader must know about it (where it changed meaning), `worry` to how much
it matters and what a good value is; `lead` and
`appendix` are html of the caller’s. Without a `title`, title and lead say the verdicts
([`headline()`](_autosummary/opsward.trend.html.md#opsward.trend.headline)).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.trend.retired_skills(shown, `*`, installed, min_share=0.5)

The skills a home had and has no more, told from the lists sessions were shown
(`(project, listing row)`): not `installed`, not shown in the last two weeks, and shown in
at least `min_share` of the projects that had a list between their first day and their last.
A project’s own skill is shown in that project only. A skill that came with Claude Code and
went cannot be told from one of the home’s.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.trend.trend(sources, \*, since=None, now=None, is_file=<function Path.is_file>, born=<functools._lru_cache_wrapper object>, stop='~')

The numbers for every week from `since` (default: the first call) to the last week that
ended, each with its verdict.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### opsward.trend.verdict(before, now, `*`, better, share=True)

Whether the weeks `now` differ from the weeks `before` by more than weeks differ among
themselves. `better` is `"higher"`, `"lower"` or `""` (a number with no good side:
then `up` or `down`). Fewer than three weeks on a side cannot be told.

* **Return type:**
  [`Verdict`](_autosummary/opsward.trend.html.md#opsward.trend.Verdict)

### opsward.trend.week_of(ts)

The Monday (UTC, ISO date) of the week `ts` falls in.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.trend.weeks_between(first, last)

Every week’s Monday from `first`’s to `last`’s.

```pycon
>>> weeks_between("2026-12-01", "2026-12-15")
['2026-11-30', '2026-12-07', '2026-12-14']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/opsward.trend_cost.html.md

# opsward.trend_cost

What the weeks cost in tokens and what set the work off: context for [`opsward.trend`](_autosummary/opsward.trend.html.md#module-opsward.trend).

None of these series has a good side. They explain the numbers of the page, they do not score it,
and each says what can mislead in it (`Series.misleads`, shown under its figure):

- **token units** of a week: its tokens weighted by [`WEIGHTS`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.WEIGHTS), what each kind costs beside
  a new input token. The unit is comparable within one model, not across models;
- the share of those units **by model family** and **by effort**;
- in main sessions, the share **set off by** the person, a finished background task, another
  session or a schedule: the units spent after each message, until the next one;
- **the longest run of messages from other sessions** with no person in between.

The rows come from astern’s index (`messages` and `prompts` of `astern.facts`), one
[`Usage`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.Usage) per transcript, subagents included. A resumed session’s transcript repeats the
messages of the one it goes on from, so a message id counts once, where it is met first.

```pycon
>>> units([ "", "", "", "", 100, 20, 1000, 10])  # input, cache write, cache read, output
275.0
>>> model_family("claude-opus-4-8"), model_family("claude-3-5-sonnet-20241022"), model_family("")
('Opus', 'Sonnet', 'Not recorded')
```

### Module Attributes

| [`WEIGHTS`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.WEIGHTS)        | What a token of each kind costs beside a new input token.                                   |
|-----------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| [`SECTION`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.SECTION)        | The section of the page these series are drawn under.                                       |
| [`MAX_NAMED`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.MAX_NAMED)      | How many values of a share (families, efforts) are named; the others are one line, "Other". |
| [`SET_OFF`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.SET_OFF)        | Who set work off, by astern's word for the writer of a message.                             |
| [`GO_ON`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.GO_ON)          | what follows still belongs to the message before.                                           |
| [`MAYBE_A_PERSON`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.MAYBE_A_PERSON) | Writers after whom nobody can say that no person came in between.                           |

### Functions

| [`cost_series`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.cost_series)(usage, weeks, \*[, weights])   | The series of this module, for each of `weeks`.                                |
|---------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| [`model_family`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.model_family)(model)                        | The family of a model id, whoever serves it; the id itself when it names none. |
| [`units`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.units)(message[, weights])                  | The tokens of one `messages` row, weighted.                                    |

### Classes

| [`Usage`](_autosummary/opsward.trend_cost.html.md#opsward.trend_cost.Usage)([messages, prompts, main, headless, ...])   | What one transcript spent: astern's `messages` rows (`[time, id, model, effort, input, cache write, cache read, output, cache write kept an hour]`) and `prompts` rows (`[time, id, writer, characters]`).   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### opsward.trend_cost.GO_ON *= ('harness',)*

what follows still belongs to the message before.

* **Type:**
  Writers that start nothing

### opsward.trend_cost.MAX_NAMED *= 4*

How many values of a share (families, efforts) are named; the others are one line, “Other”.

### opsward.trend_cost.MAYBE_A_PERSON *= ('person', 'connector', 'unknown')*

Writers after whom nobody can say that no person came in between.

### opsward.trend_cost.SECTION *= 'What the weeks cost, and what set the work off'*

The section of the page these series are drawn under.

### opsward.trend_cost.SET_OFF *= {'connector': 'The person', 'person': 'The person', 'schedule': 'A schedule', 'session': 'Another session', 'task': 'A finished background task'}*

Who set work off, by astern’s word for the writer of a message. A connector is a person
writing through an app.

### *class* opsward.trend_cost.Usage(messages=(), prompts=(), main=True, headless=False, session='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What one transcript spent: astern’s `messages` rows (`[time, id, model, effort, input,
cache write, cache read, output, cache write kept an hour]`) and `prompts` rows
(`[time, id, writer, characters]`).

### opsward.trend_cost.WEIGHTS *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]* *= {'cache_read': 0.1, 'cache_write': 1.25, 'cache_write_hour': 2.0, 'input': 1.0, 'output': 5.0}*

What a token of each kind costs beside a new input token. A cache write costs
more when it is kept for an hour than for five minutes.

### opsward.trend_cost.cost_series(usage, weeks, `*`, weights={'cache_read': 0.1, 'cache_write': 1.25, 'cache_write_hour': 2.0, 'input': 1.0, 'output': 5.0})

The series of this module, for each of `weeks`. `usage` is read once, in its order.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Series`](_autosummary/opsward.trend.html.md#opsward.trend.Series)]

### opsward.trend_cost.model_family(model)

The family of a model id, whoever serves it; the id itself when it names none.

```pycon
>>> [model_family(m) for m in ("us.anthropic.claude-opus-4-1-v1:0", "claude-2.1", "gpt5", "us.meta.llama3-1-70b", "o3")]
['Opus', 'Claude', 'Gpt', 'Llama', 'o3']
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.trend_cost.units(message, weights={'cache_read': 0.1, 'cache_write': 1.25, 'cache_write_hour': 2.0, 'input': 1.0, 'output': 5.0})

The tokens of one `messages` row, weighted. Its last column is the part of the cache write
kept for an hour, which a row of an older index does not have: it is then counted as none, as it
is when `weights` has no `cache_write_hour`.

```pycon
>>> row = ["", "", "", "", 0, 100, 0, 0]
>>> units(row), units([*row, 60]), units([*row, 60], {**WEIGHTS, "cache_write_hour": 1.25})
(125.0, 170.0, 125.0)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)


# _autosummary/opsward.triage.html.md

# opsward.triage

Skill triage: which skill should have caught a noted problem, and what to propose.

A skill-based agent system improves when each problem someone notes (a person’s “that’s
wrong”, a failed check, a review finding) is traced to the instruction that should have
prevented it. This module does the deterministic half of that trace, over any set of
instruction roots (skill folders, `CLAUDE.md` / `AGENTS.md` files), each labelled with
its **layer** (`core`, a client’s name, `project`…):

* [`find_rules()`](_autosummary/opsward.triage.html.md#opsward.triage.find_rules) answers “do we have a rule about X?”: the units of guidance inside the
  instruction files (list items, paragraphs, table rows, via `toolery.rules`), ranked by
  BM25, each with its owner, layer and `file:line`. A client skill that declares
  `metadata: {specialises: <core>}` and says `Overrides TR-3: ...` is linked to the core
  rule it replaces, and the other way round.
* [`triage()`](_autosummary/opsward.triage.html.md#opsward.triage.triage) places one noted problem on the **verdict ladder**: `coverage` (no skill
  owns the subject), `content` (the owner holds no rule about it), `routing` (the owner
  holds the rule but the session did not load it), `adherence` (loaded, held the rule,
  not followed: move it up a rung, never repeat it louder), or `unknown-routing` (the rule
  exists; no evidence whether it was loaded). Whether the problem is about instructions at
  all (rather than a code bug) is the caller’s judgement, made first.
* [`coverage()`](_autosummary/opsward.triage.html.md#opsward.triage.coverage) runs [`triage()`](_autosummary/opsward.triage.html.md#opsward.triage.triage) over many notes and counts the verdicts, the owners
  hit and the notes nothing covers; [`overlap()`](_autosummary/opsward.triage.html.md#opsward.triage.overlap) lists skill pairs whose descriptions
  share most of their subject words (candidates for routing confusion).
* [`Proposal`](_autosummary/opsward.triage.html.md#opsward.triage.Proposal) and [`ProposalStore`](_autosummary/opsward.triage.html.md#opsward.triage.ProposalStore) keep the proposed changes and the human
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

| [`DFLT_OWNER_SHARE`](_autosummary/opsward.triage.html.md#opsward.triage.DFLT_OWNER_SHARE)   | A skill owns a note's subject when it holds at least this IDF-weighted share of its words.                                                                                                  |
|---------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_RULE_SHARE`](_autosummary/opsward.triage.html.md#opsward.triage.DFLT_RULE_SHARE)    | A rule speaks to a note when it holds at least this IDF-weighted share of its words.                                                                                                        |
| [`DFLT_UNSEEN`](_autosummary/opsward.triage.html.md#opsward.triage.DFLT_UNSEEN)        | A note word found in no instruction weighs this fraction of the rarest seen word.                                                                                                           |
| [`PROPOSAL_KINDS`](_autosummary/opsward.triage.html.md#opsward.triage.PROPOSAL_KINDS)     | a skill's content or routing, a new skill, a rule moved up a rung, or a pattern kept as data ([`opsward.datarules`](_autosummary/opsward.datarules.html.md#module-opsward.datarules)). |

### Functions

| [`coverage`](_autosummary/opsward.triage.html.md#opsward.triage.coverage)(notes, \*[, roots])                      | Triage every note and summarise: verdict counts, owners hit, the notes nothing covers.                                                                                                                                                                            |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`default_roots`](_autosummary/opsward.triage.html.md#opsward.triage.default_roots)()                                   | The user's skills and `CLAUDE.md` (layer `core`), the project's (layer `project`).                                                                                                                                                                                |
| [`file_owner`](_autosummary/opsward.triage.html.md#opsward.triage.file_owner)(path)                                  | The owner name `toolery.rules` gives an instruction file that is not a skill: `parent/name`.                                                                                                                                                                      |
| [`find_rules`](_autosummary/opsward.triage.html.md#opsward.triage.find_rules)(query, \*[, roots, cards, limit, ...]) | The rules about `query` across `roots` (or prebuilt rule `cards`), best first.                                                                                                                                                                                    |
| [`idf_table`](_autosummary/opsward.triage.html.md#opsward.triage.idf_table)(cards, \*[, tokenize, unseen])          | An IDF function over `cards`' texts.                                                                                                                                                                                                                              |
| [`layer_of`](_autosummary/opsward.triage.html.md#opsward.triage.layer_of)(target, roots)                           | The layer of the root that holds skill or file `target` (None when no root holds it).                                                                                                                                                                             |
| [`load_settings`](_autosummary/opsward.triage.html.md#opsward.triage.load_settings)([path])                             | A host's triage settings (YAML or JSON): `roots` (`[{path, layer}]` or `"path:layer"`), `approvers` (layer -> who decides; `*` for the rest), `proposals` (the store's path), `thresholds` (`owner`, `rule`), `notes` (feedback sources, for the host's own use). |
| [`loaded_skills`](_autosummary/opsward.triage.html.md#opsward.triage.loaded_skills)(records)                            | The skills a Claude Code transcript loaded: by the Skill tool, or by reading a SKILL.md.                                                                                                                                                                          |
| [`overlap`](_autosummary/opsward.triage.html.md#opsward.triage.overlap)(\*[, roots, skills, min_share])           | Skill pairs whose descriptions share at least `min_share` of their subject words (IDF-weighted, the smaller description's view): candidates for routing confusion.                                                                                                |
| [`owner_ranker`](_autosummary/opsward.triage.html.md#opsward.triage.owner_ranker)(rules, skills, \*[, key])            | A function of a note giving `(*owner, share)` per owner, best first, for many notes over the same cards.                                                                                                                                                          |
| [`read_notes`](_autosummary/opsward.triage.html.md#opsward.triage.read_notes)(path, \*[, text_field, recursive])     | Notes from a JSON-lines file (one object per line, its text under `text_field`), a JSON file (one object, or a list of them), or a folder of such files (`*.jsonl`, `*.json`; `recursive` for subfolders).                                                        |
| [`read_transcript`](_autosummary/opsward.triage.html.md#opsward.triage.read_transcript)(path)                             | The JSON records of a Claude Code transcript file (bad lines skipped).                                                                                                                                                                                            |
| [`roots_from_settings`](_autosummary/opsward.triage.html.md#opsward.triage.roots_from_settings)(settings)                     | The settings' `roots` as [`Root`](_autosummary/opsward.triage.html.md#opsward.triage.Root) s (default roots when there are none).                                                                                                                                             |
| [`roots_of`](_autosummary/opsward.triage.html.md#opsward.triage.roots_of)(specs, \*[, missing])                    | Parse root specs.                                                                                                                                                                                                                                                 |
| [`rule_cards`](_autosummary/opsward.triage.html.md#opsward.triage.rule_cards)(roots)                                 | The rule cards of every root (`toolery.rules`), each tagged with its root's layer.                                                                                                                                                                                |
| [`share`](_autosummary/opsward.triage.html.md#opsward.triage.share)(weights, present)                           | The weighted share of `weights`' words found in `present`.                                                                                                                                                                                                        |
| [`skill_cards`](_autosummary/opsward.triage.html.md#opsward.triage.skill_cards)(roots)                                | One description-level card per skill (folder roots) or per file (file roots), with layer.                                                                                                                                                                         |
| [`triage`](_autosummary/opsward.triage.html.md#opsward.triage.triage)(note, \*[, roots, rules, skills, ...])     | Place one noted problem on the verdict ladder (see the module docstring).                                                                                                                                                                                         |

### Classes

| [`Proposal`](_autosummary/opsward.triage.html.md#opsward.triage.Proposal)(kind, target, layer, text[, ...])        | A proposed change to the instructions, waiting on (or carrying) a person's decision.      |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`ProposalStore`](_autosummary/opsward.triage.html.md#opsward.triage.ProposalStore)(path, \*[, approvers, ...])         | Proposals as append-only JSON lines: each line a full snapshot; the last one per id wins. |
| [`Root`](_autosummary/opsward.triage.html.md#opsward.triage.Root)(path[, layer])                               | An instruction root: a folder of skills or one instruction file, and its layer.           |
| [`RuleHit`](_autosummary/opsward.triage.html.md#opsward.triage.RuleHit)(owner, layer, text, source, share, score) | A rule found for a query: where it is, how much of the query it holds, its layer links.   |
| [`Verdict`](_autosummary/opsward.triage.html.md#opsward.triage.Verdict)(verdict, owner, layer, owner_share, ...)  | Where a noted problem sits on the ladder, the evidence, and what to propose.              |

### opsward.triage.DFLT_OWNER_SHARE *= 0.4*

A skill owns a note’s subject when it holds at least this IDF-weighted share of its words.

### opsward.triage.DFLT_RULE_SHARE *= 0.5*

A rule speaks to a note when it holds at least this IDF-weighted share of its words.

### opsward.triage.DFLT_UNSEEN *= 0.5*

A note word found in no instruction weighs this fraction of the rarest seen word.

### opsward.triage.PROPOSAL_KINDS *= frozenset({'content', 'new-skill', 'pattern', 'routing', 'rung-up'})*

a skill’s content or routing, a new skill, a rule moved up a rung,
or a pattern kept as data ([`opsward.datarules`](_autosummary/opsward.datarules.html.md#module-opsward.datarules)). A host may pass its own `kinds`.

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
  [`Proposal`](_autosummary/opsward.triage.html.md#opsward.triage.Proposal)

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
  [`Proposal`](_autosummary/opsward.triage.html.md#opsward.triage.Proposal)

#### approvers_for(layer)

The people the map names for `layer` (else for `*`).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### decide(pid, status, `*`, by, reason='', applied_in='', override=False)

Record a person’s decision (or that an approved change was applied, and where).

Only the moves in [`MOVES`](_autosummary/opsward.triage.html.md#opsward.triage.ProposalStore.MOVES) are allowed. Approving or rejecting needs `by` to be
one of the layer’s approvers (or allowed by `may_decide`); with `override`, one of
`overriders`, with a `reason` that is kept. With no approver for the layer, nobody
may approve: the gate fails closed. `applied` needs `applied_in` (a PR, a commit, a
version); anyone who applied it may record it.

* **Return type:**
  [`Proposal`](_autosummary/opsward.triage.html.md#opsward.triage.Proposal)

#### pending()

Proposals waiting on a decision.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Proposal`](_autosummary/opsward.triage.html.md#opsward.triage.Proposal)]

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
  [`Root`](_autosummary/opsward.triage.html.md#opsward.triage.Root)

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Root`](_autosummary/opsward.triage.html.md#opsward.triage.Root)]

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`RuleHit`](_autosummary/opsward.triage.html.md#opsward.triage.RuleHit)]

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

The settings’ `roots` as [`Root`](_autosummary/opsward.triage.html.md#opsward.triage.Root) s (default roots when there are none).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Root`](_autosummary/opsward.triage.html.md#opsward.triage.Root)]

### opsward.triage.roots_of(specs, `*`, missing='raise')

Parse root specs. A root that does not exist raises (`missing="raise"`): a moved
skills folder must not quietly turn every verdict into `coverage`. `"drop"` skips it.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Root`](_autosummary/opsward.triage.html.md#opsward.triage.Root)]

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
its transcript: [`loaded_skills()`](_autosummary/opsward.triage.html.md#opsward.triage.loaded_skills)), or `None` when unknown; a file root (a
`CLAUDE.md`) counts as loaded whenever `loaded` is given, since it is always in context. Owners are ranked by the
matched share of the note’s words held by its description or by its best single rule;
the rule is the best rule of the top owner by the same measure.

* **Return type:**
  [`Verdict`](_autosummary/opsward.triage.html.md#opsward.triage.Verdict)


# _autosummary/opsward.triggers.html.md

# opsward.triggers

Trigger eval (opsward#130): does a skill load when it should, and stay unloaded otherwise?

The golden tasks of [`opsward.evals`](_autosummary/opsward.evals.html.md#module-opsward.evals) ask whether work is better *with* a skill than
without it. This asks the question before that one: when a session gets a request the skill
was written for, does it load the skill at all? Each [`TriggerCase`](_autosummary/opsward.triggers.html.md#opsward.triggers.TriggerCase) is a request and
whether the skill should load; [`run_triggers()`](_autosummary/opsward.triggers.html.md#opsward.triggers.run_triggers) gives it to a *runner*, once per run, and
counts each direction on its own, since a description that fires on everything passes every
“should load” case.

The runner is injected. [`claude_runner()`](_autosummary/opsward.triggers.html.md#opsward.triggers.claude_runner) starts one fresh headless Claude Code session
per run in the directory where the skill is installed (each is a paid model session) and reads
the answer from the session’s own events: a program decides, not a model
([`skill_loaded()`](_autosummary/opsward.triggers.html.md#opsward.triggers.skill_loaded)). A loaded skill ends the session there and then, so a case costs only
what it takes to decide it.

```pycon
>>> cases = [TriggerCase("t1", "Name my package", True), TriggerCase("t2", "Fix a typo", False)]
>>> eager = lambda case, names: Observed(loaded=True)
>>> report = run_triggers(cases, skill="naming", runner=eager)
>>> report.rate(True), report.rate(False)
(1.0, 0.0)
```

### Module Attributes

| [`READ_ONLY_TOOLS`](_autosummary/opsward.triggers.html.md#opsward.triggers.READ_ONLY_TOOLS)     | it has to pick a skill, not do the work.                                                                                                                                                                                                                                              |
|----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`PARENT_SESSION_VARS`](_autosummary/opsward.triggers.html.md#opsward.triggers.PARENT_SESSION_VARS) | with them a session started from inside another one would take itself for part of it, or take over its effort.                                                                                                                                                                        |
| [`Runner`](_autosummary/opsward.triggers.html.md#opsward.triggers.Runner)              | A runner gives one case to a fresh session and says what it did with the skill, given every name it answers to; it raises when the session says nothing about the skill (it failed, was stopped, or was not offered it: [`NotOffered`](_autosummary/opsward.triggers.html.md#opsward.triggers.NotOffered)). |

### Functions

| [`claude_runner`](_autosummary/opsward.triggers.html.md#opsward.triggers.claude_runner)([cwd, command, max_turns, ...])      | A runner that starts a fresh headless Claude Code session in *cwd* for every run.                                                                                                                                                                                        |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`exam_line`](_autosummary/opsward.triggers.html.md#opsward.triggers.exam_line)(report, \*, subject, exam[, model, ...]) | One machine-readable result of a trigger run, in the fields of equerry's `ExamLine` (as [`opsward.evals.exam_line()`](_autosummary/opsward.evals.html.md#opsward.evals.exam_line)): both directions together as the result, each on its own under `directions`. |
| [`load_trigger_cases`](_autosummary/opsward.triggers.html.md#opsward.triggers.load_trigger_cases)(path)                           | Cases from `{"triggers": [{"id", "prompt", "should_load", "why"}]}`.                                                                                                                                                                                                     |
| [`observe`](_autosummary/opsward.triggers.html.md#opsward.triggers.observe)(lines, names)                              | What a session did with the skill called one of *names*, from its `stream-json` *lines*, read no further than the first load.                                                                                                                                            |
| [`run_triggers`](_autosummary/opsward.triggers.html.md#opsward.triggers.run_triggers)(cases, \*, skill, runner[, ...])      | Give every case to *runner* `runs` times (at most *workers* at once) and count.                                                                                                                                                                                          |
| [`skill_loaded`](_autosummary/opsward.triggers.html.md#opsward.triggers.skill_loaded)(event, names, \*[, any_scope])        | How a stream-json *event* loads the skill called one of *names*: `'Skill'` (a call to the skill tool), `'Read'` (a read of the `SKILL.md` in its folder), or `''`.                                                                                                       |

### Classes

| [`CaseResult`](_autosummary/opsward.triggers.html.md#opsward.triggers.CaseResult)(case[, loaded, not_loaded, errors])   | The runs of one case: how many loaded the skill, how many did not, and the errors.   |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`Observed`](_autosummary/opsward.triggers.html.md#opsward.triggers.Observed)(loaded[, by, listed, model])            | What one session did.                                                                |
| [`TriggerCase`](_autosummary/opsward.triggers.html.md#opsward.triggers.TriggerCase)(id, prompt, should_load[, why])      | A request, and whether the skill should load for it (`why`: which neighbour has it). |
| [`TriggerReport`](_autosummary/opsward.triggers.html.md#opsward.triggers.TriggerReport)(skill, runs[, results, ...])       | Every case's runs, counted per direction.                                            |

### Exceptions

| [`NotOffered`](_autosummary/opsward.triggers.html.md#opsward.triggers.NotOffered)(names, listed[, model])   | The session was never offered the skill, so that it did not load says nothing.   |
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
stopped, or was not offered it: [`NotOffered`](_autosummary/opsward.triggers.html.md#opsward.triggers.NotOffered)). One that has a `stop()` is told to
end its sessions when the run is interrupted.

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`TriggerCase`](_autosummary/opsward.triggers.html.md#opsward.triggers.TriggerCase), [`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]], [`Observed`](_autosummary/opsward.triggers.html.md#opsward.triggers.Observed)]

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
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`TriggerCase`](_autosummary/opsward.triggers.html.md#opsward.triggers.TriggerCase), [`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]], [`Observed`](_autosummary/opsward.triggers.html.md#opsward.triggers.Observed)]

### opsward.triggers.exam_line(report, `*`, subject, exam, model='', subject_version=None, when=None, \*\*extra)

One machine-readable result of a trigger run, in the fields of equerry’s `ExamLine`
(as [`opsward.evals.exam_line()`](_autosummary/opsward.evals.html.md#opsward.evals.exam_line)): both directions together as the result, each on its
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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TriggerCase`](_autosummary/opsward.triggers.html.md#opsward.triggers.TriggerCase)]

### opsward.triggers.observe(lines, names)

What a session did with the skill called one of *names*, from its `stream-json`
*lines*, read no further than the first load.

“Not loaded” is an answer only from a session that started and then finished or ran out
of turns.

* **Raises:**
  * [**NotOffered**](_autosummary/opsward.triggers.html.md#opsward.triggers.NotOffered) – the session listed its skills, and this one is not among them. Said
    as soon as it is known: the session need not go on.
  * [**RuntimeError**](https://docs.python.org/3/builtins/exceptions.html#RuntimeError) – the session ended in any other way, or its lines stop before it did.
* **Return type:**
  [`Observed`](_autosummary/opsward.triggers.html.md#opsward.triggers.Observed)

### opsward.triggers.run_triggers(cases, `*`, skill, runner, aliases=(), runs=1, workers=2)

Give every case to *runner* `runs` times (at most *workers* at once) and count.

*aliases* are the other names the skill answers to (its folder’s, when its frontmatter
names it otherwise). A run that raises is recorded, never raised. A session that is not
offered the skill stops the run: the others would say as little and cost as much. An
interrupt ends the sessions under way (the runner’s `stop()`) before it is raised.

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – no case, a case [`load_trigger_cases()`](_autosummary/opsward.triggers.html.md#opsward.triggers.load_trigger_cases) would refuse, or a count
  below 1.
* **Return type:**
  [`TriggerReport`](_autosummary/opsward.triggers.html.md#opsward.triggers.TriggerReport)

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


# _autosummary/opsward.util.html.md

# opsward.util

Shared helpers for opsward.

### Module Attributes

| [`IGNORE_PATH_MARKER`](_autosummary/opsward.util.html.md#opsward.util.IGNORE_PATH_MARKER)   | Put this on a line (as `<!-- opsward: ignore-path -->` or `# opsward: ignore-path`) and the paths on it are not checked; alone on its line, it covers the next line too.   |
|-----------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`checked_lines`](_autosummary/opsward.util.html.md#opsward.util.checked_lines)(content, \*[, marker])          | `content` without the lines an ignore-path marker covers.                                                      |
|------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|
| [`extract_paths`](_autosummary/opsward.util.html.md#opsward.util.extract_paths)(content)                        | Plausible repo-relative file paths cited in markdown, minus URLs and ignored lines.                            |
| [`iter_files`](_autosummary/opsward.util.html.md#opsward.util.iter_files)(directory, \*[, suffix, ...])      | Yield files in *directory*, optionally filtered by suffix.                                                     |
| [`iter_subdirs`](_autosummary/opsward.util.html.md#opsward.util.iter_subdirs)(directory)                       | Yield immediate subdirectories of *directory*, sorted by name.                                                 |
| [`numbered_checked_lines`](_autosummary/opsward.util.html.md#opsward.util.numbered_checked_lines)(content, \*[, marker]) | The lines [`checked_lines()`](_autosummary/opsward.util.html.md#opsward.util.checked_lines) keeps, each with its number from 1. |
| [`read_json_safe`](_autosummary/opsward.util.html.md#opsward.util.read_json_safe)(path)                          | Read a JSON file, returning None on any failure.                                                               |
| [`read_text_safe`](_autosummary/opsward.util.html.md#opsward.util.read_text_safe)(path)                          | Read a text file, returning '' if it doesn't exist or can't be decoded.                                        |
| [`without_generated_regions`](_autosummary/opsward.util.html.md#opsward.util.without_generated_regions)(content)            | `content` with every generated region (its marker lines included) removed.                                     |

### opsward.util.IGNORE_PATH_MARKER *= 'opsward: ignore-path'*

Put this on a line (as `<!-- opsward: ignore-path -->` or `# opsward: ignore-path`)
and the paths on it are not checked; alone on its line, it covers the next line too.

### opsward.util.checked_lines(content, `*`, marker='opsward: ignore-path')

`content` without the lines an ignore-path marker covers.

A marker quoted in backticks (prose *about* the marker) is not a marker.

```pycon
>>> checked_lines("a/b.py\nold/c.py <!-- opsward: ignore-path -->\n# opsward: ignore-path\ntmp/d.py\ne/f.py")
'a/b.py\ne/f.py'
>>> checked_lines("<!-- opsward: ignore-path -->\n<!-- opsward: ignore-path -->\nx/y.py\nz/w.py")
'z/w.py'
>>> checked_lines("Use `<!-- opsward: ignore-path -->` on src/a.py")
'Use `<!-- opsward: ignore-path -->` on src/a.py'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.util.extract_paths(content)

Plausible repo-relative file paths cited in markdown, minus URLs and ignored lines.

The one extractor behind the currency score, the cross-reference check, the stale-path
finding and the ADR drift check, so `opsward: ignore-path` silences all of them. Paths
inside a generated region ([`without_generated_regions()`](_autosummary/opsward.util.html.md#opsward.util.without_generated_regions)) are not cited by hand.

```pycon
>>> extract_paths("See `src/a.py`, https://x.io/b.html and ./docs/c.md")
['src/a.py', './docs/c.md']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.util.iter_files(directory, `*`, suffix='', recursive=False, \_seen=None)

Yield files in *directory*, optionally filtered by suffix.

`recursive=True` walks subdirectories too, depth-first in name order. Hidden
folders are skipped (opsward’s choice: `.trash` and the like are not agents),
a folder already visited through a symlink is not re-entered, and a folder that
cannot be read is skipped rather than raised.

### opsward.util.iter_subdirs(directory)

Yield immediate subdirectories of *directory*, sorted by name.

### opsward.util.numbered_checked_lines(content, `*`, marker='opsward: ignore-path')

The lines [`checked_lines()`](_autosummary/opsward.util.html.md#opsward.util.checked_lines) keeps, each with its number from 1.

```pycon
>>> list(numbered_checked_lines("a\nb  # opsward: ignore-path\nc"))
[(1, 'a'), (3, 'c')]
```

### opsward.util.read_json_safe(path)

Read a JSON file, returning None on any failure.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### opsward.util.read_text_safe(path)

Read a text file, returning ‘’ if it doesn’t exist or can’t be decoded.

```pycon
>>> from pathlib import Path
>>> read_text_safe(Path('/nonexistent/file.txt'))
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### opsward.util.without_generated_regions(content)

`content` with every generated region (its marker lines included) removed.

A begin marker with no end marker after it removes nothing. Linear in the lines.

```pycon
>>> without_generated_regions("a/b.py\n<!-- q:map:begin -->\nx/y.md\n<!-- q:map:end -->\nc/d.py")
'a/b.py\nc/d.py'
>>> without_generated_regions("Between `<!-- q:map:begin -->` and the end\nsrc/real.py")
'Between `<!-- q:map:begin -->` and the end\nsrc/real.py'
>>> without_generated_regions("<!-- q:map:begin -->\nkept/a.py")
'<!-- q:map:begin -->\nkept/a.py'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/opsward.weekly.html.md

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
   file, or opened another file there from a folder above: [`package_first_edits()`](_autosummary/opsward.weekly.html.md#opsward.weekly.package_first_edits)).
4. **Component issues resolved**: of the issues titled `Component: ...` the owner filed in the
   window and at least a week old, the share since closed. How many are filed a week is its guard,
   not the number: more of them can mean more gaps or better reporting. Beside it,
   [`components_reused()`](_autosummary/opsward.weekly.html.md#opsward.weekly.components_reused): of those closed as completed, for how many a later use could
   > be checked, and how many of these a later session used.
5. **Corrections that held**: of the folders with a write-back at least a week old, the share where
   no correction was prompted again ([`corrections_held()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections_held)), from the fix-at-source hook’s event
   log. The share of corrections written back ([`corrections()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections): `writeback-seen` events over
   the triggers that can be written back, [`resolvable()`](_autosummary/opsward.weekly.html.md#opsward.weekly.resolvable)) is its guard.

Each number is paired with a **guard**: the figure that moves when the number is gamed
(`GUARDS`). The page shows them beside the numbers, and the scheduled job
([`opsward.scheduled`](_autosummary/opsward.scheduled.html.md#module-opsward.scheduled)) reports them in the standing issue.

Only metadata is read: tool names, file paths, skill names, timestamps, and Bash command text,
matched and never stored. Never prompt or file text. Every source is a keyword argument (`sessions`, `skills_dirs`, `search`,
`events`, `history`), so a caller or a test can point it elsewhere.

```pycon
>>> NUMBERS[0].key, {n.better for n in NUMBERS}
('search_before_write', {'higher'})
```

### Module Attributes

| [`SEARCH_AGENTS`](_autosummary/opsward.weekly.html.md#opsward.weekly.SEARCH_AGENTS)         | an Explore agent, a search skill, or a fleet search command at the start of a Bash command (not after a pipe).                                                      |
|------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`LOCAL_SEARCH_TOOLS`](_autosummary/opsward.weekly.html.md#opsward.weekly.LOCAL_SEARCH_TOOLS)    | Grep and Glob, or rg/grep/find/fd starting a Bash command.                                                                                                          |
| [`WEAK`](_autosummary/opsward.weekly.html.md#opsward.weekly.WEAK)                  | The `strength` the fix-at-source hook gives a `trigger-prompt` that never arms its Stop check (a standing-instruction phrasing): no `writeback-seen` can follow it. |
| [`STRONG`](_autosummary/opsward.weekly.html.md#opsward.weekly.STRONG)                | a write-back can follow it.                                                                                                                                         |
| [`CORRECTIONS_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.CORRECTIONS_BASIS)     | How [`corrections()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections) counts its triggers.                                                                             |
| [`MIXED_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIXED_BASIS)           | some of them were weak, so its ratio is compared with no other window's (#126).                                                                                     |
| [`Session`](_autosummary/opsward.weekly.html.md#opsward.weekly.Session)               | `(session_id, records)`.                                                                                                                                            |
| [`ASK_NOTHING`](_autosummary/opsward.weekly.html.md#opsward.weekly.ASK_NOTHING)           | Commands that set up a session and ask nothing of it.                                                                                                               |
| [`MAX_PAGES`](_autosummary/opsward.weekly.html.md#opsward.weekly.MAX_PAGES)             | past it, the list says it was cut.                                                                                                                                  |
| [`SCRATCH`](_autosummary/opsward.weekly.html.md#opsward.weekly.SCRATCH)               | A file under one of these folders is thrown away, not kept.                                                                                                         |
| [`CENSUS_THRESHOLD`](_autosummary/opsward.weekly.html.md#opsward.weekly.CENSUS_THRESHOLD)      | A session that reads this many distinct SKILL.md files is an audit or census, not a use.                                                                            |
| [`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) | a recent one has had no time to recur.                                                                                                                              |
| [`BUILDER_SPAN`](_autosummary/opsward.weekly.html.md#opsward.weekly.BUILDER_SPAN)          | its calls before then are not a reuse, its later ones are.                                                                                                          |
| [`MIN_TRACEABLE`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIN_TRACEABLE)         | Under this many components that can be traced, [`components_reused()`](_autosummary/opsward.weekly.html.md#opsward.weekly.components_reused) gives no ratio.                                 |
| [`OPENING_SECONDS`](_autosummary/opsward.weekly.html.md#opsward.weekly.OPENING_SECONDS)       | How far a prompt's time in the hook's log may be from its time in the transcript.                                                                                   |
| [`Call`](_autosummary/opsward.weekly.html.md#opsward.weekly.Call)                  | One tool call, parsed once: `(moment, cwd, name, args, segments, code)`.                                                                                            |

### Functions

| [`all_homes`](_autosummary/opsward.weekly.html.md#opsward.weekly.all_homes)()                                        | Every Claude home astern knows on this machine (its accounts, and the mirrors of other machines'), through astern, an optional dependency imported only here.                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`astern_counts`](_autosummary/opsward.weekly.html.md#opsward.weekly.astern_counts)([store, lens])                       | A counts provider that reads astern's `tooling` findings instead of the transcripts.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| [`claude_md_before_edit`](_autosummary/opsward.weekly.html.md#opsward.weekly.claude_md_before_edit)(sessions, \*[, ...])         | Number 3: (session, package) pairs whose nearest `CLAUDE.md` was loaded before the first edit.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| [`comparable`](_autosummary/opsward.weekly.html.md#opsward.weekly.comparable)(previous[, current])                    | `previous` (a stored result) without what it counted on another basis (#117, #126).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`component_handles`](_autosummary/opsward.weekly.html.md#opsward.weekly.component_handles)(added)                           | How a later call would show it uses a component, from the files its pull request added (tests and hidden folders left out, but for `.claude/skills`), in two kinds.                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`component_issues`](_autosummary/opsward.weekly.html.md#opsward.weekly.component_issues)(\*, days, now[, search])          | `Component:` issues filed in the window, and per week: the guard of number 4.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| [`component_issues_acted_on`](_autosummary/opsward.weekly.html.md#opsward.weekly.component_issues_acted_on)(\*, days, now[, search]) | Number 4: of the `Component:` issues filed in the window and at least [`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share since closed (completed, or closed as a duplicate or not planned because the component already existed).                                                                                                                                                                                                                                                                                                                                                                      |
| [`components_reused`](_autosummary/opsward.weekly.html.md#opsward.weekly.components_reused)(\*, days, now, sessions[, ...])  | Beside number 4: of the `Component:` issues closed as completed between `days` and [`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) ago, how many a later session used: a tool call made after the close, in a session (with its subagents) ran or imported what the closing pull request added, or loaded the skill it added ([`component_handles()`](_autosummary/opsward.weekly.html.md#opsward.weekly.component_handles); a script only from its own repository, a SKILL.md only through it or an installed skills folder, and only read; read from Bash commands, Skill calls and SKILL.md reads in the transcripts of the homes read). |
| [`corrections`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections)(events, \*, days, now)                 | Guard of number 5: corrections written back (`writeback-seen`) over the triggers a write-back can resolve ([`resolvable()`](_autosummary/opsward.weekly.html.md#opsward.weekly.resolvable)), in the window.                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| [`corrections_basis`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections_basis)(result)                          | The basis `result`'s corrections were counted on; a window with unrated prompts is [`MIXED_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIXED_BASIS) whatever its label says (#121's records said `resolvable` for it).                                                                                                                                                                                                                                                                                                                                                                                                                        |
| [`corrections_held`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections_held)(events, \*, days, now[, opened])  | Number 5: of the folders with a write-back at least [`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share where no correction was prompted again ([`corrections_recurred()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections_recurred)).                                                                                                                                                                                                                                                                                                                                                                               |
| [`corrections_recurred`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections_recurred)(events, \*, days, now)        | What number 5 counts: of the folders (`cwd`) whose first write-back in the window is at least [`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share where the user *prompted a correction* (a `trigger-prompt` that [`resolvable()`](_autosummary/opsward.weekly.html.md#opsward.weekly.resolvable) counts) again afterwards.                                                                                                                                                                                                                                                                                               |
| [`gh_closed_components`](_autosummary/opsward.weekly.html.md#opsward.weekly.gh_closed_components)(\*, since, until[, ...])      | The `gh` user's `title` issues closed as completed between `since` and `until` (dates): `{url, closed_at, added}`, where `added` lists the files the closing pull request added, or is `None` when no pull request closed it (a commit, or by hand).                                                                                                                                                                                                                                                                                                                                                                                      |
| [`gh_component_issues`](_autosummary/opsward.weekly.html.md#opsward.weekly.gh_component_issues)(\*, since[, title, ...])       | How many issues the `gh` user filed since `since` (a date) whose title has `title`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`guard_values`](_autosummary/opsward.weekly.html.md#opsward.weekly.guard_values)(result[, previous])                   | Each guard's value in `result` (`None` when it cannot be computed), by guard key.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| [`installed_skills`](_autosummary/opsward.weekly.html.md#opsward.weekly.installed_skills)(dirs)                             | Skill names: the folders holding a `SKILL.md` directly under each of `dirs`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| [`is_headless`](_autosummary/opsward.weekly.html.md#opsward.weekly.is_headless)(records)                               | Whether a program started the session (`claude -p`, the SDK), not a person or another session: an exam, an eval or a job that starts hundreds of short runs would otherwise decide the week's numbers.                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| [`new_source_files`](_autosummary/opsward.weekly.html.md#opsward.weekly.new_source_files)(records, \*[, suffixes, kind_of]) | Each new source file one session writes: `(the Write, after a fleet search, after any search)`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| [`opened_at`](_autosummary/opsward.weekly.html.md#opsward.weekly.opened_at)(sessions)                                | When each session's first prompt came (UTC), for the sessions of [`transcripts()`](_autosummary/opsward.weekly.html.md#opsward.weekly.transcripts), whose reader marks it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| [`package_first_edits`](_autosummary/opsward.weekly.html.md#opsward.weekly.package_first_edits)(records, \*, root_of)          | The first edit one session makes in each package: `(the edit, the package's folder, its CLAUDE.md was loaded before)`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| [`propose`](_autosummary/opsward.weekly.html.md#opsward.weekly.propose)(result, previous)                          | One target condition: the number that got worse the most since last time.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| [`read_events`](_autosummary/opsward.weekly.html.md#opsward.weekly.read_events)([path])                                | The fix-at-source hook's events (`$FIX_AT_SOURCE_LOG`, else its default path).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| [`render`](_autosummary/opsward.weekly.html.md#opsward.weekly.render)(result)                                     | The weekly look as a markdown page: the numbers, the change since last time, one proposal.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| [`resolvable`](_autosummary/opsward.weekly.html.md#opsward.weekly.resolvable)(event)                                  | Whether a fix-at-source event is a trigger a write-back can resolve: a fix commit, or a prompt that armed the hook's Stop check.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| [`search_before_write`](_autosummary/opsward.weekly.html.md#opsward.weekly.search_before_write)(sessions, \*[, suffixes])      | Number 1: new source files written after a fleet search, over all new source files.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`skill_use`](_autosummary/opsward.weekly.html.md#opsward.weekly.skill_use)(sessions, \*, installed[, ...])          | Number 2: how each skill was loaded, and the installed skills no session loaded at all.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| [`subagent_transcripts`](_autosummary/opsward.weekly.html.md#opsward.weekly.subagent_transcripts)([home, days])                 | The subagents' transcripts under `home` (`projects/<project>/<session>/subagents/*.jsonl`) modified within `days`, each as `(parent session id, records)`; read apart from [`transcripts()`](_autosummary/opsward.weekly.html.md#opsward.weekly.transcripts), so the other numbers keep counting the main transcripts alone.                                                                                                                                                                                                                                                                                                                                 |
| [`timed_tool_uses`](_autosummary/opsward.weekly.html.md#opsward.weekly.timed_tool_uses)(records)                           | Every tool call in a transcript, in order, with its time and id (`""` when absent).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`tool_uses`](_autosummary/opsward.weekly.html.md#opsward.weekly.tool_uses)(records)                                 | `(cwd, tool name, input)` for every tool call in a transcript, in order.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| [`transcript_counts`](_autosummary/opsward.weekly.html.md#opsward.weekly.transcript_counts)(sessions, \*[, ...])             | The default counts provider: one pass over the transcripts' tool calls.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| [`transcripts`](_autosummary/opsward.weekly.html.md#opsward.weekly.transcripts)([home, days])                          | Top-level Claude Code transcripts under `home` (default `~/.claude`) modified within `days`, as `(session_id, records)`; a session found twice is read once.                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| [`weekly`](_autosummary/opsward.weekly.html.md#opsward.weekly.weekly)(\*[, days, home, homes, sessions, ...])     | The five numbers over the last `days`, last time's values, and one proposed change.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |

### Classes

| [`Guard`](_autosummary/opsward.weekly.html.md#opsward.weekly.Guard)(number, key, label, field, better, ...)   | The figure that catches one number being gamed: where it is in the result, which way is healthy.              |
|--------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------|
| [`Listed`](_autosummary/opsward.weekly.html.md#opsward.weekly.Listed)([iterable])                              | A list that says whether its source cut it short (more issues, or a pull request's files, than were read).    |
| [`Number`](_autosummary/opsward.weekly.html.md#opsward.weekly.Number)(key, label, field, better, target)       | One of the five: where its value is in the result, which way is better, and the change it suggests.           |
| [`SkillCounts`](_autosummary/opsward.weekly.html.md#opsward.weekly.SkillCounts)(invoked, read[, census_sessions])   | What a counts provider returns: Skill-tool calls per skill, sessions that read each SKILL.md, audit sessions. |
| [`Use`](_autosummary/opsward.weekly.html.md#opsward.weekly.Use)(ts, id, cwd, name, args)                    | One tool call: when (ISO, UTC), its id, the session's cwd, the tool, its input.                               |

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

How [`corrections()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections) counts its triggers. A past result without it counted every prompt,
so its values are not compared with this one ([`comparable()`](_autosummary/opsward.weekly.html.md#opsward.weekly.comparable)).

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

Under this many components that can be traced, [`components_reused()`](_autosummary/opsward.weekly.html.md#opsward.weekly.components_reused) gives no ratio.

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
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]], [`SkillCounts`](_autosummary/opsward.weekly.html.md#opsward.weekly.SkillCounts)]

### opsward.weekly.claude_md_before_edit(sessions, `*`, is_file=None, stop='~')

Number 3: (session, package) pairs whose nearest `CLAUDE.md` was loaded before the first edit.

Loaded as [`package_first_edits()`](_autosummary/opsward.weekly.html.md#opsward.weekly.package_first_edits) says. `stop` is where the search for a `CLAUDE.md`
ends (default: home).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.comparable(previous, current=None)

`previous` (a stored result) without what it counted on another basis (#117, #126).

The two corrections shares ([`corrections_held()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections_held) and its guard) are compared only between two
windows on [`CORRECTIONS_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.CORRECTIONS_BASIS): they are left out when `previous` is not (an older version,
or a [`MIXED_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIXED_BASIS) window), or `current` (this run’s result) is not. The value
the scheduled job last reported is kept whenever `previous` says its basis (resolvable
or mixed), so the same ratio is not posted again each week a window stays mixed, nor when
it turns resolvable (for the same events, unrated prompts only add to the denominator,
so a mixed ratio is never above the resolvable one); a basis that flips back and forth
is posted again only below what the last run held it to. It is left out only for a record from before the
basis was recorded. `current` `None` stands for a
run on [`CORRECTIONS_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.CORRECTIONS_BASIS). A record of a version whose skill number was the share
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
[`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share since closed (completed, or closed as a
duplicate or not planned because the component already existed).

`search` must take `state` and `until` as [`gh_component_issues()`](_autosummary/opsward.weekly.html.md#opsward.weekly.gh_component_issues) does.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.components_reused(\*, days, now, sessions, closed=<function gh_closed_components>, builder_span=datetime.timedelta(days=1), min_traceable=5)

Beside number 4: of the `Component:` issues closed as completed between `days` and
[`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) ago, how many a later session used: a tool call made after the close, in
a session (with its subagents) ran or imported what the closing pull request added, or loaded the skill
it added ([`component_handles()`](_autosummary/opsward.weekly.html.md#opsward.weekly.component_handles); a script only from its own repository, a SKILL.md only through it or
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
can resolve ([`resolvable()`](_autosummary/opsward.weekly.html.md#opsward.weekly.resolvable)), in the window. `weak` counts the prompts left out,
`unknown_strength` the others left out (a strength the hook does not write, or one it
says did not arm its Stop check), `unrated` the prompts with neither a strength nor
`armed` (logged before the hook rated strength: counted, which makes `basis`
[`MIXED_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIXED_BASIS)), and
`surplus` the write-backs beyond the triggers, which the ratio leaves out.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.weekly.corrections_basis(result)

The basis `result`’s corrections were counted on; a window with unrated prompts is
[`MIXED_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIXED_BASIS) whatever its label says (#121’s records said `resolvable` for it).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### opsward.weekly.corrections_held(events, `*`, days, now, opened=None)

Number 5: of the folders with a write-back at least [`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the
share where no correction was prompted again ([`corrections_recurred()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections_recurred)).

A prompt that opens its session is not a correction given again: it is the task, most often
a brief that says “fix it at the source”. It is left out when `opened` ([`opened_at()`](_autosummary/opsward.weekly.html.md#opsward.weekly.opened_at))
knows when the session’s first prompt came; `opening_prompts` counts those that came after a write-back. The price: a
session opened with a repeated correction is not seen either, and a session of a Claude home
that is not read keeps its opening prompt. `again_for_certain` leaves out the
prompts logged before the hook rated strength, which may be weak ones: in a
[`MIXED_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIXED_BASIS) window the true share is between the two.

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
least [`RECURRENCE_AFTER_DAYS`](_autosummary/opsward.weekly.html.md#opsward.weekly.RECURRENCE_AFTER_DAYS) old, the share where the user *prompted a correction*
(a `trigger-prompt` that [`resolvable()`](_autosummary/opsward.weekly.html.md#opsward.weekly.resolvable) counts) again afterwards.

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
pull request’s files 100 a page, up to [`MAX_PAGES`](_autosummary/opsward.weekly.html.md#opsward.weekly.MAX_PAGES) pages each; `truncated` is set when some
were left unread. A partial answer (an issue whose closing pull request the token cannot read) keeps
what came back; `run` is injectable.

* **Return type:**
  [`Listed`](_autosummary/opsward.weekly.html.md#opsward.weekly.Listed)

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
search)`. New: the session had not read or edited it. A scratch file ([`SCRATCH`](_autosummary/opsward.weekly.html.md#opsward.weekly.SCRATCH)) is not
counted: it is thrown away, and needs no search. `kind_of` says which calls are a
search.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Use`](_autosummary/opsward.weekly.html.md#opsward.weekly.Use), [`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]]

### opsward.weekly.opened_at(sessions)

When each session’s first prompt came (UTC), for the sessions of [`transcripts()`](_autosummary/opsward.weekly.html.md#opsward.weekly.transcripts), whose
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
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Use`](_autosummary/opsward.weekly.html.md#opsward.weekly.Use), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]]

### opsward.weekly.propose(result, previous)

One target condition: the number that got worse the most since last time. When none did,
the weakest share, if `previous` holds no value of it (one counted on another basis,
[`comparable()`](_autosummary/opsward.weekly.html.md#opsward.weekly.comparable), or new), and with no history the weakest of all the shares: a share’s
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
before the hook wrote that is judged by its `strength`: [`STRONG`](_autosummary/opsward.weekly.html.md#opsward.weekly.STRONG) arms it.

A prompt logged before the hook rated strength (no `strength` key) counts, as all
prompts did, and makes the window’s basis [`MIXED_BASIS`](_autosummary/opsward.weekly.html.md#opsward.weekly.MIXED_BASIS) ([`corrections()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections)). Any
other strength (`weak`, a misspelling, a value a later hook adds) does not count: an
allow-list, so a strength that does not arm the Stop check never returns to the
denominator. `unknown_strength` in [`corrections()`](_autosummary/opsward.weekly.html.md#opsward.weekly.corrections) counts the unrecognised ones.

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
[`SkillCounts`](_autosummary/opsward.weekly.html.md#opsward.weekly.SkillCounts). The default is [`transcript_counts()`](_autosummary/opsward.weekly.html.md#opsward.weekly.transcript_counts); [`astern_counts()`](_autosummary/opsward.weekly.html.md#opsward.weekly.astern_counts)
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
within `days`, each as `(parent session id, records)`; read apart from [`transcripts()`](_autosummary/opsward.weekly.html.md#opsward.weekly.transcripts), so the
other numbers keep counting the main transcripts alone.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]

### opsward.weekly.timed_tool_uses(records)

Every tool call in a transcript, in order, with its time and id (`""` when absent).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Use`](_autosummary/opsward.weekly.html.md#opsward.weekly.Use)]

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
  [`SkillCounts`](_autosummary/opsward.weekly.html.md#opsward.weekly.SkillCounts)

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

Sessions a program started ([`is_headless()`](_autosummary/opsward.weekly.html.md#opsward.weekly.is_headless)) are counted apart and left out of the numbers.

`homes` reads several Claude homes at once (transcripts and skills of each; a session
found in two is read once), `"all"` every home astern knows ([`all_homes()`](_autosummary/opsward.weekly.html.md#opsward.weekly.all_homes)); `home` is the
single-home form and `homes` wins. The reuse look also reads the homes’ subagent transcripts.

`closed_components` is the source of [`components_reused()`](_autosummary/opsward.weekly.html.md#opsward.weekly.components_reused). Left out, it is
[`gh_closed_components()`](_autosummary/opsward.weekly.html.md#opsward.weekly.gh_closed_components) when `search` is the `gh` one too, and nothing otherwise: a caller
that replaced the GitHub source is never sent to `gh` behind its back.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)


# ai-agents.html.md

# For AI agents

`opsward` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `opsward`

Run opsward to assess and improve this project’s AI agent setup. Use when the user says ‘opsward’, ‘check my setup’, ‘improve my AI config’, or wants a full audit and remediation.

Source: [`.claude/skills/opsward`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward).

### `opsward-add-drift-check`

Add a new staleness or drift check to opsward’s maintain stage (maintain.py), so `opsward maintain` reports a new kind of MaintenanceSuggestion — a stale reference, an out-of-sync index, an outdated or empty doc, an incomplete skill. Use when extending what `opsward maintain` detects, adding a suggestion category, or deciding whether a finding belongs in maintain or in the diagnose score. Covers the check-generator shape, categories, the diff field, the exit-code contract, and the CLI golden it can move.

Source: [`.claude/skills/opsward-add-drift-check`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-add-drift-check).

### `opsward-add-recommendation`

Add a tech-stack→skill mapping to opsward’s recommendation engine in recommend.py, so `opsward recommend` suggests an ecosystem skill when it detects a dependency or framework (e.g. Supabase, FastAPI, Tailwind). Use when extending the curated `_RECOMMENDATIONS` list, adding a new detection signal, or changing where recommended skills are sourced from.

Source: [`.claude/skills/opsward-add-recommendation`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-add-recommendation).

### `opsward-add-scan-field`

Add a new fact that opsward learns about a target project — a field on ScanResult populated by scan.py — and consume it downstream in score/generate/maintain/recommend. Use when a new check, score, template variable, or drift detector needs data the scan does not yet collect (a new config file, a new .claude/ inventory, a project signal), or when changing project-type detection. Covers the read-only contract, the dataclass-default rule, the util read helpers, and the CLI goldens a scan change can move.

Source: [`.claude/skills/opsward-add-scan-field`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-add-scan-field).

### `opsward-add-scoring`

Add or adjust opsward’s quality scoring — a CLAUDE.md sub-dimension, a whole weighted component, or the skill/spec validation rules — in score.py. Use when changing how `opsward diagnose` grades a project, tuning weights or point thresholds, adding a new ComponentScore, or modifying validate_skill_spec. Explains the pure-function contract, the weighting math, and the constants to keep balanced.

Source: [`.claude/skills/opsward-add-scoring`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-add-scoring).

### `opsward-add-template`

Add or edit a generation template in opsward — a doc template (architecture.md, testing.md, …), an installable skill (SKILL.md), or an agent definition — and wire it into generate.py so opsward produces it. Use when adding a new artifact opsward should scaffold into target projects, adding a template variable, or changing what `opsward generate` / `install-skills` emit. Covers string.Template rules and the python/jsts/shared layout.

Source: [`.claude/skills/opsward-add-template`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-add-template).

### `opsward-dev`

Contributor guide for developing opsward itself — its architecture, hard invariants, and where each kind of change goes. Use when modifying opsward’s own source (scan/score/generate/maintain/recommend/cli), adding a template, scoring dimension, or skill recommendation, or when unsure which module owns a change. NOT for running opsward on a target project (use the `opsward` skill for that).

Source: [`.claude/skills/opsward-dev`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-dev).

### `opsward-diagnose`

Diagnose the health of this project’s AI agent setup. Use when the user asks to check, audit, or score the project’s CLAUDE.md, skills, docs, or agent configuration.

Source: [`.claude/skills/opsward-diagnose`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-diagnose).

### `opsward-generate`

Generate missing AI setup artifacts for this project. Use when the user asks to scaffold, create, or bootstrap CLAUDE.md, docs, skills, or agent configuration.

Source: [`.claude/skills/opsward-generate`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-generate).

### `opsward-maintain`

Check documentation and AI setup for staleness, drift, or inconsistency. Use when the user asks to maintain, refresh, or update project docs and AI configuration.

Source: [`.claude/skills/opsward-maintain`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-maintain).

### `opsward-subagents`

Decide which of a repo’s skills should also run as subagents (in their own context), declare it in each skill’s frontmatter, and generate or refresh the twin agent files with opsward. Use when a skill does bulky or read-heavy work whose output should stay out of the main context, when a skill needs a tool restriction or a cheaper model, when a hand-written agent duplicates a skill, when `opsward maintain` reports a `subagent_twin` finding, or when asked “should this skill be a subagent”, “make this skill usable as a subagent”, “generate agents from skills”, or to sweep a repo for skill/agent pairs. Also usable as a subagent itself.

Source: [`.claude/skills/opsward-subagents`](https://github.com/addaix/opsward/tree/HEAD/.claude/skills/opsward-subagents).

## Subagents

Subagents are Markdown files with a frontmatter (`name`, `description`, `tools`) and a system prompt as the body. Copy one into your project’s `.claude/agents/` (or your agent host’s equivalent) to delegate the task it describes.

### `opsward-subagents`

Decide which of a repo’s skills should also run as subagents (in their own context), declare it in each skill’s frontmatter, and generate or refresh the twin agent files with opsward. Use when a skill does bulky or read-heavy work whose output should stay out of the main context, when a skill needs a tool restriction or a cheaper model, when a hand-written agent duplicates a skill, when `opsward maintain` reports a `subagent_twin` finding, or when asked “should this skill be a subagent”, “make this skill usable as a subagent”, “generate agents from skills”, or to sweep a repo for skill/agent pairs. Also usable as a subagent itself.

Source: [`.claude/agents/opsward-subagents.md`](https://github.com/addaix/opsward/tree/HEAD/.claude/agents/opsward-subagents.md); tools: `Bash, Read, Grep, Glob, Edit, Write`.

### `setup-auditor`

Read-only diagnostic agent that audits the project’s AI setup (CLAUDE.md, skills, docs, rules). Use when you want to check the health of the project’s agent configuration without making changes.

Source: [`.claude/agents/setup-auditor.md`](https://github.com/addaix/opsward/tree/HEAD/.claude/agents/setup-auditor.md).

## Instruction files

Files agents read before working in this repository.

- [`CLAUDE.md`](https://github.com/addaix/opsward/tree/HEAD/CLAUDE.md): read by Claude Code
- [`AGENTS.md`](https://github.com/addaix/opsward/tree/HEAD/AGENTS.md): read by Codex, Copilot, Cursor and other agents

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://addaix.github.io/opsward/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`opsward.md`](https://addaix.github.io/opsward/opsward.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://addaix.github.io/opsward/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-29 00:40 UTC** from commit c58524c on branch main, for **opsward 0.0.91** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.91) is behind the latest release on PyPI (0.0.92): `pip install opsward` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | c58524c649ba3842fafa3b59282e59fb0956733e |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/opsward        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/opsward                                                                |
| Run          | 52418422853                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | c58524c649ba3842fafa3b59282e59fb0956733e (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #8f3254                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.92, newer than the documented version (0.0.91).

## Reproduce

```bash
git clone https://github.com/addaix/opsward && cd opsward
git checkout c58524c649ba3842fafa3b59282e59fb0956733e
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


