"""Which user-level skills a session can get to from what it always sees, and which nothing names.

Claude Code lists the installed skills to every session, but a large library does not fit: many
are listed by name only (``skillOverrides`` in ``settings.json``). Such a skill is used when
something the session reads names it: the user's ``CLAUDE.md``, an agent's description, or a skill
loaded on the way (a router). One that nothing names is installed and, in practice, unreachable.
:func:`reach` follows the mentions and says how far each skill is; :func:`render` prints it.

- **0 hops**: listed with its description, so a session can choose it by itself.
- **1 hop**: named in what every session sees (the home's ``CLAUDE.md`` with its ``@imports``,
  its ``rules/`` that are not bound to some paths), in the definition of an agent, or in the files of a skill at 0 hops.
- **n + 1 hops**: named in the files of a skill at n hops (its ``SKILL.md`` and other ``.md``).
- **Unreachable**: none of these. ``unnamed`` are the skills that none of the files above
  name, whoever can load them.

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

import yaml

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
#: Where a home, and a project, set ``skillOverrides``; the last one wins.
HOME_SETTINGS = ("settings.json",)
PROJECT_SETTINGS = (".claude/settings.json", ".claude/settings.local.json")
PROJECT_INSTRUCTIONS = ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md")
#: How deep Claude Code follows ``@path`` imports.
IMPORT_DEPTH = 4
#: What is no import, and what Claude Code strips: code, and a comment on lines of its own.
_CODE = re.compile(r"^ *(```|~~~).*?^ *\1[^\n]*$|`[^`\n]+`", re.MULTILINE | re.DOTALL)
_COMMENT = re.compile(r"^<!--.*?-->[ \t]*$", re.MULTILINE | re.DOTALL)
_IMPORT = re.compile(r"(?:^|(?<=\s))@([^\s`]+)")


# ------------------------------------------------------------------------- mentions


def mentions(names: Iterable[str]) -> Callable[[str], set[str]]:
    """A function from a text to the skills of *names* it names.

    Always counted: a path (``skills/<name>``, ``<name>/SKILL.md``). A name of several words
    (``landing-a-branch``) counts wherever it stands alone. A one-word name is often an ordinary
    word (``audio``, ``run``), so it counts only when written as a name: in backticks, bold,
    quotes or double brackets, as a command (``/audio``), or beside the word "skill".

    Never counted: a plugin's skill (``plugin:audio``), and a word of a file name, a URL's
    query or a longer path.

    >>> named = mentions(["audio", "do-research", "run"])
    >>> sorted(named("Read `audio` first, then do-research; the run took an hour."))
    ['audio', 'do-research']
    >>> sorted(named("The run skill; see ~/.claude/skills/audio/SKILL.md."))
    ['audio', 'run']
    >>> sorted(named("my-do-research-notes, src/audio/x.py, /runs, p:audio, do-research.py"))
    []
    """
    names = sorted(set(names), key=len, reverse=True)
    if not names:
        return lambda text: set()
    alt = "|".join(map(re.escape, names))
    word = re.compile(rf"(?<![\w-])(?P<name>{alt})(?![\w-])")
    folder = re.compile(r"(?:skills|\.\.)[/\\]$")
    inside = re.compile(r"[/\\](?:SKILL\.md|references[/\\])")
    file_name = re.compile(r"\.(?!md\b)[A-Za-z]\w*")
    opens = re.compile(r"(?:`|\*\*|\[\[|[\"'])/?$")
    closes = re.compile(r"[:,.]?(?:`|\*\*|\]\]|[\"'])|\|")

    def written_as_a_name(text: str, m: re.Match) -> bool:
        before, after = text[max(0, m.start() - 12) : m.start()], text[m.end() :][:16]
        if folder.search(before) or inside.match(after):
            return True
        if re.search(r"(?:\w:|=)$", before) or file_name.match(after):
            return False
        if before[-1:] in ("/", "\\") or after[:1] in ("/", "\\"):
            # "/audio" as a command, not a folder of a path
            command = re.search(r"(?:^|[\s`(\"'*])/$", before)
            return bool(command) and after[:1] not in ("/", "\\")
        if "-" in m["name"] or "_" in m["name"]:
            return True
        return (
            bool(opens.search(before) and closes.match(after))
            or bool(re.match(r"[`*\"']*\s+skills?\b", after, re.IGNORECASE))
            or bool(re.search(r"\bskill:?\s+[`*\"']*$", before, re.IGNORECASE))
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
    return str(value).strip().lower() in ("true", "yes", "on", "1")


def _front_matter(text: str) -> tuple[dict, str]:
    """``(fields, body)`` as Claude Code reads them: no fields when the YAML does not parse."""
    found = re.match(
        r"\ufeff?---[ \t]*\n(.*?)^---[ \t]*$\n?", text, re.DOTALL | re.MULTILINE
    )
    if not found:
        return {}, text
    try:
        fields = yaml.safe_load(found.group(1))
    except yaml.YAMLError:
        fields = None
    return fields if isinstance(fields, dict) else {}, text[found.end() :]


def skill_overrides(
    folder: Path, *, files: Iterable[str] = HOME_SETTINGS
) -> dict[str, str]:
    """``{skill: value}`` of ``skillOverrides`` in the settings *files* of a folder, the last
    one winning."""
    found: dict[str, str] = {}
    for name in files:
        try:
            data = json.loads((folder / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        values = data.get("skillOverrides") if isinstance(data, Mapping) else None
        if isinstance(values, Mapping):
            found.update({str(k): str(v) for k, v in values.items()})
    return found


def _listing(skill_md: str, override: str | None) -> str:
    """How a skill with this ``SKILL.md`` text and settings override is listed: without a
    ``description``, by the first line of its body."""
    state = OVERRIDES.get(override or "on", LISTED)
    if state in (OFF, HIDDEN):
        return state
    fields, body = _front_matter(skill_md)
    if _is_true(fields.get("disable-model-invocation")):
        return HIDDEN
    return state if fields.get("description") or body.strip() else NAME_ONLY


def _markdown_of(folder: Path) -> str:
    """The text of every ``.md`` of a skill's folder, linked folders included."""
    seen: set[str] = set()
    texts = []
    for root, folders, found in os.walk(folder, followlinks=True):
        real = os.path.realpath(root)
        if real in seen:
            folders.clear()
            continue
        seen.add(real)
        folders.sort()
        texts += [
            read_text_safe(Path(root, n)) for n in sorted(found) if n.endswith(".md")
        ]
    return "\n\n".join(filter(None, texts))


