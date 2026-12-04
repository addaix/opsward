"""Primitive cards: a visual one-page summary of one agent primitive, kept in sync with it.

A *primitive* is a skill, a subagent, a hook, or a named group of them. Its card says, for
a human, what it does and how it fits: the job, what fires it, its steps, what it reads
and returns, what routes to it and what it hands off to. The card's source is a small
JSON file kept **next to the primitive**, so the two change in the same diff:

- ``card.json`` in a skill's directory (beside ``SKILL.md``);
- ``<name>.card.json`` beside an agent or hook file (``agents/x.md``, ``hooks/x.py``).

The rendered SVG sits beside it (``card.svg`` / ``<name>.card.svg``) and is committed, so a
README or ``SKILL.md`` can link it by relative path and it shows on any Git host. The JSON
is the single source of truth: never edit the SVG. Its schema is
``opsward/data/card.schema.json``.

Staying in sync is a *fingerprint*: the card lists its primitive's files (``sources``),
and the fingerprint hashes the part of each file that says what the primitive does (a
Markdown file's frontmatter ``description`` and its headings, a Python module's
docstring, any other file whole). ``ack`` records it when someone has checked that the
card still holds; ``check`` reports a card whose primitive changed since (``stale``), one
never reviewed, one whose source is gone, and one whose committed SVG is not what its
JSON renders. A typo fixed in a paragraph does not flag a card; a new step or trigger
does. Decision record: ``misc/docs/decisions/0013-primitive-cards.md``.

Publishing a card elsewhere (a document reader, a wiki) is the caller's: every function
here works on files, and :func:`iter_cards` gives a publisher everything it needs.
"""

from __future__ import annotations

import ast
import datetime
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Iterator, Mapping, Optional

CARD_FILE = "card.json"
CARD_SUFFIX = ".card.json"
STATES = ("fresh", "stale", "unreviewed", "missing-source", "unrendered", "invalid")

_SCHEMA_PATH = Path(__file__).parent / "data" / "card.schema.json"
_FENCE = re.compile(r"^\s*(```|~~~)")
_HEADING = re.compile(r"^#{1,6}\s")
_DESCRIPTION = re.compile(r"^description:\s*(.*?)(?=^\S|\Z)", re.S | re.M)


@dataclass(frozen=True)
class CardStatus:
    """Where one card stands against its primitive."""

    name: str
    path: str
    state: str
    note: str = ""


# --------------------------------------------------------------------------- finding


def card_files(*roots: str | Path) -> Iterator[Path]:
    """Every card file under ``roots``: a card file itself, a directory holding cards
    (``card.json``, ``*.card.json``), or a directory of skill directories."""
    seen: set[Path] = set()
    for root in roots:
        root = Path(root).expanduser()
        if root.is_file():
            found = [root]
        else:
            found = [
                *root.glob(CARD_FILE),
                *root.glob("*" + CARD_SUFFIX),
                *root.glob("*/" + CARD_FILE),
            ]
        for path in sorted(found):
            real = path.resolve()
            if real not in seen and real.is_file():
                seen.add(real)
                yield real


def installed_roots(config_dir: Optional[str | Path] = None) -> list[Path]:
    """The real directories behind an agent home's installed skills, agents and hooks.

    Installed entries are often symlinks into the repositories that own them, so this is
    how to find every card on a machine without knowing where each repository lives.
    """
    home = Path(
        config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"
    ).expanduser()
    roots: set[Path] = set()
    for sub in ("skills", "agents", "hooks"):
        folder = home / sub
        if not folder.is_dir():
            continue
        for entry in folder.iterdir():
            real = entry.resolve()
            roots.add(real if real.is_dir() else real.parent)
    return sorted(roots)


def load_card(path: str | Path) -> dict:
    """The card's JSON, with ``_path`` set to where it was read from."""
    card = json.loads(Path(path).read_text(encoding="utf-8"))
    card["_path"] = str(path)
    return card


def iter_cards(*roots: str | Path) -> Iterator[dict]:
    """Load every card under ``roots`` (default: this machine's installed primitives)."""
    for path in card_files(*(roots or installed_roots())):
        yield load_card(path)


def svg_path(card_path: str | Path) -> Path:
    """``card.json`` -> ``card.svg``; ``x.card.json`` -> ``x.card.svg``."""
    p = Path(card_path)
    return p.with_name(p.name[: -len(".json")] + ".svg")


def find_card(name: str, *roots: str | Path) -> Path:
    """The card file of the primitive called ``name`` (or ``name`` itself, if a file)."""
    if Path(name).is_file():
        return Path(name).resolve()
    for path in card_files(*(roots or installed_roots())):
        if load_card(path).get("name") == name:
            return path
    raise LookupError(f"no card named {name!r}; `opsward cards ls` lists them")


# --------------------------------------------------------------------------- schema


