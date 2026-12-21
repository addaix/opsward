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


def _patch_release_hint(golden: Path) -> str:
    """Why a replay may differ for a reason nobody caused: the golden was recorded on another
    patch release of this CPython minor version (argparse rewords its usage and error text
    between them, opsward#134); ``""`` when the releases match or the golden does not say."""
    try:
        recorded = json.loads(golden.read_text(encoding="utf-8"))["recorded_with"]["python"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    running = platform.python_version()
    if recorded == running:
        return ""
    return (
        f"\n\nNote: {golden.name} was recorded on Python {recorded} and this is {running}. "
        f"argparse's usage and error wording changes between patch releases, so a case the "
        f"change never touched can differ here. Record goldens on the patch release CI uses "
        f"(misc/docs/cli_goldens.md), and read the diff before re-recording."
    )


def test_cli_surface_is_unchanged():
    """Every recorded argv still produces the same exit code, stdout and stderr."""
    cw_testing = pytest.importorskip("cw.testing")
    golden = _golden_for_this_python()
    try:
        _replay(cw_testing, golden)
    except AssertionError as failure:
        hint = _patch_release_hint(golden)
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
    golden.write_text(json.dumps({"recorded_with": {"python": "3.0.0"}}))
    hint = _patch_release_hint(golden)
    assert "recorded on Python 3.0.0" in hint and platform.python_version() in hint
    golden.write_text(json.dumps({"recorded_with": {"python": platform.python_version()}}))
    assert _patch_release_hint(golden) == ""
    golden.write_text("{}")
    assert _patch_release_hint(golden) == ""
