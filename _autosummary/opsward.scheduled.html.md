# opsward.scheduled

`opsward weekly` and `memory-audit` as a scheduled job that speaks only when it must (opsward#95).

`python -m opsward.scheduled` is what the whenthen intent `opsward-weekly` (package data,
`data/intents/opsward-weekly.json`) runs. One run:

1. reads every Claude home this machine knows (astern’s, when installed; else `~/.claude`),
   or the `homes` of the config;
2. runs [`opsward.weekly.weekly()`](opsward.weekly.html.md#opsward.weekly.weekly) over them, **saving the run to the history** (the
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
   ([`opsward.trend.refresh_page()`](opsward.trend.html.md#opsward.trend.refresh_page); needs `astern`), news or not. A page that fails does
   not undo the run: it is recorded, and the job exits 1 saying why.

The standing-issue update is the seam `update_issue(repo, marker, title, body) -> str`
(default [`gh_update_issue()`](#opsward.scheduled.gh_update_issue), which calls `gh`); tests pass a fake.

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
`candidates.repo` ([`opsward.candidates`](opsward.candidates.html.md#module-opsward.candidates)); the standing issue lists them either way.

```pycon
>>> trips({"numbers": {"corrections": 0.2}}, {"corrections": {"min": 0.5}})
[Trip(key='corrections', value=0.2, bound='min', limit=0.5)]
```

### Module Attributes

| [`MAX_LISTED`](#opsward.scheduled.MAX_LISTED)      | How many stranded rules the standing issue lists by name.                  |
|------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`DFLT_THRESHOLDS`](#opsward.scheduled.DFLT_THRESHOLDS) | it must stay at or above; `max`: at or below.                              |
| [`MIN_FOLDERS`](#opsward.scheduled.MIN_FOLDERS)     | a low share is then on the weekly page only.                               |
| [`PERHAPS_SAID`](#opsward.scheduled.PERHAPS_SAID)    | Said beside a stranded rule that a line of its owner matches by its words. |

### Functions

| [`gh_update_issue`](#opsward.scheduled.gh_update_issue)(repo, marker, title, body)   | Create, or update and comment on, the one open issue of `repo` that this account opened and whose body holds `marker`; its URL.       |
|-----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| [`issue_body`](#opsward.scheduled.issue_body)(result, found[, names, fixes])    | The standing issue's body: the marker, what crossed, the stranded rules, then the weekly page.                                        |
| [`known_homes`](#opsward.scheduled.known_homes)()                                | Every Claude home astern knows, else `~/.claude`.                                                                                     |
| [`load_config`](#opsward.scheduled.load_config)([path])                          | The config file, validated (missing: empty); a threshold in it replaces the default of that number, and `{}` switches the number off. |
| [`main`](#opsward.scheduled.main)([argv])                                 | `python -m opsward.scheduled`: silent unless a number is news.                                                                        |
| [`news`](#opsward.scheduled.news)(result, reported[, thresholds])         | The trips not yet reported, or worse than when they were (`reported`: key to value).                                                  |
| [`run`](#opsward.scheduled.run)(\*[, config, homes, update_issue, ...])  | One scheduled run: `{"spoke": bool, "news": [keys], "issue": url or None}`.                                                           |
| [`stranded`](#opsward.scheduled.stranded)(homes)                              | `(count, candidates)` of the stranded rules over `homes`, from one audit.                                                             |
| [`stranded_rules`](#opsward.scheduled.stranded_rules)(homes)                        | Fleet-wide, non-stub auto-memories over `homes`, until each is moved or deleted.                                                      |
| [`trips`](#opsward.scheduled.trips)(result[, thresholds])                  | The numbers of `result` (its `numbers` mapping) past their bounds.                                                                    |

### Classes

| [`Trip`](#opsward.scheduled.Trip)(key, value, bound, limit)   | One number on the wrong side of its bound.   |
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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Trip`](#opsward.scheduled.Trip)]

### opsward.scheduled.run(\*, config=None, homes=None, update_issue=<function gh_update_issue>, weekly_kwargs=None, open_candidates=None, is_private=None, refresh_page=None)

One scheduled run: `{"spoke": bool, "news": [keys], "issue": url or None}`.

The run is saved to the history only after its report went out (or when there was
nothing to report), with `reported`: what the standing issue currently says, and
`reported_basis` (`corrections`) and `held_reported_basis` (`corrections_held`):
the basis a reported corrections share was counted on. A
[`MIXED_BASIS`](opsward.weekly.html.md#opsward.weekly.MIXED_BASIS) share counts prompts that may be weak, so it reads
low: below a reported resolvable one it is news only when it would be with every such
prompt left out (`_may_reach()`, `_held_may_reach()`), and once the window turns
resolvable the reported mixed share gives way to the current one, news or not.

The share of corrections written back is a guard of the weekly look; it is judged here only
when the config gives `corrections` a threshold.

The stranded rules are listed by name in the standing issue only when its repository is
private (`is_private(repo)`, default [`opsward.candidates.repo_is_private()`](opsward.candidates.html.md#opsward.candidates.repo_is_private)). When a
number is news and `candidates.open_prs` is on, each stranded rule is also opened as an
unmerged PR (`open_candidates(candidates, repo)`, default
[`opsward.candidates.open_candidates()`](opsward.candidates.html.md#opsward.candidates.open_candidates)), after the issue is updated and whatever it
does: the PR URLs are under `"candidates"`, any failure under `"candidates_errors"`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### opsward.scheduled.stranded(homes)

`(count, candidates)` of the stranded rules over `homes`, from one audit.

The count is every fleet-wide, non-stub auto-memory. One that its owner perhaps says already
is in it, with a hint: the audit only matches words, so leaving it out could lose a rule. The
candidates are one [`opsward.candidates.Candidate`](opsward.candidates.html.md#opsward.candidates.Candidate) per name.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### opsward.scheduled.stranded_rules(homes)

Fleet-wide, non-stub auto-memories over `homes`, until each is moved or deleted.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### opsward.scheduled.trips(result, thresholds={'claude_md_before_edit': {'min': 0.5}, 'component_issues': {'min': 0.5}, 'corrections_held': {'min': 0.8}, 'search_before_write': {'min': 0.5}, 'skill_use': {'min': 0.5}, 'stranded_rules': {'max': 5}})

The numbers of `result` (its `numbers` mapping) past their bounds.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Trip`](#opsward.scheduled.Trip)]
