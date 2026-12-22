"""A team roster generated from ``metadata.equerry`` (opsward#82, part 1).

A skill or an agent that belongs to a team says so in its own frontmatter, with the facts the
roster needs, so the roster is derived and never hand-kept (equerry ``docs/teams.md``)::

    ---
    name: ip-chain-check
    description: ...
    metadata:
      equerry: {team: legal, class: mechanic, origin: agent, version: "2", status: active}
    ---

``team``, ``class``, ``origin``, ``version`` and ``status`` are required; ``origin_ask``,
``author_model`` and ``sources`` are optional. The value may be a flow map (a string, which
is all the Agent Skills spec allows under ``metadata``) or a nested map. :func:`entries`
reads ``.claude/skills/*/SKILL.md`` and ``.claude/agents/*.md`` and returns the roster
entries sorted by id, and the problems found in malformed declarations; :func:`render`
writes them as YAML; :func:`check` says whether a ``roster.yaml`` on disk is current.

The generated file has no dates: the same primitives give the same bytes, so a committed
roster can be checked. ``created`` and ``last_validated`` stay with whoever validates.

>>> parse_declaration("{team: legal, class: mechanic, origin: human, version: 1, status: active}")["team"]
'legal'
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path

from opsward.scan import _parse_frontmatter
from opsward.util import read_text_safe

ROSTER_FILE = "roster.yaml"
CLASSES = ("mechanic", "instance", "fleet")
ORIGINS = ("human", "agent", "imported")
STATUSES = ("proposed", "active", "quarantined", "retired")
REQUIRED = ("team", "class", "origin", "version", "status")
OPTIONAL = ("origin_ask", "author_model", "sources")
#: A team's name, as equerry's schema takes it (used with ``fullmatch``).
TEAM_NAME = re.compile(r"[a-z][a-z0-9-]*")
_FLOW_PAIR = re.compile(r"\s*([\w\-]+)\s*:\s*")


def parse_declaration(value) -> dict:
    """The ``metadata.equerry`` declaration as a dict, from a mapping or a flow-map string
    (``{team: legal, sources: [a, b]}``); ``ValueError`` when it is neither.

    >>> parse_declaration("{team: legal, sources: [a, b], origin_ask: 'x, y'}")
    {'team': 'legal', 'sources': ['a', 'b'], 'origin_ask': 'x, y'}
    """
    if isinstance(value, Mapping):
        return dict(value)
    if (
        not isinstance(value, str)
        or not value.strip().startswith("{")
        or not value.strip().endswith("}")
    ):
        raise ValueError("metadata.equerry must be a map: {team: ..., class: ..., ...}")
    body = value.strip()[1:-1]
    out: dict = {}
    pos = 0
    while pos < len(body):
        m = _FLOW_PAIR.match(body, pos)
        if not m:
            if body[pos:].strip():
                raise ValueError(f"cannot read {body[pos:].strip()!r}")
            break
        key, pos = m.group(1), m.end()
        pos, out[key] = _read_value(body, pos)
    return out


def _read_value(body: str, pos: int):
    if body[pos : pos + 1] in "\"'":
        quote = body[pos]
        end = body.find(quote, pos + 1)
        if end < 0:
            raise ValueError("an unclosed quote")
        value, pos = body[pos + 1 : end], end + 1
    elif body[pos : pos + 1] == "[":
        end = body.find("]", pos)
        if end < 0:
            raise ValueError("an unclosed [")
        inner = body[pos + 1 : end]
        value = [i.strip().strip("\"'") for i in inner.split(",") if i.strip()]
        pos = end + 1
    else:
        end = body.find(",", pos)
        end = len(body) if end < 0 else end
        value, pos = body[pos:end].strip(), end
    while pos < len(body) and body[pos] in ", ":
        pos += 1
    return pos, value


def problems_of(decl: Mapping) -> list[str]:
    """What is wrong with a parsed declaration (empty when it is well-formed)."""
    out = [f"missing {k!r}" for k in REQUIRED if decl.get(k) in (None, "")]
    for key, allowed in (("class", CLASSES), ("origin", ORIGINS), ("status", STATUSES)):
        if decl.get(key) not in (None, "") and decl[key] not in allowed:
            out.append(f"{key} {decl[key]!r} is not one of {', '.join(allowed)}")
    team = decl.get("team")
    if team not in (None, "") and not TEAM_NAME.fullmatch(str(team)):
        out.append(
            f"team {team!r} must be lower-case letters, digits and hyphens, a letter first"
        )
    if "sources" in decl and not isinstance(decl["sources"], list):
        out.append("sources must be a list")
    out += [f"unknown key {k!r}" for k in decl if k not in REQUIRED + OPTIONAL]
    return out


def _primitives(project: Path):
    for md in sorted((project / ".claude" / "skills").glob("*/SKILL.md")):
        yield "skill", md.parent.name, md
    for md in sorted((project / ".claude" / "agents").glob("*.md")):
        yield "subagent", md.stem, md


def entries(project: str | Path) -> tuple[list[dict], list[str]]:
    """``(roster entries sorted by id, problems)`` for the primitives of *project* that
    declare ``metadata.equerry``; one without the key is not on a roster and is skipped."""
    project = Path(project)
    found, problems = [], []
    for kind, name, md in _primitives(project):
        meta = _parse_frontmatter(read_text_safe(md)).get("metadata")
        if not isinstance(meta, dict) or "equerry" not in meta:
            continue
        where = md.relative_to(project).as_posix()
        try:
            decl = parse_declaration(meta["equerry"])
        except ValueError as e:
            problems.append(f"{where}: {e}")
            continue
        bad = problems_of(decl)
        if bad:
            problems += [f"{where}: {b}" for b in bad]
            continue
        found.append(
            {
                "id": f"{decl['team']}/{name}",
                "kind": kind,
                "class": decl["class"],
                "where": where,
                "version": str(decl["version"]),
                "origin": decl["origin"],
                "origin_ask": decl.get("origin_ask"),
                "status": decl["status"],
                "author_model": decl.get("author_model"),
                "sources": list(decl.get("sources") or []),
            }
        )
    ids = [e["id"] for e in found]
    problems += [
        f"duplicate id {i!r}" for i in sorted({i for i in ids if ids.count(i) > 1})
    ]
    return sorted(found, key=lambda e: e["id"]), problems


def render(items: list[dict]) -> str:
    """The roster as YAML (every scalar JSON-quoted, which YAML reads), one block per entry."""
    if not items:
        return "[]\n"
    lines = []
    for e in items:
        keys = list(e)
        for i, key in enumerate(keys):
            value = e[key]
            text = (
                json.dumps(value, ensure_ascii=False) if value is not None else "null"
            )
            lines.append(f"{'- ' if i == 0 else '  '}{key}: {text}")
    return "\n".join(lines) + "\n"


def check(project: str | Path, *, path: str | Path | None = None) -> tuple[bool, str]:
    """``(is the roster file current, what is wrong)``; a missing file is not current."""
    items, problems = entries(project)
    if problems:
        return False, "; ".join(problems)
    target = Path(path) if path else Path(project) / ROSTER_FILE
    want = render(items)
    have = target.read_text(encoding="utf-8") if target.is_file() else None
    if have == want:
        return True, ""
    return (
        False,
        f"{target.name} is missing"
        if have is None
        else f"{target.name} differs from what the primitives declare",
    )
