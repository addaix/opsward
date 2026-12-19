"""Tests for opsward.triage: rule lookup across layers, the verdict ladder, coverage, proposals."""

import json
from pathlib import Path

import pytest

from opsward import cli
from opsward.triage import (
    Proposal,
    ProposalStore,
    Root,
    coverage,
    find_rules,
    loaded_skills,
    overlap,
    read_notes,
    roots_of,
    triage,
)

# Invented skills: a core skill with stable rule IDs, a client specialisation that overrides one.
CORE = """---
name: temporal-reasoning
description: Reason about dates, times and opening hours in plans and itineraries.
---
# Temporal reasoning

- TR-1: A date outside the trip's start and end dates is an error, never a silent fix.
- TR-2: Opening hours bound every visit; no museum visit at 2 a.m.
"""

CLIENT = """---
name: acme-temporal-reasoning
description: Acme's additions to temporal reasoning for its tours.
metadata: {specialises: temporal-reasoning}
---
Load temporal-reasoning first; this adds to and overrides it.

## Overrides

- Overrides TR-2: Acme's sunrise tours may start at 5 a.m.
"""

PIANO = """---
name: piano-voicing
description: Voice piano chords for jazz standards.
---
- Drop the fifth before the third when the voicing is crowded.
"""


@pytest.fixture
def tree(tmp_path):
    core, client = tmp_path / "core", tmp_path / "acme"
    for root, name, text in (
        (core, "temporal-reasoning", CORE),
        (core, "piano-voicing", PIANO),
        (client, "acme-temporal-reasoning", CLIENT),
    ):
        (root / name).mkdir(parents=True)
        (root / name / "SKILL.md").write_text(text)
    agents_md = tmp_path / "AGENTS.md"
    agents_md.write_text("# House rules\n\n- Never force-push to the main branch.\n")
    return roots_of([f"{core}:core", f"{client}:acme", f"{agents_md}:core"])


def test_root_parse():
    assert Root.parse("/a/b:acme") == Root(Root.parse("/a/b").path, "acme")
    assert Root.parse("/a/b").layer == "core"
    assert Root.parse(r"C:\\skills").layer == "core"  # a drive letter is not a path:layer split


def test_find_rules_links_layers(tree):
    hits = find_rules("opening hours for a museum visit", roots=tree, limit=3)
    top = hits[0]
    assert (top.owner, top.rule_id, top.layer) == ("temporal-reasoning", "TR-2", "core")
    path, line = top.source.rsplit(":", 1)
    assert (Path(path).parent.name, Path(path).name, line) == ("temporal-reasoning", "SKILL.md", "8")
    assert any("acme-temporal-reasoning (acme)" in o for o in top.overridden_by)
    over = next(h for h in find_rules("sunrise tours", roots=tree) if h.overrides)
    assert (over.owner, over.layer, over.overrides, over.core) == (
        "acme-temporal-reasoning",
        "acme",
        ("TR-2",),
        "temporal-reasoning",
    )
    assert find_rules("kubernetes autoscaling", roots=tree) == []


@pytest.mark.parametrize(
    "note, loaded, verdict, owner",
    [
        ("The plan put a day outside the trip's start and end dates", None, "unknown-routing", "temporal-reasoning"),
        ("The plan put a day outside the trip's start and end dates", [], "routing", "temporal-reasoning"),
        ("The plan put a day outside the trip's start and end dates", ["temporal-reasoning"], "adherence", "temporal-reasoning"),
        ("Someone force-pushed to the main branch", [], "adherence", "AGENTS_OWNER"),  # always loaded
        ("The jazz chord voicing for the piano ignored the melody note", None, "content", "piano-voicing"),
        ("The invoice total was rounded wrong in euros", None, "coverage", None),
    ],
)
def test_verdict_ladder(tree, note, loaded, verdict, owner):
    v = triage(note, roots=tree, loaded=loaded)
    if owner == "AGENTS_OWNER":
        owner = f"{tree[-1].path.parent.name}/AGENTS.md"
    assert (v.verdict, v.owner) == (verdict, owner)
    assert v.proposal_kind in {"evidence", "routing", "rung-up", "content", "new-skill"}


def test_loaded_skills_from_transcript_records():
    rec = {
        "type": "assistant",
        "message": {
            "content": [
                {"type": "tool_use", "name": "Skill", "input": {"skill": "temporal-reasoning"}},
                {"type": "tool_use", "name": "Bash", "input": {"command": "cat ~/.claude/skills/maps/SKILL.md"}},
            ]
        },
    }
    assert loaded_skills([rec]) == {"temporal-reasoning", "maps"}


