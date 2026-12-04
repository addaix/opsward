"""Draw a primitive card as one self-contained SVG: phone-first, light and dark.

The card is drawn 420 units wide and sized by ``viewBox`` only, so it scales to any
column. It carries its own ``<style>`` with a ``prefers-color-scheme: dark`` block, uses
system font stacks only (an SVG shown as an ``<img>`` cannot load fonts), and has no
script, no ``foreignObject`` and no external image: it renders the same inlined in a page,
as an ``<img>`` in a README on any Git host, or opened alone.

Text is wrapped here, from a per-character width table (``data/char_widths.json``: the
widest of the common system faces, measured in a browser), so every block fits its
column on every device. The composition, top to bottom: a header tinted in the kind's
colour (kind, name, tagline); a group's parts as tiles; *how it fits* (what calls it, a
funnel into the name, what it hands off to); what fires it; its steps as numbered nodes
on a line; what it reads and returns; what it does not do; where it lives.

The look is a *style* (:data:`STYLES`): ``fieldcard`` (system sans, quiet greys, a
kind-tinted header) is the default; ``specimen`` (warm paper, serif prose, numerals) is
the alternative. Other drawings that should look like the same family (a map of the
fleet that links to cards) import :data:`TOKENS`, :data:`KIND_COLOURS` and
:func:`style_block` rather than copy them.
"""

from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Mapping, Sequence

# ------------------------------------------------------------------ geometry and type
#: The drawn width, the outer margin and the content width, in SVG units.
W, PAD = 420, 20
CW = W - 2 * PAD
RADIUS = 14
FUNNEL_BAND = 40
LABEL = 12  # capitals section labels
CAPS_TRACK = 0.08  # em of letter-spacing on capitals labels
CODE_EM = 0.92  # `code` spans inside prose are set at this fraction of the prose size
MONO_ADVANCE = 0.602

SANS = "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"
SERIF = "ui-serif, 'Iowan Old Style', Charter, Georgia, 'Noto Serif', serif"
FONTS = {"sans": SANS, "mono": MONO, "serif": SERIF}

# ------------------------------------------------------------------------- colour
#: Per kind: (light text/stroke, dark text/stroke, light tint, dark tint). A kind looks
#: the same on every card and in every drawing of the family; colour always comes with
#: an icon and a word.
KIND_COLOURS = {
    "skill": ("#0b6e5f", "#5fd4bf", "#e2f1ed", "#0f2c28"),
    "agent": ("#6537c4", "#b8a3ff", "#eee8fb", "#231b3b"),
    "hook": ("#9a4a05", "#f0b25c", "#fbecd9", "#30220e"),
    "group": ("#334155", "#c3ccd8", "#e8ecf1", "#1e252e"),
}
ON_KIND = ("#ffffff", "#111214")  # text on a solid kind fill, light / dark
#: The class names a drawing uses for a kind: text fill, stroke, tint fill, solid fill.
KIND_CLASSES = {"text": "k-{kind}", "stroke": "ks-{kind}", "tint": "kt-{kind}",
                "fill": "kf-{kind}", "on_fill": "onk"}

#: Neutral tokens per look and theme.
TOKENS = {
    "fieldcard": {
        "light": dict(bg="#fcfcfb", fg="#17181b", mut="#5c5d66", border="#e3e3e7",
                      strong="#b7b8c0", chip="#ffffff", soft="#f1f1f3"),
        "dark": dict(bg="#121315", fg="#ececef", mut="#a3a4ae", border="#2b2c31",
                     strong="#4b4c55", chip="#191a1d", soft="#1c1d21"),
    },
    "specimen": {
        "light": dict(bg="#faf6ee", fg="#1c1a17", mut="#665e52", border="#ddd4c2",
                      strong="#b3a892", chip="#fffdf8", soft="#f1ebdf"),
        "dark": dict(bg="#181613", fg="#ece6da", mut="#aba191", border="#38322a",
                     strong="#5a5246", chip="#211e19", soft="#24201b"),
    },
}

#: A look: its tokens, its prose face, and its type scale.
STYLES = {
    "fieldcard": dict(face="sans", name=26, tagline=17, tagline_lh=24, tagline_italic=False,
                      body=15.5, body_lh=21, detail=14.5, detail_lh=20, step=16,
                      role=14, role_lh=19, header="band", steps="nodes", pill="kind"),
    "specimen": dict(face="serif", name=28, tagline=19, tagline_lh=26, tagline_italic=True,
                     body=16, body_lh=22, detail=15, detail_lh=21, step=17,
                     role=14.5, role_lh=19, header="rule", steps="numerals", pill="ink"),
}
DEFAULT_STYLE = "fieldcard"


