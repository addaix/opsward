"""Tests for opsward.generate."""

import json
import tempfile
from pathlib import Path

import pytest

from opsward.base import ProjectType, ScanResult
from opsward.generate import (
    generate,
    generate_skills,
    _SKILL_NAMES,
    _load_template,
    _build_variables,
    _build_starter_hooks,
    _has_deploy_artifacts,
)
from opsward.scan import scan

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def python_scan():
    return scan(FIXTURES / "python_project")


@pytest.fixture
def jsts_scan():
    return scan(FIXTURES / "jsts_project")


@pytest.fixture
def bare_scan():
    return scan(FIXTURES / "bare_project")


# -- Template loading --


def test_load_shared_template():
    content = _load_template("shared/known_issues.md")
    assert "# Known Issues" in content


def test_load_python_template():
    content = _load_template("python/conventions.md")
    assert "snake_case" in content


def test_load_jsts_template():
    content = _load_template("jsts/conventions.md")
    assert "camelCase" in content


# -- Variable extraction --


def test_variables_python(python_scan):
    v = _build_variables(python_scan)
    assert v["project_name"] == "myproject"
    assert v["project_type"] == "python"
    assert v["docs_path"] == "misc/docs"


def test_variables_jsts(jsts_scan):
    v = _build_variables(jsts_scan)
    assert v["project_name"] == "my-ts-app"
    assert v["project_type"] == "jsts"
    assert v["docs_path"] == "docs"


# -- Selective generation --


def test_bare_generates_everything(bare_scan):
    files = generate(bare_scan)
    names = {f.target_path.name for f in files}
    # Should generate CLAUDE.md and core docs at minimum
    assert "CLAUDE.md" in names
    assert "docs_guide.md" in names
    assert "architecture.md" in names
    assert "known_issues.md" in names
    assert "conventions.md" in names


def test_python_skips_existing_docs(python_scan):
    files = generate(python_scan)
    names = {f.target_path.name for f in files}
    # python_project already has architecture.md and docs_guide.md
    assert "architecture.md" not in names
    assert "docs_guide.md" not in names
    # But should still generate missing ones
    assert "known_issues.md" in names
    assert "conventions.md" in names


def test_python_skips_existing_claude_md(python_scan):
    files = generate(python_scan)
    names = {f.target_path.name for f in files}
    # python_project already has CLAUDE.md
    assert "CLAUDE.md" not in names


def test_generates_ai_artifacts(bare_scan):
    files = generate(bare_scan)
    names = {f.target_path.name for f in files}
    assert "setup-auditor.md" in names
    # Skills produce SKILL.md, check by parent dir
    skill_parents = {
        f.target_path.parent.name for f in files if f.target_path.name == "SKILL.md"
    }
    assert "opsward" in skill_parents
    assert "opsward-diagnose" in skill_parents
    assert "opsward-generate" in skill_parents
    assert "opsward-maintain" in skill_parents


def test_this_repos_own_copies_of_the_shipped_skills_are_current():
    """`.claude/skills/<name>` is a real copy: a link would drop the template from the sdist."""
    root = Path(__file__).parent.parent
    for name in _SKILL_NAMES:
        copy = root / ".claude" / "skills" / name / "SKILL.md"
        template = root / "opsward/data/templates/shared" / name / "SKILL.md"
        assert not copy.parent.is_symlink(), name
        assert copy.read_text(encoding="utf-8") == template.read_text(encoding="utf-8"), name


