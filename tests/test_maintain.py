"""Tests for opsward.maintain."""

import tempfile
from pathlib import Path

import pytest

from opsward.maintain import maintain
from opsward.scan import scan

FIXTURES = Path(__file__).parent / 'fixtures'


@pytest.fixture
def stale_scan():
    return scan(FIXTURES / 'stale_project')


@pytest.fixture
def python_scan():
    return scan(FIXTURES / 'python_project')


@pytest.fixture
def bare_scan():
    return scan(FIXTURES / 'bare_project')


# -- Stale paths in CLAUDE.md --


def test_detects_stale_paths(stale_scan):
    suggestions = maintain(stale_scan)
    stale = [s for s in suggestions if s.category == 'stale_path']
    assert len(stale) >= 2  # src/core.py and src/utils.py
    descriptions = ' '.join(s.description for s in stale)
    assert 'src/core.py' in descriptions
    assert 'src/utils.py' in descriptions


def test_no_stale_paths_when_no_claude_md(bare_scan):
    suggestions = maintain(bare_scan)
    stale = [s for s in suggestions if s.category == 'stale_path']
    assert stale == []


# -- docs_guide.md sync --


def test_detects_unlisted_doc(stale_scan):
    suggestions = maintain(stale_scan)
    sync = [s for s in suggestions if s.category == 'sync_issue']
    unlisted = [s for s in sync if 'unlisted_doc' in s.description]
    assert len(unlisted) == 1
    assert 'not listed in docs_guide.md' in unlisted[0].description


def test_detects_missing_referenced_doc(stale_scan):
    suggestions = maintain(stale_scan)
    sync = [s for s in suggestions if s.category == 'sync_issue']
    missing = [s for s in sync if 'deleted_doc' in s.description]
    assert len(missing) == 1
    assert 'does not exist' in missing[0].description


def test_sync_diff_provided_for_unlisted(stale_scan):
    suggestions = maintain(stale_scan)
    unlisted = [
        s for s in suggestions
        if s.category == 'sync_issue' and 'not listed' in s.description
    ]
    for s in unlisted:
        assert s.diff, f'Expected diff for: {s.description}'
        assert '+' in s.diff


def test_no_sync_issues_when_no_docs_guide(bare_scan):
    suggestions = maintain(bare_scan)
    sync = [s for s in suggestions if s.category == 'sync_issue']
    assert sync == []


# -- Clean project has no issues (or minimal) --


def test_clean_project_minimal_issues(python_scan):
    suggestions = maintain(python_scan)
    # The python fixture is reasonably clean; should have no stale paths
    stale = [s for s in suggestions if s.category == 'stale_path']
    assert stale == []


# -- Empty docs detection --


def test_detects_empty_docs():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        docs = root / 'docs'
        docs.mkdir()
        # Create a tiny stub doc
        (docs / 'stub.md').write_text('# S')
        # Create a real doc
        (docs / 'real.md').write_text('# Real\n\n' + 'Content ' * 20)

        sr = scan(root)
        suggestions = maintain(sr)
        empty = [s for s in suggestions if s.category == 'empty_doc']
        assert len(empty) == 1
        assert 'stub' in empty[0].description


# -- Skills without description --


def test_skill_without_skill_md():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        skill_dir = root / '.claude' / 'skills' / 'broken-skill'
        skill_dir.mkdir(parents=True)
        # No SKILL.md

        sr = scan(root)
        suggestions = maintain(sr)
        incomplete = [s for s in suggestions if s.category == 'incomplete_skill']
        assert len(incomplete) == 1
        assert 'broken-skill' in incomplete[0].description


# -- Integration: maintain returns list --


def test_maintain_returns_list(stale_scan):
    result = maintain(stale_scan)
    assert isinstance(result, list)
    for s in result:
        assert hasattr(s, 'category')
        assert hasattr(s, 'description')
        assert hasattr(s, 'diff')


# -- Categories are from a known set --


_KNOWN_CATEGORIES = {
    'stale_path', 'sync_issue', 'outdated_doc', 'claude_md_size',
    'incomplete_skill', 'empty_doc',
}


def test_all_categories_known(stale_scan):
    suggestions = maintain(stale_scan)
    for s in suggestions:
        assert s.category in _KNOWN_CATEGORIES, (
            f'Unknown category: {s.category}'
        )


# -- CLAUDE.md size (thorwhalen/opsward#30) --


def _scan_with_claude_md(content):
    from opsward.base import ScanResult

    return ScanResult(project_root=Path('/tmp/x'), claude_md_content=content)


