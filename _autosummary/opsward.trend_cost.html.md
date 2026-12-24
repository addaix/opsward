# opsward.trend_cost

What the weeks cost in tokens and what set the work off: context for [`opsward.trend`](opsward.trend.html.md#module-opsward.trend).

None of these series has a good side. They explain the numbers of the page, they do not score it,
and each says what can mislead in it (`Series.misleads`, shown under its figure):

- **token units** of a week: its tokens weighted by [`WEIGHTS`](#opsward.trend_cost.WEIGHTS), what each kind costs beside
  a new input token. The unit is comparable within one model, not across models;
- the share of those units **by model family** and **by effort**;
- in main sessions, the share **set off by** the person, a finished background task, another
  session or a schedule: the units spent after each message, until the next one;
- **the longest run of messages from other sessions** with no person in between.

The rows come from astern’s index (`messages` and `prompts` of `astern.facts`), one
[`Usage`](#opsward.trend_cost.Usage) per transcript, subagents included. A resumed session’s transcript repeats the
messages of the one it goes on from, so a message id counts once, where it is met first.

```pycon
>>> units([ "", "", "", "", 100, 20, 1000, 10])  # input, cache write, cache read, output
275.0
>>> model_family("claude-opus-4-8"), model_family("claude-3-5-sonnet-20241022"), model_family("")
('Opus', 'Sonnet', 'Not recorded')
```

### Module Attributes

| [`WEIGHTS`](#opsward.trend_cost.WEIGHTS)        | What a token of each kind costs beside a new input token.                                   |
|-----------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| [`SECTION`](#opsward.trend_cost.SECTION)        | The section of the page these series are drawn under.                                       |
| [`MAX_NAMED`](#opsward.trend_cost.MAX_NAMED)      | How many values of a share (families, efforts) are named; the others are one line, "Other". |
| [`SET_OFF`](#opsward.trend_cost.SET_OFF)        | Who set work off, by astern's word for the writer of a message.                             |
| [`GO_ON`](#opsward.trend_cost.GO_ON)          | what follows still belongs to the message before.                                           |
| [`MAYBE_A_PERSON`](#opsward.trend_cost.MAYBE_A_PERSON) | Writers after whom nobody can say that no person came in between.                           |

### Functions

| [`cost_series`](#opsward.trend_cost.cost_series)(usage, weeks, \*[, weights])   | The series of this module, for each of `weeks`.                                |
|---------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| [`model_family`](#opsward.trend_cost.model_family)(model)                        | The family of a model id, whoever serves it; the id itself when it names none. |
| [`units`](#opsward.trend_cost.units)(message[, weights])                  | The tokens of one `messages` row, weighted.                                    |

### Classes

| [`Usage`](#opsward.trend_cost.Usage)([messages, prompts, main, headless, ...])   | What one transcript spent: astern's `messages` rows (`[time, id, model, effort, input, cache write, cache read, output, cache write kept an hour]`) and `prompts` rows (`[time, id, writer, characters]`).   |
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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Series`](opsward.trend.html.md#opsward.trend.Series)]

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
