"""Template loading and generation. ScanResult -> list[GeneratedFile].

Never overwrites existing files (overwrite_policy='skip' by default).
"""

import ast
import importlib.resources
from pathlib import Path
from string import Template

from opsward.base import GeneratedFile, ProjectType, ScanResult
from opsward.subagents import subagent_files, twin_for_rendered_skill
from opsward.util import read_text_safe

# Names never shown in a module map (VCS, caches, build/vendor output)
_MAP_SKIP_NAMES = frozenset({"node_modules", "__pycache__", ".git", "dist", "build"})
# Top-level files worth listing in a module map (config + source)
_MAP_FILE_SUFFIXES = (".py", ".ts", ".js", ".json", ".toml", ".yaml", ".yml")
# Stand-in when no description can be honestly derived (user fills it in)
_DESCRIBE_PLACEHOLDER = "<!-- describe -->"

# Skills that opsward installs — each maps to shared/<name>/SKILL.md template
_SKILL_NAMES = (
    "opsward",
    "opsward-diagnose",
    "opsward-generate",
    "opsward-maintain",
    "opsward-subagents",
)

# Agent definitions that opsward installs
_AGENT_NAMES = ("setup-auditor",)

#: Docs a publication project's map stands for, so ``generate`` does not scaffold them.
_PUBLICATION_OWNED_DOCS = frozenset({"docs_guide", "architecture"})


def generate(
    scan_result: ScanResult,
    *,
    agents_md: bool = False,
    hooks: bool = False,
) -> list[GeneratedFile]:
    """Determine which artifacts are missing, render templates, return files to create.

    >>> from pathlib import Path
    >>> from opsward.base import ScanResult
    >>> files = generate(ScanResult(project_root=Path('/tmp/empty')))
    >>> any(f.target_path.name == 'CLAUDE.md' for f in files)
    True
    """
    sr = scan_result
    variables = _project_variables(sr)
    docs_path = variables["docs_path"]
    existing_docs = {d.name for d in sr.docs}
    existing_skills = {s.name for s in sr.skills}
    existing_agents = {a.name for a in sr.agents}

    files: list[GeneratedFile] = []
    # A publication project (opsward#114): its publication tool owns AGENTS.md, and
    # once AGENTS.md shows the map, the map is the docs index and the architecture and
    # CLAUDE.md is one line importing it.
    publication = sr.publication is not None
    mapped = publication and sr.publication.has_map_markers
    skip_docs = _PUBLICATION_OWNED_DOCS if mapped else frozenset()

    # ---- CLAUDE.md ----
    if sr.claude_md_path is None and mapped:
        files.append(
            _render(
                "shared/claude_md_import.md", sr.project_root / "CLAUDE.md", variables
            )
        )
    elif sr.claude_md_path is None and not publication:
        files.append(
            _render(
                "shared/claude_md.md",
                sr.project_root / "CLAUDE.md",
                variables,
            )
        )

    # ---- Documentation layer ----
    # Always-generated docs
    for doc_name in ("docs_guide", "architecture", "known_issues", "conventions"):
        if doc_name not in existing_docs and doc_name not in skip_docs:
            template_name = _template_for_doc(doc_name, sr.project_type)
            target = sr.project_root / docs_path / f"{doc_name}.md"
            files.append(_render(template_name, target, variables))

    # Conditional docs
    if _has_tests(sr) and "testing" not in existing_docs:
        template_name = _template_for_doc("testing", sr.project_type)
        target = sr.project_root / docs_path / "testing.md"
        files.append(_render(template_name, target, variables))

    if _has_deploy_artifacts(sr) and "deployment" not in existing_docs:
        target = sr.project_root / docs_path / "deployment.md"
        files.append(_render("shared/deployment.md", target, variables))

    # Offered docs (always generated if missing, low priority)
    if "roadmap" not in existing_docs:
        target = sr.project_root / docs_path / "roadmap.md"
        files.append(_render("shared/roadmap.md", target, variables))

    # Decisions template
    decisions_dir = sr.project_root / docs_path / "decisions"
    template_target = decisions_dir / "0000-template.md"
    if not template_target.exists():
        files.append(
            _render(
                "shared/decisions/0000-template.md",
                template_target,
                variables,
            )
        )

    # ---- AI configuration layer ----
    # setup-auditor agent
    if "setup-auditor" not in existing_agents:
        target = sr.project_root / ".claude" / "agents" / "setup-auditor.md"
        files.append(_render("shared/setup-auditor.md", target, variables))

    # Subagent twins declared by the project's own skills (ADR 0009): the
    # declaration is the evidence; a twin that already exists is left alone.
    for gf in subagent_files(sr):
        if gf.target_path.stem not in existing_agents:
            files.append(gf)

    # AI-enhanced skills (invoke opsward CLI + Claude interpretation)
    for skill_name in _SKILL_NAMES:
        if skill_name not in existing_skills:
            target = sr.project_root / ".claude" / "skills" / skill_name / "SKILL.md"
            rendered = _render(f"shared/{skill_name}/SKILL.md", target, variables)
            files.append(rendered)
            # A shipped skill that declares a twin gets it in the same run.
            twin = twin_for_rendered_skill(rendered.content, target, sr.project_root)
            if twin is not None and twin.target_path.stem not in existing_agents:
                files.append(twin)

    # ---- AGENTS.md (cross-platform agent instructions) ----
    if agents_md and sr.agents_md_path is None and not publication:
        files.append(
            _render(
                "shared/agents_md.md",
                sr.project_root / "AGENTS.md",
                variables,
            )
        )

    # ---- Hook scaffolding ----
    if hooks and sr.hooks_config is None:
        # Claude Code reads a project's hooks from its settings file. An existing one is
        # not overwritten: the command shows it as skipped.
        files.append(
            GeneratedFile(
                target_path=sr.project_root / ".claude" / "settings.json",
                content=_build_starter_hooks(),
            )
        )

    return files


