"""Tests for opsward.decision_check and `opsward decision check`: what fails a build, and what must not."""

import contextlib
import io
import subprocess
import time
from pathlib import Path

import cw
import pytest

from opsward.cli import _dispatch_funcs
from opsward.decision_check import check, check_texts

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


def _commit(root, message="x"):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    for args in (["add", "-A"], [*who, "commit", "-qm", message]):
        subprocess.run(["git", "-C", str(root), *args], check=True)


PAIR = {"docs/adr/0001-old.md": OLD, "docs/adr/0002-new.md": NEW}


@pytest.mark.parametrize("folder", ["docs/adr", "misc/docs/decisions", "adrs"])
def test_sound_records_pass(repo, folder):
    root = repo(
        {
            f"{folder}/0001-old.md": OLD,
            f"{folder}/0002-new.md": NEW,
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
            {"docs/adr/0001-old.md": "# Old\n\nAccepted\n"},
            "docs/adr/0002-new.md:5: tells of",
        ),
        (
            {"docs/adr/0002-new.md": "# New\n\nAccepted\n"},
            "docs/adr/0001-old.md:5: tells of",
        ),
        (
            {"docs/adr/0002-new.md": "# New\n\nin 0001-day steps, $0001, 12-month\n"},
            None,
        ),
        (
            {"docs/adr/0003-c.md": "Superseded by [3. New way](0009-new.md)\n"},
            "links to 0009-new.md",
        ),
        (
            {"docs/adr/0003-c.md": "status: x\nsuperseded-by: ADR-0002\n"},
            "docs/adr/0003-c.md:2: tells of",
        ),
        (
            {"docs/adr/0003-c.md": 'See [it](../gone.md "why").\n'},
            "links to ../gone.md",
        ),
        (
            {"docs/adr/0003-c.md": "- ```\n  [a](x.md)\n  ```\n\n[it](../gone.md)\n"},
            "0003-c.md:5: links to",
        ),
        (
            {"README.md": "See [it](docs/adr/0007-gone.md#why).\n"},
            "links to docs/adr/0007-gone.md",
        ),
    ],
)
def test_a_broken_link_fails(repo, files, problem):
    found = _problems(repo({**PAIR, **files}))
    if problem is None:  # "0001-day" reads as the id: a miss, on the cheap side
        assert found == []
    else:
        assert len(found) == 1 and problem in found[0], found


def test_a_path_in_code_fails_only_when_the_record_was_once_here(repo):
    root = repo({**PAIR, "docs/adr/0003-gone.md": "# x\n", "pkg/a.py": "# why: docs/adr/0003-gone.md\n",
                 "pkg/b.py": "# their docs/adr/0009-theirs.md, and ADR-0042\n"})  # fmt: skip
    _commit(root)
    assert _problems(root) == []
    assert len(_problems(root, fails=False)) == 2
    (root / "docs/adr/0003-gone.md").unlink()
    _commit(root)
    assert _problems(root) == [
        "pkg/a.py:1: names the record docs/adr/0003-gone.md, which is gone"
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Superseded by 2024 guidelines; supersedes 1000 lines, 100% of 802.11 and 404 handlers",
        "Superseded by [0012](https://example.com/docs/adr/0012-x.md)",
        "Superseded by ADR-0012 of the other project",
        "Not superseded by [0002](0002-new.md). If superseded by 0002 later, update.",
        "[a](<0001-old.md>) [b](my%20file.md) [c](a(b).md) [d](0002-new.md?plain=1) [e](0002-new.md 'T')",
        "[a](data:image/png;base64,AA.md) [b](tel:1.23) [c](MAILTO:a@b.co) [d](//cdn.x/y.js) [e](~/n.md)",
        "[a](../../issues/3) [b](../../../other/README.md) [c](..\\x.md) [d](www.example.com) \\[e\\](gone.md)",
        "``[a](gone.md)`` `a\n[b](gone.md)` <!-- [c](NNNN-title.md)\n[d](gone.md) --> arr[0](foo)",
        "    [a](gone.md)",
        "> ```\n> [a](gone.md)\n> ```",
        "```md\n```py\n[a](gone.md)\n```",
        "[a](../../built/out.html) [b](../../sub/README.md)",
        "[a](gone.md) <!-- opsward: ignore-path -->\n<!-- opsward: ignore-path -->\n[a](gone.md)",
    ],
)
def test_what_is_no_proof_of_a_broken_link_does_not_fail(repo, text):
    files = {**PAIR, "docs/adr/0003-c.md": f"# C\n\n{text}\n", "docs/adr/my file.md": "x",
             "docs/adr/a(b).md": "x", ".gitignore": "built/\n"}  # fmt: skip
    root = repo(files)
    entry = "160000," + "1" * 40 + ",sub"  # a submodule that is not checked out
    subprocess.run(
        ["git", "-C", str(root), "update-index", "--add", "--cacheinfo", entry],
        check=True,
    )
    assert _problems(root) == []


def test_a_record_that_could_not_be_read_is_not_called_silent(repo):
    root = repo({"docs/adr/0001-old.md": OLD, "docs/adr/0002-new.md": "x"})
    (root / "docs/adr/0002-new.md").write_bytes(
        "caf\xe9 supersedes 0001".encode("latin-1")
    )
    assert check(root) == []


def test_names_that_are_not_a_second_record(repo):
    names = ["adr/2026-01-02-a.md", "adr/2026-03-04-b.md", "adr/2024-a.md", "adr/2024-b.md", "docs/adr/0001-old.fr.md",
             "docs/adr/0001-old-notes.md", "docs/adr/0001-old-appendix.md", "tests/fixtures/docs/adr/0001-x.md"]  # fmt: skip
    assert check(repo({**PAIR, **dict.fromkeys(names, "x\n")})) == []


@pytest.mark.parametrize(
    "unit",
    [
        "<!-- ",
        "](a#",
        '](a "',
        "supersedes [",
        "` ",
        "supersedes" + " " * 900,
        "docs/adr/",
    ],
)
def test_hostile_text_is_read_in_linear_time(unit):
    text = (unit * (100_000 // len(unit))).replace("] ", "]\n")
    lines = "\n".join(text[i : i + 3000] for i in range(0, len(text), 3000))
    start = time.monotonic()
    check_texts(
        {"docs/adr/0001-x.md": lines, "a.py": lines},
        names=["docs/adr/0001-x.md", "a.py"],
    )
    assert time.monotonic() - start < 5  # a quadratic scan takes minutes


def test_this_repository_passes_its_own_check():
    root = Path(__file__).resolve().parent.parent
    if not (root / ".git").exists():
        pytest.skip("not a checkout")
    assert _problems(root) == []


def test_the_command_exits_by_the_result(repo, tmp_path_factory):
    root = repo(PAIR)
    rc, out, _ = _run(["decision", "check", "-p", str(root)])
    assert rc in (0, None) and "no broken link" in out
    (root / "docs/adr/0002-new.md").write_text("# New\n")
    rc, out, _ = _run(["decision", "check", "-p", str(root)])
    assert rc == 1 and "docs/adr/0001-old.md:5" in out
    rc, _, err = _run(["decision", "check", "-p", str(tmp_path_factory.mktemp("bare"))])
    assert rc == 2 and "as a git repository: fatal" in err
