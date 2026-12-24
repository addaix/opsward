"""The share of merged pull requests that were repaired, on small made-up repositories."""

import os
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from opsward import repairs as r

DAY = datetime(2026, 9, 7, 12, tzinfo=timezone.utc)  # a Monday


class Repo:
    """A repository in which every change is a merged pull request."""

    def __init__(self, path):
        self.path, self.number = path, 0
        path.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *args, at=DAY):
        env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "PATH": os.environ["PATH"],
               "GIT_AUTHOR_DATE": at.isoformat(), "GIT_COMMITTER_DATE": at.isoformat()}  # fmt: skip
        who = ("-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false")
        subprocess.run(["git", "-C", str(self.path), *who, *args], check=True, env=env, capture_output=True)

    def change(self, *files):
        for f in files:
            (self.path / f).parent.mkdir(parents=True, exist_ok=True)
            with (self.path / f).open("a") as fh:
                fh.write(f"{self.number}\n")
        self.git("add", "-A")

    def pr(self, title, *files, day=0.0, body="", number=True):
        self.number += 1
        self.change(*files)
        subject = f"{title} (#{self.number})" if number else title
        self.git("commit", "-q", "-m", f"{subject}\n\n{body}", at=DAY + timedelta(days=day))
        return self.number

    def pairs(self, **kw):
        return [(p.first.number, p.fix.number, p.files) for p in r.repairs(r.merged_prs(self.path), **kw)]


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path / "one")


def test_a_file_changed_again_by_a_fix_within_two_weeks_is_a_repair(repo):
    first = repo.pr("feat: a clock", "clock.py", "face.py")
    repo.pr("feat: a second hand", "clock.py", day=2)  # says nothing of a fix
    fix = repo.pr("fix: the clock runs backwards", "clock.py", day=5)
    assert repo.pairs() == [(first, fix, ("clock.py",)), (first + 1, fix, ("clock.py",))]


def test_a_fix_too_late_or_elsewhere_repairs_nothing(repo):
    repo.pr("feat: a clock", "clock.py")
    repo.pr("fix: the bell", "bell.py", day=1)
    repo.pr("fix: the clock", "clock.py", day=15)
    assert repo.pairs() == []
    assert repo.pairs(within_days=20) == [(1, 3, ("clock.py",))]


def test_a_commit_of_the_pull_request_may_say_it_fixes(repo):
    repo.pr("feat: a clock", "clock.py")
    repo.pr("feat: a face", "clock.py", day=1, body="Fixes #9")  # closes an issue: no fix
    repo.pr("feat: hands", "clock.py", day=2, body="* feat: hands\n* fix(clock): the hour\n")
    assert repo.pairs() == [(1, 3, ("clock.py",)), (2, 3, ("clock.py",))]


def test_a_commit_that_is_no_pull_request_does_not_count(repo):
    repo.pr("feat: a clock", "clock.py")
    repo.pr("fix: pushed to main", "clock.py", day=1, number=False)
    assert repo.pairs() == [] and len(r.merged_prs(repo.path)) == 1


def test_a_file_most_pull_requests_change_links_nothing(repo):
    routine = ("CHANGELOG.md", "pyproject.toml", "web/pnpm-lock.yaml", "bun.lockb", "Cargo.toml", "app/registry.py")
    for i in range(12):
        repo.pr(f"{'fix' if i % 2 else 'feat'}: part {i}", f"part{i}.py", *routine, day=i / 10)
    assert repo.pairs() == []
    # the registry is known only by how often it is changed, the others by name
    assert {f for _, _, files in repo.pairs(common_share=1) for f in files} == {"app/registry.py"}


def test_a_merge_commit_is_a_pull_request_too(repo):
    repo.pr("feat: a clock", "clock.py")
    repo.git("checkout", "-q", "-b", "side")
    repo.change("clock.py")
    repo.git("commit", "-q", "-m", "fix: the hour", at=DAY + timedelta(days=1))
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "side", "-m", "Merge pull request #7 from a/side\n\nBetter hours",
             at=DAY + timedelta(days=2))  # fmt: skip
    pr = r.merged_prs(repo.path)[-1]
    assert (pr.number, pr.title, pr.fixes, pr.files) == (7, "Better hours", True, frozenset({"clock.py"}))
    assert repo.pairs() == [(1, 7, ("clock.py",))]