def _schema() -> dict:
    return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def _check(value, schema: Mapping, where: str) -> Iterator[str]:
    """The subset of JSON Schema the card schema uses, so no validator is needed."""
    if "anyOf" in schema:
        branches = [list(_check(value, s, where)) for s in schema["anyOf"]]
        if all(branches):
            yield min(branches, key=len)[0]
        return
    if "const" in schema and value != schema["const"]:
        yield f"{where}: must be {schema['const']!r}"
    if "enum" in schema and value not in schema["enum"]:
        yield f"{where}: {value!r} is not one of {', '.join(schema['enum'])}"
    kind = schema.get("type")
    if kind == "string":
        if not isinstance(value, str):
            yield f"{where}: must be a string"
            return
        if len(value) > schema.get("maxLength", 10**9):
            yield f"{where}: {len(value)} characters, at most {schema['maxLength']}"
        if "pattern" in schema and not re.match(schema["pattern"], value):
            yield f"{where}: {value!r} does not match {schema['pattern']}"
    elif kind == "array":
        if not isinstance(value, list):
            yield f"{where}: must be a list"
            return
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", 10**9):
            yield (
                f"{where}: {len(value)} items, between {schema.get('minItems', 0)}"
                f" and {schema.get('maxItems', 'any')}"
            )
        for i, item in enumerate(value):
            yield from _check(item, schema.get("items", {}), f"{where}[{i}]")
    elif kind == "object":
        if not isinstance(value, dict):
            yield f"{where}: must be an object"
            return
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                yield f"{where}: missing {key!r}"
        for key, item in value.items():
            if key.startswith("_"):
                continue
            if key in props:
                yield from _check(item, props[key], f"{where}.{key}")
            elif schema.get("additionalProperties") is False:
                yield f"{where}: unknown field {key!r}"


def validate_card(card: Mapping) -> list[str]:
    """Problems with a card's JSON, as sentences; empty when it is valid.

    >>> validate_card({"card": 1})[:1]
    ["card: missing 'kind'"]
    """
    return list(_check(dict(card), _schema(), "card"))


# --------------------------------------------------------------------------- sync


def _markdown_fingerprint(text: str) -> str:
    description, body = [], text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            front, body = text[3:end], text[end + 4 :]
            m = _DESCRIPTION.search(front)
            if m:
                description = [" ".join(m.group(1).split())]
    headings, in_fence = [], False
    for line in body.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence and _HEADING.match(line):
            headings.append(line.strip())
    return "\n".join(description + headings)


def _python_fingerprint(text: str) -> str:
    try:
        return ast.get_docstring(ast.parse(text)) or text
    except SyntaxError:
        return text


def source_fingerprint(path: str | Path, text: str) -> str:
    """The part of a primitive's file that says what the primitive does.

    >>> source_fingerprint("SKILL.md", "---\\ndescription: Do X.\\n---\\n# T\\nprose\\n## Step")
    'Do X.\\n# T\\n## Step'
    """
    suffix = Path(path).suffix
    if suffix == ".md":
        return _markdown_fingerprint(text)
    if suffix == ".py":
        return _python_fingerprint(text)
    return text


def fingerprint(card: Mapping) -> str:
    """One short hash over the fingerprints of the card's ``sources``, in order."""
    base = Path(card["_path"]).parent
    digest = hashlib.sha256()
    for rel in card["sources"]:
        path = base / rel
        text = (
            path.read_text(encoding="utf-8", errors="replace")
            if path.is_file()
            else "<missing>"
        )
        digest.update(f"{rel}\0{source_fingerprint(path, text)}\0".encode())
    return "sha256:" + digest.hexdigest()[:16]


def card_status(
    card: Mapping, *, render: Optional[Callable[[Mapping], str]] = None
) -> CardStatus:
    """Classify one card; pass ``render`` to also compare the committed SVG."""
    name, path = card.get("name", "?"), card["_path"]
    problems = validate_card(card)
    if problems:
        return CardStatus(name, path, "invalid", "; ".join(problems[:3]))
    base = Path(path).parent
    missing = [s for s in card["sources"] if not (base / s).is_file()]
    if missing:
        return CardStatus(name, path, "missing-source", "no " + ", ".join(missing))
    reviewed = card.get("reviewed")
    if not reviewed:
        return CardStatus(
            name, path, "unreviewed", f"check it, then: opsward cards ack {name}"
        )
    if reviewed["fingerprint"] != fingerprint(card):
        return CardStatus(
            name,
            path,
            "stale",
            f"the primitive changed since {reviewed['date']}: update the card, "
            f"then opsward cards render {name} and opsward cards ack {name}",
        )
    if render is not None:
        svg = svg_path(path)
        if not svg.is_file() or svg.read_text(encoding="utf-8") != render(card):
            return CardStatus(
                name, path, "unrendered", f"run: opsward cards render {name}"
            )
    return CardStatus(name, path, "fresh")


def _write_card(card: Mapping) -> None:
    data = {k: v for k, v in card.items() if not k.startswith("_")}
    Path(card["_path"]).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def ack_card(card: dict, *, today: Optional[str] = None) -> dict:
    """Record that the card holds for its primitive as it is now; write it back."""
    card["reviewed"] = {
        "fingerprint": fingerprint(card),
        "date": today or datetime.date.today().isoformat(),
    }
    _write_card(card)
    return card


def render_card_file(
    card: Mapping, *, render: Optional[Callable[[Mapping], str]] = None
) -> Path:
    """Write the card's SVG beside its JSON and return its path."""
    if render is None:
        from opsward.svgcard import render_card as render
    problems = validate_card(card)
    if problems:
        raise ValueError(f"{card['_path']}: " + "; ".join(problems))
    out = svg_path(card["_path"])
    out.write_text(render(card), encoding="utf-8")
    return out


def statuses(
    cards: Iterable[Mapping], *, render: Optional[Callable[[Mapping], str]] = None
) -> Iterator[CardStatus]:
    """:func:`card_status` over many cards."""
    for card in cards:
        yield card_status(card, render=render)


def cards_for_source(source: str | Path, *roots: str | Path) -> Iterator[dict]:
    """The cards that list ``source`` among their sources (to remind whoever edits it)."""
    target = Path(source).resolve()
    for card in iter_cards(*roots):
        base = Path(card["_path"]).parent
        if any((base / s).resolve() == target for s in card.get("sources", [])):
            yield card
