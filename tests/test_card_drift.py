"""``opsward maintain`` reports card drift (opsward#103)."""

import json

from opsward.base import ScanResult
from opsward.cards import load_card, render_card_file
from opsward.maintain import maintain


def _card():
    return {
        "card": 1,
        "kind": "skill",
        "name": "demo",
        "tagline": "Do the demo thing.",
        "fires_when": ["asked for a demo"],
        "steps": [{"label": "One", "detail": "first"}, {"label": "Two"}],
        "returns": ["a demo"],
        "sources": ["SKILL.md"],
    }


def _project(tmp_path):
    d = tmp_path / "skills" / "demo"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text("# demo\n")
    (d / "card.json").write_text(json.dumps(_card()))
    render_card_file(load_card(d / "card.json"))
    return d


def _drift(root):
    return [s for s in maintain(ScanResult(project_root=root)) if s.category == "card_drift"]


def test_fresh_card_is_not_drift(tmp_path):
    _project(tmp_path)
    assert _drift(tmp_path) == []


def test_doctored_card_is_drift(tmp_path):
    d = _project(tmp_path)
    svg = d / "card.svg"
    svg.write_text(svg.read_text().replace("Do the demo thing.", "Doctored."))
    (found,) = _drift(tmp_path)
    assert "skills/demo/card.svg" in found.description
    assert found.triage == "align"


def test_missing_svg_and_invalid_card_are_not_drift(tmp_path):
    d = _project(tmp_path)
    (d / "card.svg").unlink()
    assert _drift(tmp_path) == []
    (d / "card.json").write_text("{not json")
    assert _drift(tmp_path) == []