def test_the_share_per_week_over_several_repositories(tmp_path):
    one, two = Repo(tmp_path / "one"), Repo(tmp_path / "two")
    for i in range(6):
        one.pr(f"feat: part {i}", f"part{i}.py")
        two.pr(f"feat: piece {i}", f"piece{i}.py")
    one.pr("fix: parts", "part0.py", "part1.py", day=8)
    two.pr("fix: piece", "piece0.py", day=20)  # too late
    s = r.repair_rate([one.path, two.path], since="2026-09-07", now=DAY + timedelta(days=30))
    assert s.points == {"2026-09-07": 0.167, "2026-09-14": None, "2026-09-21": None, "2026-09-28": None}
    assert (s.cases["2026-09-07"], s.cases["2026-09-14"], s.better) == (12, 1, "lower")
    early = r.repair_rate([one.path, two.path], since="2026-09-07", now=DAY + timedelta(days=14))
    assert early.points["2026-09-07"] is None  # a repair may still come


def test_a_folder_that_is_no_repository_is_said(tmp_path):
    with pytest.raises(RuntimeError, match="git could not read"):
        r.merged_prs(tmp_path)


def test_a_file_a_few_pull_requests_change_links_them_whatever_their_number(repo):
    repo.pr("feat: core", "core.py", "versioning.py")
    repo.pr("fix: core", "core.py", "versioning.py", day=1)
    for i in range(12):
        repo.pr(f"feat: part {i}", f"part{i}.py", day=2)
        if i in (7, 11):  # the tenth pull request changed the answer once
            assert repo.pairs() == [(1, 2, ("core.py", "versioning.py"))]


def test_two_weeks_to_the_second_is_still_within(repo):
    repo.pr("feat: a clock", "clock.py")
    repo.pr("fix: the clock", "clock.py", day=14)
    assert len(repo.pairs()) == 1
    repo.pr("feat: a bell", "bell.py", day=20)
    repo.pr("fix: the bell", "bell.py", day=34 + 1 / 86400)
    assert len(repo.pairs()) == 1


def test_the_order_of_merging_counts_not_the_dates(repo):
    repo.pr("feat: a clock", "clock.py", day=3)
    repo.pr("fix: the clock", "clock.py", day=1.9)
    assert repo.pairs() == [(1, 2, ("clock.py",))]
    assert [p.number for p in r.merged_prs(repo.path, since="2026-09-10")] == [1]


def test_any_byte_a_message_or_a_path_can_hold(repo):
    odd = ("a file.py", "\u00e9t\u00e9.py", 'quo"te.py', "two\nlines.py")
    repo.pr("feat: odd \x1e names \x1f", *odd, body="one\x1etwo\x1fthree\n\nfour")
    repo.git("commit", "-q", "--allow-empty", "-m", "chore: empty (#9)", at=DAY)
    first, *_, empty = r.merged_prs(repo.path)
    assert first.files == set(odd) and first.number == 1
    assert (empty.number, empty.files) == (9, frozenset())


def test_a_merge_under_the_title_of_the_pull_request_is_read_by_its_commits(repo):
    repo.pr("fix: long ago", "old.py")
    repo.git("checkout", "-q", "-b", "side")
    repo.change("clock.py")
    repo.git("commit", "-q", "-m", "fix: the hour")
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "side", "-m", "Better hours (#7)")
    repo.pr("Merge pull request #8 from a/b", "clock.py", number=False)  # one parent: a squash
    assert [(p.number, p.fixes) for p in r.merged_prs(repo.path)] == [(1, True), (7, True), (8, False)]


@pytest.mark.parametrize("title", [
    "fix: x", "Bugfix: crash on start", "BUG: wrong hour", "Reverting the clock", "Correct the hour",
    "Resolve crash when empty", 'Revert "feat: a clock"', "Hotfix the bell", "Repair the clock", "fix(clock)!: x",
])  # fmt: skip
def test_titles_that_say_a_fix(title):
    assert r.says_fix(title)


@pytest.mark.parametrize("title", [
    "feat(repairs): which were repaired", "feat(fix-at-source): a hook", "feat: fixed-width columns",
    "test: regression tests for the parser", "docs: how to fix a broken install", "A fixed-width font",
    "Linear regression model", "Prefix the names", "The correct hour",
])  # fmt: skip
def test_titles_that_do_not(title):
    assert not r.says_fix(title)


# --- what a checkout knows ------------------------------------------------------------------------


def _clone(repo, to, *options):
    url = repo.path.as_uri()
    subprocess.run(["git", "clone", "-q", *options, url, str(to)], check=True, capture_output=True)
    return to