# ---------------------------------------------------------------------------
# Template loading via importlib.resources
# ---------------------------------------------------------------------------


def _load_template(name: str) -> str:
    """Load a template file from opsward.data.templates."""
    templates = importlib.resources.files("opsward.data.templates")
    return (templates / name).read_text(encoding="utf-8")


def _render(
    template_name: str,
    target_path: Path,
    variables: dict[str, str],
) -> GeneratedFile:
    """Load template, substitute variables, return a GeneratedFile."""
    raw = _load_template(template_name)
    # Use safe_substitute so unset variables remain as ${name} (valid markdown)
    content = Template(raw).safe_substitute(variables)
    return GeneratedFile(target_path=target_path, content=content)


# ---------------------------------------------------------------------------
# Targeted skill/agent generation (for install-skills command)
# ---------------------------------------------------------------------------


def generate_skills(
    target_dir: Path,
    *,
    scan_result: ScanResult | None = None,
    include_agents: bool = True,
) -> list[GeneratedFile]:
    """Generate only the opsward skill and agent files for *target_dir*.

    If *scan_result* is provided, template variables are substituted from the
    scan.  Otherwise templates are rendered without project-specific
    substitution (suitable for global ``~/.claude/`` installation).

    >>> from pathlib import Path
    >>> files = generate_skills(Path('/tmp/test'))
    >>> any('opsward-diagnose' in str(f.target_path) for f in files)
    True
    """
    variables = _project_variables(scan_result) if scan_result is not None else {}
    files: list[GeneratedFile] = []

    for skill_name in _SKILL_NAMES:
        target = target_dir / "skills" / skill_name / "SKILL.md"
        rendered = _render(f"shared/{skill_name}/SKILL.md", target, variables)
        files.append(rendered)
        if include_agents:
            # ``target_dir`` is the ``.claude`` dir itself; its parent is the root the
            # twin's source path is relative to.
            twin = twin_for_rendered_skill(rendered.content, target, target_dir.parent)
            if twin is not None:
                files.append(
                    GeneratedFile(
                        target_path=target_dir / "agents" / twin.target_path.name,
                        content=twin.content,
                    )
                )

    if include_agents:
        for agent_name in _AGENT_NAMES:
            target = target_dir / "agents" / f"{agent_name}.md"
            files.append(_render(f"shared/{agent_name}.md", target, variables))

    return files


# ---------------------------------------------------------------------------
# Variable extraction from ScanResult
# ---------------------------------------------------------------------------


def _project_variables(sr: ScanResult) -> dict[str, str]:
    """The template variables, with the docs folder this project really has."""
    return {**_build_variables(sr), "docs_path": _project_docs_path(sr)}


