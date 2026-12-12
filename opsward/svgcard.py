"""Draw a primitive card as one self-contained SVG, with :mod:`opsward.svgkit`.

The composition, top to bottom: a header tinted in the kind's colour (a group's header
carries a stripe in its members' colours) with the kind, the name and the job; a group's
parts as tiles; *how it fits*, a funnel from what calls it, into the name, out to what it
hands off to; what fires it; its steps as numbered nodes on a line (a conditional step
dashed); what it reads and returns; what it does not do; where it lives, and the date the
card was last checked against its primitive.

Drawn 420 units wide (``width``/``height`` set, so a page without CSS shows it at that
size; ``viewBox`` scales it to a column). Five text sizes, none under 13 units (10.6 px
at phone width). Every class sits under the root class ``pc``, and the ids derive from
the name, so several cards inline in one page do not interfere.

The SVG carries a *stamp*, ``<!-- opsward card <hash> render <n> -->``: the hash of the
card JSON it was drawn from, and :data:`RENDER_VERSION`. A check compares stamps, never
bytes, so a newer renderer reads as "re-render" (advice), not as a broken card.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Mapping, Optional

from opsward.svgkit import (
    KIND_ICON,
    caps,
    caps_width,
    chips,
    esc,
    fit_size,
    icon,
    style_block,
    text,
    text_width,
    thumb,
    wrap,
    wrap_name,
    wrap_path,
)

#: Bump when the drawing changes, so committed cards read as "re-render" (not failing).
RENDER_VERSION = 2  # 2: colours as var(--opsward-*), data-theme (opsward#113)
SCOPE = "pc"
W, PAD = 420, 20
CW = W - 2 * PAD
RADIUS = 14
BAND = 40  # height of each funnel band
NAME, TAGLINE, STEP, BODY, SMALL = 26, 17, 16, 15, 13
TAGLINE_LH, STEP_LH, BODY_LH, SMALL_LH = 24, 21, 20, 18

_STAMP = re.compile(
    r"<!-- opsward card (?P<hash>[0-9a-f]+) render (?P<version>\d+) -->"
)


def card_hash(card: Mapping) -> str:
    """A short hash of the card's content (keys starting with ``_`` left out)."""
    data = {k: v for k, v in card.items() if not k.startswith("_")}
    blob = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def read_stamp(svg: str) -> Optional[tuple[str, int]]:
    """``(card hash, render version)`` from an SVG drawn here, else ``None``."""
    m = _STAMP.search(svg[:2000])
    return (m["hash"], int(m["version"])) if m else None


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]", "-", str(name).lower())


def _rule_label(els, y, label):
    els.append(caps(PAD, y, label, size=SMALL, cls="sans mut"))
    lw = caps_width(label, SMALL) + 10
    els.append(
        f'<line class="rule" x1="{PAD + lw:.1f}" x2="{W - PAD}" '
        f'y1="{y - 4.5:.1f}" y2="{y - 4.5:.1f}" stroke-width="1"/>'
    )
    return y + 24


def _header(els, card):
    k, parts = card["kind"], card.get("parts") or []
    y = 42
    body = [
        icon(KIND_ICON[k], PAD, y - 13, 16, f"ks-{k}"),
        caps(PAD + 22, y, k, size=SMALL, cls=f"sans k-{k}"),
    ]
    if parts:
        mx = PAD + 22 + caps_width(k, SMALL) + 7
        body.append(
            text(
                mx,
                y,
                esc(" + ".join(p["kind"] for p in parts)),
                size=SMALL,
                cls="sans mut",
                raw=True,
            )
        )
    y += 40
    body.append(
        text(
            PAD,
            y,
            card["name"],
            size=fit_size(card["name"], CW, NAME),
            weight=700,
            cls="mono fg",
        )
    )
    y += 32
    for line in wrap(card["tagline"], CW, TAGLINE):
        body.append(text(PAD, y, line, size=TAGLINE, cls="sans fg"))
        y += TAGLINE_LH
    y += 6
    clip = f"{SCOPE}-{_slug(card['name'])}-clip"
    els.append(
        f'<clipPath id="{clip}"><rect x="0.5" y="0.5" width="{W - 1}" height="{y + RADIUS:.0f}" rx="{RADIUS}"/></clipPath>'
    )
    els.append(
        f'<g clip-path="url(#{clip})"><rect class="kt-{k}" x="0" y="0" width="{W}" height="{y:.1f}"/>'
    )
    if parts:  # a group is its members: a stripe in their colours
        seg = W / len(parts)
        els += [
            f'<rect class="kf-{p["kind"]}" x="{i * seg:.1f}" y="0" width="{seg + 0.5:.1f}" height="5"/>'
            for i, p in enumerate(parts)
        ]
    els.append("</g>")
    els += body
    return y + 22