def test_maintain_flags_oversized_claude_md():
    content = '# P\n\n## Narrative\n' + 'story line\n' * 2000
    found = [s for s in maintain(_scan_with_claude_md(content)) if s.category == 'claude_md_size']
    assert len(found) == 1
    assert 'Narrative' in found[0].description


def test_maintain_size_threshold_is_keyword_both_sides():
    content = '# P\n\n## A\n' + 'x' * 2000
    sr = _scan_with_claude_md(content)
    cats = lambda **kw: {s.category for s in maintain(sr, **kw)}
    assert 'claude_md_size' not in cats()
    assert 'claude_md_size' in cats(claude_md_max_chars=1000)


def test_contract_test_check_flags_missing_and_absent_files(tmp_path):
    from opsward.base import ScanResult
    from opsward.maintain import _check_contract_tests

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_present.py").write_text("")
    sr = ScanResult(project_root=tmp_path, fleet_relations=[
        {"id": "me->a", "provider": "a", "pattern": "customer-supplier", "contract_status": "missing", "tests": []},
        {"id": "me->b", "provider": "b", "pattern": "upstream-downstream", "contract_status": "partial",
         "tests": ["org/me:tests/test_present.py", "org/me:tests/test_gone.py"]},
    ])
    found = [s.description for s in _check_contract_tests(sr)]
    assert len(found) == 2
    assert found[0].startswith("`me->a`") and "`tests/test_gone.py`" in found[1]


def test_contract_test_check_is_silent_without_a_map(tmp_path):
    from opsward.base import ScanResult
    from opsward.maintain import _check_contract_tests

    assert list(_check_contract_tests(ScanResult(project_root=tmp_path))) == []


# -- CLAUDE.md as Claude reads it: an AGENTS.md import is followed --


def _stale_in(tmp_path, files):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf-8')
    found = maintain(scan(tmp_path, claude_config_dir=None))
    return [s.description for s in found if s.category == 'stale_path']


@pytest.mark.parametrize(
    'claude_md, shim',
    [
        ('CLAUDE.md', '@AGENTS.md\n'),
        ('CLAUDE.md', '\ufeff@AGENTS.md\n'),
        ('CLAUDE.md', 'The rules are in @AGENTS.md, read them.\n'),
        ('.claude/CLAUDE.md', '@../AGENTS.md\n'),
    ],
)
def test_a_stale_path_in_an_imported_agents_md_is_found_there(tmp_path, claude_md, shim):
    files = {
        claude_md: shim + '\nSee `src/old.py`.\n',
        'AGENTS.md': 'Core: `src/gone.py`, `src/here.py`.\n',
        'src/here.py': '',
    }
    assert _stale_in(tmp_path, files) == [
        'CLAUDE.md references `src/old.py` but it does not exist',
        'AGENTS.md references `src/gone.py` but it does not exist',
    ]


@pytest.mark.parametrize(
    'claude_md, text',
    [
        ('CLAUDE.md', 'Nothing imported.\n'),
        ('.claude/CLAUDE.md', '@AGENTS.md\n'),  # resolves to .claude/AGENTS.md: not read
        ('CLAUDE.md', '```\n@AGENTS.md\n```\n'),
    ],
)
def test_an_agents_md_that_is_not_imported_is_not_judged(tmp_path, claude_md, text):
    files = {claude_md: text, 'AGENTS.md': 'Core: `src/gone.py`.\n'}
    assert _stale_in(tmp_path, files) == []


def test_each_file_keeps_its_own_ignore_markers(tmp_path):
    files = {
        # the marker covers the line after it in its own file, not the first one imported
        'CLAUDE.md': 'x\n<!-- opsward: ignore-path -->\n@AGENTS.md\n',
        'AGENTS.md': '`src/gone.py`\n`src/spared.py` <!-- opsward: ignore-path -->\n',
    }
    assert _stale_in(tmp_path, files) == [
        'AGENTS.md references `src/gone.py` but it does not exist'
    ]


def test_a_claude_md_that_is_the_agents_md_is_judged_once(tmp_path):
    text = "Read by other hosts too, through\n@AGENTS.md\nSee `docs/gone.md`.\n"
    for name in ("CLAUDE.md", "AGENTS.md"):
        (tmp_path / name).write_text(text)
    found = [s for s in maintain(scan(tmp_path, claude_config_dir=None)) if s.category == "stale_path"]
    assert [s.description for s in found] == ["CLAUDE.md references `docs/gone.md` but it does not exist"]
