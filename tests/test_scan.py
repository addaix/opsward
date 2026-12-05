"""Tests for opsward.scan."""

from pathlib import Path

import pytest

from opsward.base import ProjectType
from opsward.scan import scan

FIXTURES = Path(__file__).parent / 'fixtures'


@pytest.fixture
def python_project():
    return FIXTURES / 'python_project'


@pytest.fixture
def jsts_project():
    return FIXTURES / 'jsts_project'


@pytest.fixture
def bare_project():
    return FIXTURES / 'bare_project'


# -- Project type detection --


def test_detect_python(python_project):
    result = scan(python_project)
    assert result.project_type is ProjectType.python


def test_detect_jsts(jsts_project):
    result = scan(jsts_project)
    assert result.project_type is ProjectType.jsts


def test_detect_unknown(bare_project):
    result = scan(bare_project)
    assert result.project_type is ProjectType.unknown


# -- CLAUDE.md --


def test_claude_md_found(python_project):
    result = scan(python_project)
    assert result.claude_md_path is not None
    assert result.claude_md_path.name == 'CLAUDE.md'
    assert 'Python expert' in result.claude_md_content


def test_claude_md_missing(bare_project):
    result = scan(bare_project)
    assert result.claude_md_path is None
    assert result.claude_md_content == ''


# -- Skills --


def test_skills_inventory(python_project):
    result = scan(python_project)
    assert len(result.skills) == 1
    skill = result.skills[0]
    assert skill.name == 'my-skill'
    assert skill.has_skill_md is True
    assert 'testing purposes' in skill.description


# -- Agents --


def test_agents_inventory(python_project):
    result = scan(python_project)
    assert len(result.agents) == 1
    assert result.agents[0].name == 'code-reviewer'


# -- Rules --


def test_rules_inventory(python_project):
    result = scan(python_project)
    assert len(result.rules) == 1
    assert result.rules[0].name == 'no-print'
    assert 'logging module' in result.rules[0].content


# -- Hooks --


def test_hooks_found(python_project):
    result = scan(python_project)
    assert result.hooks_path is not None
    assert result.hooks_config is not None
    assert 'pre_commit' in result.hooks_config


def test_hooks_missing(bare_project):
    result = scan(bare_project)
    assert result.hooks_path is None
    assert result.hooks_config is None


# -- Docs --


def test_docs_inventory(python_project):
    result = scan(python_project)
    assert len(result.docs) == 2
    names = {d.name for d in result.docs}
    assert 'architecture' in names
    assert 'docs_guide' in names


def test_docs_guide_detected(python_project):
    result = scan(python_project)
    assert result.has_docs_guide is True
    assert result.docs_guide_path is not None


def test_doc_size_ignores_crlf_line_endings(tmp_path):
    """A CRLF checkout (Git for Windows' default) must not change reported doc sizes.

    Regression: sizes were raw ``st_size``, so the stub heuristics that use them
    (``maintain``'s minimum-size check, ``score``'s empty-doc check) gave different
    answers for the same repo depending on the host's line endings.
    """
    body = "# Stub\n\nTODO\nTODO\nTODO\nTODO\nTODO\nTODO\nTODO\n"
    sizes = {}
    for eol in ("\n", "\r\n"):
        root = tmp_path / repr(eol)
        (root / "docs").mkdir(parents=True)
        (root / "docs" / "stub.md").write_bytes(body.replace("\n", eol).encode())
        (doc,) = scan(root).docs
        sizes[eol] = doc.size_bytes
    assert sizes["\r\n"] == sizes["\n"] == len(body.encode())


def test_no_docs(bare_project):
    result = scan(bare_project)
    assert result.docs == []
    assert result.has_docs_guide is False


# -- Bare project returns sensible defaults --


def test_bare_project_defaults(bare_project):
    result = scan(bare_project)
    assert result.skills == []
    assert result.agents == []
    assert result.rules == []
    assert result.docs == []


def test_agents_in_subfolders_are_found_and_named_by_frontmatter():
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        sub = root / ".claude" / "agents" / "team"
        sub.mkdir(parents=True)
        (sub / "scout.md").write_text("---\nname: fleet-scout\ndescription: Reads the fleet.\n---\nBody.\n")
        (root / ".claude" / "agents" / "plain.md").write_text("# Plain\n\nTop-level agent.\n")
        (root / ".claude" / "agents" / ".hidden").mkdir()
        (root / ".claude" / "agents" / ".hidden" / "x.md").write_text("---\nname: hidden\n---\n")
        result = scan(root, claude_config_dir=None)
        assert {a.name for a in result.agents} == {"fleet-scout", "plain"}
        scout = next(a for a in result.agents if a.name == "fleet-scout")
        assert scout.path.resolve() == (sub / "scout.md").resolve() and scout.description == "Reads the fleet."


def test_agent_scan_survives_symlink_loops_unreadable_folders_and_readmes():
    import os
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        agents = root / ".claude" / "agents"
        (agents / "review").mkdir(parents=True)
        (agents / "top.md").write_text("---\nname: top\ndescription: Top.\n---\n")
        (agents / "review" / "README.md").write_text("# About these agents\n")  # documentation, not an agent
        (agents / "review" / "r.md").write_text("---\nname: reviewer\ndescription: Reviews.\n---\n")
        try:
            os.symlink(agents, agents / "loop", target_is_directory=True)
        except (OSError, NotImplementedError):
            pass
        locked = agents / "locked"
        locked.mkdir()
        (locked / "x.md").write_text("---\nname: locked\n---\n")
        os.chmod(locked, 0)
        try:
            result = scan(root, claude_config_dir=None)
        finally:
            os.chmod(locked, 0o755)
        names = sorted(a.name for a in result.agents)
        assert names in (["reviewer", "top"], ["locked", "reviewer", "top"])  # root may ignore mode 000
        assert names.count("top") == 1  # the loop did not multiply it


def test_fleet_relations_read_through_portulan(tmp_path):
    import pytest

    pytest.importorskip("portulan")
    from opsward.scan import scan

    proj = tmp_path / "me"
    proj.mkdir()
    fm = tmp_path / "fleet-map.yaml"
    fm.write_text(
        "version: 1\n"
        "contexts:\n  me: {responsibility: x, repos: [org/me]}\n  you: {responsibility: y, repos: [org/you]}\n"
        "relations:\n  - {consumer: me, provider: you, pattern: customer-supplier}\n"
        "  - {consumer: you, provider: me, pattern: customer-supplier}\n"
    )
    r = scan(proj, claude_config_dir=None, fleet_map=fm)
    assert [x["id"] for x in r.fleet_relations] == ["me->you"]
    assert r.fleet_relations[0]["contract_status"] == "missing"
    assert scan(proj, claude_config_dir=None, fleet_map=None).fleet_relations == []
