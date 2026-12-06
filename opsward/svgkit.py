"""A small kit for self-contained, phone-first SVG infographics, in light and dark.

What a drawing needs when it must render the same as an ``<img>`` in a README, inline in
a page, or opened alone: no script, no ``foreignObject``, no external image, no web font
(an ``<img>`` cannot load one, so the faces are system stacks), a ``<style>`` that themes
itself with ``prefers-color-scheme``, and text wrapped by the program, since SVG does not
wrap. Primitive cards (:mod:`opsward.svgcard`) are drawn with it, and so can any drawing
that should look like the same family (a map of the agents that links to their cards).

- **Colour:** :data:`KIND_COLOURS` (a skill, an agent, a hook, a group always look the
  same) and the neutral :data:`TOKENS`; :func:`style_block` emits them as classes, scoped
  under one root class so two drawings inlined in one page cannot restyle each other.
- **Text:** :func:`text_width` from a measured per-character table
  (``data/char_widths.json``: the widest of the common system faces, measured in a
  browser), :func:`wrap` (no one-word last line, over-long words broken),
  :func:`wrap_path`, :func:`wrap_name`, :func:`fit_size`, and :func:`esc`, which also
  drops the characters XML 1.0 forbids.
- **Marks:** :func:`text`, :func:`caps`, :func:`icon` (Lucide; ``icons=`` adds or overrides
  some), :func:`chips`.
- **Thumbnail:** :func:`thumb`, a square tile (kind icon, kind word, name) in the same
  classes, for lists and link previews where a whole card is too tall.

Nothing here knows about cards. Standard library only.
"""

from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Mapping

# ------------------------------------------------------------------------- type
SANS = (
    "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
)
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"
FONTS = {"sans": SANS, "mono": MONO}
CAPS_TRACK = 0.08  # em of letter-spacing on capitals labels
CODE_EM = 0.92  # `code` spans inside prose are set at this fraction of the prose size
MONO_ADVANCE = 0.602

# ------------------------------------------------------------------------- colour
#: Per kind: (light text/stroke, dark text/stroke, light tint, dark tint). Colour always
#: comes with an icon and a word, never alone.
KIND_COLOURS = {
    "skill": ("#0b6e5f", "#5fd4bf", "#e2f1ed", "#0f2c28"),
    "agent": ("#6537c4", "#b8a3ff", "#eee8fb", "#231b3b"),
    "hook": ("#9a4a05", "#f0b25c", "#fbecd9", "#30220e"),
    "group": ("#334155", "#c3ccd8", "#e8ecf1", "#1e252e"),
}
#: The alert colour, (light text/stroke, dark text/stroke, light tint, dark tint), for the
#: one thing in a drawing that needs attention; with an icon and a word, like a kind.
ALERT = ("#b42318", "#ff8a80", "#fdeceb", "#3a1614")
ON_KIND = ("#ffffff", "#111214")  # text on a solid kind fill, light / dark
KIND_ICON = {"skill": "book-open", "agent": "bot", "hook": "zap", "group": "boxes"}

#: Neutral tokens per theme: ground, text, muted text, hairline, strong line, chip fill,
#: soft fill. Muted text passes 5.4:1 on every fill; ``strong`` is for graphic lines (3:1).
TOKENS = {
    "light": dict(
        bg="#fcfcfb",
        fg="#17181b",
        mut="#5c5d66",
        border="#e3e3e7",
        strong="#8b8c96",
        chip="#ffffff",
        soft="#f1f1f3",
    ),
    "dark": dict(
        bg="#121315",
        fg="#ececef",
        mut="#a3a4ae",
        border="#2b2c31",
        strong="#6e6f7a",
        chip="#191a1d",
        soft="#1c1d21",
    ),
}


