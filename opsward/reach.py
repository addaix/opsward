"""Which user-level skills a session can get to from what it always sees, and which nothing names.

Claude Code lists the installed skills to every session, but a large library does not fit: many
are listed by name only (``skillOverrides`` in ``settings.json``). Such a skill is used when
something the session reads names it: the user's ``CLAUDE.md``, an agent's description, or a skill
loaded on the way (a router). One that nothing names is installed and, in practice, unreachable.
:func:`reach` follows the mentions and says how far each skill is; :func:`render` prints it.

- **0 hops**: listed with its description, so a session can choose it by itself.
- **1 hop**: named in what every session sees (the home's ``CLAUDE.md`` with its ``@imports``,
  its ``rules/``), in the definition of an agent, or in the files of a skill at 0 hops.
- **n + 1 hops**: named in the files of a skill at n hops (its ``SKILL.md`` and other ``.md``).
- **Unreachable**: none of these. ``unnamed`` are those that no file names at all, an
  unreachable one included.

What counts as naming a skill is :func:`mentions`. What a session is told by hooks, plugins or the
person typing is not seen. **Never loaded** has one definition in opsward,
:func:`opsward.weekly.skill_use`: neither the Skill tool nor a read of its ``SKILL.md`` loaded it,
in the sessions of the last ``days`` of this home. ``reach(days=30)`` and ``opsward weekly`` give
the same list for the same home and days.

Report-only: nothing is written.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path

from opsward.memory_audit import parse_frontmatter
from opsward.util import read_text_safe
from opsward.weekly import (
    DFLT_CLAUDE_HOME,
    Session,
    installed_skills,
    skill_use,
    transcripts,
)

SKILL_FILE = "SKILL.md"
#: How a skill stands in the listing every session gets.
LISTED, NAME_ONLY, HIDDEN, OFF = "listed", "name-only", "hidden", "off"
#: What a ``skillOverrides`` value makes of it (Claude Code's own four values).
OVERRIDES = {
    "on": LISTED,
    "name-only": NAME_ONLY,
    "user-invocable-only": HIDDEN,
    "off": OFF,
}
SETTINGS_FILES = ("settings.json", "settings.local.json")
PROJECT_INSTRUCTIONS = ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md")
#: How deep Claude Code follows ``@path`` imports.
IMPORT_DEPTH = 5
_IMPORT = re.compile(r"(?:^|(?<=\s))@([^\s`]+)")


# ------------------------------------------------------------------------- mentions


def mentions(names: Iterable[str]) -> Callable[[str], set[str]]:
    """A function from a text to the skills of *names* it names.

    Always counted: a path (``skills/<name>``, ``<name>/SKILL.md``). A name of several words
    (``landing-a-branch``) counts wherever it stands alone. A one-word name is often an ordinary
    word (``audio``, ``run``), so it counts only when written as a name: in backticks, bold or
    double brackets, as a command (``/audio``), or beside the word "skill".

    >>> named = mentions(["audio", "do-research", "run"])
    >>> sorted(named("Read `audio` first, then do-research; the run took an hour."))
    ['audio', 'do-research']
    >>> sorted(named("The run skill; see ~/.claude/skills/audio/SKILL.md."))
    ['audio', 'run']
    >>> sorted(named("my-do-research-notes, src/audio/x.py, /runs"))
    []
    """
    names = sorted(set(names), key=len, reverse=True)
    if not names:
        return lambda text: set()
    alt = "|".join(map(re.escape, names))
    word = re.compile(rf"(?<![\w-])(?P<name>{alt})(?![\w-])")

    def written_as_a_name(text: str, m: re.Match) -> bool:
        before, after = text[max(0, m.start() - 8) : m.start()], text[m.end() :][:10]
        if before.endswith("skills/") or after.startswith("/" + SKILL_FILE):
            return True
        if before.endswith("/") or after.startswith("/"):
            # "/audio" as a command, not a folder of a path
            return bool(re.search(r"(?:^|[\s`(\"'])/$", before)) and after[:1] != "/"
        if "-" in m["name"] or "_" in m["name"]:
            return True
        return (
            before[-1:] == "`" == after[:1]
            or (before[-2:] == "**" and after[:2] == "**")
            or (before[-2:] == "[[" and after[:2] == "]]")
            or bool(re.match(r"[`*]*\s+skills?\b", after, re.IGNORECASE))
            or bool(re.search(r"\bskill:?\s+[`*]*$", before, re.IGNORECASE))
        )

    def named(text: str) -> set[str]:
        found: set[str] = set()
        for m in word.finditer(text):
            if m["name"] not in found and written_as_a_name(text, m):
                found.add(m["name"])
        return found

    return named


# --------------------------------------------------------------------------- reading


def _is_true(value: object) -> bool:
    return str(value).strip().lower() == "true"


def skill_overrides(home: Path) -> dict[str, str]:
    """``{skill: value}`` of ``skillOverrides`` in the home's settings, the local file last."""
    found: dict[str, str] = {}
    for name in SETTINGS_FILES:
        try:
            data = json.loads((home / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        values = data.get("skillOverrides") if isinstance(data, Mapping) else None
        if isinstance(values, Mapping):
            found.update({str(k): str(v) for k, v in values.items()})
    return found


def _listing(skill_md: str, override: str | None) -> str:
    """How a skill with this ``SKILL.md`` text and settings override is listed."""
    state = OVERRIDES.get(override or "on", LISTED)
    if state in (OFF, HIDDEN):
        return state
    fields, _ = parse_frontmatter(skill_md)
    if _is_true(fields.get("disable-model-invocation")):
        return HIDDEN
    return state if fields.get("description") else NAME_ONLY


def _markdown_of(folder: Path) -> str:
    """The text of every ``.md`` of a skill's folder."""
    files = (
        Path(root, name)
        for root, _, found in os.walk(folder)
        for name in sorted(found)
        if name.endswith(".md")
    )
    return "\n\n".join(filter(None, map(read_text_safe, files)))


def _with_imports(path: Path, *, depth: int = IMPORT_DEPTH) -> Iterator[str]:
    """The text of an instruction file, then of the files it imports (``@path``)."""
    seen: set[Path] = set()

    def read(path: Path, depth: int) -> Iterator[str]:
        real = path.resolve()
        if real in seen or not path.is_file():
            return
        seen.add(real)
        text = read_text_safe(path) or ""
        yield text
        for ref in _IMPORT.findall(text) if depth else ():
            yield from read(path.parent / Path(ref).expanduser(), depth - 1)

    yield from read(path, depth)


def _instructions(folder: Path, names: Iterable[str], rules: Path) -> str:
    """What a session always sees of one place: its instruction files, and the rules that are
    not bound to some paths."""
    texts = [t for name in names for t in _with_imports(folder / name)]
    for rule in sorted(rules.rglob("*.md")) if rules.is_dir() else ():
        text = read_text_safe(rule) or ""
        if not re.match(r"---\n(?:.*\n)*?paths:", text):
            texts.append(text)
    return "\n\n".join(texts)


# --------------------------------------------------------------------------- the walk


def _hops(start: Mapping[str, int], names_in: Mapping[str, set[str]]) -> dict[str, int]:
    """The fewest hops to each skill, from the *start* ones over ``{skill: skills it names}``."""
    found = dict(start)
    level = min(found.values(), default=0)
    while any(h >= level for h in found.values()):
        for skill in [s for s, h in found.items() if h == level]:
            for other in names_in.get(skill, ()):
                if found.get(other, level + 2) > level + 1:
                    found[other] = level + 1
        level += 1
    return found


def reach(
    *projects: str | os.PathLike,
    home: str | os.PathLike | None = None,
    days: float | None = None,
    sessions: Iterable[Session] | None = None,
) -> dict:
    """How far each skill of ``<home>/skills`` is from what every session sees.

    ``projects``: folders whose own ``CLAUDE.md`` and rules a session started there sees too;
    ``by_project`` lists what each of them makes reachable, or nearer. ``days`` also reads this
    home's transcripts of that many days, for ``never_loaded`` (the definition of
    :func:`opsward.weekly.skill_use`); ``sessions`` gives them instead.

    A skill that is off, or only for the user to call (``hidden``), is counted by itself: a
    session cannot load it, whoever names it.
    """
    home = Path(home or DFLT_CLAUDE_HOME).expanduser()
    skills = home / "skills"
    if not skills.is_dir():
        raise FileNotFoundError(f"no skills folder at {skills.as_posix()}")
    names = installed_skills([skills])
    overrides = skill_overrides(home)
    listing = {
        name: _listing(
            read_text_safe(skills / name / SKILL_FILE) or "", overrides.get(name)
        )
        for name in names
    }
    loadable = [n for n in names if listing[n] in (LISTED, NAME_ONLY)]
    named = mentions(names)
    names_in = {
        name: named(_markdown_of(skills / name)) - {name}
        for name in names
        if listing[name] != OFF
    }
    agents = home / "agents"
    in_agents = {
        path.stem: named(read_text_safe(path) or "")
        for path in (sorted(agents.rglob("*.md")) if agents.is_dir() else ())
    }
    always = named(_instructions(home, ["CLAUDE.md"], home / "rules"))

    def walk(seen: set[str]) -> dict[str, int]:
        start = {n: 0 for n in loadable if listing[n] == LISTED}
        for name in seen.union(*in_agents.values()):
            start.setdefault(name, 1)
        found = _hops(start, names_in)
        return {n: found[n] for n in loadable if n in found}

    hops = walk(always)
    by_project = {}
    for project in projects:
        folder = Path(project).expanduser()
        theirs = named(
            _instructions(folder, PROJECT_INSTRUCTIONS, folder / ".claude" / "rules")
        )
        there = walk(always | theirs)
        by_project[str(project)] = {
            n: h for n, h in sorted(there.items()) if h < hops.get(n, h + 1)
        }
    inbound = always.union(*in_agents.values(), *names_in.values())
    out = {
        "home": home.as_posix(),
        "installed": len(names),
        "listing": {
            state: sorted(n for n in names if listing[n] == state)
            for state in (LISTED, NAME_ONLY, HIDDEN, OFF)
        },
        "hops": dict(sorted(hops.items(), key=lambda kv: (kv[1], kv[0]))),
        "unreachable": [n for n in loadable if n not in hops],
        "unnamed": [n for n in loadable if n not in inbound],
        "by_project": by_project,
        "days": days,
        "never_loaded": None,
    }
    if days is not None or sessions is not None:
        if sessions is None:
            sessions = transcripts(home, days=float(days))
        out["never_loaded"] = skill_use(sessions, installed=names)["never_invoked"]
    return out


def render(result: Mapping) -> str:
    """The report as a short markdown page."""
    listing, hops = result["listing"], result["hops"]
    can_load = len(listing[LISTED]) + len(listing[NAME_ONLY])
    lines = [
        f"# Skill reach: {result['home']}",
        "",
        f"{len(hops)} of {can_load} skills a session can load are within reach;"
        f" {len(result['unreachable'])} are not ({len(listing[LISTED])} listed with a"
        f" description, {len(listing[NAME_ONLY])} by name only).",
        "",
        "| Hops | Skills |",
        "|---|---|",
    ]
    for level in sorted(set(hops.values())):
        lines.append(f"| {level} | {sum(h == level for h in hops.values())} |")
    lines += [f"| unreachable | {len(result['unreachable'])} |", ""]

    def section(title: str, names: Iterable[str]) -> None:
        names = list(names)
        if names:
            lines.extend([f"**{title} ({len(names)}):** {', '.join(names)}", ""])

    never = set(result["never_loaded"] or ())
    unnamed = set(result["unnamed"])
    section(
        "Unreachable, and no file names them",
        [n for n in result["unreachable"] if n in unnamed],
    )
    section(
        "Unreachable, named only by skills or files a session does not get to",
        [n for n in result["unreachable"] if n not in unnamed],
    )
    if result["never_loaded"] is not None:
        window = f" in {result['days']:g} days" if result["days"] else ""
        section(
            f"Unreachable and never loaded{window}",
            [n for n in result["unreachable"] if n in never],
        )
        section(f"Never loaded{window}, within reach", [n for n in hops if n in never])
    section("For the user to call only", listing[HIDDEN])
    section("Off", listing[OFF])
    for project, gained in result["by_project"].items():
        section(f"Nearer in {project}", (f"{n} ({h})" for n, h in gained.items()))
    lines.append(
        "To make a skill reachable: name it where a session looks (CLAUDE.md, or a router"
        " skill within reach), list its description, or retire it."
    )
    return "\n".join(lines) + "\n"