def test_generate_skills_without_scan():
    """generate_skills works without a ScanResult (global install)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        target = Path(tmpdir) / ".claude"
        files = generate_skills(target)
        skill_parents = {
            f.target_path.parent.name for f in files if f.target_path.name == "SKILL.md"
        }
        assert "opsward" in skill_parents
        assert "opsward-diagnose" in skill_parents
        assert "opsward-generate" in skill_parents
        assert "opsward-maintain" in skill_parents
        # Also includes agent by default
        agent_names = {
            f.target_path.stem for f in files if "agents" in str(f.target_path)
        }
        assert "setup-auditor" in agent_names


def test_generate_skills_no_agents():
    """generate_skills can exclude agents."""
    with tempfile.TemporaryDirectory() as tmpdir:
        target = Path(tmpdir) / ".claude"
        files = generate_skills(target, include_agents=False)
        agent_files = [f for f in files if f.target_path.parent.name == "agents"]
        assert len(agent_files) == 0


def test_skips_existing_agents(python_scan):
    """python_project has code-reviewer agent; setup-auditor is still generated."""
    files = generate(python_scan)
    # setup-auditor doesn't exist in the fixture, so it should be generated
    agent_names = {f.target_path.stem for f in files if "agents" in str(f.target_path)}
    assert "setup-auditor" in agent_names


def test_no_deployment_for_library(python_scan):
    """python_project has no deploy artifacts, so no deployment.md."""
    files = generate(python_scan)
    names = {f.target_path.name for f in files}
    assert "deployment.md" not in names


def test_ci_workflows_are_not_a_deploy_signal():
    """A project with only .github/workflows/ (CI) must NOT be treated as deployed.

    Regression for #2: bare CI workflows were mis-read as a deployment signal,
    triggering a spurious deployment.md on essentially every library with CI.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "pyproject.toml").write_text("[project]\nname = 'x'\n")
        (root / ".github" / "workflows").mkdir(parents=True)
        (root / ".github" / "workflows" / "ci.yml").write_text("on: push\n")
        sr = scan(root)
        assert _has_deploy_artifacts(sr) is False
        names = {f.target_path.name for f in generate(sr)}
        assert "deployment.md" not in names


def test_real_deploy_artifact_is_detected():
    """A Dockerfile is a genuine deploy signal → deployment.md is offered."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "pyproject.toml").write_text("[project]\nname = 'x'\n")
        (root / "Dockerfile").write_text("FROM python:3.12\n")
        sr = scan(root)
        assert _has_deploy_artifacts(sr) is True
        names = {f.target_path.name for f in generate(sr)}
        assert "deployment.md" in names


def test_starter_hooks_matcher_is_a_string():
    """Claude Code hooks require `matcher` to be a string regex, not a dict.

    Regression for #3: a dict matcher is silently ignored, so the hook never fires.
    """
    config = json.loads(_build_starter_hooks())
    for event_entries in config["hooks"].values():
        for entry in event_entries:
            if "matcher" in entry:
                assert isinstance(entry["matcher"], str)


def test_testing_generated_when_tests_exist(python_scan):
    """python_project has a tests/ dir."""
    files = generate(python_scan)
    names = {f.target_path.name for f in files}
    assert "testing.md" in names


def test_no_testing_for_bare(bare_scan):
    """bare_project has no tests/ dir or test config."""
    files = generate(bare_scan)
    names = {f.target_path.name for f in files}
    assert "testing.md" not in names


# -- Module map (derived from docstrings) --


def _make_python_pkg(root: Path) -> Path:
    """Build a tiny python project: pkg with __init__ + two documented modules."""
    (root / "pyproject.toml").write_text('[project]\nname = "demo"\n')
    pkg = root / "demo"
    pkg.mkdir()
    (pkg / "__init__.py").write_text('"""Demo package facade."""\n')
    (pkg / "core.py").write_text('"""Core domain logic."""\n\n\ndef f():\n    pass\n')
    (pkg / "util.py").write_text('"""Shared helpers."""\n')
    (root / "tests").mkdir()
    return root


def test_module_map_uses_docstrings():
    """Each module's description is its top-level docstring's first line."""
    from opsward.generate import _detect_module_map

    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        _make_python_pkg(root)
        mm = _detect_module_map(scan(root))
        # package description comes from __init__.py docstring
        assert "`demo/` — Demo package facade." in mm
        # submodules nested (two-space indent) with their docstring first-lines
        assert "  - `core.py` — Core domain logic." in mm
        assert "  - `util.py` — Shared helpers." in mm
        # __init__.py is the package description, not listed as its own submodule
        assert "`__init__.py`" not in mm


def test_module_map_no_blank_descriptions():
    """Regression: a documented module must never render a bare trailing dash."""
    from opsward.generate import _detect_module_map

    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        _make_python_pkg(root)
        mm = _detect_module_map(scan(root))
        for line in mm.splitlines():
            assert not line.rstrip().endswith("—"), f"blank description: {line!r}"


def test_module_map_placeholder_for_undocumented():
    """Dirs/files with no derivable docstring get a fill-in placeholder, not blank."""
    from opsward.generate import _detect_module_map

    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "pyproject.toml").write_text('[project]\nname = "demo"\n')
        (root / "tests").mkdir()  # plain dir: no __init__, no docstring
        mm = _detect_module_map(scan(root))
        assert "`tests/` — <!-- describe -->" in mm


# -- Evidence-gated doc claims --


def test_testing_md_omits_conftest_when_absent():
    """Regression: testing.md must not claim a conftest.py that does not exist."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "pyproject.toml").write_text(
            '[project]\nname = "demo"\n[tool.pytest.ini_options]\n'
        )
        (root / "tests").mkdir()
        (root / "tests" / "test_x.py").write_text("def test_x():\n    assert True\n")
        testing = next(
            f for f in generate(scan(root)) if f.target_path.name == "testing.md"
        )
        assert "conftest.py" not in testing.content


