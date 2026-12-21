"""Assert opsward's command line has not moved since it was recorded.

``misc/cli_golden_py3XX.json`` were recorded from the **argh-based** CLI, before the
migration to ``cw`` and before any source edit; ``misc/cli_cases.txt`` is the corpus they
were recorded from. This test replays them against whatever dispatcher is installed now, so
neither a refactor here nor a new ``cw`` release can change what a shell sees without a test
going red.

Every case's exit code, stdout, stderr and normalised ``usage:`` line is asserted, and so is
the full ``--help`` body (``strict_help``). Nothing is advisory.

**One golden per CPython minor version, and that is not a workaround.** ``argparse`` is part
of the standard library and rewrites its own text between versions -- 3.12 stopped listing
``nargs='*'`` positionals among "the following arguments are required", and it changed how
``invalid choice`` quotes the choices. Those two cases are the *only* difference between the
3.10 and the 3.12 recording, they predate this repo's migration, and argh produces them
identically. A single golden asserted across a matrix would therefore fail for something
nobody caused, which is the fastest way to teach a team to ignore a red parity test.

To add a Python version to CI, record a golden for it (see CLAUDE.md, "CLI Pattern"). An
unrecorded version fails loudly rather than silently skipping: a parity test that quietly
does nothing is worse than no parity test.

**Windows** is asserted in full, with no content exceptions. It used to need six --
opsward printed ``misc\\docs\\...`` where POSIX printed ``misc/docs/...``, and reported
file sizes inflated by CRLF checkout (a 37-byte stub measured 40) -- but both were fixed
in #21 (display paths now render via ``PurePath.as_posix()``; ``.gitattributes`` pins
``eol=lf`` so a Windows checkout no longer inflates byte counts), so nothing is exempted
any more.
"""

import json
import platform
import re
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DIR = REPO_ROOT / "misc"

#: Previously the six cases whose *content* differed on Windows because of opsward's own
#: output (OS-separated paths, CRLF-inflated byte counts) -- fixed in #21. Kept as an empty
#: tuple, rather than deleted, so `expect_diff=` below still documents what it is for.
WINDOWS_CONTENT_DIFFS: list[list[str]] = []


def _golden_for_this_python() -> Path:
    """The golden recorded by the CPython running this test."""
    major, minor = sys.version_info[:2]
    path = GOLDEN_DIR / f"cli_golden_py{major}{minor}.json"
    if path.exists():
        return path
    recorded = sorted(p.name for p in GOLDEN_DIR.glob("cli_golden_py*.json"))
    pytest.fail(
        f"no CLI golden recorded for Python {major}.{minor} (have: {', '.join(recorded)}). "
        f"argparse's own wording differs between CPython versions, so each version in CI "
        f"needs its own recording. See CLAUDE.md, 'CLI Pattern', for how to make one."
    )


def _console_script() -> str:
    """The installed ``opsward`` executable, however this environment lays it out."""
    found = shutil.which("opsward")
    if found:
        return found
    # A venv whose bin/ is not on PATH -- common under `uv run` and tox.
    for name in ("opsward", "opsward.exe"):
        candidate = Path(sys.executable).parent / name
        if candidate.exists():
            return str(candidate)
    pytest.fail(
        "the `opsward` console script is not installed, so the CLI cannot be checked. "
        "Install the package (`pip install -e .`) before running this test."
    )


def _patch_release_hint(golden: Path, failure: str) -> str:
    """A note for a replay that failed on another patch release of the CPython minor version
    the golden was recorded on (argparse rewords its usage and error text between them,
    opsward#134); ``""`` when the releases match, the golden does not say, or a case changed
    its exit code (that is never argparse's wording)."""
    try:
        recorded = json.loads(golden.read_text(encoding="utf-8"))["recorded_with"]["python"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    running = platform.python_version()
    if not isinstance(recorded, str) or recorded == running:
        return ""
    if recorded.split(".")[:2] != running.split(".")[:2]:
        return ""
    if re.search(r"^returncode:", failure, re.M):
        return ""
    return (
        f"\n\nNote: {golden.name} was recorded on Python {recorded} and this is {running}. "
        f"If every difference above is argparse's own usage or error wording, it comes from "
        f"the patch release, not from the change: re-record on the patch release CI uses "
        f"(misc/docs/cli_goldens.md), after reading the diff."
    )


def test_cli_surface_is_unchanged():
    """Every recorded argv still produces the same exit code, stdout and stderr."""
    cw_testing = pytest.importorskip("cw.testing")
    golden = _golden_for_this_python()
    try:
        _replay(cw_testing, golden)
    except AssertionError as failure:
        hint = _patch_release_hint(golden, str(failure))
        if not hint:
            raise
        raise AssertionError(f"{failure}{hint}") from None


def _replay(cw_testing, golden: Path) -> None:
    cw_testing.assert_replay(
        golden,
        prog=[_console_script()],
        cwd=str(REPO_ROOT),
        # `diagnose` reads the user's global skill scope ($CLAUDE_CONFIG_DIR/skills) for
        # shadowing and listing-budget findings (opsward#35). Point it at nothing so the
        # recording and every replay see the same, empty, scope. Record with the same pin.
        env={"CLAUDE_CONFIG_DIR": str(REPO_ROOT / "tests" / "fixtures" / "no-such-config-dir")},
        strict_help=True,
        expect_diff=WINDOWS_CONTENT_DIFFS if sys.platform == "win32" else (),
    )


def test_a_failure_on_another_patch_release_says_so(tmp_path):
    golden = tmp_path / "cli_golden_py312.json"
    running = platform.python_version()
    other = ".".join(running.split(".")[:2] + ["0"])
    if other == running:
        other = ".".join(running.split(".")[:2] + ["99"])
    wording = "$ opsward x\nstderr:\n  - usage: a\n  + usage: b"

    def hint(recorded, failure=wording):
        golden.write_text(json.dumps({"recorded_with": {"python": recorded}}))
        return _patch_release_hint(golden, failure)

    assert f"recorded on Python {other}" in hint(other) and running in hint(other)
    assert hint(running) == ""  # the same release
    assert hint("2.7.18") == ""  # another minor version is another golden
    assert hint(None) == "" and hint(["3", "12"]) == ""
    assert hint(other, wording + "\nreturncode:\n  - 2\n  + 1") == ""  # never wording
    golden.write_text("{}")
    assert _patch_release_hint(golden, wording) == ""
