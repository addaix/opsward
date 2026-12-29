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
four digits (`0007-x.md`, `ADR-007-x.md`). [`opsward.decisions.check_decisions()`](opsward.decisions.html.md#opsward.decisions.check_decisions) is the
wider, heuristic look that `maintain` takes.

### Module Attributes

| [`FOLDERS`](#opsward.decision_check.FOLDERS)         | Folder names that hold decision records.                                        |
|------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`EXAMPLE_FOLDERS`](#opsward.decision_check.EXAMPLE_FOLDERS) | Folders whose records and references are examples, not the repository's own.    |
| [`CODE_SUFFIXES`](#opsward.decision_check.CODE_SUFFIXES)   | Files read for references to a record.                                          |
| [`MAX_BYTES`](#opsward.decision_check.MAX_BYTES)       | A larger file, or a longer line, is generated or data; reading it buys nothing. |
| [`HEAD_LINES`](#opsward.decision_check.HEAD_LINES)      | the status part, not the discussion further down.                               |

### Functions

| [`check`](#opsward.decision_check.check)(root)                                    | The findings for the git repository at *root*; `ValueError` when git cannot read it.       |
|-------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------|
| [`check_texts`](#opsward.decision_check.check_texts)(texts, \*, names[, was_here, ...]) | The findings for *texts* (path to content), given every tracked name.                      |
| [`record_id`](#opsward.decision_check.record_id)(path)                                | The id of the decision record at *path*, without leading zeros; `None` for any other file. |

### Classes

| [`Finding`](#opsward.decision_check.Finding)(path, line, problem[, fails])   | One broken link: where, what, and whether a build should fail on it.   |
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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Finding`](#opsward.decision_check.Finding)]

### opsward.decision_check.check_texts(texts, \*, names, was_here=<function \_nothing>, is_ignored=<function \_nothing>)

The findings for *texts* (path to content), given every tracked name.

*was_here* says whether a path was ever tracked, *is_ignored* whether git ignores it.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Finding`](#opsward.decision_check.Finding)]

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