def _build_variables(sr: ScanResult) -> dict[str, str]:
    """Extract template variables from a ScanResult (``docs_path``: the convention's)."""
    root = sr.project_root
    project_name = _detect_project_name(sr)
    project_description = _detect_description(sr)

    return {
        "project_name": project_name,
        "project_description": project_description,
        "project_type": sr.project_type.value,
        "docs_path": _docs_path(sr.project_type),
        "tech_stack": _detect_tech_stack(sr),
        "module_map": _detect_module_map(sr),
        "commands": _detect_commands(sr),
        "conventions": _detect_conventions_summary(sr),
        "package_manager": _detect_package_manager(sr),
        "formatter": _detect_formatter(sr),
        "linter": _detect_linter(sr),
        "line_length": _detect_line_length(sr),
        "test_framework": _detect_test_framework(sr),
        "test_command": _detect_test_command(sr),
        "test_dir": _detect_test_dir(sr),
        "test_structure": _detect_test_structure(sr),
        "coverage_command": _detect_coverage_command(sr),
        "additional_docs_table": _build_additional_docs_table(sr),
        "glossary_entries": "| <!-- Add terms here --> | |",
        "env_vars_table": "| <!-- Add variables here --> | | |",
    }


def _project_docs_path(sr: ScanResult) -> str:
    """The docs folder the project has, relative to its root, else the convention's."""
    from opsward.scan import docs_dir_for  # lazy, as in maintain and cli

    docs_dir = docs_dir_for(sr.project_root, sr.project_type, sr.docs_guide_path)
    return docs_dir.relative_to(sr.project_root).as_posix()


def _docs_path(project_type: ProjectType) -> str:
    """The folder a project without docs gets."""
    if project_type == ProjectType.jsts:
        return "docs"
    return "misc/docs"


def _detect_project_name(sr: ScanResult) -> str:
    root = sr.project_root
    # Try pyproject.toml
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        for line in read_text_safe(pyproject).splitlines():
            if line.strip().startswith("name"):
                parts = line.split("=", 1)
                if len(parts) == 2:
                    return parts[1].strip().strip('"').strip("'")
    # Try package.json
    import json

    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(read_text_safe(pkg))
            if "name" in data:
                return data["name"]
        except (json.JSONDecodeError, ValueError):
            pass
    return root.name


def _detect_description(sr: ScanResult) -> str:
    root = sr.project_root
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        for line in read_text_safe(pyproject).splitlines():
            if line.strip().startswith("description"):
                parts = line.split("=", 1)
                if len(parts) == 2:
                    return parts[1].strip().strip('"').strip("'")
    import json

    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(read_text_safe(pkg))
            if "description" in data:
                return data["description"]
        except (json.JSONDecodeError, ValueError):
            pass
    return f"A {sr.project_type.value} project"


def _detect_tech_stack(sr: ScanResult) -> str:
    parts = []
    root = sr.project_root
    if sr.project_type in (ProjectType.python, ProjectType.mixed):
        parts.append("Python")
    if sr.project_type in (ProjectType.jsts, ProjectType.mixed):
        if (root / "tsconfig.json").exists():
            parts.append("TypeScript")
        else:
            parts.append("JavaScript")
    if not parts:
        parts.append(sr.project_type.value)
    return ", ".join(parts)


def _module_docstring_summary(py_file: Path) -> str | None:
    """First line of a Python module's top-level docstring, or None.

    Descriptions are *derived*, never guessed: if a module has no docstring (or
    fails to parse) we return None so the caller can emit a fill-in placeholder
    rather than assert something unverified.
    """
    try:
        tree = ast.parse(read_text_safe(py_file))
    except (SyntaxError, ValueError):
        return None
    doc = ast.get_docstring(tree)
    if not doc:
        return None
    first = doc.strip().splitlines()[0].strip()
    return first or None


def _package_summary(directory: Path) -> str:
    """Package description from its ``__init__.py`` docstring, else a placeholder."""
    init = directory / "__init__.py"
    if init.is_file():
        summary = _module_docstring_summary(init)
        if summary:
            return summary
    return _DESCRIBE_PLACEHOLDER


def _submodule_lines(package_dir: Path) -> list[str]:
    """Nested bullets for a Python package's direct ``.py`` submodules (one level).

    Only descends into real packages (those with ``__init__.py``). Private and
    dunder modules (``_x.py``, ``__init__.py``, ``__main__.py``) are skipped —
    ``__init__``'s docstring is already the package's own description.
    """
    if not (package_dir / "__init__.py").is_file():
        return []
    lines = []
    for sub in sorted(package_dir.iterdir(), key=lambda p: p.name):
        if sub.suffix != ".py" or sub.name.startswith("_"):
            continue
        summary = _module_docstring_summary(sub)
        lines.append(f"  - `{sub.name}` — {summary or _DESCRIBE_PLACEHOLDER}")
    return lines


