"""Recommend skills from the ecosystem based on project tech stack.

Maps detected dependencies and frameworks to curated skill sources. What a project depends on
is read from where its manifests declare it (:func:`dependency_names`), never from their prose.
"""

import ast
import configparser
import json
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from opsward.base import ScanResult
from opsward.util import read_text_safe

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - 3.10 only
    import tomli as tomllib


@dataclass(frozen=True)
class SkillRecommendation:
    """A recommended skill from the ecosystem."""

    name: str
    reason: str
    source: str  # URL or repo reference


# ---------------------------------------------------------------------------
# Curated mapping: dependency signals -> skill recommendations
# ---------------------------------------------------------------------------

# Each entry: (signals, SkillRecommendation)
# A signal is one lower-case word of a dependency's name: "react" is in "react-dom", not in "preact"
_RECOMMENDATIONS: list[tuple[tuple[str, ...], SkillRecommendation]] = [
    (
        ("supabase",),
        SkillRecommendation(
            name="supabase",
            reason="Supabase dependency detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("stripe",),
        SkillRecommendation(
            name="stripe",
            reason="Stripe dependency detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("cloudflare", "wrangler"),
        SkillRecommendation(
            name="cloudflare-workers",
            reason="Cloudflare dependency detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("firebase", "firestore"),
        SkillRecommendation(
            name="firebase",
            reason="Firebase dependency detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("prisma",),
        SkillRecommendation(
            name="prisma",
            reason="Prisma ORM detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("docker",),
        SkillRecommendation(
            name="docker",
            reason="Docker usage detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("terraform",),
        SkillRecommendation(
            name="terraform",
            reason="Terraform dependency detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("fastapi",),
        SkillRecommendation(
            name="fastapi",
            reason="FastAPI framework detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("django", "djangorestframework"),
        SkillRecommendation(
            name="django",
            reason="Django framework detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("flask",),
        SkillRecommendation(
            name="flask",
            reason="Flask framework detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("react", "next", "nextjs"),
        SkillRecommendation(
            name="nextjs",
            reason="React/Next.js dependency detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("tailwindcss", "tailwind"),
        SkillRecommendation(
            name="tailwindcss",
            reason="Tailwind CSS detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("vercel",),
        SkillRecommendation(
            name="vercel",
            reason="Vercel deployment detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("netlify",),
        SkillRecommendation(
            name="netlify",
            reason="Netlify deployment detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
    (
        ("anthropic", "claude"),
        SkillRecommendation(
            name="anthropic-sdk",
            reason="Anthropic/Claude dependency detected",
            source="https://github.com/VoltAgent/awesome-agent-skills",
        ),
    ),
]


def recommend_skills(scan_result: ScanResult) -> list[SkillRecommendation]:
    """Recommend ecosystem skills based on detected tech stack.

    >>> from pathlib import Path
    >>> from opsward.base import ScanResult
    >>> recommend_skills(ScanResult(project_root=Path('/tmp/empty')))
    []
    """
    return list(_iter_recommendations(scan_result))


def _iter_recommendations(sr: ScanResult) -> Iterable[SkillRecommendation]:
    """Yield skill recommendations matching the project's dependency signals."""
    words = {
        word for name in dependency_names(sr.project_root) for word in _words(name)
    }
    existing_skills = {s.name for s in sr.skills}
    seen_names: set[str] = set()

    for signals, rec in _RECOMMENDATIONS:
        if rec.name in existing_skills or rec.name in seen_names:
            continue
        if not words.isdisjoint(signals):
            seen_names.add(rec.name)
            yield rec


def _words(name: str) -> set[str]:
    """The words of a package's name.

    >>> sorted(_words("@supabase/supabase-js")), sorted(_words("Flask_Login"))
    (['js', 'supabase'], ['flask', 'login'])
    """
    return set(re.findall(r"[a-z0-9]+", name.lower()))


# ---------------------------------------------------------------------------
# What a project depends on
# ---------------------------------------------------------------------------


def dependency_names(root: Path) -> Iterator[str]:
    """The names of what the manifests at ``root`` declare: packages, the programs that
    ``package.json`` scripts run, container images, and ``docker`` for a container file. A
    manifest that cannot be read declares nothing."""
    for filename, declared in _MANIFESTS.items():
        text = read_text_safe(root / filename).lstrip("\ufeff")
        if not text:
            continue
        try:
            yield from declared(text)
        except (ValueError, SyntaxError, RecursionError, configparser.Error):
            continue


def _table(data: object, *keys: str) -> Mapping:
    """The table at ``keys`` in ``data``, empty when there is none."""
    for key in keys:
        data = data.get(key) if isinstance(data, Mapping) else None
    return data if isinstance(data, Mapping) else {}


def _required(specs: object) -> Iterator[str]:
    """The package named by each requirement of a list.

    >>> list(_required(["FastAPI[all]>=0.1", "x @ https://x.io", "# no", "-r y.txt", {"a": 1}]))
    ['FastAPI', 'x']
    """
    for spec in specs if isinstance(specs, list) else ():
        if isinstance(spec, str) and (m := re.match(r"\s*([A-Za-z0-9][\w.-]*)", spec)):
            yield m.group(1)


def _in_pyproject(text: str) -> Iterator[str]:
    data = tomllib.loads(text)
    yield from _required(_table(data, "project").get("dependencies"))
    for group in (
        *_table(data, "project", "optional-dependencies").values(),
        *_table(data, "dependency-groups").values(),
        *_table(data, "tool", "pdm", "dev-dependencies").values(),
        _table(data, "tool", "uv").get("dev-dependencies"),
    ):
        yield from _required(group)
    poetry = _table(data, "tool", "poetry")
    for group in (poetry, *_table(poetry, "group").values()):
        yield from _table(group, "dependencies")
        yield from _table(group, "dev-dependencies")


def _in_setup_cfg(text: str) -> Iterator[str]:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(text)
    yield from _required(
        parser.get("options", "install_requires", fallback="").splitlines()
    )
    if parser.has_section("options.extras_require"):
        for _, group in parser.items("options.extras_require"):
            yield from _required(group.splitlines())


def _in_setup_py(text: str) -> Iterator[str]:
    """The strings of ``install_requires`` and ``extras_require``, written in the call or in a
    name the module assigns; nothing is run."""
    tree = ast.parse(text)
    assigned = {
        target.id: node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    resolved = lambda node: (
        assigned.get(node.id, node) if isinstance(node, ast.Name) else node
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg in (
            "install_requires",
            "extras_require",
        ):
            value = resolved(node.value)
            groups = value.values if isinstance(value, ast.Dict) else [value]
            for group in map(resolved, groups):
                yield from _required(
                    [n.value for n in ast.walk(group) if isinstance(n, ast.Constant)]
                )


def _in_requirements(text: str) -> Iterator[str]:
    return _required(text.splitlines())


def _in_package_json(text: str) -> Iterator[str]:
    data = json.loads(text)
    for kind in ("", "dev", "peer", "optional"):
        yield from _table(data, f"{kind}Dependencies" if kind else "dependencies")
    for command in _table(data, "scripts").values():
        if isinstance(command, str):  # a bare word: a program, not a path or an option
            yield from re.findall(r"(?<!\S)[A-Za-z][\w-]*(?![^\s;&|])", command)


def _in_container_file(text: str) -> Iterator[str]:
    yield "docker"
    yield from re.findall(
        r"""(?im)^\s*(?:-\s+)?(?:FROM|image:)\s+(?:--\S+\s+)*["']?([\w./-]+)""", text
    )


_MANIFESTS = {
    "pyproject.toml": _in_pyproject,
    "setup.py": _in_setup_py,
    "setup.cfg": _in_setup_cfg,
    "requirements.txt": _in_requirements,
    "package.json": _in_package_json,
    "Dockerfile": _in_container_file,
    "docker-compose.yml": _in_container_file,
    "docker-compose.yaml": _in_container_file,
}
