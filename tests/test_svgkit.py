"""opsward.svgkit: the shared icon set and its override seam, style classes, capitals (addaix/opsward#96)."""

import re

import pytest

from opsward import svgkit

LISTED = (
    "terminal clock file-text circle-dot user git-merge message-square droplet refresh-cw "
    "list-checks calendar scan-face bell-ring square-check-big shield-alert smartphone cloud "
    "server laptop arrow-up-right signpost search package download"
).split()


@pytest.mark.parametrize("name", LISTED)
def test_every_listed_lucide_icon_draws(name):
    drawn = svgkit.icon(name, 0, 0, 24, "muts")
    assert drawn.startswith('<g class="ico muts"') and re.search(
        r"<(path|circle|rect)", drawn
    )


def test_the_icons_argument_adds_and_overrides_without_touching_the_shared_set():
    mine = {"mine": '<path d="M0 0h24"/>', "clock": '<path d="M1 1"/>'}
    assert "M0 0h24" in svgkit.icon("mine", 0, 0, 24, "muts", icons=mine)
    assert "M1 1" in svgkit.icon("clock", 0, 0, 24, "muts", icons=mine)
    assert "M1 1" not in svgkit.icon("clock", 0, 0, 24, "muts")
    assert "mine" not in svgkit.ICONS


def test_an_unknown_icon_says_how_to_add_it():
    with pytest.raises(KeyError, match="icons="):
        svgkit.icon("nope", 0, 0, 24, "muts")


def test_the_style_block_has_the_shared_classes_in_both_themes():
    css = svgkit.style_block("pc")
    for cls in ("inks", "muts", "cardf", "dashb", "tnum", "alert", "alerts", "alertt"):
        assert f".pc .{cls}{{" in css, cls
    dark = css.split("prefers-color-scheme:dark")[1]
    assert svgkit.ALERT[1] in dark and svgkit.ALERT[0] not in dark
    assert f".pc .cardf{{fill:{svgkit.TOKENS['dark']['bg']}}}" in dark


def test_caps_keeps_the_letters_on_x_whatever_the_anchor():
    start = svgkit.caps(100, 0, "ab", size=10, cls="mut")
    end = svgkit.caps(100, 0, "ab", size=10, cls="mut", anchor="end")
    middle = svgkit.caps(100, 0, "ab", size=10, cls="mut", anchor="middle")
    assert 'x="100.0"' in start and "text-anchor" not in start
    assert (
        'text-anchor="end"' in end and f'x="{100 + svgkit.CAPS_TRACK * 10:.1f}"' in end
    )
    assert (
        'text-anchor="middle"' in middle
        and f'x="{100 + svgkit.CAPS_TRACK * 5:.1f}"' in middle
    )


def test_fit_size_in_capitals_mode_counts_the_tracking():
    label = "SOME LABEL"
    width = svgkit.caps_width(label, 12)
    assert svgkit.fit_size(label, width + 1, 12, caps=True) == 12
    assert svgkit.fit_size(label, width / 2, 12, caps=True) < 12
    plain = svgkit.fit_size(label, width - 1, 12)  # text_width ignores the tracking
    assert svgkit.fit_size(label, width - 1, 12, caps=True) <= plain
