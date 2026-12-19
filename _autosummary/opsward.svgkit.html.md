# opsward.svgkit

A small kit for self-contained, phone-first SVG infographics, in light and dark.

What a drawing needs when it must render the same as an `<img>` in a README, inline in
a page, or opened alone: no script, no `foreignObject`, no external image, no web font
(an `<img>` cannot load one, so the faces are system stacks), a `<style>` that themes
itself with `prefers-color-scheme`, and text wrapped by the program, since SVG does not
wrap. Primitive cards ([`opsward.svgcard`](opsward.svgcard.html.md#module-opsward.svgcard)) are drawn with it, and so can any drawing
that should look like the same family (a map of the agents that links to their cards).

- **Colour:** [`KIND_COLOURS`](#opsward.svgkit.KIND_COLOURS) (a skill, an agent, a hook, a group always look the
  same), [`ALERT`](#opsward.svgkit.ALERT), and svgtype’s neutral `TOKENS`; [`style_block()`](#opsward.svgkit.style_block) emits
  them as classes through `svgtype.style_block()`: scoped under one root class so two
  drawings inlined in one page cannot restyle each other, each colour
  `var(--opsward-<token>, #hex)`, dark by `prefers-color-scheme` or `data-theme`.
- **Text:** measuring and wrapping come from svgtype ([`text_width()`](#opsward.svgkit.text_width), [`wrap()`](#opsward.svgkit.wrap),
  [`wrap_path()`](#opsward.svgkit.wrap_path), [`wrap_name()`](#opsward.svgkit.wrap_name), [`fit_size()`](#opsward.svgkit.fit_size), [`esc()`](#opsward.svgkit.esc)), re-exported here.
- **Marks:** `text()`, [`caps()`](#opsward.svgkit.caps), [`icon()`](#opsward.svgkit.icon) (Lucide; `icons=` adds or overrides
  some), [`chips()`](#opsward.svgkit.chips).
- **Thumbnail:** [`thumb()`](#opsward.svgkit.thumb), a square tile (kind icon, kind word, name) in the same
  classes, for lists and link previews where a whole card is too tall.

Nothing here knows about cards. Standard library and svgtype only (addaix/opsward#113).

### Module Attributes

| [`KIND_COLOURS`](#opsward.svgkit.KIND_COLOURS)   | (light text/stroke, dark text/stroke, light tint, dark tint).                                                                                                              |
|-----------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`ALERT`](#opsward.svgkit.ALERT)          | The alert colour, (light text/stroke, dark text/stroke, light tint, dark tint), for the one thing in a drawing that needs attention; with an icon and a word, like a kind. |
| [`VAR_PREFIX`](#opsward.svgkit.VAR_PREFIX)     | Custom properties are named `--opsward-<token>`, so a page that inlines a card can theme it on purpose without its own `--bg` restyling the card by accident.              |
| [`ICONS`](#opsward.svgkit.ICONS)          | Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT); all other copyright (c) for Lucide are held by Lucide Contributors 2022.   |

### Functions

| [`caps`](#opsward.svgkit.caps)(x, y, s, \*, size, cls[, anchor])       | A capitals label (700, tracked); `anchor` is `start`, `middle` or `end`.                                                                |
|-----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| [`caps_width`](#opsward.svgkit.caps_width)(text, size)                       | Width of `text` set as a capitals label: bold capitals tracked by `CAPS_TRACK`.                                                         |
| [`chips`](#opsward.svgkit.chips)(items, x0, y0, width, \*[, size, ...]) | Chips laid left to right, wrapping; an item is a name or `{name, note}`.                                                                |
| [`esc`](#opsward.svgkit.esc)(s)                                       | Escape for XML text or attributes, dropping characters XML 1.0 forbids.                                                                 |
| [`fit_size`](#opsward.svgkit.fit_size)(text, width, size, \*[, face, ...]) | The largest size up to `size` (down to `floor` of it) at which `text` fits.                                                             |
| [`icon`](#opsward.svgkit.icon)(name, x, y, size, cls, \*[, icons])     | A 24x24 stroke icon drawn at `size`; `icons` (name to inner SVG) is merged over [`ICONS`](#opsward.svgkit.ICONS). |
| [`rich`](#opsward.svgkit.rich)(s)                                      | Text content with `backticked` spans set in mono.                                                                                       |
| [`style_block`](#opsward.svgkit.style_block)(scope, \*[, tokens])             | The `<style>` element: every rule under `.{scope}`, the root's class.                                                                   |
| `text`(x, y, s, \*, size, cls[, weight, ...])                                                 |                                                                                                                                         |
| [`text_width`](#opsward.svgkit.text_width)(text, size[, face, weight])       | Estimated rendered width; backticked spans count as mono at `CODE_EM`.                                                                  |
| [`thumb`](#opsward.svgkit.thumb)(name, kind, \*[, parts, size, scope])  | A square thumbnail: a kind-tinted tile with the kind's icon and word, and the name.                                                     |
| [`wrap`](#opsward.svgkit.wrap)(text, width, size[, face, weight])      | Greedy word wrap that avoids a one-word last line when a narrower measure can.                                                          |
| [`wrap_name`](#opsward.svgkit.wrap_name)(name, width, size)                 | Wrap a monospace identifier, breaking only after `_`, `-`, `.` or `/`.                                                                  |
| [`wrap_path`](#opsward.svgkit.wrap_path)(path, width, size)                 | Wrap a monospace path list, breaking only after `/` or a space.                                                                         |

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

`caps=True` measures it as a capitals label ([`caps_width()`](#opsward.svgkit.caps_width)), whose width is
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

A 24x24 stroke icon drawn at `size`; `icons` (name to inner SVG) is merged over [`ICONS`](#opsward.svgkit.ICONS).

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