def _parts(els, y, card):
    parts, gap = card["parts"], 8
    cols = 2 if len(parts) in (2, 4) else 3
    tw = (CW - gap * (cols - 1)) / cols
    for i in range(0, len(parts), cols):
        row = parts[i : i + cols]
        names = [
            [] if p["name"] == card["name"] else wrap_name(p["name"], tw - 18, 14)
            for p in row
        ]
        roles = [wrap(p["role"], tw - 18, BODY) for p in row]
        name_h = max(len(n) for n in names) * 18
        th = 40 + name_h + max(len(r) for r in roles) * BODY_LH + 8
        for j, p in enumerate(row):
            x, pk = PAD + j * (tw + gap), p["kind"]
            els.append(
                f'<rect class="kt-{pk}" x="{x:.1f}" y="{y:.1f}" width="{tw:.1f}" height="{th:.1f}" rx="6"/>'
            )
            els.append(
                f'<rect class="kf-{pk}" x="{x:.1f}" y="{y:.1f}" width="{tw:.1f}" height="3" rx="1.5"/>'
            )
            els.append(icon(KIND_ICON[pk], x + 9, y + 14, 14, f"ks-{pk}"))
            els.append(caps(x + 28, y + 26, pk, size=SMALL, cls=f"sans k-{pk}"))
            ty = y + 48
            for line in names[j]:
                els.append(text(x + 9, ty, line, size=14, weight=700, cls="mono fg"))
                ty += 18
            ty = y + 48 + name_h + (2 if names[j] or name_h else 0)
            for line in roles[j]:
                els.append(text(x + 9, ty, line, size=BODY, cls="sans fg"))
                ty += BODY_LH
        y += th + gap
    return y + 16


def _arrow(x, y):
    """A small downward arrowhead with its tip at (x, y)."""
    return f'<path class="arrow" d="M{x - 5:.1f} {y - 7:.1f} L{x + 5:.1f} {y - 7:.1f} L{x:.1f} {y:.1f} Z"/>'


def _fits(els, y, card):
    k, fits = card["kind"], card.get("fits") or {}
    up, down = fits.get("upstream") or [], fits.get("downstream") or []
    y = _rule_label(els, y, "How it fits")
    pill_w = min(text_width(card["name"], BODY, "mono", 700) + 36, CW)
    pill_x = (W - pill_w) / 2
    if up:
        els_up, bottom, widths = chips(up, PAD, y - 6, CW, center=True)
        bl, br = (
            (W - widths[-1]) / 2,
            (W + widths[-1]) / 2,
        )  # from the row nearest the name
        top = bottom + 6
        els += els_up
        els.append(
            f'<path class="rule2" fill="none" stroke-width="1.5" d="M{bl + 8:.1f} {top:.1f} '
            f'L{pill_x + 6:.1f} {top + BAND - 2:.1f} M{br - 8:.1f} {top:.1f} L{pill_x + pill_w - 6:.1f} {top + BAND - 2:.1f}"/>'
        )
        els.append(
            text(
                W / 2,
                top + BAND / 2 + 2,
                "call it",
                size=SMALL,
                cls="sans mut",
                italic=True,
                anchor="middle",
            )
        )
        els.append(_arrow(W / 2, top + BAND))
        y = top + BAND + 2
    els.append(
        f'<rect class="kf-{k}" x="{pill_x:.1f}" y="{y:.1f}" width="{pill_w:.1f}" height="32" rx="16"/>'
    )
    els.append(
        text(
            W / 2,
            y + 21,
            card["name"],
            size=fit_size(card["name"], pill_w - 24, BODY),
            weight=700,
            anchor="middle",
            cls="mono onk",
        )
    )
    y += 32
    if down:
        els_down, bottom, widths = chips(down, PAD, y + BAND + 8, CW, center=True)
        bl, br = (W - widths[0]) / 2, (W + widths[0]) / 2  # to the row nearest the name
        els.append(
            f'<path class="rule2" fill="none" stroke-width="1.5" d="M{pill_x + 6:.1f} {y + 2:.1f} '
            f'L{bl + 8:.1f} {y + BAND + 2:.1f} M{pill_x + pill_w - 6:.1f} {y + 2:.1f} L{br - 8:.1f} {y + BAND + 2:.1f}"/>'
        )
        els.append(
            text(
                W / 2,
                y + BAND / 2 + 6,
                "hands off to",
                size=SMALL,
                cls="sans mut",
                italic=True,
                anchor="middle",
            )
        )
        els.append(_arrow(W / 2, y + BAND + 6))
        els += els_down
        y = bottom
    return y + 34


