# CLI goldens

The CLI surface (every command, flag, `--help` body and error message) is pinned so a refactor cannot change it by accident. This page is the procedure for changing it on purpose.

`misc/cli_golden_py<major><minor>.json` records every argv in `misc/cli_cases.txt` — exit code, stdout, stderr, `usage:` line and the full `--help` body — and `tests/test_cli_parity.py` replays the one matching the running CPython. Adding a command or a flag will fail that test. Re-record **every** golden, each on its own interpreter:

```bash
CLAUDE_CONFIG_DIR=$PWD/tests/fixtures/no-such-config-dir \
python3.12 -m cw.testing characterize opsward --cases misc/cli_cases.txt \
    -o misc/cli_golden_py312.json
```

The recorder runs the `opsward` that is first on `PATH`: put the recording environment's `bin` first (`PATH=/tmp/py312/bin:$PATH`), or it records another installed copy, silently. In the diff, only the cases you meant to change may differ.

The `CLAUDE_CONFIG_DIR` pin matters: `diagnose` reads the user's global skill scope (`$CLAUDE_CONFIG_DIR/skills`, default `~/.claude/skills`) for shadowing and listing-budget findings, and `tests/test_cli_parity.py` replays with the same pin so the recording and every replay see an empty scope.

Put the resulting diff in the PR. Never re-record to make a red test green without first reading what changed.

Two rules for the corpus:

- **No case may print an absolute path.** The goldens are committed and have to replay on someone else's machine, so `--format json` and `install-skills` happy paths are deliberately excluded (both name the *resolved* project root).
- **Record on the patch release CI uses, not only the same minor version.** `argparse` also rewords its usage and error text between patch releases of one minor version: the "the following arguments are required" line for a command with two positionals differs between 3.12.1 and 3.12.12, so a golden recorded on a local 3.12.1 fails on CI's 3.12.x for cases nobody touched. CI's interpreter comes from uv and floats to the latest patch release, so record on the latest one, the release the last CI run used: its pytest header says it (`gh run view <run id> -R addaix/opsward --log | grep "platform linux -- Python 3.12"`). Record with that interpreter, e.g. `uv venv -p 3.12.16 /tmp/py312` then `/tmp/py312/bin/python -m cw.testing characterize ...` with this package installed in it. Each golden stores the release it was recorded on (`recorded_with.python`); when a replay on another patch release fails with no exit code changed, `tests/test_cli_parity.py` ends its failure with a note saying so.
- **One golden per CPython version in the CI matrix.** `argparse` is stdlib and rewrites its own text between versions — 3.12 stopped listing `nargs='*'` positionals among "the following arguments are required", and changed how `invalid choice` quotes the choices. Those are the only two cases that differ between the 3.10 and 3.12 recordings. Adding a version to `[tool.wads.ci.testing]` means recording a golden for it; the test fails loudly rather than skipping if one is missing.

The dispatch itself follows the SSOT pattern: `opsward/cli.py` owns the `_dispatch_funcs` mapping (name → command; `decision` is the one nested group) and `opsward/__main__.py` only runs `cw.dispatch(_dispatch_funcs)`. Do not pass `prog=`: leaving it to `argparse` is what keeps `python -m opsward` reporting `__main__.py` and the console script reporting `opsward`, which the goldens record.