def _kind_css(mode: int) -> str:
    out = [
        f".k-{k}{{fill:{v[mode]}}}.ks-{k}{{stroke:{v[mode]}}}"
        f".kt-{k}{{fill:{v[2 + mode]}}}.kf-{k}{{fill:{v[mode]}}}"
        for k, v in KIND_COLOURS.items()
    ]
    return "".join(out) + f".onk{{fill:{ON_KIND[mode]}}}"


def style_block(style: str = DEFAULT_STYLE) -> str:
    """The ``<style>`` element of a look: light, then a ``prefers-color-scheme`` dark."""

    def block(t: Mapping, mode: int) -> str:
        return (
            f".card{{fill:{t['bg']};stroke:{t['border']}}}"
            f".fg{{fill:{t['fg']}}}.mut{{fill:{t['mut']}}}"
            f".rule{{stroke:{t['border']}}}.rule2{{stroke:{t['strong']}}}"
            f".chip{{fill:{t['chip']};stroke:{t['border']}}}.soft{{fill:{t['soft']}}}"
            f".ink{{fill:{t['fg']}}}.onink{{fill:{t['bg']}}}"
            f".ico.fgs{{stroke:{t['fg']}}}.ico.muts{{stroke:{t['mut']}}}"
            + _kind_css(mode)
        )

    tok, face = TOKENS[style], FONTS[STYLES[style]["face"]]
    return (
        "<style>"
        f"text{{font-family:{face}}}.sans{{font-family:{SANS}}}"
        f".mono{{font-family:{MONO}}}.serif{{font-family:{SERIF}}}"
        ".ico{fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}"
        + block(tok["light"], 0)
        + "@media (prefers-color-scheme:dark){"
        + block(tok["dark"], 1)
        + "}</style>"
    )


# ------------------------------------------------------------------ measuring text
@lru_cache(maxsize=1)
def _widths() -> dict:
    path = Path(__file__).parent / "data" / "char_widths.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _table(face: str, weight: int) -> dict:
    base, italic = face.replace("-i", ""), face.endswith("-i")
    if italic:
        return _widths()[f"{base}-italic"]
    suffix = "" if weight < 600 else "-semibold" if weight < 700 else "-bold"
    return _widths()[base + suffix]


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
        _advance(seg, size * CODE_EM, "mono", 400) if i % 2 else _advance(seg, size, face, weight)
        for i, seg in enumerate(text.split("`"))
    )


def caps_width(text: str, size: float) -> float:
    return _advance(text.upper(), size, "sans", 700) + len(text) * CAPS_TRACK * size


def _greedy(text: str, width: float, size: float, face: str, weight: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split(" "):
        cand = f"{cur} {word}" if cur else word
        if cur and text_width(cand, size, face, weight) > width:
            lines.append(cur)
            cur = word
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


def wrap(text: str, width: float, size: float, face: str = "sans", weight: int = 400) -> list[str]:
    """Greedy word wrap, avoiding a one-word last line when a narrower measure can.

    >>> wrap("one two three", 1000, 10)
    ['one two three']
    """
    lines = _greedy(text, width, size, face, weight)
    if len(lines) > 1 and " " not in lines[-1].strip():
        for k in (0.95, 0.9, 0.85, 0.8, 0.75):
            alt = _greedy(text, width * k, size, face, weight)
            if len(alt) == len(lines) and " " in alt[-1].strip():
                return alt
    return lines


def wrap_path(path: str, width: float, size: float) -> list[str]:
    """Wrap a monospace path list, breaking only after ``/`` or a space."""
    lines, cur = [], ""
    for tok in re.findall(r"[^/ ]*[/ ]?", path):
        if cur and _advance(cur + tok.rstrip(), size, "mono", 400) > width:
            lines.append(cur.rstrip())
            cur = tok
        else:
            cur += tok
    return lines + ([cur.rstrip()] if cur.strip() else [])


# ------------------------------------------------------------------ SVG elements
def _esc(s: str) -> str:
    return html.escape(s, quote=True)


def _rich(s: str) -> str:
    return "".join(
        f'<tspan class="mono" font-size="{CODE_EM * 100:.0f}%">{_esc(p)}</tspan>' if i % 2 else _esc(p)
        for i, p in enumerate(s.split("`"))
    )


def _text(x, y, s, *, size, cls, weight=400, anchor=None, track=None, italic=False, raw=False):
    attrs = f' font-weight="{weight}"' if weight != 400 else ""
    attrs += f' text-anchor="{anchor}"' if anchor else ""
    attrs += f' letter-spacing="{track}"' if track else ""
    attrs += ' font-style="italic"' if italic else ""
    body = s if raw else _rich(s)
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}"{attrs} class="{cls}">{body}</text>'