def _theme_rules(s: str, t: Mapping, mode: int) -> str:
    rules = [
        f"{s}.card{{fill:{t['bg']};stroke:{t['border']}}}",
        f"{s}.fg{{fill:{t['fg']}}}{s}.mut{{fill:{t['mut']}}}",
        f"{s}.rule{{stroke:{t['border']}}}{s}.rule2{{stroke:{t['strong']}}}",
        f"{s}.chip{{fill:{t['chip']};stroke:{t['border']}}}{s}.soft{{fill:{t['soft']}}}",
        f"{s}.ink{{fill:{t['fg']}}}{s}.onink{{fill:{t['bg']}}}{s}.arrow{{fill:{t['strong']}}}",
        f"{s}.ico.fgs{{stroke:{t['fg']}}}{s}.ico.muts{{stroke:{t['mut']}}}{s}.ico.oninks{{stroke:{t['bg']}}}",
        f"{s}.dashb{{fill:none;stroke:{t['strong']}}}",
        f"{s}.inks{{stroke:{t['fg']}}}{s}.muts{{stroke:{t['mut']}}}{s}.cardf{{fill:{t['bg']}}}",
        f"{s}.alert{{fill:{ALERT[mode]}}}{s}.alerts{{stroke:{ALERT[mode]}}}{s}.alertt{{fill:{ALERT[2 + mode]}}}",
    ]
    for k, v in KIND_COLOURS.items():
        rules.append(
            f"{s}.k-{k}{{fill:{v[mode]}}}{s}.ks-{k}{{stroke:{v[mode]}}}"
            f"{s}.kt-{k}{{fill:{v[2 + mode]}}}{s}.kf-{k}{{fill:{v[mode]}}}"
        )
    rules.append(f"{s}.onk{{fill:{ON_KIND[mode]}}}")
    return "".join(rules)


def style_block(scope: str, *, tokens: Mapping = TOKENS) -> str:
    """The ``<style>`` element: every rule under ``.{scope}``, the root's class.

    >>> '.pc .fg{' in style_block('pc')
    True
    """
    s = f".{scope} "
    return (
        "<style>"
        f"{s}text{{font-family:{SANS}}}{s}.sans{{font-family:{SANS}}}{s}.mono{{font-family:{MONO}}}"
        f"{s}.ico{{fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}}"
        f"{s}.tnum{{font-variant-numeric:tabular-nums}}"
        + _theme_rules(s, tokens["light"], 0)
        + "@media (prefers-color-scheme:dark){"
        + _theme_rules(s, tokens["dark"], 1)
        + "}</style>"
    )


# ------------------------------------------------------------------ measuring text
@lru_cache(maxsize=1)
def _widths() -> dict:
    path = Path(__file__).parent / "data" / "char_widths.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _table(face: str, weight: int) -> dict:
    if face.endswith("-i"):
        return _widths()[face[:-2] + "-italic"]
    return _widths()[
        face + ("" if weight < 600 else "-semibold" if weight < 700 else "-bold")
    ]


def _advance(s: str, size: float, face: str, weight: int) -> float:
    if face == "mono":
        return len(s) * MONO_ADVANCE * size
    t = _table(face, weight)
    return sum(t.get(ch, t["M"] * 0.8) for ch in s) * size


def text_width(text: str, size: float, face: str = "sans", weight: int = 400) -> float:
    """Estimated rendered width; backticked spans count as mono at :data:`CODE_EM`.

    >>> text_width("abc", 10, "mono") == 3 * MONO_ADVANCE * 10
    True
    """
    return sum(
        _advance(seg, size * CODE_EM, "mono", 400)
        if i % 2
        else _advance(seg, size, face, weight)
        for i, seg in enumerate(text.split("`"))
    )


def caps_width(text: str, size: float) -> float:
    return _advance(text.upper(), size, "sans", 700) + len(text) * CAPS_TRACK * size


def _break_word(
    word: str, width: float, size: float, face: str, weight: int
) -> list[str]:
    """Cut a word wider than the column into pieces that fit."""
    pieces, cur = [], ""
    for ch in word:
        if cur and text_width(cur + ch, size, face, weight) > width:
            pieces.append(cur)
            cur = ch
        else:
            cur += ch
    return pieces + [cur]