def _fires_when(els, y, card):
    k = card["kind"]
    y = _rule_label(els, y, "Fires when")
    for t in card["fires_when"]:
        t = {"text": t} if isinstance(t, str) else t
        els.append(
            f'<rect class="kf-{k}" x="{PAD}" y="{y - 10:.1f}" width="6" height="6"/>'
        )
        for line in wrap(t["text"], CW - 18, STEP):
            els.append(text(PAD + 18, y, line, size=STEP, cls="sans fg"))
            y += STEP_LH
        if t.get("note"):
            for line in wrap(t["note"], CW - 18, BODY):
                els.append(text(PAD + 18, y, line, size=BODY, cls="sans mut"))
                y += BODY_LH
        if t.get("enforced"):
            ek = t.get("by", "hook")
            els.append(icon("lock", PAD + 18, y - 11.5, 14, f"ks-{ek}"))
            els.append(
                text(
                    PAD + 38,
                    y,
                    esc(t["enforced"]),
                    size=BODY,
                    weight=600,
                    cls=f"sans k-{ek}",
                    raw=True,
                )
            )
            y += BODY_LH
        y += 10
    return y + 14


def _steps(els, y, card):
    k = card["kind"]
    y = _rule_label(els, y, "What it does") + 6
    gut, nx = 40, PAD + 12
    line_at, first, last = len(els), None, None
    for i, s in enumerate(card["steps"], 1):
        cond, cy = s.get("when"), y - 5.5
        first = cy if first is None else first
        if cond:
            start = (last if last is not None else cy - 24) + 12
            els.append(
                f'<line class="card" x1="{nx}" x2="{nx}" y1="{start:.1f}" y2="{cy - 12:.1f}" stroke-width="4"/>'
            )
            els.append(
                f'<line class="ks-{k}" x1="{nx}" x2="{nx}" y1="{start:.1f}" y2="{cy - 12:.1f}" stroke-width="2" stroke-dasharray="3 3"/>'
            )
            els.append(
                f'<circle class="card ks-{k}" cx="{nx}" cy="{cy:.1f}" r="12" stroke-width="1.75" stroke-dasharray="3 2.5"/>'
            )
            els.append(
                text(
                    nx,
                    cy + 4.6,
                    str(i),
                    size=SMALL,
                    weight=700,
                    anchor="middle",
                    cls=f"sans k-{k}",
                )
            )
        else:
            last = cy
            els.append(f'<circle class="kf-{k}" cx="{nx}" cy="{cy:.1f}" r="12"/>')
            els.append(
                text(
                    nx,
                    cy + 4.6,
                    str(i),
                    size=SMALL,
                    weight=700,
                    anchor="middle",
                    cls="sans onk",
                )
            )
        label_lines = wrap(s["label"], CW - gut, STEP, weight=700)
        for n, line in enumerate(label_lines):
            els.append(
                text(
                    PAD + gut,
                    y + n * STEP_LH,
                    line,
                    size=STEP,
                    weight=700,
                    cls="sans fg",
                )
            )
        y += (len(label_lines) - 1) * STEP_LH
        if cond:
            tag = f"only if {cond}"
            tx = PAD + gut + text_width(label_lines[-1], STEP, "sans", 700) + 10
            if tx + caps_width(tag, SMALL) > W - PAD:
                tx, y = PAD + gut, y + STEP_LH
            tw = caps_width(tag, SMALL)
            els.append(
                f'<line class="ks-{k}" x1="{tx:.1f}" x2="{tx + tw:.1f}" y1="{y + 4:.1f}" y2="{y + 4:.1f}" stroke-width="1.25" stroke-dasharray="2 2"/>'
            )
            els.append(caps(tx, y - 1, tag, size=SMALL, cls=f"sans k-{k}"))
        y += STEP_LH + 1
        for line in (
            wrap(s.get("detail") or "", CW - gut, BODY) if s.get("detail") else []
        ):
            els.append(text(PAD + gut, y, line, size=BODY, cls="sans mut"))
            y += BODY_LH
        if s.get("options"):
            els_opt, bottom, _ = chips(
                s["options"],
                PAD + gut,
                y - 12,
                CW - gut,
                size=SMALL + 1,
                h=26,
                gap=5,
                pad=9,
                face="sans",
            )
            els += els_opt
            y = bottom + 20
        y += 14
    if last is not None and last > first:
        els.insert(
            line_at,
            f'<line class="ks-{k}" x1="{nx}" x2="{nx}" y1="{first:.1f}" y2="{last:.1f}" stroke-width="2.5"/>',
        )
    return y + 6