def _caps(x, y, s, *, size, cls):
    return _text(x, y, _esc(s.upper()), size=size, weight=700, cls=cls,
                 track=f"{CAPS_TRACK}em", raw=True)


#: Lucide icons (ISC licence), 24x24 stroke paths.
ICONS = {
    "bot": '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/>',
    "book-open": '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
    "zap": '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>',
    "boxes": '<path d="M2.97 12.92A2 2 0 0 0 2 14.63v3.24a2 2 0 0 0 .97 1.71l3 1.8a2 2 0 0 0 2.06 0L12 19v-5.5l-5-3-4.03 2.42Z"/><path d="m7 16.5-4.74-2.85"/><path d="m7 16.5 5-3"/><path d="M7 16.5v5.17"/><path d="M12 13.5V19l3.97 2.38a2 2 0 0 0 2.06 0l3-1.8a2 2 0 0 0 .97-1.71v-3.24a2 2 0 0 0-.97-1.71L17 10.5l-5 3Z"/><path d="m17 16.5-5-3"/><path d="m17 16.5 4.74-2.85"/><path d="M17 16.5v5.17"/><path d="M7.97 4.42A2 2 0 0 0 7 6.13v4.37l5 3 5-3V6.13a2 2 0 0 0-.97-1.71l-3-1.8a2 2 0 0 0-2.06 0l-3 1.8Z"/><path d="M12 8 7.26 5.15"/><path d="m12 8 4.74-2.85"/><path d="M12 13.5V8"/>',
    "ban": '<circle cx="12" cy="12" r="10"/><path d="M4.929 4.929 19.07 19.071"/>',
    "lock": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "log-in": '<path d="m10 17 5-5-5-5"/><path d="M15 12H3"/><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/>',
    "log-out": '<path d="m16 17 5-5-5-5"/><path d="M21 12H9"/><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>',
}
KIND_ICON = {"skill": "book-open", "agent": "bot", "hook": "zap", "group": "boxes"}


def icon(name: str, x: float, y: float, size: float, cls: str) -> str:
    return (f'<g class="ico {cls}" transform="translate({x:.1f} {y:.1f}) '
            f'scale({size / 24:.4f})">{ICONS[name]}</g>')


def _chips(items, x0, y0, width, *, size=13, h=26, gap=6, pad=9, face="mono", center=False):
    """Chips laid left to right, wrapping. Returns (elements, bottom y, row widths)."""
    rows, cur, cur_w = [], [], 0.0
    for it in items:
        name, note = (it, None) if isinstance(it, str) else (it["name"], it.get("note"))
        f = "sans" if " " in name else face
        w = text_width(name, size, f) + 2 * pad
        w += text_width(" " + note, size - 0.5, "sans") if note else 0
        w = min(w, width)
        if cur and cur_w + gap + w > width:
            rows.append((cur, cur_w))
            cur, cur_w = [], 0.0
        cur.append((name, note, f, w))
        cur_w += (gap if cur_w else 0) + w
    if cur:
        rows.append((cur, cur_w))
    els, y = [], y0
    for chips, rw in rows:
        x = x0 + ((width - rw) / 2 if center else 0)
        for name, note, f, w in chips:
            els.append(f'<rect class="chip" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" '
                       f'height="{h}" rx="{h / 2 if center else 6}" stroke-width="1"/>')
            t = f'<tspan class="{f} fg">{_esc(name)}</tspan>'
            if note:
                t += f'<tspan class="sans mut" font-size="{size - 0.5}"> {_esc(note)}</tspan>'
            els.append(f'<text x="{x + pad:.1f}" y="{y + h / 2 + size * 0.35:.1f}" '
                       f'font-size="{size}">{t}</text>')
            x += w + gap
        y += h + gap
    return els, y - gap, [rw for _, rw in rows]


def _rule_label(els, y, label):
    els.append(_caps(PAD, y, label, size=LABEL, cls="sans mut"))
    lw = caps_width(label, LABEL) + 10
    els.append(f'<line class="rule" x1="{PAD + lw:.1f}" x2="{W - PAD}" '
               f'y1="{y - 4:.1f}" y2="{y - 4:.1f}" stroke-width="1"/>')
    return y + 22