def _greedy(text: str, width: float, size: float, face: str, weight: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        for piece in (
            _break_word(word, width, size, face, weight)
            if text_width(word, size, face, weight) > width
            else [word]
        ):
            cand = f"{cur} {piece}" if cur else piece
            if cur and text_width(cand, size, face, weight) > width:
                lines.append(cur)
                cur = piece
            else:
                cur = cand
    if cur:
        lines.append(cur)
    out, open_tick = [], False  # keep `code` spans balanced on each line
    for line in lines:
        s = ("`" if open_tick else "") + line
        open_tick = s.count("`") % 2 == 1
        out.append(s + ("`" if open_tick else ""))
    return out


def wrap(
    text: str, width: float, size: float, face: str = "sans", weight: int = 400
) -> list[str]:
    """Greedy word wrap that avoids a one-word last line when a narrower measure can.

    >>> wrap("one two three", 1000, 10)
    ['one two three']
    >>> all(text_width(x, 15) <= 100 for x in wrap("w" * 60, 100, 15))
    True
    """
    lines = _greedy(text, width, size, face, weight)
    if len(lines) > 1 and " " not in lines[-1].strip():
        for k in (0.95, 0.9, 0.85, 0.8, 0.75):
            alt = _greedy(text, width * k, size, face, weight)
            if len(alt) == len(lines) and " " in alt[-1].strip():
                return alt
    return lines


def _wrap_tokens(tokens: Iterable[str], width: float, size: float) -> list[str]:
    lines, cur = [], ""
    for tok in tokens:
        if cur and _advance((cur + tok).rstrip(), size, "mono", 400) > width:
            lines.append(cur.rstrip())
            cur = tok
        else:
            cur += tok
    return lines + ([cur.rstrip()] if cur.strip() else [])


def wrap_path(path: str, width: float, size: float) -> list[str]:
    """Wrap a monospace path list, breaking only after ``/`` or a space."""
    return _wrap_tokens(re.findall(r"[^/ ]*[/ ]?", path), width, size)


def wrap_name(name: str, width: float, size: float) -> list[str]:
    """Wrap a monospace identifier, breaking only after ``_``, ``-``, ``.`` or ``/``.

    >>> wrap_name("prior_art_nudge.py", 103, 13.5)
    ['prior_art_', 'nudge.py']
    """
    return _wrap_tokens(re.findall(r"[^_./-]*[_./-]?", name), width, size)


def fit_size(
    text: str,
    width: float,
    size: float,
    *,
    face: str = "mono",
    weight: int = 700,
    floor: float = 0.6,
    caps: bool = False,
) -> float:
    """The largest size up to ``size`` (down to ``floor`` of it) at which ``text`` fits.

    ``caps=True`` measures it as a :func:`caps` label (bold capitals plus tracking), whose
    width is not ``text_width``'s.

    >>> fit_size("abcdef", 200, 10, caps=True)
    10
    >>> fit_size("abcdef", 20, 10, caps=True) < 10
    True
    """
    w = caps_width(text, size) if caps else text_width(text, size, face, weight)
    return round(size if w <= width else max(size * floor, size * width / w), 1)


# ------------------------------------------------------------------ marks
_NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def esc(s: str) -> str:
    """Escape for XML text or attributes, dropping characters XML 1.0 forbids."""
    return html.escape(_NOT_XML.sub("", s), quote=True)


def rich(s: str) -> str:
    """Text content with `backticked` spans set in mono."""
    return "".join(
        f'<tspan class="mono" font-size="{CODE_EM * 100:.0f}%">{esc(p)}</tspan>'
        if i % 2
        else esc(p)
        for i, p in enumerate(s.split("`"))
    )


def text(
    x, y, s, *, size, cls, weight=400, anchor=None, track=None, italic=False, raw=False
):
    attrs = f' font-weight="{weight}"' if weight != 400 else ""
    attrs += f' text-anchor="{anchor}"' if anchor else ""
    attrs += f' letter-spacing="{track}"' if track else ""
    attrs += ' font-style="italic"' if italic else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}"{attrs} class="{cls}">'
        f"{s if raw else rich(s)}</text>"
    )


