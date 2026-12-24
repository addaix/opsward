"""Recommend skills from the ecosystem based on project tech stack.

Maps detected dependencies and frameworks to curated skill sources. What a project depends on
is read from where its manifests declare it (:func:`dependency_names`), never from their prose.
"""

import ast
import configparser
import json
import re
import warnings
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


#: What reading a malformed manifest raises (``ast.parse`` runs out of memory on deep nesting).
_UNREADABLE = (ValueError, SyntaxError, RecursionError, MemoryError, configparser.Error)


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
        except _UNREADABLE:
            continue


def _table(data: object, *keys: str) -> Mapping:
    """The table at ``keys`` in ``data``, empty when there is none."""
    for key in keys:
        data = data.get(key) if isinstance(data, Mapping) else None
    return data if isinstance(data, Mapping) else {}


def _required(specs: object) -> Iterator[str]:
    """The package named by each requirement of a list; for a bare URL, its ``#egg=`` or file.

    >>> list(_required(["FastAPI[all]>=0.1", "x @ https://x.io", "# no", "-r y.txt", {"a": 1}]))
    ['FastAPI', 'x']
    >>> list(_required(["-e git+ssh://git@h.io/o/r#egg=y", "git+https://h.io/o/z.git@main"]))
    ['y', 'z']
    """
    for spec in specs if isinstance(specs, list) else ():
        if not isinstance(spec, str):
            continue
        spec = re.sub(r"^\s*(-e|--editable)[\s=]+", "", spec).strip()
        if re.match(r"[A-Za-z][\w+.-]*://", spec):
            egg = re.search(r"[#&]egg=([\w.-]+)", spec)
            last = re.split(r"\.git\b|[@#?\s]", spec.rpartition("/")[2])[0]
            yield egg.group(1) if egg else last
        elif m := re.match(r"[A-Za-z0-9][\w.-]*", spec):
            yield m.group()


def _in_pyproject(text: str) -> Iterator[str]:
    data = tomllib.loads(text)
    yield from _required(_table(data, "project").get("dependencies"))
    for group in (
        *_table(data, "project", "optional-dependencies").values(),
        *_table(data, "dependency-groups").values(),
        *_table(data, "tool", "pdm", "dev-dependencies").values(),
        _table(data, "tool", "uv").get("dev-dependencies"),
        *(
            _table(env).get(kind)
            for env in _table(data, "tool", "hatch", "envs").values()
            for kind in ("dependencies", "extra-dependencies")
        ),
    ):
        yield from _required(group)
    poetry = _table(data, "tool", "poetry")
    for group in (poetry, *_table(poetry, "group").values()):
        yield from _table(group, "dependencies")
        yield from _table(group, "dev-dependencies")


def _in_setup_cfg(text: str) -> Iterator[str]:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = lambda key: key.lower().replace("-", "_")
    parser.read_string(text)
    yield from _required(
        parser.get("options", "install_requires", fallback="").splitlines()
    )
    if parser.has_section("options.extras_require"):
        for _, group in parser.items("options.extras_require"):
            yield from _required(group.splitlines())


def _in_setup_py(text: str) -> Iterator[str]:
    """The strings given to ``install_requires`` and ``extras_require``, as an argument or a key
    of a dict, written there or in a name the file assigns; nothing is run."""
    with warnings.catch_warnings():
        warnings.simplefilter(
            "ignore"
        )  # an invalid escape in their file is not ours to report
        tree = ast.parse(text)
    assigned: dict[str, list[ast.AST]] = {}
    given: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and node.value:
            for target in getattr(node, "targets", None) or [node.target]:
                if isinstance(target, ast.Name):
                    assigned.setdefault(target.id, []).append(node.value)
        elif isinstance(node, ast.keyword) and node.arg in _SETUP_KEYS:
            given.append(node.value)
        elif isinstance(node, ast.Dict):
            given += [
                value
                for key, value in zip(node.keys, node.values)
                if isinstance(key, ast.Constant) and key.value in _SETUP_KEYS
            ]

    def strings(node: ast.AST) -> Iterator[str]:
        if isinstance(node, ast.Constant):
            yield from str(node.value).splitlines()
        elif isinstance(node, ast.Name):
            for value in assigned.pop(node.id, ()):  # once: a name may refer to itself
                yield from strings(value)
        else:
            # the keys of extras_require are the names of the extras
            inside = (
                node.values
                if isinstance(node, ast.Dict)
                else ast.iter_child_nodes(node)
            )
            for child in inside:
                yield from strings(child)

    for node in given:
        yield from _required(list(strings(node)))


_SETUP_KEYS = ("install_requires", "extras_require")


def _in_requirements(text: str) -> Iterator[str]:
    return _required(text.splitlines())


def _in_package_json(text: str) -> Iterator[str]:
    data = json.loads(text)
    for kind in ("", "dev", "peer", "optional"):
        yield from _table(data, f"{kind}Dependencies" if kind else "dependencies")
    for script in _table(data, "scripts").values():
        if isinstance(script, str):
            yield from _programs(script)


#: What stands before the program a script runs.
_RUNNERS = {"npx", "pnpx", "bunx", "bun", "pnpm", "yarn", "dlx", "exec", "cross-env", "env"}  # fmt: skip


def _programs(script: str) -> Iterator[str]:
    """The program each command of a script runs, also a quoted one; not its arguments.

    >>> list(_programs('CI=1 next build && npx wrangler@latest deploy; echo "next: docker"'))
    ['next', 'wrangler']
    >>> list(_programs("concurrently 'next dev' 'stripe listen' && npm publish --tag next"))
    ['concurrently', 'next', 'stripe', 'npm']
    """
    script = re.sub(r"""\becho\b(?:"[^"]*"|'[^']*'|[^;&|"'])*""", "", script)
    for command in re.split(r"""[;&|()"'\n]+|\s--\s""", script):
        for word in command.split():
            if word in _RUNNERS or word.startswith("-") or "=" in word:
                continue
            if not word.startswith("@"):
                word = word.rpartition("/")[2]
            yield re.sub(r"(?<=.)@.*", "", word)
            break


def _in_container_file(text: str) -> Iterator[str]:
    yield "docker"
    stages = set()  # a stage's name is not an image
    for m in re.finditer(
        r"""(?im)^[ \t]*(?:-[ \t]+)?(?:FROM|image:)[ \t]+(?:--\S+[ \t]+)*["']?([\w./-]+)[^\s"']*["']?"""
        r"""[ \t]*(?:AS[ \t]+(\S+)[ \t]*)?(?:\#.*)?$""",
        text,
    ):
        if m[1] not in stages:
            yield m[1]
        stages.add(m[2])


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