def test_testing_md_includes_conftest_when_present():
    """When a conftest.py exists, testing.md cites its real path."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "pyproject.toml").write_text(
            '[project]\nname = "demo"\n[tool.pytest.ini_options]\n'
        )
        (root / "tests").mkdir()
        (root / "tests" / "conftest.py").write_text("import pytest\n")
        testing = next(
            f for f in generate(scan(root)) if f.target_path.name == "testing.md"
        )
        assert "tests/conftest.py" in testing.content


# -- Template rendering --


def test_templates_are_valid_markdown(bare_scan):
    """All generated content should be valid markdown (no raw ${...} errors)."""
    files = generate(bare_scan)
    for gf in files:
        # safe_substitute leaves unresolved vars as ${name} which is valid markdown
        assert gf.content, f"Empty content for {gf.target_path}"
        # Should not contain Template errors
        assert "Traceback" not in gf.content


def test_python_conventions_uses_python_template(python_scan):
    files = generate(python_scan)
    conv = next((f for f in files if f.target_path.name == "conventions.md"), None)
    assert conv is not None
    assert "snake_case" in conv.content  # Python-specific content


def test_overwrite_policy_is_skip():
    """All generated files should default to skip policy."""
    with tempfile.TemporaryDirectory() as tmpdir:
        sr = ScanResult(project_root=Path(tmpdir))
        files = generate(sr)
        for gf in files:
            assert gf.overwrite_policy == "skip"


# -- Write mode integration --


def test_write_creates_files():
    """Test that files are actually created in a temp dir."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        # Create a pyproject.toml so it's detected as Python
        (root / "pyproject.toml").write_text('[project]\nname = "testproj"\n')

        sr = scan(root)
        files = generate(sr)

        assert len(files) > 0
        # Write them
        for gf in files:
            gf.target_path.parent.mkdir(parents=True, exist_ok=True)
            gf.target_path.write_text(gf.content)

        # Verify
        assert (root / "CLAUDE.md").exists()
        assert "testproj" in (root / "CLAUDE.md").read_text()

        # Re-scan — now nothing should be generated
        sr2 = scan(root)
        files2 = generate(sr2)
        # Most files should be skipped now (some may still be missing
        # if the scan doesn't find them in the right place)
        generated_names_1 = {f.target_path.name for f in files}
        generated_names_2 = {f.target_path.name for f in files2}
        assert len(generated_names_2) < len(generated_names_1)


# -- Docs path by project type --


def test_python_docs_path():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        files = generate(
            ScanResult(
                project_root=root,
                project_type=ProjectType.python,
            )
        )
        doc_files = [f for f in files if "docs_guide.md" == f.target_path.name]
        assert doc_files
        # .as_posix(), not str(): target_path is a real filesystem Path (a WindowsPath
        # renders with backslashes on Windows, correctly, since it is used to write the
        # file to disk) -- the assertion is about the logical path, not the OS rendering.
        assert "misc/docs" in doc_files[0].target_path.as_posix()


def test_jsts_docs_path():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        files = generate(
            ScanResult(
                project_root=root,
                project_type=ProjectType.jsts,
            )
        )
        doc_files = [f for f in files if "docs_guide.md" == f.target_path.name]
        assert doc_files
        # .as_posix(), not str() -- see test_python_docs_path.
        path_str = doc_files[0].target_path.as_posix()
        assert "misc/docs" not in path_str
        assert "/docs/" in path_str
