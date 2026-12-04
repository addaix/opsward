"""Tests for opsward.svgcard: the card SVG is self-contained, themed, and fits its column."""

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from opsward.cards import card_status, load_card, svg_path
from opsward.svgcard import CW, read_stamp, render_card
from opsward.svgkit import style_block, text_width, wrap

FIXTURE = Path(__file__).parent / "fixtures" / "cards_project" / "skills" / "demo" / "card.json"
NS = "{http://www.w3.org/2000/svg}"


def _card(**over):
    card = json.loads(FIXTURE.read_text())
    card.update(over)
    return card


GROUP = _card(
    kind="group",
    name="a-group",
    parts=[
        {"kind": "hook", "name": "a_hook.py", "role": "blocks the thing until the gate ran"},
        {"kind": "agent", "name": "an-agent", "role": "judges in a fresh context"},
        {"kind": "skill", "name": "a-skill", "role": "the procedure"},
        {"kind": "skill", "name": "b-skill", "role": "a second procedure"},
    ],
    fires_when=[
        {"text": "a scaffold command", "note": "gh repo create, uv init", "enforced": "Blocked until it ran", "by": "hook"},
        "a question",
    ],
    steps=[
        {"label": "One", "detail": "uses `code` inside"},
        {"label": "Two", "detail": "a verdict", "options": ["a", "b", "c"]},
        {"label": "Three", "detail": "only sometimes", "when": "build new"},
    ],
    fits={},
)


@pytest.mark.parametrize("card", [_card(), GROUP], ids=["skill", "group"])
def test_render_is_self_contained_svg(card):
    svg = render_card(card)
    root = ET.fromstring(svg)  # well-formed XML
    assert root.tag == NS + "svg" and root.get("role") == "img"
    assert root.get("viewBox").startswith("0 0 420 ")
    for banned in ("<script", "foreignObject", "href=", "@import"):
        assert banned not in svg
    assert all(ref.startswith("url(#") for ref in re.findall(r"url\([^)]*\)", svg))  # internal only
    assert "prefers-color-scheme:dark" in svg
    assert render_card(card) == svg  # deterministic
    assert root.get("width") == "420" and root.get("class") == "pc"
    assert read_stamp(svg)[1] >= 1


def test_kind_and_name_are_in_the_title():
    root = ET.fromstring(render_card(GROUP))
    assert root.find(NS + "title").text == "a-group (group)"


def test_wrap_keeps_lines_inside_the_column():
    long = "Search the packages, the skills and every past verdict for a natural home " * 3
    for line in wrap(long, CW, 15):
        assert text_width(line, 15) <= CW
    assert len(wrap("short", CW, 15)) == 1


def test_style_block_is_scoped_and_exposes_kind_classes():
    css = style_block("pc")
    for kind in ("skill", "agent", "hook", "group"):
        assert f".pc .k-{kind}{{" in css and f".pc .kt-{kind}{{" in css
    assert "}text{" not in css and "}.card{" not in css  # nothing unscoped


def test_two_cards_have_distinct_ids():
    a, b = render_card(_card()), render_card(GROUP)
    ids = lambda s: {e.get("id") for e in ET.fromstring(s).iter() if e.get("id")}
    assert not ids(a) & ids(b)


def test_hostile_text_still_makes_wellformed_xml():
    card = _card(tagline="<&> \"quotes\" " + "W" * 200, name="x" * 40)
    ET.fromstring(render_card(card))


def test_fixture_svg_is_current():
    """The committed fixture SVG is what the renderer draws (re-render it after a change:
    python -m opsward cards ack tests/fixtures/cards_project/skills)."""
    card = load_card(FIXTURE)
    assert svg_path(FIXTURE).read_text() == render_card(card)
    assert card_status(card).state == "fresh"


def test_style_block_has_dashed_box_tabular_and_on_ink_icon_classes():
    css = style_block("fa")
    assert ".fa .dashb{fill:none" in css and ".fa .tnum{" in css and ".fa .ico.oninks{" in css


def test_icons_include_the_atlas_set():
    from opsward.svgkit import ICONS

    for name in ("scan-face", "bell-ring", "smartphone", "server", "laptop", "terminal", "download"):
        assert ICONS[name].startswith("<"), name
