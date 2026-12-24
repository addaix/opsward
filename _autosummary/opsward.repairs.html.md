# opsward.repairs

How much of the merged work had to be repaired: read from the history of local checkouts.

Counting merged pull requests rewards splitting work, and hardly any title says “revert”. This
module asks the history instead: a merged pull request **was repaired** when a file it changed was
changed again within `WITHIN_DAYS` days by another one that says it fixes something.

[`repairs()`](#opsward.repairs.repairs) gives the pairs, for reading them; [`repair_rate()`](#opsward.repairs.repair_rate) the share per week over a
list of repositories. Everything comes from `git log`, so it costs no GitHub quota, and a
checkout is only read.

What counts, and what does not:

- a *merged pull request* is a commit on the default branch’s first-parent line whose subject ends in
  `(#12)`, or a `Merge pull request #12` commit. One merged by rebasing leaves no such trace and is
  not counted; a direct commit whose subject ends in an issue’s number is;
- it *says it fixes something* when the type of its title does (`fix:`), or a word of a title that has
  no type ([`FIX_TITLE`](#opsward.repairs.FIX_TITLE)), or one of its commits is a `fix:`. “Fixes #12” in a body only closes an
  issue, and a looser word in one commit of many says little: neither counts;
- a file that many pull requests change (a changelog, a version, a lock file) links nothing: it is left
  out by name (`ROUTINE_FILES`) and by how often it is changed (`common_share`);
- a file that was renamed in between is another file.

**A checkout knows only what it last fetched.** A week is read from a checkout only when its default
branch was fetched after the days a repair may take ([`known_until()`](#opsward.repairs.known_until)), so an old one gives fewer
cases, not a good share, but for three odd cases it names. Fetch the checkouts first.

**It is not on the trend page, because most of what it flags is not a repair.** A file changed again
by a fix is no proof that the first change was wrong: the fix is often about something else in the same
file. In December 2026 one reader read 20 flagged pairs drawn at random, and 4 were true repairs. The
rule was made stricter since and still flags 16 of them, the 4 true ones included: 10% to 49% of the
pairs that both rules flag in those repositories, at 95%. Of 20 other pairs, whose fix also replaced a line the first one
wrote, 7 were (18% to 57%): too few to say that this second rule is better. Read the pairs ([`repairs()`](#opsward.repairs.repairs)) for
what they are, and do not read the share as a rate of failure.

```pycon
>>> says_fix("fix(cli): the exit code"), says_fix("Fixing the clock"), says_fix("feat: a fixed prefix")
(True, True, False)
>>> says_fix("feat: a page", "* feat: a page\n* fix: its title"), says_fix("feat: x", "Fixes #12")
(True, False)
```

### Module Attributes

| [`COMMON_SHARE`](#opsward.repairs.COMMON_SHARE)   | A file changed by more than this share of a repository's pull requests links nothing.   |
|-----------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| [`COMMON_FROM`](#opsward.repairs.COMMON_FROM)    | in a young one every file is changed often.                                             |
| [`FIX_TITLE`](#opsward.repairs.FIX_TITLE)      | What says "fix" in a title that has no conventional type.                               |

### Functions

| [`known_until`](#opsward.repairs.known_until)(repo)                             | Up to when a checkout knows what was merged.                                                                                                                                     |
|------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`merged_prs`](#opsward.repairs.merged_prs)(repo, \*[, since, branch])         | The pull requests merged into `branch` (default: the remote's default branch as last fetched, else `HEAD`), oldest first; from the day `since` on, when it is given.             |
| [`repair_rate`](#opsward.repairs.repair_rate)(repos, \*, since[, now, ...])     | The share of each week's merged pull requests that were repaired, over `repos`, as a [`opsward.trend.Series`](opsward.trend.html.md#opsward.trend.Series). |
| [`repairs`](#opsward.repairs.repairs)(prs, \*[, within_days, common_share]) | Each pull request of one repository that was repaired, with the first one that did it.                                                                                           |
| [`says_fix`](#opsward.repairs.says_fix)(title[, commits])                    | Whether a pull request's title, or one of its commits, says that it fixes something.                                                                                             |

### Classes

| [`MergedPR`](#opsward.repairs.MergedPR)(repo, number, commit, at, title, ...)   | One merged pull request, as the history shows it.           |
|---------------------------------------------------------------------------------------------------|-------------------------------------------------------------|
| [`Repair`](#opsward.repairs.Repair)(first, fix, files)                        | `first` was repaired by `fix`, which changed `files` again. |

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MergedPR`](#opsward.repairs.MergedPR)]

### opsward.repairs.repair_rate(repos, \*, since, now=None, within_days=14, common_share=0.2, on_error=<function \_warn>)

The share of each week’s merged pull requests that were repaired, over `repos`, as a
[`opsward.trend.Series`](opsward.trend.html.md#opsward.trend.Series). A week has a value once `within_days` have passed since its
end, and when it has enough of them ([`opsward.trend.MIN_CASES`](opsward.trend.html.md#opsward.trend.MIN_CASES)).

A checkout counts in a week only when it knows of the repairs that week could have
([`known_until()`](#opsward.repairs.known_until)). A pull request found in several checkouts counts once. A folder that git
cannot read is left out and given to `on_error` (default: a warning).

### opsward.repairs.repairs(prs, `*`, within_days=14, common_share=0.2)

Each pull request of one repository that was repaired, with the first one that did it.
`prs` are in the order they were merged, which their times may not quite follow.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Repair`](#opsward.repairs.Repair)]

### opsward.repairs.says_fix(title, commits='')

Whether a pull request’s title, or one of its commits, says that it fixes something.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