def caps(x, y, s, *, size, cls, anchor=None):
    """A capitals label (700, tracked); ``anchor`` is ``start``, ``middle`` or ``end``.

    The tracking is added after every letter, the last one too, so an ``end`` or ``middle``
    anchor is nudged by the trailing space to keep the letters themselves on ``x``.

    >>> 'x="100.0"' in caps(100, 0, "ab", size=10, cls="mut")
    True
    >>> 'x="100.8"' in caps(100, 0, "ab", size=10, cls="mut", anchor="end")
    True
    """
    x += {"end": 1, "middle": 0.5}.get(anchor or "", 0) * CAPS_TRACK * size
    return text(
        x,
        y,
        esc(s.upper()),
        size=size,
        weight=700,
        cls=cls,
        track=f"{CAPS_TRACK}em",
        anchor=anchor,
        raw=True,
    )


#: Lucide icons, 24x24 stroke paths. Lucide is ISC-licensed: Copyright (c) for portions of
#: Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT); all other copyright
#: (c) for Lucide are held by Lucide Contributors 2022. Permission to use, copy, modify,
#: and/or distribute this software for any purpose with or without fee is hereby granted,
#: provided that the above copyright notice and this permission notice appear in all copies.
ICONS = {
    "bot": '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/>',
    "book-open": '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
    "zap": '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>',
    "boxes": '<path d="M2.97 12.92A2 2 0 0 0 2 14.63v3.24a2 2 0 0 0 .97 1.71l3 1.8a2 2 0 0 0 2.06 0L12 19v-5.5l-5-3-4.03 2.42Z"/><path d="m7 16.5-4.74-2.85"/><path d="m7 16.5 5-3"/><path d="M7 16.5v5.17"/><path d="M12 13.5V19l3.97 2.38a2 2 0 0 0 2.06 0l3-1.8a2 2 0 0 0 .97-1.71v-3.24a2 2 0 0 0-.97-1.71L17 10.5l-5 3Z"/><path d="m17 16.5-5-3"/><path d="m17 16.5 4.74-2.85"/><path d="M17 16.5v5.17"/><path d="M7.97 4.42A2 2 0 0 0 7 6.13v4.37l5 3 5-3V6.13a2 2 0 0 0-.97-1.71l-3-1.8a2 2 0 0 0-2.06 0l-3 1.8Z"/><path d="M12 8 7.26 5.15"/><path d="m12 8 4.74-2.85"/><path d="M12 13.5V8"/>',
    "ban": '<circle cx="12" cy="12" r="10"/><path d="M4.929 4.929 19.07 19.071"/>',
    "lock": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "log-in": '<path d="m10 17 5-5-5-5"/><path d="M15 12H3"/><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/>',
    "log-out": '<path d="m16 17 5-5-5-5"/><path d="M21 12H9"/><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>',
    "arrow-up-right": '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>',
    "bell-ring": '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M22 8c0-2.3-.8-4.3-2-6"/><path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/><path d="M4 2C2.8 3.7 2 5.7 2 8"/>',
    "cloud": '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>',
    "download": '<path d="M12 15V3"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/>',
    "laptop": '<path d="M18 5a2 2 0 0 1 2 2v8.526a2 2 0 0 0 .212.897l1.068 2.127a1 1 0 0 1-.9 1.45H3.62a1 1 0 0 1-.9-1.45l1.068-2.127A2 2 0 0 0 4 15.526V7a2 2 0 0 1 2-2z"/><path d="M20.054 15.987H3.946"/>',
    "package": '<path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z"/><path d="M12 22V12"/><path d="m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7"/><path d="m7.5 4.27 9 5.15"/>',
    "scan-face": '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><path d="M9 9h.01"/><path d="M15 9h.01"/>',
    "search": '<path d="m21 21-4.34-4.34"/><circle cx="11" cy="11" r="8"/>',
    "server": '<rect width="20" height="8" x="2" y="2" rx="2" ry="2"/><rect width="20" height="8" x="2" y="14" rx="2" ry="2"/><line x1="6" x2="6.01" y1="6" y2="6"/><line x1="6" x2="6.01" y1="18" y2="18"/>',
    "shield-alert": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
    "signpost": '<path d="M12 13v8"/><path d="M12 3v3"/><path d="M2.354 10.354a1.207 1.207 0 0 1 0-1.708l2.06-2.06A2 2 0 0 1 5.828 6h12.344a2 2 0 0 1 1.414.586l2.06 2.06a1.207 1.207 0 0 1 0 1.708l-2.06 2.06a2 2 0 0 1-1.414.586H5.828a2 2 0 0 1-1.414-.586z"/>',
    "smartphone": '<rect width="14" height="20" x="5" y="2" rx="2" ry="2"/><path d="M12 18h.01"/>',
    "square-check-big": '<path d="M21 10.656V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h12.344"/><path d="m9 11 3 3L22 4"/>',
    "terminal": '<path d="M12 19h8"/><path d="m4 17 6-6-6-6"/>',
    "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "file-text": '<path d="M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z"/><path d="M14 2v5a1 1 0 0 0 1 1h5"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
    "circle-dot": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="1"/>',
    "git-merge": '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9a9 9 0 0 0 9 9"/>',
    "message-square": '<path d="M22 17a2 2 0 0 1-2 2H6.828a2 2 0 0 0-1.414.586l-2.202 2.202A.71.71 0 0 1 2 21.286V5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2z"/>',
    "droplet": '<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z"/>',
    "refresh-cw": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
    "list-checks": '<path d="M13 5h8"/><path d="M13 12h8"/><path d="M13 19h8"/><path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/>',
    "calendar": '<path d="M8 2v3"/><path d="M16 2v3"/><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/>',
}