def _fetched(clone, at):
    head = clone / ".git" / "FETCH_HEAD"
    head.touch()
    os.utime(head, (at.timestamp(), at.timestamp()))


def _twelve(repo):
    for i in range(12):
        repo.pr(f"feat: part {i}", f"part{i}.py")
    return repo


def _week(*repos, **kw):
    s = r.repair_rate(repos, since="2026-09-07", now=DAY + timedelta(days=30), **kw)
    return s.points["2026-09-07"], s.cases["2026-09-07"]


def test_one_repository_in_several_checkouts_counts_once(repo, tmp_path):
    _twelve(repo).pr("fix: part", "part0.py", day=1)
    clone = _clone(repo, tmp_path / "clone")
    _fetched(clone, DAY + timedelta(days=29))
    assert _week(repo.path) == _week(repo.path, clone, repo.path) == (0.077, 13)


def test_a_checkout_that_was_not_fetched_since_says_nothing(repo, tmp_path):
    clone = _clone(_twelve(repo), tmp_path / "clone")
    repo.pr("fix: parts", *(f"part{i}.py" for i in range(6)), day=8)
    assert _week(clone) == (None, 0)  # its last word is of the first day
    _fetched(clone, DAY + timedelta(days=5))
    assert _week(clone) == (None, 0)
    assert _week(clone, repo.path) == (0.5, 12)


def test_a_folder_that_cannot_be_read_does_not_lose_the_others(repo, tmp_path):
    empty, lost = Repo(tmp_path / "empty"), []
    (tmp_path / "none").mkdir()
    got = _week(_twelve(repo).path, tmp_path / "none", empty.path, on_error=lambda p, e: lost.append(p.name))
    assert got == (0.0, 12) and lost == ["none"] and r.merged_prs(empty.path) == []
    with pytest.warns(UserWarning, match="left out"):
        _week(tmp_path / "none")


def test_where_a_shallow_history_was_cut_is_not_read(repo, tmp_path):
    repo.pr("feat: a", "a.py")
    repo.pr("feat: b", "b.py")
    repo.pr("feat: c", "c.py")
    repo.pr("fix: a", "a.py", day=1)
    assert [p.number for p in r.merged_prs(_clone(repo, tmp_path / "cut", "--depth", "2"))] == [4]


def test_a_partial_clone_is_not_fetched_into(repo, tmp_path):
    repo.git("config", "uploadpack.allowFilter", "true")
    clone = _clone(_twelve(repo), tmp_path / "part", "--filter=tree:0", "--no-checkout")
    before = sorted(p.name for p in (clone / ".git" / "objects").rglob("*"))
    try:
        r.merged_prs(clone)
    except RuntimeError:  # what is missing is said, by a git that knows how to refuse
        pass
    if _git_version() >= (2, 45):
        assert before == sorted(p.name for p in (clone / ".git" / "objects").rglob("*"))


def _git_version():
    said = subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout
    return tuple(int(n) for n in said.split()[2].split(".")[:2])


def test_the_callers_git_settings_change_nothing(repo, tmp_path, monkeypatch):
    repo.pr("feat: a clock", "docs/clock.md")
    clean = r.merged_prs(repo.path)
    other = Repo(tmp_path / "other")
    other.pr("feat: elsewhere", "x.py")
    monkeypatch.setenv("GIT_DIR", str(other.path / ".git"))
    repo.git("config", "log.showSignature", "true")
    repo.git("config", "diff.relative", "true")
    assert r.merged_prs(repo.path) == clean
    assert r.merged_prs(repo.path / "docs")[0].files == clean[0].files
    repo.git("branch", "docs")  # a branch and a folder of one name
    assert r.merged_prs(repo.path, branch="docs") == clean


def test_without_the_remotes_head_its_main_is_read(repo, tmp_path):
    clone = _clone(_twelve(repo), tmp_path / "clone")
    for args in (["remote", "set-head", "origin", "--delete"], ["checkout", "-q", "HEAD~5"]):
        subprocess.run(["git", "-C", str(clone), *args], check=True, capture_output=True)
    assert len(r.merged_prs(clone)) == 12


def test_the_remotes_default_branch_is_read_not_the_one_checked_out(tmp_path):
    origin = Repo(tmp_path / "origin")
    origin.pr("feat: a clock", "clock.py")
    subprocess.run(["git", "clone", "-q", str(origin.path), str(tmp_path / "copy")], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path / "copy"), "checkout", "-q", "--orphan", "other"], check=True, capture_output=True)
    assert [pr.number for pr in r.merged_prs(tmp_path / "copy")] == [1]