def _svg(height, title, desc, style, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height:.0f}" '
        f'role="img" aria-labelledby="t d">'
        f"<title id=\"t\">{_esc(title)}</title><desc id=\"d\">{_esc(desc)}</desc>"
        f"{style_block(style)}"
        f'<rect class="card" x="0.5" y="0.5" width="{W - 1}" height="{height - 1:.0f}" '
        f'rx="{RADIUS}" stroke-width="1"/>\n' + "\n".join(body) + "</svg>\n"
    )


# ------------------------------------------------------------------ the card
def _as_trigger(t):
    return {"text": t} if isinstance(t, str) else t


def _header(els, card, st):
    k, face = card["kind"], st["face"]
    if st["header"] == "rule":
        r = RADIUS - 0.5
        els.append(f'<path class="kf-{k}" d="M{RADIUS} 0.5 H{W - RADIUS} a{r} {r} 0 0 1 {r} {r} '
                   f'V6 H0.5 V{RADIUS} a{r} {r} 0 0 1 {r} -{r} Z"/>')
    band_at, y = len(els), 40
    els.append(icon(KIND_ICON[k], PAD, y - 13, 16, f"ks-{k}"))
    els.append(_caps(PAD + 22, y, k, size=12.5, cls=f"sans k-{k}"))
    if card.get("parts"):
        mx = PAD + 22 + caps_width(k, 12.5) + 6
        parts = " + ".join(p["kind"] for p in card["parts"])
        els.append(_text(mx, y, _esc(parts), size=13, cls="sans mut", raw=True))
    y += 40
    els.append(_text(PAD, y, card["name"], size=st["name"], weight=700, cls="mono fg"))
    y += 32
    tface = face + ("-i" if st["tagline_italic"] else "")
    for line in wrap(card["tagline"], CW, st["tagline"], tface):
        els.append(_text(PAD, y, line, size=st["tagline"], cls=f"{face} fg",
                         italic=st["tagline_italic"]))
        y += st["tagline_lh"]
    if st["header"] == "band":
        y += 6
        r = RADIUS - 0.5
        els.insert(band_at, f'<path class="kt-{k}" d="M0.5 {y:.1f} V{RADIUS} a{r} {r} 0 0 1 {r} -{r} '
                            f'H{W - RADIUS} a{r} {r} 0 0 1 {r} {r} V{y:.1f} Z"/>')
        return y + 20
    return y + 12


def _parts(els, y, parts, st):
    n, gap = len(parts), 8
    cols = 2 if n in (2, 4) else 3
    tw = (CW - gap * (cols - 1)) / cols
    for i in range(0, n, cols):
        row = parts[i: i + cols]
        texts = [wrap(p["role"], tw - 18, st["role"], st["face"]) for p in row]
        th = 14 + 16 + 22 + max(len(t) for t in texts) * st["role_lh"] + 6
        for j, (p, lines) in enumerate(zip(row, texts)):
            x, pk = PAD + j * (tw + gap), p["kind"]
            els.append(f'<rect class="kt-{pk}" x="{x:.1f}" y="{y:.1f}" width="{tw:.1f}" height="{th:.1f}" rx="6"/>')
            els.append(f'<rect class="kf-{pk}" x="{x:.1f}" y="{y:.1f}" width="{tw:.1f}" height="3" rx="1.5"/>')
            els.append(icon(KIND_ICON[pk], x + 9, y + 14, 14, f"ks-{pk}"))
            els.append(_caps(x + 28, y + 25.5, pk, size=12, cls=f"sans k-{pk}"))
            els.append(_text(x + 9, y + 48, p["name"], size=13.5, weight=700, cls="mono fg"))
            ty = y + 68
            for line in lines:
                els.append(_text(x + 9, ty, line, size=st["role"], cls=f"{st['face']} fg"))
                ty += st["role_lh"]
        y += th + gap
    return y + 18


