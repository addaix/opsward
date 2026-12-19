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
    assert (p.id[:2], p.status, p.approver) == ("P-", "proposed", "the client lead")
    q = st.add(Proposal("routing", "temporal-reasoning", "core", "x"))
    assert q.approver == "the owner"
    with pytest.raises(ValueError):
        st.decide(p.id, "applied", by="a bot")  # not approved yet
    with pytest.raises(ValueError):
        st.decide(p.id, "approved", by="")  # a decision names who made it
    with pytest.raises(ValueError):
        st.add(Proposal("delete-everything", "x", "core", "y"))
    st.decide(p.id, "approved", by="the client lead")
    st.decide(p.id, "applied", by="the builder", applied_in="v0.4.0")
    assert [x.id for x in st.pending()] == [q.id]
    assert ProposalStore(tmp_path / "p.jsonl")[p.id].applied_in == "v0.4.0"


def test_cli_rules_and_triage(tree, capsys):
    specs = [f"{r.path}:{r.layer}" for r in tree]
    cli.rules("opening hours museum", *specs, format="json")
    assert json.loads(capsys.readouterr().out)[0]["rule_id"] == "TR-2"
    cli.triage("a date outside the trip's start and end dates", *specs, loaded="piano-voicing")
    out = capsys.readouterr().out
    assert "verdict: routing" in out and "temporal-reasoning" in out


def test_decisions_are_the_approvers_and_move_one_way(tmp_path):
    st = ProposalStore(tmp_path / "p.jsonl", approvers={"acme": "lead", "*": "owner"}, overriders=["owner"])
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


# --- the adversarial review's findings, pinned -------------------------------------------------------


def test_the_gate_fails_closed_and_ignores_a_proposer_set_approver(tmp_path):
    st = ProposalStore(tmp_path / "p.jsonl")  # no approvers at all
    p = st.add(Proposal("content", "x", "core", "a rule", approver="agent"))
    assert p.approver == ""
    with pytest.raises(ValueError, match="nobody"):
        st.decide(p.id, "approved", by="agent")
    st2 = ProposalStore(tmp_path / "p.jsonl", approvers={"acme": ["Ana", "Ben"]})
    q = st2.add(Proposal("content", "x", "acme", "a rule"))
    with pytest.raises(ValueError, match="may not override"):
        st2.decide(q.id, "approved", by="intruder", override=True, reason="because")
    assert st2.decide(q.id, "approved", by="BEN ").status == "approved"
    st3 = ProposalStore(tmp_path / "p.jsonl", approvers={"*": "Ana"}, overriders=["Lead"])
    r = st3.add(Proposal("content", "x", "core", "a rule"))
    assert st3.decide(r.id, "rejected", by="lead", override=True, reason="away").reason == "override of Ana: away"


def test_concurrent_writers_lose_nothing(tmp_path):
    import multiprocessing as mp

    path = tmp_path / "p.jsonl"
    procs = [mp.get_context("spawn").Process(target=_add_many, args=(str(path), 15)) for _ in range(4)]
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    assert len(list(ProposalStore(path))) == 60


def _add_many(path, n):
    st = ProposalStore(path, approvers={"*": "a"})
    for i in range(n):
        st.add(Proposal("content", "x", "core", f"rule {i}"))


def test_a_torn_line_and_unknown_fields_do_not_lose_records(tmp_path):
    path = tmp_path / "p.jsonl"
    st = ProposalStore(path, approvers={"*": "a"})
    p = st.add(Proposal("content", "x", "core", "a rule"))
    with open(path, "a") as fh:
        fh.write('{"id": "torn", "kind": "cont')  # a crash mid-write
    st.decide(p.id, "rejected", by="a")
    assert st[p.id].status == "rejected" and st.skipped == 1
    with open(path, "a") as fh:
        fh.write(json.dumps({**json.loads(path.read_text().splitlines()[-1]), "host_meta": 1}) + "\n")
    assert st[p.id].status == "rejected" and st[p.id].extra == {"host_meta": 1}


def test_a_missing_root_raises_and_a_time_is_not_a_layer(tmp_path):
    with pytest.raises(FileNotFoundError):
        roots_of([str(tmp_path / "gone") + ":acme"])
    assert Root.parse("/data/runs/2026-12-19T10:00").layer == "core"


def test_one_name_in_two_layers_stays_two_owners(tmp_path):
    _skill(tmp_path / "core", "dates", "Dates in a plan.", "- Check every date against the trip span.")
    _skill(tmp_path / "acme", "dates", "Dates for Acme.", "- Acme trips start on a Monday, never a Sunday.")
    roots = roots_of([f"{tmp_path / 'core'}:core", f"{tmp_path / 'acme'}:acme"])
    v = triage("Acme trips start on a Monday, never a Sunday", roots=roots, loaded={"plugin:dates"})
    assert (v.owner, v.layer, v.verdict) == ("dates", "acme", "adherence")
    assert any("(acme)" in a or "(acme)" in b for a, b, _ in overlap(roots=roots, min_share=0.0))


def test_a_specialisation_is_skipped_by_name_not_by_substring(tmp_path):
    _skill(tmp_path, "dates", "Dates in a trip plan: check spans.", "- x")
    _skill(tmp_path, "acme-dates", "Dates in a trip plan for acme: check spans.", "- x",
           meta="metadata: {specialises: update-dates}")
    pairs = {(a, b) for a, b, _ in overlap(roots=roots_of([tmp_path]), min_share=0.3)}
    assert ("acme-dates", "dates") in pairs


def test_read_notes_takes_lists_boms_and_subfolders(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "n.json").write_text(json.dumps([{"id": "n1", "text": "x"}, {"id": "n2", "text": "y"}]))
    (tmp_path / "b.jsonl").write_text('\ufeff{"id": "n3", "text": "z"}\n', encoding="utf-8")
    (tmp_path / "c.json.bak").write_text('{"id": "n4", "text": "w"}')
    assert [n["id"] for n in read_notes(tmp_path, recursive=True)] == ["n1", "n2", "n3"]


def _skill(root, name, description, body, *, meta=""):
    d = Path(root) / name
    d.mkdir(parents=True, exist_ok=True)
    front = f"---\nname: {name}\ndescription: {description}\n" + (meta + "\n" if meta else "") + "---\n"
    (d / "SKILL.md").write_text(front + body + "\n")