def icon(
    name: str,
    x: float,
    y: float,
    size: float,
    cls: str,
    *,
    icons: Mapping[str, str] | None = None,
) -> str:
    """A 24x24 stroke icon drawn at ``size``; ``icons`` (name to inner SVG) is merged over :data:`ICONS`.

    >>> '<circle' in icon("clock", 0, 0, 24, "muts")
    True
    >>> icon("mine", 0, 0, 24, "muts", icons={"mine": "<path d='M0 0'/>"}).count("<path")
    1
    >>> icon("nope", 0, 0, 24, "muts")
    Traceback (most recent call last):
    ...
    KeyError: "no icon 'nope'; pass icons={'nope': '<path .../>'} or use one of ICONS"
    """
    known = {**ICONS, **icons} if icons else ICONS
    if name not in known:
        raise KeyError(
            f"no icon {name!r}; pass icons={{{name!r}: '<path .../>'}} or use one of ICONS"
        )
    return (
        f'<g class="ico {cls}" transform="translate({x:.1f} {y:.1f}) '
        f'scale({size / 24:.4f})">{known[name]}</g>'
    )


def chips(
    items,
    x0,
    y0,
    width,
    *,
    size=15,
    note_size=13,
    h=28,
    gap=6,
    pad=10,
    face="mono",
    center=False,
):
    """Chips laid left to right, wrapping; an item is a name or ``{name, note}``.

    Returns (elements, bottom y, the width of each row). A name with a space is set in
    sans; a note follows it in muted sans.
    """
    rows, cur, cur_w = [], [], 0.0
    for it in items:
        name, note = (it, None) if isinstance(it, str) else (it["name"], it.get("note"))
        f = "sans" if " " in name else face
        w = text_width(name, size, f) + 2 * pad
        w += text_width(" " + note, note_size, "sans") if note else 0
        w = min(w, width)
        if cur and cur_w + gap + w > width:
            rows.append((cur, cur_w))
            cur, cur_w = [], 0.0
        cur.append((name, note, f, w))
        cur_w += (gap if cur_w else 0) + w
    if cur:
        rows.append((cur, cur_w))
    els, y = [], y0
    for row, rw in rows:
        x = x0 + ((width - rw) / 2 if center else 0)
        for name, note, f, w in row:
            els.append(
                f'<rect class="chip" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" '
                f'height="{h}" rx="{h / 2 if center else 6}" stroke-width="1"/>'
            )
            t = f'<tspan class="{f} fg">{esc(name)}</tspan>'
            if note:
                t += f'<tspan class="sans mut" font-size="{note_size}"> {esc(note)}</tspan>'
            els.append(
                f'<text x="{x + pad:.1f}" y="{y + h / 2 + size * 0.35:.1f}" '
                f'font-size="{size}">{t}</text>'
            )
            x += w + gap
        y += h + gap
    return els, y - gap, [rw for _, rw in rows]