def _fits(els, y, card, st):
    k, fits = card["kind"], card.get("fits") or {}
    up, down = fits.get("upstream") or [], fits.get("downstream") or []
    y = _rule_label(els, y + 8, "How it fits")
    pill_w = text_width(card["name"], 15, "mono") + 36
    pill_x = (W - pill_w) / 2
    label_cls = f"{st['face']} mut"
    if up:
        y -= 4
        chips, bottom, widths = _chips(up, PAD, y, CW, center=True)
        bl, br = (W - max(widths)) / 2, (W + max(widths)) / 2
        top = bottom + 5
        els.append(f'<path class="soft" d="M{bl:.1f} {top:.1f} H{br:.1f} '
                   f'L{pill_x + pill_w:.1f} {top + FUNNEL_BAND:.1f} H{pill_x:.1f} Z"/>')
        els += chips
        els.append(_text(W / 2, top + FUNNEL_BAND / 2 + 4.5, "called by", size=13.5,
                         cls=label_cls, italic=True, anchor="middle"))
        y = top + FUNNEL_BAND
    pill_cls, name_cls = ("ink", "onink") if st["pill"] == "ink" else (f"kf-{k}", "onk")
    els.append(f'<rect class="{pill_cls}" x="{pill_x:.1f}" y="{y:.1f}" width="{pill_w:.1f}" height="32" rx="16"/>')
    els.append(_text(W / 2, y + 21, card["name"], size=15, weight=700, anchor="middle",
                     cls=f"mono {name_cls}"))
    y += 32
    if down:
        chips, bottom, widths = _chips(down, PAD, y + FUNNEL_BAND + 5, CW, center=True)
        bl, br = (W - max(widths)) / 2, (W + max(widths)) / 2
        els.append(f'<path class="soft" d="M{pill_x:.1f} {y:.1f} H{pill_x + pill_w:.1f} '
                   f'L{br:.1f} {y + FUNNEL_BAND:.1f} H{bl:.1f} Z"/>')
        els += chips
        els.append(_text(W / 2, y + FUNNEL_BAND / 2 + 4.5, "hands off to", size=13.5,
                         cls=label_cls, italic=True, anchor="middle"))
        y = bottom
    return y + 34


def _fires_when(els, y, card, st):
    k, face = card["kind"], st["face"]
    y = _rule_label(els, y, "Fires when")
    for t in map(_as_trigger, card["fires_when"]):
        els.append(f'<rect class="kf-{k}" x="{PAD}" y="{y - 9:.1f}" width="6" height="6"/>')
        for line in wrap(t["text"], CW - 18, st["body"], face):
            els.append(_text(PAD + 18, y, line, size=st["body"], cls=f"{face} fg"))
            y += st["body_lh"]
        for line in wrap(t.get("note") or "", CW - 18, 14) if t.get("note") else []:
            els.append(_text(PAD + 18, y, line, size=14, cls="sans mut"))
            y += 19
        if t.get("enforced"):
            ek = t.get("by", "hook")
            els.append(icon("lock", PAD + 18, y - 10.5, 13, f"ks-{ek}"))
            els.append(_text(PAD + 36, y, _esc(t["enforced"]), size=13.5, weight=600,
                             cls=f"sans k-{ek}", raw=True))
            y += 19
        y += 10
    return y + 14


def _steps(els, y, card, st):
    k, face = card["kind"], st["face"]
    y = _rule_label(els, y, "What it does") + 6
    nodes = st["steps"] == "nodes"
    gut, nx = (40 if nodes else 44), PAD + 12
    line_at, first, last = len(els), None, None
    for i, s in enumerate(card["steps"], 1):
        cond = s.get("when")
        if nodes:
            cy = y - 5.5
            first = cy if first is None else first
            if cond:
                start = (last if last is not None else cy - 24) + 12
                els.append(f'<line class="card" x1="{nx}" x2="{nx}" y1="{start:.1f}" y2="{cy - 12:.1f}" stroke-width="4"/>')
                els.append(f'<line class="ks-{k}" x1="{nx}" x2="{nx}" y1="{start:.1f}" y2="{cy - 12:.1f}" '
                           f'stroke-width="2" stroke-dasharray="3 3"/>')
                els.append(f'<circle class="card ks-{k}" cx="{nx}" cy="{cy:.1f}" r="12" '
                           f'stroke-width="1.75" stroke-dasharray="3 2.5"/>')
                els.append(_text(nx, cy + 4.6, str(i), size=13, weight=700, anchor="middle", cls=f"sans k-{k}"))
            else:
                last = cy
                els.append(f'<circle class="kf-{k}" cx="{nx}" cy="{cy:.1f}" r="12"/>')
                els.append(_text(nx, cy + 4.6, str(i), size=13, weight=700, anchor="middle", cls="sans onk"))
        else:
            els.append(_text(PAD, y + 8, str(i), size=30, weight=700, italic=bool(cond), cls=f"serif k-{k}"))
        els.append(_text(PAD + gut, y, s["label"], size=st["step"], weight=700, cls=f"{face} fg"))
        if cond:
            tx = PAD + gut + text_width(s["label"], st["step"], face, 700) + 10
            tag = f"only if {cond}"
            tw = caps_width(tag, 11)
            els.append(f'<line class="ks-{k}" x1="{tx:.1f}" x2="{tx + tw:.1f}" y1="{y + 3.5:.1f}" '
                       f'y2="{y + 3.5:.1f}" stroke-width="1.25" stroke-dasharray="2 2"/>')
            els.append(_caps(tx, y - 1, tag, size=11, cls=f"sans k-{k}"))
        y += st["detail_lh"] + (1 if nodes else 0)
        for line in wrap(s.get("detail") or "", CW - gut, st["detail"], face) if s.get("detail") else []:
            els.append(_text(PAD + gut, y, line, size=st["detail"], cls=f"{face} mut"))
            y += st["detail_lh"]
        if s.get("options"):
            chips, bottom, _ = _chips(s["options"], PAD + gut, y - 10, CW - gut, size=12.5,
                                      h=22, gap=5, pad=8, face="sans")
            els += chips
            y = bottom + 18
        y += 14
    if nodes and last is not None and last > first:
        els.insert(line_at, f'<line class="ks-{k}" x1="{nx}" x2="{nx}" y1="{first:.1f}" '
                            f'y2="{last:.1f}" stroke-width="2.5"/>')
    return y + 6


