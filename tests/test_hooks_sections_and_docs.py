"""Hooks as Claude Code reads them, sections with sub-headings, and the docs folder in use."""

import json

import pytest

from opsward.generate import generate, generate_skills
from opsward.lint import lint
from opsward.scan import _docs_dir, docs_dir_for, scan
from opsward.score import (
    _dim_architecture,
    _dim_conventions,
    _find_section,
    diagnose,
    validate_hooks_config,
)


def _config(event, handler, **entry):
    return {"hooks": {event: [{**entry, "hooks": [handler]}]}}


COMMAND = {"type": "command", "command": "echo hi"}


# -- hook events and handler types --


@pytest.mark.parametrize(
    "event",
    ["PreToolUse", "PermissionRequest", "PostToolUseFailure", "SubagentStart", "Setup"]
    + ["TeammateIdle", "ConfigChange", "WorktreeCreate", "PostCompact", "SessionEnd"],
)
def test_todays_events_are_known(event):
    assert validate_hooks_config(_config(event, COMMAND)) == []


def test_an_unknown_event_is_still_reported():
    assert validate_hooks_config(_config("PostToolUsed", COMMAND)) == [
        "unknown hook event 'PostToolUsed'"
    ]


@pytest.mark.parametrize(
    "handler",
    [
        COMMAND,
        {"type": "http", "url": "https://hooks.example.com/x", "timeout": 30},
        {"type": "mcp_tool", "server": "s", "tool": "t"},
        {"type": "prompt", "prompt": "Is it done? $ARGUMENTS"},
        {"type": "agent", "prompt": "Check the tests"},
    ],
)
def test_every_handler_type_is_accepted_and_needs_its_fields(handler):
    assert validate_hooks_config(_config("Stop", handler)) == []
    for field in set(handler) - {"type", "timeout"}:
        partial = {k: v for k, v in handler.items() if k != field}
        (violation,) = validate_hooks_config(_config("Stop", partial))
        assert f"`{field}`" in violation


@pytest.mark.parametrize("handler", ["echo", {}, {"command": "x"}, {"type": ["command"]}])
def test_a_handler_without_a_type_is_reported(handler):
    (violation,) = validate_hooks_config(_config("Stop", handler))
    assert "each hook needs `type: command` and a `command`" in violation


def test_an_unknown_handler_type_is_named():
    (violation,) = validate_hooks_config(_config("Stop", {"type": "comand", "command": "x"}))
    assert "unknown hook type 'comand'" in violation


# -- where hooks are read from --


def _write(root, name, data):
    path = root / ".claude" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data))
    return path


@pytest.mark.parametrize("name", ["settings.json", "settings.local.json", "hooks.json"])
def test_hooks_are_found_in_each_file(tmp_path, name):
    path = _write(tmp_path, name, _config("Stop", COMMAND))
    result = scan(tmp_path, claude_config_dir=None)
    assert result.hooks_path == path
    suggestions = diagnose(result).suggestions
    assert not any("hooks" in s.lower() and ".claude/" in s for s in suggestions)


def test_a_settings_file_without_hooks_does_not_hide_the_hooks(tmp_path):
    _write(tmp_path, "settings.json", {"permissions": {"allow": []}})
    path = _write(tmp_path, "settings.local.json", _config("Stop", COMMAND))
    assert scan(tmp_path, claude_config_dir=None).hooks_path == path


def test_settings_that_hold_no_hooks_are_no_hooks(tmp_path):
    _write(tmp_path, "settings.json", {"permissions": {"allow": []}})
    _write(tmp_path, "settings.local.json", ["not an object"])
    result = scan(tmp_path, claude_config_dir=None)
    assert result.hooks_path is None and result.hooks_config is None


def test_the_file_claude_code_reads_comes_before_hooks_json(tmp_path):
    _write(tmp_path, "hooks.json", _config("Stop", COMMAND))
    path = _write(tmp_path, "settings.json", _config("PostToolUse", COMMAND))
    assert scan(tmp_path, claude_config_dir=None).hooks_path == path


def test_the_suggestion_names_the_file_the_hooks_are_in(tmp_path):
    _write(tmp_path, "settings.json", _config("Nope", COMMAND))
    suggestions = diagnose(scan(tmp_path, claude_config_dir=None)).suggestions
    assert any("Fix the hooks config in .claude/settings.json" in s for s in suggestions)


def test_starter_hooks_are_not_offered_beside_hooks_in_settings(tmp_path):
    _write(tmp_path, "settings.json", _config("Stop", COMMAND))
    files = generate(scan(tmp_path, claude_config_dir=None), hooks=True)
    assert not [f for f in files if f.target_path.name == "settings.json"]


# -- sections --

CLAUDE_MD = """# My project conventions and structure

Intro.

## Architecture

### Core

- `app/core.py` — the domain model

```bash
# a comment, not a heading
ls app/
```

#### Deeper

- `app/io.py` — reads and writes

## Commands

- not architecture
"""