def _with_imports(path: Path, *, depth: int = IMPORT_DEPTH) -> Iterator[str]:
    """The text of an instruction file, then of the files it imports (``@path``, outside
    code), as a session gets them: without the comments that stand on lines of their own."""
    seen: set[Path] = set()

    def read(path: Path, depth: int) -> Iterator[str]:
        try:
            path = path.expanduser()
            real = path.resolve()
            if real in seen or not path.is_file():
                return
        except (OSError, RuntimeError, ValueError):
            return  # an "@word" that is no path at all
        seen.add(real)
        text = _COMMENT.sub("", read_text_safe(path) or "")
        yield text
        for ref in _IMPORT.findall(_CODE.sub(" ", text)) if depth else ():
            yield from read(
                path.parent / ref if ref[0] != "~" else Path(ref), depth - 1
            )

    yield from read(path, depth)


def _instructions(folder: Path, names: Iterable[str], rules: Path) -> str:
    """What a session always sees of one place: its instruction files, and the rules that are
    not bound to some paths."""
    texts = [t for name in names for t in _with_imports(folder / name)]
    for rule in sorted(rules.rglob("*.md")) if rules.is_dir() else ():
        fields, body = _front_matter(read_text_safe(rule) or "")
        if not fields.get("paths"):
            texts.append(body)
    return "\n\n".join(texts)


def _agent_text(path: Path) -> str:
    """An agent's definition, with the skills it preloads written as names."""
    text = read_text_safe(path) or ""
    skills = _front_matter(text)[0].get("skills") or ()
    if isinstance(skills, str):
        skills = re.split(r"[,\s]+", skills)
    if not isinstance(skills, (list, tuple)):
        skills = ()
    return text + "\n" + " ".join(f"`{s}`" for s in skills)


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

    ``projects``: folders whose own ``CLAUDE.md``, rules and settings a session started there
    gets too;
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
    folders = [Path(p).expanduser() for p in projects]
    for folder in folders:
        if not folder.is_dir():
            raise FileNotFoundError(f"no project folder at {folder.as_posix()}")
    names = installed_skills([skills])
    text = {n: read_text_safe(skills / n / SKILL_FILE) or "" for n in names}
    # a skill is called by the ``name`` of its frontmatter where that is not its folder's
    called = {str(_front_matter(text[n])[0].get("name") or n): n for n in names}
    called.update({n: n for n in names})
    find = mentions(called)

    def named(text: str) -> set[str]:
        return {called[n] for n in find(text)}

    def listing_with(overrides: Mapping[str, str]) -> dict[str, str]:
        of = {called[k]: v for k, v in overrides.items() if k in called}
        return {n: _listing(text[n], of.get(n)) for n in names}

    names_in = {n: named(_markdown_of(skills / n)) - {n} for n in names}
    agents = home / "agents"
    in_agents = set().union(
        *(
            named(_agent_text(path))
            for path in (sorted(agents.rglob("*.md")) if agents.is_dir() else ())
        )
    )
    always = named(_instructions(home, ["CLAUDE.md"], home / "rules"))

    def walk(seen: set[str], listing: Mapping[str, str]) -> dict[str, int]:
        can_load = {n for n in names if listing[n] in (LISTED, NAME_ONLY)}
        start = {n: 0 for n in can_load if listing[n] == LISTED}
        for name in (seen | in_agents) & can_load:
            start.setdefault(name, 1)
        return _hops(start, {n: names_in[n] & can_load for n in can_load})

    overrides = skill_overrides(home)
    listing = listing_with(overrides)
    loadable = [n for n in names if listing[n] in (LISTED, NAME_ONLY)]
    hops = walk(always, listing)
    by_project = {}
    for project, folder in zip(projects, folders):
        theirs = named(
            _instructions(folder, PROJECT_INSTRUCTIONS, folder / ".claude" / "rules")
        )
        there = walk(
            always | theirs,
            listing_with(overrides | skill_overrides(folder, files=PROJECT_SETTINGS)),
        )
        by_project[str(project)] = {
            n: h for n, h in sorted(there.items()) if h < hops.get(n, h + 1)
        }
    inbound = always.union(
        in_agents, *(names_in[n] for n in names if listing[n] != OFF)
    )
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
        "Unreachable, and nothing read here names them",
        [n for n in result["unreachable"] if n in unnamed],
    )
    section(
        "Unreachable, named only by skills a session does not get to",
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
        nearer = [f"{n} ({h})" for n, h in gained.items()]
        section(f"Nearer in {project}", nearer)
        if not nearer:
            lines += [f"**Nearer in {project}:** nothing", ""]
    lines.append(
        "To make a skill reachable: name it where a session looks (CLAUDE.md, or a router"
        " skill within reach), list its description, or retire it."
    )
    return "\n".join(lines) + "\n"