def _in_out(els, y, card, st):
    face = st["face"]
    y = _rule_label(els, y, "In and out")
    half = (CW - 21) / 2
    cols = [("log-in", "reads", card.get("reads") or []),
            ("log-out", "returns", card.get("returns") or [])]
    bottom = y
    for j, (ic, label, items) in enumerate(cols):
        x = PAD + j * (half + 21)
        els.append(icon(ic, x, y - 13, 16, "muts"))
        els.append(_text(x + 22, y, label, size=13.5, cls=f"{face} mut", italic=True))
        yy = y + 23
        for item in items:
            for line in wrap(item, half, 15, face):
                els.append(_text(x, yy, line, size=15, cls=f"{face} fg"))
                yy += 20
            yy += 4
        bottom = max(bottom, yy)
    els.append(f'<line class="rule" x1="{PAD + half + 10.5:.1f}" x2="{PAD + half + 10.5:.1f}" '
               f'y1="{y - 14:.1f}" y2="{bottom - 10:.1f}" stroke-width="1"/>')
    return bottom + 14


def _does_not(els, y, card, st):
    face = st["face"]
    serif = face == "serif"
    size = 16 if serif else 15
    y = _rule_label(els, y, "Does not")
    els.append(icon("ban", PAD, y - 14, 17, "muts"))
    for line in wrap(card["not"], CW - 28, size, face + ("-i" if serif else "")):
        els.append(_text(PAD + 28, y, line, size=size, cls=f"{face} fg", italic=serif))
        y += 22
    return y + 16


def _footer(els, y, card):
    reviewed = (card.get("reviewed") or {}).get("date", "not reviewed")
    els.append(f'<line class="rule" x1="{PAD}" x2="{W - PAD}" y1="{y:.1f}" y2="{y:.1f}" stroke-width="1"/>')
    y += 22
    els.append(_caps(PAD, y, "Lives in", size=12, cls="sans mut"))
    els.append(_text(W - PAD, y, reviewed, size=12, cls="mono mut", anchor="end"))
    y += 19
    for line in wrap_path(card.get("home") or "", CW, 12.5):
        els.append(_text(PAD, y, line, size=12.5, cls="mono mut"))
        y += 18
    return y + 8


def render_card(card: Mapping, *, style: str = DEFAULT_STYLE) -> str:
    """The SVG of one card (its JSON as a mapping); pure, so it can be compared."""
    st = STYLES[style]
    els: list[str] = []
    y = _header(els, card, st)
    if card.get("parts"):
        y = _parts(els, y, card["parts"], st)
    y = _fits(els, y, card, st)
    y = _fires_when(els, y, card, st)
    y = _steps(els, y, card, st)
    y = _in_out(els, y, card, st)
    if card.get("not"):
        y = _does_not(els, y, card, st)
    y = _footer(els, y, card)
    return _svg(y, f"{card['name']} ({card['kind']})", card["tagline"], style, els)


def render_cards(cards: Sequence[Mapping], *, style: str = DEFAULT_STYLE) -> list[str]:
    return [render_card(c, style=style) for c in cards]