def test_coverage_reports_ids_never_text(tree, tmp_path):
    notes = tmp_path / "notes.jsonl"
    notes.write_text(
        json.dumps({"id": "n1", "body": "a date outside the trip's start and end dates"})
        + "\n"
        + json.dumps({"id": "n2", "body": "the invoice total was rounded wrong"})
        + "\nnot json\n"
    )
    report = coverage(read_notes(notes, text_field="body"), roots=tree)
    assert report["notes"] == 2 and report["uncovered"] == ["n2"]
    assert report["verdicts"]["unknown-routing"] == 1
    assert "invoice" not in json.dumps({k: v for k, v in report.items() if k != "per_note"})


def test_overlap_skips_declared_specialisation(tree):
    assert all({"temporal-reasoning", "acme-temporal-reasoning"} != {a, b} for a, b, _ in overlap(roots=tree, min_share=0.0))


def test_proposal_store_needs_a_person(tmp_path):
    st = ProposalStore(tmp_path / "p.jsonl", approvers={"acme": "the client lead", "*": "the owner"})
    p = st.add(Proposal("content", "acme-temporal-reasoning", "acme", "Invented: tours end by 22:00."))
    assert (p.id, p.status, p.approver) == ("P0001", "proposed", "the client lead")
    assert st.add(Proposal("routing", "temporal-reasoning", "core", "x")).approver == "the owner"
    with pytest.raises(ValueError):
        st.decide(p.id, "applied", by="a bot")  # not approved yet
    with pytest.raises(ValueError):
        st.decide(p.id, "approved", by="")  # a decision names who made it
    with pytest.raises(ValueError):
        st.add(Proposal("delete-everything", "x", "core", "y"))
    st.decide(p.id, "approved", by="the client lead")
    st.decide(p.id, "applied", by="the builder", applied_in="v0.4.0")
    assert [x.id for x in st.pending()] == ["P0002"]
    assert ProposalStore(tmp_path / "p.jsonl")[p.id].applied_in == "v0.4.0"


def test_cli_rules_and_triage(tree, capsys):
    specs = [f"{r.path}:{r.layer}" for r in tree]
    cli.rules("opening hours museum", *specs, format="json")
    assert json.loads(capsys.readouterr().out)[0]["rule_id"] == "TR-2"
    cli.triage("a date outside the trip's start and end dates", *specs, loaded="piano-voicing")
    out = capsys.readouterr().out
    assert "verdict: routing" in out and "temporal-reasoning" in out


def test_decisions_are_the_approvers_and_move_one_way(tmp_path):
    st = ProposalStore(tmp_path / "p.jsonl", approvers={"acme": "lead", "*": "owner"})
    p = st.add(Proposal("content", "acme-temporal-reasoning", "acme", "Invented rule."))
    with pytest.raises(ValueError, match="for lead to decide"):
        st.decide(p.id, "approved", by="somebody else")
    with pytest.raises(ValueError, match="reason"):
        st.decide(p.id, "approved", by="owner", override=True)
    st.decide(p.id, "approved", by="owner", override=True, reason="lead away a month")
    assert "override of lead" in st[p.id].reason
    with pytest.raises(ValueError, match="applied_in"):
        st.decide(p.id, "applied", by="builder")
    st.decide(p.id, "applied", by="builder", applied_in="v2")
    with pytest.raises(ValueError, match="cannot become approved"):
        st.decide(p.id, "approved", by="lead")


def test_cli_layer_defaults_to_the_targets_root(tree, tmp_path, capsys, monkeypatch):
    conf = tmp_path / "triage.yaml"
    conf.write_text(
        json.dumps(
            {
                "roots": [{"path": str(r.path), "layer": r.layer} for r in tree],
                "approvers": {"acme": "lead", "*": "owner"},
                "proposals": str(tmp_path / "p.jsonl"),
            }
        )
    )
    cli.proposals_add("content", "acme-temporal-reasoning", "Invented.", settings=str(conf))
    assert "waiting on lead" in capsys.readouterr().out


def test_rules_cli_has_a_cut_off(tree, capsys):
    specs = [f"{r.path}:{r.layer}" for r in tree]
    cli.rules("museum parking for coaches near the station", *specs)
    assert "No rule about" in capsys.readouterr().out


def test_triage_verdict_carries_the_override_link(tree):
    v = triage("no museum visit outside its opening hours", roots=tree)
    assert v.owner == "temporal-reasoning" and v.rule.rule_id == "TR-2"
    assert any("acme-temporal-reasoning" in o for o in v.rule.overridden_by)