def test_a_section_keeps_its_sub_headings_and_fenced_comments():
    section = _find_section(CLAUDE_MD, ("architecture",))
    assert "app/core.py" in section and "app/io.py" in section
    assert "# a comment, not a heading" in section
    assert "not architecture" not in section and "## Commands" not in section
    notes = []
    assert _dim_architecture(CLAUDE_MD, notes) == 20 and notes == []


def test_the_document_s_title_is_not_a_section():
    assert _find_section(CLAUDE_MD, ("conventions",)).strip() == "Intro."
    notes = []
    assert _dim_conventions("# Conventions\n\n## Commands\n\n`ruff` x.py ```\n", notes) == 0


@pytest.mark.parametrize("fence", ["```", "~~~", "````"])
def test_a_heading_inside_a_fence_starts_no_section(fence):
    text = f"{fence}md\n## Structure\nin a fence\n{fence}\n\n## Other\n"
    assert _find_section(text, ("structure",)) == ""


def test_a_hash_without_a_space_is_no_heading():
    assert _find_section("## Style\n#hashtag\n#!/bin/sh\ntext\n", ("style",)).count("\n") == 2


# -- the docs folder --


def _project(root, marker, docs=None):
    (root / marker).write_text('{"name": "x"}' if marker.endswith("json") else "[project]\nname='x'\n")
    if docs:
        (root / docs).mkdir(parents=True)
    return scan(root, claude_config_dir=None)


@pytest.mark.parametrize(
    "marker, docs, expected",
    [
        ("pyproject.toml", None, "misc/docs"),
        ("pyproject.toml", "docs", "docs"),
        ("pyproject.toml", "misc/docs", "misc/docs"),
        ("package.json", None, "docs"),
        ("package.json", "misc/docs", "misc/docs"),
    ],
)
def test_generated_docs_go_where_the_docs_are(tmp_path, marker, docs, expected):
    result = _project(tmp_path, marker, docs)
    files = generate(result)
    folder = docs_dir_for(tmp_path, result.project_type)
    assert folder == tmp_path / expected
    made = [f for f in files if f.target_path.name in ("docs_guide.md", "roadmap.md")]
    assert {f.target_path.parent for f in made} == {folder}
    assert folder / "decisions" / "0000-template.md" in {f.target_path for f in files}
    pointing = [f for f in files if f.target_path.name in ("CLAUDE.md", "setup-auditor.md")]
    assert len(pointing) == 2
    skills = generate_skills(tmp_path / ".claude", scan_result=result)
    pointing += [f for f in skills if f.target_path.name == "setup-auditor.md"]
    assert len(pointing) == 3
    for f in pointing:
        assert f"`{expected}/docs_guide.md`" in f.content


def test_a_second_run_offers_no_second_docs_folder(tmp_path):
    for f in generate(_project(tmp_path, "pyproject.toml", "docs")):
        f.target_path.parent.mkdir(parents=True, exist_ok=True)
        f.target_path.write_text(f.content)
    assert not (tmp_path / "misc").exists()
    again = generate(scan(tmp_path, claude_config_dir=None))
    assert not [f for f in again if "docs" in f.target_path.relative_to(tmp_path).parts]


def test_lint_reads_the_new_handlers(tmp_path):
    _write(tmp_path, "settings.json", _config("SubagentStart", {"type": "prompt", "prompt": "x"}))
    findings = list(lint(scan(tmp_path, claude_config_dir=None), validators="opsward"))
    assert findings == []


@pytest.mark.parametrize("data", [{"hooks": {}}, {"hooks": None}, 5, True, "hooks", ["hooks"]])
def test_settings_that_hold_nothing_do_not_hide_the_hooks(tmp_path, data):
    hooks = _config("Stop", {"type": "command", "command": "true"})
    _write(tmp_path, "settings.json", data)
    _write(tmp_path, "settings.local.json", hooks)
    assert scan(tmp_path).hooks_path.name == "settings.local.json"


def test_every_section_that_matches_is_read():
    text = "# App\n## Architecture\n### Structure\n`a.py`\n## Notes\nno\n## Module map\n`b.py`\n"
    section = _find_section(text, ["architecture", "structure", "module map"])
    assert section == "### Structure\n`a.py`\n`b.py`"


def test_a_fence_may_close_deeper_than_it_opened():
    text = "## Setup\n   ```sh\n   # x\n    ```\n## Structure\n`a.py`"
    assert _find_section(text, ["structure"]) == "`a.py`"


def test_of_two_docs_folders_the_guide_s_is_used(tmp_path):
    for folder in ("docs", "misc/docs"):
        (tmp_path / folder).mkdir(parents=True)
    assert _docs_dir(tmp_path) == tmp_path / "docs"
    (tmp_path / "misc/docs/docs_guide.md").write_text("# Guide\n")
    assert _docs_dir(tmp_path) == tmp_path / "misc/docs"


@pytest.mark.parametrize("opening", ["```md", "```python"])
def test_a_fence_further_in_does_not_close_the_code_block(opening):
    text = f"{opening}\n- item\n\n    ```\n    ls\n    ```\n```\n\n## Structure\n`a.py`\n"
    assert _find_section(text, ["structure"]) == "`a.py`"
