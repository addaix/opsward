"""``svgkit.thumb`` and ``svgcard.render_thumb``: a square thumbnail of a card (opsward#102)."""

import re
import xml.etree.ElementTree as ET

import pytest

from opsward import svgkit
from opsward.svgcard import render_card, render_thumb

CARD = {
    "card": 1,
    "kind": "skill",
    "name": "demo",
    "tagline": "Do the demo thing.",
    "fires_when": ["asked for a demo"],
    "steps": [{"label": "One"}],
    "returns": ["a demo"],
    "sources": ["SKILL.md"],
}


def _root(svg):
    return ET.fromstring(svg)


@pytest.mark.parametrize("size", [64, 120, 200])
def test_viewbox_is_square_and_matches_size(size):
    root = _root(svgkit.thumb("demo", "agent", size=size))
    assert root.get("viewBox") == f"0 0 {size} {size}"
    assert root.get("width") == root.get("height") == str(size)


def test_content_is_name_kind_and_the_card_classes():
    svg = render_thumb(CARD)
    assert "demo" in svg and "SKILL" in svg and "kt-skill" in svg
    assert 'class="pc"' in svg and ".pc .fg{" in svg
    card_classes = set(re.findall(r'class="([^"]+)"', render_card(CARD)))
    used = {c for v in re.findall(r'class="([^"]+)"', svg) for c in v.split()}
    known = {c for v in card_classes for c in v.split()} | {"pc"}
    assert used <= known


def test_group_draws_a_stripe_per_member():
    svg = svgkit.thumb("g", "group", parts=["skill", "hook"])
    assert "kf-skill" in svg and "kf-hook" in svg


def test_long_names_wrap_and_are_cut_at_three_lines():
    svg = svgkit.thumb("a-very-long-primitive-name-that-keeps-going-and-going-on", "hook")
    assert svg.count('class="mono fg"') <= 3 and "…" in svg


def test_markup_in_a_name_is_escaped_and_unknown_kind_refused():
    assert "<script" not in svgkit.thumb("<script>x", "skill")
    _root(svgkit.thumb("<script>x", "skill"))
    with pytest.raises(KeyError):
        svgkit.thumb("x", "nope")
