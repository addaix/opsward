"""Improvement candidates as unmerged PRs (opsward#95): the GitHub write is a fake `gh`; nothing real runs."""

import json

import pytest

from opsward import candidates as c


class FakeGh:
    def __init__(self, existing=()):
        self.calls, self.existing = [], set(existing)

    def __call__(self, *args):
        self.calls.append(args)
        if args[:2] == ("repo", "view"):
            return "main"
        if args[0] == "api" and "/git/ref/heads/" in args[1]:
            return "abc123"
        if args[:2] == ("pr", "list"):
            head = args[args.index("--head") + 1]
            return json.dumps([{"url": "u"}] if head in self.existing else [])
        if args[:2] == ("pr", "create"):
            return f"https://example.invalid/pull/{len(self.calls)}"
        return ""


def _cands(n):
    return [c.Candidate("stranded-rule", f"rule {i}", "skill:x", f"say {i}") for i in range(n)]


def test_each_candidate_becomes_one_branch_one_file_one_pr():
    gh = FakeGh()
    urls = c.open_candidates(_cands(2), "o/private", gh=gh)
    assert len(urls) == 2
    assert sum(a[:2] == ("pr", "create") for a in gh.calls) == 2
    assert sum(a[:3] == ("api", "-X", "PUT") for a in gh.calls) == 2
    put = next(a for a in gh.calls if a[:3] == ("api", "-X", "PUT"))
    assert "opsward-candidates/stranded-rule-rule-0.md" in put[3]
    assert "branch=opsward/stranded-rule-rule-0" in put
    assert not any(a[:2] == ("pr", "merge") for a in gh.calls)  # for a human: never merged here


def test_a_candidate_with_an_existing_branch_is_skipped():
    gh = FakeGh(existing={"opsward/stranded-rule-rule-0"})
    assert len(c.open_candidates(_cands(2), "o/private", gh=gh)) == 1
    assert not any("rule-0" in " ".join(a) for a in gh.calls if a[0] == "api")


def test_at_most_limit_are_opened_per_run():
    assert len(c.open_candidates(_cands(9), "o/private", gh=FakeGh(), limit=3)) == 3


def test_a_proposal_carries_the_name_and_description_but_nothing_else():
    body = _cands(1)[0].body()
    assert "rule 0" in body and "say 0" in body and "skill:x" in body


def test_a_bad_repo_is_refused_before_any_gh_call():
    gh = FakeGh()
    with pytest.raises(ValueError):
        c.open_candidates(_cands(1), "not a repo", gh=gh)
    assert not gh.calls


def test_stranded_candidates_pick_fleet_uncovered_non_stub_rows_once_per_name():
    row = {"scope": "fleet", "stub": False, "covered": False, "name": "A b", "owner": "CLAUDE.md", "description": "d"}
    rows = [row, dict(row), {**row, "covered": True, "name": "z"}, {**row, "stub": True, "name": "y"}, {**row, "scope": "project", "name": "w"}]
    assert [x.slug for x in c.stranded_candidates(rows)] == ["stranded-rule-a-b"]
