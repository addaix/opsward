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
    routine = ("CHANGELOG.md", "pyproject.toml", "web/pnpm-lock.yaml", "app/registry.py")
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
        two.pr(f"feat: part {i}", f"part{i}.py")
    one.pr("fix: parts", "part0.py", "part1.py", day=8)
    two.pr("fix: part", "part0.py", day=20)  # too late
    s = r.repair_rate([one.path, two.path], since="2026-09-07", now=DAY + timedelta(days=30))
    assert s.points == {"2026-09-07": 0.167, "2026-09-14": None, "2026-09-21": None, "2026-09-28": None}
    assert (s.cases["2026-09-07"], s.cases["2026-09-14"], s.better) == (12, 1, "lower")
    early = r.repair_rate([one.path, two.path], since="2026-09-07", now=DAY + timedelta(days=14))
    assert early.points["2026-09-07"] is None  # a repair may still come


def test_a_folder_that_is_no_repository_is_said(tmp_path):
    with pytest.raises(RuntimeError, match="git could not read"):
        r.merged_prs(tmp_path)


def test_the_remotes_default_branch_is_read_not_the_one_checked_out(tmp_path):
    origin = Repo(tmp_path / "origin")
    origin.pr("feat: a clock", "clock.py")
    subprocess.run(["git", "clone", "-q", str(origin.path), str(tmp_path / "copy")], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path / "copy"), "checkout", "-q", "--orphan", "other"], check=True, capture_output=True)
    assert [pr.number for pr in r.merged_prs(tmp_path / "copy")] == [1]
