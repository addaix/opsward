"""Improvement candidates as unmerged PRs (opsward#95): the GitHub write is a fake `gh`; nothing real runs."""

import json

import pytest

from opsward import candidates as c


class FakeGh:
    """A fake `gh`: private by default; ``existing`` heads have a PR, ``branches`` have a ref."""

    def __init__(self, existing=(), *, private=True, branches=(), fail_on=None):
        self.calls, self.existing, self.private = [], set(existing), private
        self.branches, self.fail_on = set(branches), fail_on

    def __call__(self, *args):
        self.calls.append(args)
        if self.fail_on and self.fail_on(args):
            raise RuntimeError("gh: HTTP 500")
        if args[:2] == ("repo", "view"):
            return ("true" if self.private else "false") if "isPrivate" in args else "main"
        if args[0] == "api" and "/git/ref/heads/" in args[1]:
            branch = args[1].split("/git/ref/heads/")[1]
            if branch == "main":
                return "abc123"
            if branch in self.branches:
                return "refs/heads/" + branch
            raise RuntimeError("gh: Not Found (HTTP 404)")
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
    done = c.open_candidates(_cands(2), "o/private", gh=gh)
    assert len(done.urls) == 2 and not done.errors
    assert sum(a[:2] == ("pr", "create") for a in gh.calls) == 2
    assert sum(a[:3] == ("api", "-X", "PUT") for a in gh.calls) == 2
    first = _cands(1)[0]
    put = next(a for a in gh.calls if a[:3] == ("api", "-X", "PUT"))
    assert f"repos/o/private/contents/{first.path}" in put[3]
    assert f"branch={first.branch}" in put
    assert not any(a[:2] == ("pr", "merge") for a in gh.calls)  # for a human: never merged here


def test_a_candidate_that_already_has_a_pr_is_skipped():
    first = _cands(1)[0]
    gh = FakeGh(existing={first.branch})
    assert len(c.open_candidates(_cands(2), "o/private", gh=gh).urls) == 1
    assert not any(first.branch in " ".join(a) for a in gh.calls if a[0] == "api")


def test_a_branch_left_without_a_pr_is_resumed_not_wedged_on():
    first = _cands(1)[0]
    gh = FakeGh(branches={first.branch})
    done = c.open_candidates(_cands(1), "o/private", gh=gh)
    assert len(done.urls) == 1 and not done.errors
    assert not any(a[0] == "api" and a[1].endswith("/git/refs") for a in gh.calls)  # no second create


def test_one_failing_candidate_is_recorded_and_the_next_still_opens():
    gh = FakeGh(fail_on=lambda a: a[:3] == ("api", "-X", "PUT") and "rule-0" in a[3])
    done = c.open_candidates(_cands(2), "o/private", gh=gh)
    assert len(done.urls) == 1 and len(done.errors) == 1 and "HTTP 500" in done.errors[0]


def test_a_public_repo_is_refused_before_anything_is_written():
    gh = FakeGh(private=False)
    with pytest.raises(ValueError, match="not a private"):
        c.open_candidates(_cands(1), "o/public", gh=gh)
    assert not any(a[0] == "api" or a[:2] == ("pr", "create") for a in gh.calls)


def test_at_most_limit_are_opened_per_run():
    assert len(c.open_candidates(_cands(9), "o/private", gh=FakeGh(), limit=3).urls) == 3


def test_a_proposal_carries_the_name_and_description_but_nothing_else():
    cand = c.Candidate("stranded-rule", "rule 0", "skill:x", "say 0 @alice acme/x#3\nsecond line")
    body = cand.body()
    assert "rule 0" in body and "say 0" in body and "skill:x" in body
    assert "second line" in body and "\n\n\n" not in body
    assert "`say 0 @alice acme/x#3 second line`" in body  # inert: in a code span, on one line
    assert "memory body" not in body.lower() and len(body) < 600


def test_names_that_differ_only_by_case_punctuation_or_script_get_distinct_slugs():
    names = ["Use uv", "use-uv", "use uv!", "日本語", "ひらがな", "x" * 90, "x" * 91]
    slugs = [c.Candidate("stranded-rule", n, "o", "").slug for n in names]
    assert len(set(slugs)) == len(names)
    assert all(len(s) < 80 and set(s) <= set("abcdefghijklmnopqrstuvwxyz0123456789-") for s in slugs)
    assert len(c.stranded_candidates([
        {"scope": "fleet", "stub": False, "covered": False, "name": n, "owner": "o", "description": ""}
        for n in names
    ])) == len(names)


@pytest.mark.parametrize("repo", ["not a repo", "--help/x", "a/b/c", ""])
def test_a_bad_repo_is_refused_before_any_gh_call(repo):
    gh = FakeGh()
    with pytest.raises(ValueError):
        c.open_candidates(_cands(1), repo, gh=gh)
    assert not gh.calls


def test_stranded_candidates_pick_fleet_uncovered_non_stub_rows_once_per_name():
    row = {"scope": "fleet", "stub": False, "covered": False, "name": "A b", "owner": "CLAUDE.md", "description": "d"}
    rows = [row, dict(row), {**row, "covered": True, "name": "z"}, {**row, "stub": True, "name": "y"}, {**row, "scope": "project", "name": "w"}]
    (only,) = c.stranded_candidates(rows)
    assert only.name == "A b"