def _in_out(els, y, card):
    y = _rule_label(els, y, "In and out")
    half = (CW - 21) / 2
    bottom = y
    for j, (ic, label, items) in enumerate(
        [
            ("log-in", "reads", card.get("reads") or []),
            ("log-out", "returns", card.get("returns") or []),
        ]
    ):
        x = PAD + j * (half + 21)
        els.append(icon(ic, x, y - 13, 16, "muts"))
        els.append(text(x + 22, y, label, size=SMALL, cls="sans mut", italic=True))
        yy = y + 24
        for item in items:
            for line in wrap(item, half, BODY):
                els.append(text(x, yy, line, size=BODY, cls="sans fg"))
                yy += BODY_LH
            yy += 4
        bottom = max(bottom, yy)
    els.append(
        f'<line class="rule" x1="{PAD + half + 10.5:.1f}" x2="{PAD + half + 10.5:.1f}" '
        f'y1="{y - 14:.1f}" y2="{bottom - 10:.1f}" stroke-width="1"/>'
    )
    return bottom + 14


def _does_not(els, y, card):
    y = _rule_label(els, y, "Does not")
    els.append(icon("ban", PAD, y - 14, 17, "muts"))
    for line in wrap(card["not"], CW - 28, BODY):
        els.append(text(PAD + 28, y, line, size=BODY, cls="sans fg"))
        y += BODY_LH + 2
    return y + 16


def _footer(els, y, card):
    reviewed = (card.get("reviewed") or {}).get("date", "not reviewed")
    els.append(
        f'<line class="rule" x1="{PAD}" x2="{W - PAD}" y1="{y:.1f}" y2="{y:.1f}" stroke-width="1"/>'
    )
    y += 24
    els.append(caps(PAD, y, "Lives in", size=SMALL, cls="sans mut"))
    els.append(
        text(
            W - PAD, y, f"checked {reviewed}", size=SMALL, cls="sans mut", anchor="end"
        )
    )
    y += 20
    for line in wrap_path(card.get("home") or "", CW, SMALL):
        els.append(text(PAD, y, line, size=SMALL, cls="mono mut"))
        y += SMALL_LH
    return y + 10


def render_card(card: Mapping) -> str:
    """The SVG of one valid card (its JSON as a mapping). Pure and deterministic."""
    els: list[str] = []
    y = _header(els, card)
    if card.get("parts"):
        y = _parts(els, y, card)
    y = _fits(els, y, card)
    y = _fires_when(els, y, card)
    y = _steps(els, y, card)
    y = _in_out(els, y, card)
    if card.get("not"):
        y = _does_not(els, y, card)
    h = round(_footer(els, y, card))
    ids = f"{SCOPE}-{_slug(card['name'])}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" class="{SCOPE}" width="{W}" height="{h}" '
        f'viewBox="0 0 {W} {h}" role="img" aria-labelledby="{ids}-t {ids}-d">'
        f"<!-- opsward card {card_hash(card)} render {RENDER_VERSION} -->"
        f'<title id="{ids}-t">{esc(card["name"])} ({esc(card["kind"])})</title>'
        f'<desc id="{ids}-d">{esc(card["tagline"])}</desc>'
        f"{style_block(SCOPE)}"
        f'<rect class="card" x="0.5" y="0.5" width="{W - 1}" height="{h - 1}" rx="{RADIUS}" stroke-width="1"/>\n'
        + "\n".join(els)
        + "</svg>\n"
    )


def render_thumb(card: Mapping, *, size: int = 120) -> str:
    """The square thumbnail of one valid card: its kind, name and (for a group) members."""
    return thumb(
        card["name"],
        card["kind"],
        parts=[p["kind"] for p in card.get("parts") or []],
        size=size,
        scope=SCOPE,
    )