def _detect_module_map(sr: ScanResult) -> str:
    root = sr.project_root
    if not root.is_dir():
        return f"- {_DESCRIBE_PLACEHOLDER}"
    lines: list[str] = []
    for child in sorted(root.iterdir(), key=lambda p: p.name):
        name = child.name
        if name.startswith(".") or name.startswith("_") or name in _MAP_SKIP_NAMES:
            continue
        if child.is_dir():
            lines.append(f"- `{name}/` — {_package_summary(child)}")
            lines.extend(_submodule_lines(child))
        elif child.suffix in _MAP_FILE_SUFFIXES:
            summary = (
                _module_docstring_summary(child) if child.suffix == ".py" else None
            )
            lines.append(f"- `{name}` — {summary or _DESCRIBE_PLACEHOLDER}")
    return "\n".join(lines) if lines else f"- {_DESCRIBE_PLACEHOLDER}"


def _detect_commands(sr: ScanResult) -> str:
    root = sr.project_root
    commands = []
    if sr.project_type in (ProjectType.python, ProjectType.mixed):
        if (root / "pyproject.toml").exists():
            commands.append('```bash\npip install -e ".[dev]"\npytest\n```')
    if sr.project_type in (ProjectType.jsts, ProjectType.mixed):
        pm = _detect_package_manager(sr)
        commands.append(f"```bash\n{pm} install\n{pm} run build\n{pm} test\n```")
    return "\n".join(commands) if commands else "<!-- Add build/test/run commands -->"


def _detect_package_manager(sr: ScanResult) -> str:
    root = sr.project_root
    if (root / "pnpm-lock.yaml").exists():
        return "pnpm"
    if (root / "yarn.lock").exists():
        return "yarn"
    if (root / "bun.lockb").exists():
        return "bun"
    if (root / "package-lock.json").exists():
        return "npm"
    if sr.project_type in (ProjectType.jsts, ProjectType.mixed):
        return "npm"
    return "pip"


def _detect_formatter(sr: ScanResult) -> str:
    root = sr.project_root
    pyproject_text = read_text_safe(root / "pyproject.toml")
    if "ruff" in pyproject_text:
        return "ruff format"
    if "black" in pyproject_text:
        return "black"
    if (root / ".prettierrc").exists() or (root / ".prettierrc.json").exists():
        return "prettier"
    if (root / "biome.json").exists():
        return "biome"
    return "not configured"


def _detect_linter(sr: ScanResult) -> str:
    root = sr.project_root
    pyproject_text = read_text_safe(root / "pyproject.toml")
    if "ruff" in pyproject_text:
        return "ruff"
    if "pylint" in pyproject_text:
        return "pylint"
    if (root / ".eslintrc.json").exists() or (root / ".eslintrc.js").exists():
        return "eslint"
    if (root / "biome.json").exists():
        return "biome"
    return "not configured"


def _detect_line_length(sr: ScanResult) -> str:
    pyproject_text = read_text_safe(sr.project_root / "pyproject.toml")
    for line in pyproject_text.splitlines():
        if "line-length" in line or "line_length" in line:
            parts = line.split("=", 1)
            if len(parts) == 2:
                return parts[1].strip()
    return "88"


def _detect_test_framework(sr: ScanResult) -> str:
    root = sr.project_root
    pyproject_text = read_text_safe(root / "pyproject.toml")
    if "pytest" in pyproject_text:
        return "pytest"
    if (root / "vitest.config.ts").exists():
        return "vitest"
    if (root / "jest.config.js").exists() or (root / "jest.config.ts").exists():
        return "jest"
    return "not detected"


def _detect_test_command(sr: ScanResult) -> str:
    fw = _detect_test_framework(sr)
    if fw == "pytest":
        return "pytest"
    if fw == "vitest":
        pm = _detect_package_manager(sr)
        return f"{pm} run test"
    if fw == "jest":
        pm = _detect_package_manager(sr)
        return f"{pm} test"
    return "# configure test command"


def _detect_test_dir(sr: ScanResult) -> str:
    root = sr.project_root
    if (root / "tests").is_dir():
        return "tests"
    if (root / "test").is_dir():
        return "test"
    if (root / "__tests__").is_dir():
        return "__tests__"
    if (root / "src" / "__tests__").is_dir():
        return "src/__tests__"
    return "tests"


def _detect_coverage_command(sr: ScanResult) -> str:
    fw = _detect_test_framework(sr)
    if fw == "pytest":
        return "pytest --cov"
    if fw in ("vitest", "jest"):
        pm = _detect_package_manager(sr)
        return f"{pm} run test -- --coverage"
    return "# configure coverage command"


