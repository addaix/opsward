"""Tests for opsward.decision_check and `opsward decision check`: what fails a build, and what must not."""

import contextlib
import io
import subprocess

import cw
import pytest

from opsward.cli import _dispatch_funcs
from opsward.decision_check import check

OLD = "# 0001 — Old\n\n## Status\n\nSuperseded by [0002](0002-new.md) (2026-02-01)\n"
NEW = "# 0002 — New\n\n## Status\n\nAccepted. Supersedes [0001](0001-old.md)\n"


@pytest.fixture
def repo(tmp_path):
    """A repository of the given files, tracked: ``repo({"docs/adr/0001-x.md": "..."})``."""

    def make(files):
        for name, text in files.items():
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for args in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", "-C", str(tmp_path), *args], check=True)
        return tmp_path

    return make


def _problems(root, *, fails=True):
    return [str(f) for f in check(root) if f.fails is fails]


def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cw.dispatch(_dispatch_funcs, argv, out=out, err=err)
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue(), err.getvalue()


@pytest.mark.parametrize("folder", ["docs/adr", "misc/docs/decisions", "adrs"])
def test_sound_records_pass(repo, folder):
    root = repo(
        {
            f"{folder}/0001-old.md": OLD,
            f"{folder}/0002-new.md": NEW
            + "\nSee [the code](../../pkg.py) and `[x](NNNN-slug.md)`.\n"
            if folder.count("/") == 1
            else NEW,
            f"{folder}/0000-template.md": "Superseded by [NNNN](NNNN-title.md)\n",
            "pkg.py": f'"""Old way: ADR 0001; now {folder}/0002-new.md and ADR-0002."""\n',
        }
    )
    assert check(root) == []


@pytest.mark.parametrize(
    "files, problem",
    [
        (
            {"docs/adr/0002-other.md": "# x\n"},
            "id 2 is already taken by docs/adr/0002-new.md",
        ),
        (
            {"docs/adr/0001-old.md": "# Old\n\n**Status:** Accepted\n"},
            "docs/adr/0001-old.md does not name 2 back",
        ),
        (
            {"docs/adr/0002-new.md": "# New\n\n**Status:** Accepted\n"},
            "docs/adr/0002-new.md does not name 1 back",
        ),
        (
            {"docs/adr/0003-c.md": "# C\n\n**Status:** Superseded by ADR-0009\n"},
            "there is no such record here",
        ),
        (
            {"docs/adr/0003-c.md": "# C\n\nSee [it](../gone.md).\n"},
            "links to ../gone.md",
        ),
        (
            {"README.md": "See [it](docs/adr/0007-gone.md).\n"},
            "links to docs/adr/0007-gone.md",
        ),
        (
            {"pkg.py": "# why: docs/adr/0007-gone.md\n"},
            "names the record docs/adr/0007-gone.md",
        ),
    ],
)
def test_a_broken_link_fails(repo, files, problem):
    root = repo({"docs/adr/0001-old.md": OLD, "docs/adr/0002-new.md": NEW, **files})
    found = _problems(root)
    assert len(found) == 1 and problem in found[0], found


def test_what_may_be_right_is_a_note_not_a_failure(repo):
    root = repo(
        {
            "docs/adr/0001-old.md": OLD,
            "docs/adr/0002-new.md": NEW,
            "pkg.py": "# as in ADR-0042, and other/docs/decisions/0003-x.md\n",
            "notes.md": "The other package says so in `docs/adr/0042-theirs.md`.\n",
            "tests/test_x.py": 'NAME = "docs/adr/0008-made-up.md"\n',
        }
    )
    assert _problems(root) == []
    assert len(_problems(root, fails=False)) == 4


def test_dated_names_fences_ignored_lines_and_urls_are_left_alone(repo):
    root = repo(
        {
            "adr/2026-01-02-a.md": "# A\n",
            "adr/2026-03-04-b.md": "# B\n\n```\n[x](gone.md)\n```\n",
            "docs/adr/0001-old.md": OLD,
            "docs/adr/0002-new.md": NEW,
            "a.py": "# docs/adr/0009-gone.md  opsward: ignore-path\n# https://x.org/docs/adr/0009-gone.md\n",
        }
    )
    assert check(root) == []


def test_the_command_exits_by_the_result(repo, tmp_path_factory):
    root = repo({"docs/adr/0001-old.md": OLD, "docs/adr/0002-new.md": NEW})
    rc, out, _ = _run(["decision", "check", "-p", str(root)])
    assert rc in (0, None) and "every link resolves" in out
    (root / "docs/adr/0002-new.md").unlink()
    rc, out, _ = _run(["decision", "check", "-p", str(root)])
    assert rc == 1 and "docs/adr/0001-old.md:5" in out
    rc, _, err = _run(["decision", "check", "-p", str(tmp_path_factory.mktemp("bare"))])
    assert rc == 2 and "not a git repository" in err
