# opsward.candidates

Improvement candidates, opened as unmerged pull requests for a human (opsward#95).

A candidate is one change the weekly look proposes and no agent applies. The only kind so far
is `stranded-rule`: a fleet-wide rule that sits in one folder’s auto-memory and that its
proposed owner (a skill, or the global `CLAUDE.md`) does not say yet. The candidate names the
rule and its owner; a person decides whether to move it, and merges or closes the PR.

Opening a PR is behind a flag that is **off by default** (`candidates.open_prs` in the weekly
config), and goes to the repository named by `candidates.repo`, which **must be private**: a
rule’s name and one-line description can name a client or a project, so [`open_candidates()`](#opsward.candidates.open_candidates)
refuses a repository that is not (or whose visibility cannot be read). The PR adds one proposal
file under `PROPOSAL_DIR`; it never carries the memory body, and the texts are made inert
(no `@mention` or issue cross-reference reaches anyone).

The GitHub write is the seam `gh(*args) -> str` (default [`run_gh()`](#opsward.candidates.run_gh)); tests pass a fake and
the real one is never run by them.

```pycon
>>> c = Candidate("stranded-rule", "use-uv", "skill:python-env", "Prefer uv over pip.")
>>> c.branch
'opsward/stranded-rule-use-uv-ad4ee5'
>>> c.path
'opsward-candidates/stranded-rule-use-uv-ad4ee5.md'
```

### Functions

| [`candidate_names`](#opsward.candidates.candidate_names)(candidates)                        | `name -> owner` lines for the standing issue, each inert (code spans).                          |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| [`inert`](#opsward.candidates.inert)(text)                                        | `text` as one line in a code span: no `@mention`, `owner/repo#N` link or markup fires.          |
| [`open_candidates`](#opsward.candidates.open_candidates)(candidates, repo, \*[, gh, limit]) | Open each candidate as an unmerged PR in the private `repo`.                                    |
| [`repo_is_private`](#opsward.candidates.repo_is_private)(repo, \*[, gh])                    | Whether `repo` is private; `False` when that cannot be read (unknown counts as public).         |
| [`run_gh`](#opsward.candidates.run_gh)(\*args)                                     | `gh` with `args`; its stdout.                                                                   |
| [`stranded_candidates`](#opsward.candidates.stranded_candidates)(memories)                      | One candidate per fleet-wide, non-stub memory its owner does not cover (`audit()['memories']`). |

### Classes

| [`Candidate`](#opsward.candidates.Candidate)(kind, name, owner, description[, hint])   | One proposed change: its `kind`, the `name` of what it concerns, who should own it, and a line saying what.                             |
|------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| [`Opened`](#opsward.candidates.Opened)(urls, errors)                                | What one [`open_candidates()`](#opsward.candidates.open_candidates) call did: the PRs it opened and the candidates that failed. |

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

What one [`open_candidates()`](#opsward.candidates.open_candidates) call did: the PRs it opened and the candidates that failed.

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
  [`Opened`](#opsward.candidates.Opened)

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Candidate`](#opsward.candidates.Candidate)]