def _find_conftest(sr: ScanResult) -> str | None:
    """Repo-relative path to a ``conftest.py`` if one exists, else None.

    Checks the detected test dir and the root first, then a bounded search,
    skipping hidden/vendored trees. Returns None when none exists so generated
    docs never assert a conftest that isn't there.

    Rendered with forward slashes regardless of host OS (#21): this path is
    embedded in generated doc content that ships to readers on every platform,
    so it must not carry the host's separator.
    """
    root = sr.project_root
    if not root.is_dir():
        return None
    test_dir = _detect_test_dir(sr)
    for candidate in (root / test_dir / "conftest.py", root / "conftest.py"):
        if candidate.is_file():
            return candidate.relative_to(root).as_posix()
    for found in sorted(root.rglob("conftest.py")):
        parts = found.relative_to(root).parts
        if any(p.startswith(".") or p in _MAP_SKIP_NAMES for p in parts):
            continue
        return found.relative_to(root).as_posix()
    return None


def _detect_test_structure(sr: ScanResult) -> str:
    """Bullet list for the testing doc's 'Test Structure' section.

    The conftest bullet is emitted only when a conftest.py actually exists —
    the doc must not claim fixtures live in a file the project doesn't have.
    """
    test_dir = _detect_test_dir(sr)
    lines = [
        f"- Tests live in `{test_dir}/`",
        "- Test files follow `test_{module_name}.py` naming",
    ]
    conftest = _find_conftest(sr)
    if conftest is not None:
        lines.append(f"- Fixtures and shared helpers in `{conftest}`")
    return "\n".join(lines)


def _detect_conventions_summary(sr: ScanResult) -> str:
    parts = []
    formatter = _detect_formatter(sr)
    linter = _detect_linter(sr)
    if formatter != "not configured":
        parts.append(f"- Use `{formatter}` for formatting")
    if linter != "not configured":
        parts.append(f"- Use `{linter}` for linting")
    return "\n".join(parts) if parts else "<!-- Add project conventions -->"


def _build_additional_docs_table(sr: ScanResult) -> str:
    """Build markdown table rows for docs beyond the core three."""
    core = {"architecture", "conventions", "known_issues", "docs_guide"}
    lines = []
    for doc in sr.docs:
        if doc.name not in core:
            lines.append(f"| [{doc.name}.md]({doc.name}.md) | | |")
    return "\n".join(lines) if lines else "| *No additional docs yet* | | |"


# ---------------------------------------------------------------------------
# Selective generation helpers
# ---------------------------------------------------------------------------


def _template_for_doc(doc_name: str, project_type: ProjectType) -> str:
    """Return the best template path for a doc, preferring type-specific."""
    type_key = "python" if project_type != ProjectType.jsts else "jsts"
    type_specific = f"{type_key}/{doc_name}.md"

    # Check if type-specific template exists
    try:
        _load_template(type_specific)
        return type_specific
    except (FileNotFoundError, TypeError, OSError):
        return f"shared/{doc_name}.md"


def _has_tests(sr: ScanResult) -> bool:
    root = sr.project_root
    return (
        (root / "tests").is_dir()
        or (root / "test").is_dir()
        or (root / "__tests__").is_dir()
        or _detect_test_framework(sr) != "not detected"
    )


def _build_starter_hooks() -> str:
    """Build the starter ``settings.json``: common hook patterns."""
    import json

    # NOTE: `matcher` must be a STRING regex matching tool names (e.g. "Edit|Write"),
    # NOT a dict. Claude Code does not honor a dict matcher, so the hook would
    # silently never fire. The command bodies below are intentionally no-op
    # placeholders for the user to customize.
    hooks = {
        "hooks": {
            "PostToolUse": [
                {
                    "matcher": "Edit|Write|MultiEdit",
                    "hooks": [
                        {
                            "type": "command",
                            "command": "echo 'File modified — consider running formatter'",
                        }
                    ],
                }
            ],
            "SessionStart": [
                {
                    "matcher": "startup",
                    "hooks": [
                        {
                            "type": "command",
                            "command": 'echo "Session started in $(pwd) on $(date +%Y-%m-%d)"',
                        }
                    ],
                }
            ],
        }
    }
    return json.dumps(hooks, indent=2) + "\n"


def _has_deploy_artifacts(sr: ScanResult) -> bool:
    """True only for genuine deployment signals.

    Note: the presence of ``.github/workflows/`` is deliberately NOT a signal —
    almost every library has CI workflows (test/lint/publish) without being a
    deployed application. Treating CI as deployment would mis-fire on essentially
    every project with CI and contradict the minimal-generation principle.
    """
    root = sr.project_root
    return (
        (root / "Dockerfile").exists()
        or (root / "docker-compose.yml").exists()
        or (root / "docker-compose.yaml").exists()
        or (root / "Procfile").exists()
        or (root / "fly.toml").exists()
        or (root / "render.yaml").exists()
    )
