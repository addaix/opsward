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
    light, dark = css.split("prefers-color-scheme:dark")
    assert svgkit.ALERT[1] in dark and svgkit.ALERT[0] not in dark
    assert svgkit.ALERT[0] in light
    bg = svgkit.TOKENS["dark"]["bg"]
    assert f'.pc:where(:not([data-theme="light"])) .cardf{{fill:var(--opsward-bg, {bg})}}' in dark
    assert f'.pc:where([data-theme="dark"]) .cardf{{fill:var(--opsward-bg, {bg})}}' in dark


def test_kind_colours_are_themed_tokens_a_page_can_override():
    css = svgkit.style_block("pc")
    light, dark = svgkit.KIND_COLOURS["skill"][0], svgkit.KIND_COLOURS["skill"][1]
    assert f".pc .k-skill{{fill:var(--opsward-k-skill, {light})}}" in css
    assert f'.pc:where([data-theme="dark"]) .ks-skill{{stroke:var(--opsward-k-skill, {dark})}}' in css
    tint = svgkit.KIND_COLOURS["hook"][2]
    assert f".pc .kt-hook{{fill:var(--opsward-k-hook-tint, {tint})}}" in css
    assert f".pc .onk{{fill:var(--opsward-on-kind, {svgkit.ON_KIND[0]})}}" in css


def test_the_measuring_is_svgtypes():
    import svgtype

    assert svgkit.text_width is svgtype.text_width and svgkit.esc is svgtype.esc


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
