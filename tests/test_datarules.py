"""Tests for opsward.datarules: patterns as data, checked on examples, diffed over a corpus."""

from opsward.datarules import PatternRule, behaviour_diff, check, load_rules, plain, save_rules
from opsward.triage import Proposal, ProposalStore

DAY = PatternRule(
    "day-n",
    "the word Day and a number: Day 3",
    positive=["Day 3", "DAY 12 - Munich"],
    negative=["Days later we met"],
    pattern=r"(?i)^day\s+\d+\b",
)
TAG = PatternRule("tag-n", "the German Tag and a number: Tag 3", ["Tag 3"], ["Tagesausflug"], r"^Tag\s+\d+\b")


def test_check_reports_missed_and_wrong_examples():
    assert check(DAY) == {"missed": [], "wrong": []}
    loose = PatternRule("loose", "anything starting with Day", ["Day 3"], ["Days later"], r"^Day")
    assert check(loose) == {"missed": [], "wrong": ["Days later"]}


def test_diff_and_plain_never_show_the_pattern(tmp_path):
    corpus = ["Day 3", "Tag 3", "Tag 4 - Berlin", "Tagesausflug nach Dachau", "Lunch at noon"]
    diff = behaviour_diff([DAY], [DAY, TAG], corpus)
    assert diff == {"now_read": ["Tag 3", "Tag 4 - Berlin"], "no_longer_read": []}
    text = plain(TAG, diff=diff)
    assert "would now be read: Tag 3; Tag 4 - Berlin" in text and TAG.pattern not in text
    save_rules([DAY, TAG], tmp_path / "rules.json")
    assert [r.id for r in load_rules(tmp_path / "rules.json")] == ["day-n", "tag-n"]


def test_a_pattern_proposal_goes_through_the_same_store(tmp_path):
    st = ProposalStore(tmp_path / "p.jsonl", approvers={"*": "lead"})
    p = st.add(Proposal("pattern", "day-headings", "acme", plain(TAG), evidence=["note-7"]))
    st.decide(p.id, "approved", by="lead")
    assert st[p.id].status == "approved"