# ------------------------------------------------------------------ thumbnail
def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]", "-", str(name).lower())


def thumb(
    name: str,
    kind: str,
    *,
    parts: Iterable[str] = (),
    size: int = 120,
    scope: str = "pc",
) -> str:
    """A square thumbnail: a kind-tinted tile with the kind's icon and word, and the name.

    Same style classes as a card (``scope`` is the root class, default ``pc``), so it
    themes with ``prefers-color-scheme`` and sits beside a full card without restyling
    it. ``parts`` (a group's member kinds) draws the group's stripe in their colours.
    The viewBox is ``0 0 size size``; the name is wrapped to at most three lines and the
    last is cut with an ellipsis when it still does not fit.

    >>> t = thumb("demo", "skill")
    >>> 'viewBox="0 0 120 120"' in t and 'class="mono fg"' in t
    True
    """
    if kind not in KIND_ICON:
        raise KeyError(f"no kind {kind!r}; use one of {sorted(KIND_ICON)}")
    pad, r = size * 0.1, size * 0.12
    inner = size - 2 * pad
    label = max(10.0, size * 0.1)
    face = max(12.0, size * 0.14)
    ids = f"{scope}-thumb-{_slug(name)}"
    body = [
        icon(KIND_ICON[kind], pad, pad, size * 0.18, f"ks-{kind}"),
        caps(
            pad + size * 0.18 + 6,
            pad + size * 0.18 * 0.72,
            kind,
            size=label,
            cls=f"sans k-{kind}",
        ),
    ]
    lines = wrap_name(name, inner, face)
    if len(lines) > 3:
        lines = lines[:3]
        lines[-1] = lines[-1].rstrip("-_./ ") + "…"
    y = size - pad - (len(lines) - 1) * face * 1.2
    body += [
        text(
            pad,
            y + i * face * 1.2,
            esc(ln),
            size=face,
            weight=700,
            cls="mono fg",
            raw=True,
        )
        for i, ln in enumerate(lines)
    ]
    stripe = ""
    kinds = list(parts)
    if kinds:
        seg = size / len(kinds)
        stripe = "".join(
            f'<rect class="kf-{k}" x="{i * seg:.1f}" y="0" width="{seg + 0.5:.1f}" height="4"/>'
            for i, k in enumerate(kinds)
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" class="{scope}" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img" aria-labelledby="{ids}-t">'
        f'<title id="{ids}-t">{esc(name)} ({esc(kind)})</title>'
        f"{style_block(scope)}"
        f'<clipPath id="{ids}-c"><rect x="0.5" y="0.5" width="{size - 1}" height="{size - 1}" rx="{r:.0f}"/></clipPath>'
        f'<g clip-path="url(#{ids}-c)"><rect class="kt-{kind}" x="0" y="0" width="{size}" height="{size}"/>{stripe}</g>'
        f'<rect class="rule" x="0.5" y="0.5" width="{size - 1}" height="{size - 1}" rx="{r:.0f}" fill="none" stroke-width="1"/>'
        + "".join(body)
        + "</svg>\n"
    )
