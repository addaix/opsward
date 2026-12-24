# opsward.trend

The weekly look’s numbers, week by week, as far back as the transcripts go.

[`opsward.weekly`](opsward.weekly.html.md#module-opsward.weekly) answers “how are we doing now” over one window. This module answers “is
it getting better”: it computes the same numbers, by the same definitions, for every past week,
says of each whether it is **better, worse, or cannot be told**, and draws the page that shows it.

It reads astern’s metadata-only index (`astern.facts`, an optional dependency, imported
only here), so months of transcripts cost seconds, not a second read of them. Every source is
an argument of [`trend()`](#opsward.trend.trend), so a test or another machine can give its own.

How a past week differs from [`opsward.weekly.weekly()`](opsward.weekly.html.md#opsward.weekly.weekly)’s window:

- a call belongs to the week it was made in, not to the last time its transcript changed, and a
  call repeated in a resumed session’s transcript counts once;
- “skills used” looks back 30 days from the end of the week, and a skill counts as
  installed from the first time a session was shown it to, when it is not installed now, the
  last ([`retired_skills()`](#opsward.trend.retired_skills)), so that retiring skills does not change the past;
- “corrections that held” looks back 30 days too, and has no value while that reaches before the
  first event of the hook’s log;
- a session a program started (`claude -p`) is left out, as [`opsward.weekly.weekly()`](opsward.weekly.html.md#opsward.weekly.weekly) does, but
  for what the weeks cost ([`opsward.trend_cost`](opsward.trend_cost.html.md#module-opsward.trend_cost));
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

| [`VERDICT_WEEKS`](#opsward.trend.VERDICT_WEEKS)       | the last ones that ended, against as many before them.                                                                         |
|----------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| [`VERDICT_T`](#opsward.trend.VERDICT_T)           | A difference is told from week-to-week noise when it is this many standard errors (Student's t at 95% for two groups of four). |
| [`MIN_SHIFT`](#opsward.trend.MIN_SHIFT)           | A share must also move by this much, a count by this share of itself, to be worth a word.                                      |
| [`MIN_CASES`](#opsward.trend.MIN_CASES)           | A week with fewer cases than this gives a share too shaky to draw.                                                             |
| [`MIN_WEEKS`](#opsward.trend.MIN_WEEKS)           | Fewer weeks with a value than this on a side, and nothing is said.                                                             |
| [`SAME_SESSIONS`](#opsward.trend.SAME_SESSIONS)       | How many sessions skill use is also counted at, so that a busier month is not a better one.                                    |
| [`WINDOWED`](#opsward.trend.WINDOWED)            | The numbers whose every point looks back over `USE_DAYS`.                                                                      |
| [`CLOSED_WITHIN`](#opsward.trend.CLOSED_WITHIN)       | older ones had more time to be closed.                                                                                         |
| [`FIRST_SEARCH_AGENTS`](#opsward.trend.FIRST_SEARCH_AGENTS) | the search agents and skills made since then are missing from it, so the old and the new count are both kept.                  |
| [`GLYPHS`](#opsward.trend.GLYPHS)              | a glyph and its word, never a colour alone.                                                                                    |
| [`FIVE`](#opsward.trend.FIVE)                | The five numbers, in order; everything else on the page is context.                                                            |
| [`BESIDE`](#opsward.trend.BESIDE)              | Series drawn in another's chart.                                                                                               |
| [`SOURCES`](#opsward.trend.SOURCES)             | Where a number comes from, as its figure says it.                                                                              |
| [`MAX_LINES`](#opsward.trend.MAX_LINES)           | How many lines one chart can tell apart.                                                                                       |

### Functions

| [`chart`](#opsward.trend.chart)(result, key, \*[, marks])                    | One number over the weeks as an SVG: its own line, the ones beside it, and a labelled rule at each mark (`{"date", "letter"}`) inside its span.                                                                                                                        |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`committed_on`](#opsward.trend.committed_on)(path)                                 | The date a file entered its repository (`""`: not tracked, so taken as always there).                                                                                                                                                                                  |
| [`expected_used`](#opsward.trend.expected_used)(sessions_using, sessions[, drawn])   | How many different skills `drawn` sessions picked at random from `sessions` are expected to use, given how many sessions used each (rarefaction, exact).                                                                                                               |
| [`gh_issue_dates`](#opsward.trend.gh_issue_dates)(\*[, title])                        | The `gh` user's `title` issues: `{created, closed}` (dates, `""` when open).                                                                                                                                                                                           |
| [`gh_weekly_counts`](#opsward.trend.gh_weekly_counts)(weeks, query)                     | How many issues or pull requests `query` finds in each week (`{since}`, `{until}`).                                                                                                                                                                                    |
| [`headline`](#opsward.trend.headline)(result)                                   | The page's title and opening, said from the verdicts of the five numbers: what is better and worse than in the first weeks, then what moved lately.                                                                                                                    |
| [`judge`](#opsward.trend.judge)(series, weeks)                               | Give `series` its two verdicts: the last [`VERDICT_WEEKS`](#opsward.trend.VERDICT_WEEKS) weeks against those just before, and against the first ones known.                                                                                             |
| [`judge_windowed`](#opsward.trend.judge_windowed)(series, weeks, \*[, same])          | [`judge()`](#opsward.trend.judge) for a number whose every point looks back `USE_DAYS` days.                                                                                                                                                    |
| [`load_sources`](#opsward.trend.load_sources)(\*[, db, skills_dirs, issues, ...])   | The default sources: astern's index (main sessions), GitHub, the hook's log, the homes' skills folders.                                                                                                                                                                |
| [`own_packages`](#opsward.trend.own_packages)(given)                                | Package names, from names and files: a line of a file (a `.pth`, say) is a name or the path of a package's folder, whose last part is its name.                                                                                                                        |
| [`refresh_page`](#opsward.trend.refresh_page)(page, folder, \*[, scan, ...])        | Bring the index up to date, compute the trend, write its page and values in `folder`, and publish it.                                                                                                                                                                  |
| [`render_page`](#opsward.trend.render_page)(result, \*[, title, lead, marks, ...]) | The trend as one html page: the verdicts first, one chart per number, the values folded.                                                                                                                                                                               |
| [`retired_skills`](#opsward.trend.retired_skills)(shown, \*, installed[, min_share])  | The skills a home had and has no more, told from the lists sessions were shown (`(project, listing row)`): not `installed`, not shown in the last two weeks, and shown in at least `min_share` of the projects that had a list between their first day and their last. |
| [`trend`](#opsward.trend.trend)(sources, \*[, since, now, is_file, ...])     | The numbers for every week from `since` (default: the first call) to the last week that ended, each with its verdict.                                                                                                                                                  |
| [`verdict`](#opsward.trend.verdict)(before, now, \*, better[, share])          | Whether the weeks `now` differ from the weeks `before` by more than weeks differ among themselves.                                                                                                                                                                     |
| [`week_of`](#opsward.trend.week_of)(ts)                                        | The Monday (UTC, ISO date) of the week `ts` falls in.                                                                                                                                                                                                                  |
| [`weeks_between`](#opsward.trend.weeks_between)(first, last)                         | Every week's Monday from `first`'s to `last`'s.                                                                                                                                                                                                                        |

### Classes

| [`IndexedUsage`](#opsward.trend.IndexedUsage)([db, homes])                        | What every transcript spent, read from astern's index each time it is iterated: a million messages are too many to keep.   |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------|
| [`Series`](#opsward.trend.Series)(key, label, better, points[, cases, ...]) | One number over the weeks: `points` is `{week: value or None}`, `cases` how many things each value was counted over.       |
| [`Sources`](#opsward.trend.Sources)(sessions, listings, issues, events, ...) | Everything [`trend()`](#opsward.trend.trend) reads, already loaded.                                 |
| [`Verdict`](#opsward.trend.Verdict)(word[, before, now, weeks])              | `better`, `worse`, `no change` or `cannot tell`, and the two means it rests on.                                            |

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

Everything [`trend()`](#opsward.trend.trend) reads, already loaded.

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

Give `series` its two verdicts: the last [`VERDICT_WEEKS`](#opsward.trend.VERDICT_WEEKS) weeks against those just
before, and against the first ones known.

* **Return type:**
  [`Series`](#opsward.trend.Series)

### opsward.trend.judge_windowed(series, weeks, `*`, same=None)

[`judge()`](#opsward.trend.judge) for a number whose every point looks back `USE_DAYS` days. Neighbouring
points share most of their days, so weeks are no measure of its noise: the last window is
compared with the last one that shares no day with it, and with the first. `same` is the
number at a fixed number of sessions: when it does not move the same way, the change may be
the number of sessions, and nothing can be told. A count has no known noise over such a window,
so it says which way it went and never that this is better.

* **Return type:**
  [`Series`](#opsward.trend.Series)

### opsward.trend.load_sources(\*, db=None, skills_dirs=None, issues=<function gh_issue_dates>, events=None, homes=None, own=(), leave_out=())

The default sources: astern’s index (main sessions), GitHub, the hook’s log, the homes’
skills folders. `homes` keeps only the sessions and skills of these (default: every one).
`own` are the owner’s packages ([`own_packages()`](#opsward.trend.own_packages)), for the reuse number, which passes over the files under
a folder named in `leave_out`.

* **Return type:**
  [`Sources`](#opsward.trend.Sources)

### opsward.trend.own_packages(given)

Package names, from names and files: a line of a file (a `.pth`, say) is a name or the
path of a package’s folder, whose last part is its name.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### opsward.trend.refresh_page(page, folder, \*, scan=None, sources=<function load_sources>, publish=None, now=None, homes=None, \*\*kwargs)

Bring the index up to date, compute the trend, write its page and values in `folder`,
and publish it. Returns the page’s path.

`page` is the `page` section of the scheduled job’s config, every key optional: `since`
(the first week), `marks`, `notes` and `worry` (see [`render_page()`](#opsward.trend.render_page)), `appendix`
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
([`headline()`](#opsward.trend.headline)).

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
  [`Verdict`](#opsward.trend.Verdict)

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
