"""Primitive cards: a visual one-page summary of one agent primitive, kept in sync with it.

A *primitive* is a skill, a subagent, a hook, or a named group of them. Its card says, for
a human, what it does and how it fits: the job, what fires it, its steps, what it reads
and returns, what calls it and what it hands off to. The card's source is a small JSON
file kept **next to the primitive**, so the two change in the same diff:

- ``card.json`` in a skill's directory (beside ``SKILL.md``);
- ``<name>.card.json`` beside an agent or hook file (``agents/x.md``, ``hooks/x.py``).

The SVG drawn from it (:mod:`opsward.svgcard`) sits beside it (``card.svg`` /
``<name>.card.svg``) and is committed, so a README or ``SKILL.md`` links it by relative
path and it shows on any Git host. The JSON is the single source of truth; never edit
the SVG. Schema: ``opsward/data/card.schema.json``. A card's ``name`` is its id, so names
must be unique across every card a check sees.

**Staying in sync.** The card lists its primitive's files (``sources``, relative to the
card, inside its repository). Their *fingerprint* (algorithm ``fp1``) is a hash, in
order, of each source's path and the part of it that says what the primitive does:

- a Markdown file: its frontmatter ``description`` (block-scalar indicators and quotes
  removed, whitespace collapsed), then every heading outside code fences (ATX ``#``
  headings and setext headings), each stripped;
- a Python file: its module docstring;
- anything else: the whole text.

``ack`` records the fingerprint after someone has checked that the card still holds (and
redraws the SVG, whose footer shows the date). ``check`` classifies every card:

========================  =====  ==========================================================
state                     fails  meaning
========================  =====  ==========================================================
``fresh``                 no     in step with its primitive and its SVG
``re-render``             no     the SVG was drawn by an older renderer: run ``render``
``re-ack``                no     acknowledged under an older fingerprint algorithm
``stale``                 yes    the primitive changed since the card was acknowledged
``unreviewed``            yes    never acknowledged
``unrendered``            yes    the SVG is missing or was drawn from other JSON
``missing-source``        yes    a source is gone, or points outside the repository
``duplicate-name``        yes    another card has the same name
``invalid``               yes    not JSON, or breaks the schema
========================  =====  ==========================================================

Publishing a card elsewhere is the caller's business: :func:`iter_cards` and
:func:`svg_path` give a publisher what it needs. Decision record:
``misc/docs/decisions/0013-primitive-cards.md``.
"""

from __future__ import annotations

import ast
import datetime
import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Iterator, Mapping, Optional

CARD_FILE = "card.json"
CARD_SUFFIX = ".card.json"
FINGERPRINT_ALGORITHM = "fp1"
FAILING = frozenset(
    {"stale", "unreviewed", "unrendered", "missing-source", "duplicate-name", "invalid"}
)
ADVICE = frozenset({"re-render", "re-ack"})
#: Where cards sit under a directory given as a root: the root itself, skill directories
#: one level down, and the usual layouts of a repository.
CARD_GLOBS = (
    CARD_FILE,
    "*" + CARD_SUFFIX,
    "*/" + CARD_FILE,
    "skills/*/" + CARD_FILE,
    "agents/*" + CARD_SUFFIX,
    "hooks/*" + CARD_SUFFIX,
    ".claude/skills/*/" + CARD_FILE,
    ".claude/agents/*" + CARD_SUFFIX,
    "*/data/skills/*/" + CARD_FILE,
)

_SCHEMA_PATH = Path(__file__).parent / "data" / "card.schema.json"
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_ATX = re.compile(r"^\s{0,3}#{1,6}\s")
_SETEXT = re.compile(r"^\s{0,3}(=+|-+)\s*$")
_DESCRIPTION = re.compile(r"^description:[ \t]*(.*?)(?=^\S|\Z)", re.S | re.M)
_NOT_TEXT = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]")
#: The JSON Schema keywords the built-in validator implements; the schema may use no other.
SCHEMA_KEYWORDS = frozenset(
    {
        "$schema",
        "$id",
        "title",
        "description",
        "type",
        "required",
        "additionalProperties",
        "properties",
        "items",
        "minItems",
        "maxItems",
        "maxLength",
        "pattern",
        "enum",
        "const",
        "anyOf",
    }
)


@dataclass(frozen=True)
class CardStatus:
    """Where one card stands against its primitive."""

    name: str
    path: str
    state: str
    note: str = ""

    @property
    def failing(self) -> bool:
        return self.state in FAILING


# --------------------------------------------------------------------------- finding


def card_files(*roots: str | Path) -> Iterator[Path]:
    """Every card file under ``roots``: card files themselves, or directories searched
    in the layouts of :data:`CARD_GLOBS`."""
    seen: set[Path] = set()
    for root in roots:
        root = Path(root).expanduser()
        found = (
            [root] if root.is_file() else [p for g in CARD_GLOBS for p in root.glob(g)]
        )
        for path in sorted(found):
            try:
                real = path.resolve()
            except (OSError, RuntimeError):
                continue
            if real not in seen and real.is_file():
                seen.add(real)
                yield real


def installed_roots(config_dir: Optional[str | Path] = None) -> list[Path]:
    """Where an agent home's installed primitives really live: each skill's directory,
    and the card file beside each installed agent or hook file.

    Installed entries are often symlinks into the repositories that own them, so this is
    how to find every card on a machine without knowing where each repository is.
    """
    if config_dir is None:
        from opsward.scan import default_claude_config_dir

        config_dir = default_claude_config_dir()
    home = Path(config_dir).expanduser()
    roots: set[Path] = set()
    for sub in ("skills", "agents", "hooks"):
        folder = home / sub
        if not folder.is_dir():
            continue
        for entry in folder.iterdir():
            try:
                real = entry.resolve()
            except (OSError, RuntimeError):  # a symlink loop, a dangling link
                continue
            if real.is_dir():
                roots.add(real)
            elif real.is_file():
                roots.add(real.with_name(real.stem + CARD_SUFFIX))
    return sorted(roots)


def load_card(path: str | Path) -> dict:
    """The card's JSON with ``_path`` set; a file that is not a JSON object loads as
    ``{"_path": ..., "_error": ...}``, which every status reports as ``invalid``."""
    try:
        card = json.loads(Path(path).read_text(encoding="utf-8"))
    except (
        OSError,
        ValueError,
    ) as e:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        return {"_path": str(path), "_error": f"not readable as JSON: {e}"}
    if not isinstance(card, dict):
        return {"_path": str(path), "_error": "not a JSON object"}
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
    """The card file of the primitive called ``name``."""
    found = [
        p
        for p in card_files(*(roots or installed_roots()))
        if load_card(p).get("name") == name
    ]
    if not found:
        raise LookupError(f"no card named {name!r}; `opsward cards ls` lists them")
    if len(found) > 1:
        raise LookupError(
            f"{len(found)} cards are named {name!r}: " + ", ".join(map(str, found))
        )
    return found[0]


# --------------------------------------------------------------------------- schema


def _schema() -> dict:
    return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def _type_ok(value, kind) -> bool:
    return {
        "string": isinstance(value, str),
        "array": isinstance(value, list),
        "object": isinstance(value, dict),
        "integer": isinstance(value, int) and not isinstance(value, bool),
    }.get(kind, True)


def _check(value, schema: Mapping, where: str) -> Iterator[str]:
    """The subset of JSON Schema in :data:`SCHEMA_KEYWORDS`, so no validator is needed."""
    if "anyOf" in schema:
        branches = [(s, list(_check(value, s, where))) for s in schema["anyOf"]]
        if all(errors for _, errors in branches):
            typed = [e for s, e in branches if _type_ok(value, s.get("type"))]
            yield (typed or [branches[0][1]])[0][0]
        return
    if "const" in schema and (
        value != schema["const"] or type(value) is not type(schema["const"])
    ):
        yield f"{where}: must be {schema['const']!r}"
    if "enum" in schema and value not in schema["enum"]:
        yield f"{where}: {value!r} is not one of {', '.join(map(str, schema['enum']))}"
    kind = schema.get("type")
    if kind and not _type_ok(value, kind):
        yield f"{where}: must be {'an' if kind[0] in 'aeiou' else 'a'} {kind}"
        return
    if kind == "string":
        if len(value) > schema.get("maxLength", 10**9):
            yield f"{where}: {len(value)} characters, at most {schema['maxLength']}"
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            yield f"{where}: {value!r} does not match {schema['pattern']}"
        if _NOT_TEXT.search(value):
            yield f"{where}: holds a control character"
    elif kind == "array":
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", 10**9):
            yield (
                f"{where}: {len(value)} items, between {schema.get('minItems', 0)}"
                f" and {schema.get('maxItems', 'any')}"
            )
        for i, item in enumerate(value):
            yield from _check(item, schema.get("items", {}), f"{where}[{i}]")
    elif kind == "object":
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
    """Problems with a card, as sentences; empty when it is valid.

    >>> validate_card({"card": 1})[:1]
    ["card: missing 'kind'"]
    """
    if "_error" in card:
        return [card["_error"]]
    return list(_check(dict(card), _schema(), "card"))


# --------------------------------------------------------------------------- sync


def _description(front: str) -> str:
    m = _DESCRIPTION.search(front)
    if not m:
        return ""
    value = m.group(1).strip()
    value = re.sub(r"^[>|][+-]?\d*\s*", "", value)  # a block-scalar indicator
    value = " ".join(value.split())
    if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    return value


def _markdown_fingerprint(text: str) -> str:
    text = text.lstrip("﻿").replace("\r\n", "\n")
    description, body = "", text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            description, body = _description(text[3:end]), text[end + 4 :]
    headings, fence, previous = [], None, ""
    for line in body.splitlines():
        m = _FENCE.match(line)
        if m:
            marker = m.group(1)
            if fence is None:
                fence = marker[0]
            elif marker[0] == fence:
                fence = None
        elif fence is None:
            if _ATX.match(line):
                headings.append(line.strip())
            elif _SETEXT.match(line) and previous.strip() and not _ATX.match(previous):
                headings.append(previous.strip())
        previous = line if fence is None else ""
    return "\n".join([description] + headings)


def _python_fingerprint(text: str) -> str:
    try:
        return ast.get_docstring(ast.parse(text)) or ""
    except (SyntaxError, ValueError):
        return text


def source_fingerprint(path: str | Path, text: str) -> str:
    """The part of a primitive's file that says what the primitive does.

    >>> source_fingerprint("SKILL.md", "---\\ndescription: >-\\n  Do X.\\n---\\n# T\\nprose\\n## Step")
    'Do X.\\n# T\\n## Step'
    """
    suffix = Path(path).suffix
    if suffix == ".md":
        return _markdown_fingerprint(text)
    if suffix == ".py":
        return _python_fingerprint(text)
    return text


def _repo_root(path: Path) -> Optional[Path]:
    for parent in path.resolve().parents:
        if (parent / ".git").exists():
            return parent
    return None


def _source_problems(card: Mapping) -> list[str]:
    base = Path(card["_path"]).parent
    root = _repo_root(base)
    problems = []
    for rel in card["sources"]:
        path = (base / rel).resolve()
        if root is not None and root not in path.parents:
            problems.append(f"{rel} is outside the repository")
        elif not path.is_file():
            problems.append(f"no {rel}")
    return problems


def fingerprint(card: Mapping) -> str:
    """``fp1:`` and a short hash over the fingerprints of the card's ``sources``."""
    base = Path(card["_path"]).parent
    digest = hashlib.sha256()
    for rel in card["sources"]:
        path = base / rel
        text = (
            path.read_text(encoding="utf-8", errors="replace")
            if path.is_file()
            else "<missing>"
        )
        digest.update(
            f"{rel}\0{source_fingerprint(path, text)}\0".encode("utf-8", "replace")
        )
    return f"{FINGERPRINT_ALGORITHM}:{digest.hexdigest()[:16]}"


def card_status(card: Mapping) -> CardStatus:
    """Classify one card against its primitive and its SVG."""
    from opsward.svgcard import RENDER_VERSION, card_hash, read_stamp

    name, path = str(card.get("name", "?")), card["_path"]
    problems = validate_card(card)
    if problems:
        return CardStatus(name, path, "invalid", "; ".join(problems[:3]))
    missing = _source_problems(card)
    if missing:
        return CardStatus(name, path, "missing-source", "; ".join(missing))
    reviewed = card.get("reviewed")
    if not reviewed:
        return CardStatus(
            name, path, "unreviewed", f"check it, then: opsward cards ack {name}"
        )
    algorithm, _, _ = reviewed["fingerprint"].partition(":")
    if algorithm != FINGERPRINT_ALGORITHM:
        return CardStatus(
            name,
            path,
            "re-ack",
            f"acknowledged under {algorithm or 'an older'} fingerprint: opsward cards ack {name}",
        )
    if reviewed["fingerprint"] != fingerprint(card):
        return CardStatus(
            name,
            path,
            "stale",
            f"the primitive changed since {reviewed['date']}: update the card, then opsward cards ack {name}",
        )
    svg = svg_path(path)
    stamp = (
        read_stamp(svg.read_text(encoding="utf-8", errors="replace"))
        if svg.is_file()
        else None
    )
    if stamp is None or stamp[0] != card_hash(card):
        return CardStatus(name, path, "unrendered", f"run: opsward cards render {name}")
    if stamp[1] < RENDER_VERSION:
        return CardStatus(
            name,
            path,
            "re-render",
            f"drawn by an older renderer: opsward cards render {name}",
        )
    return CardStatus(name, path, "fresh")


def statuses(cards: Iterable[Mapping]) -> Iterator[CardStatus]:
    """:func:`card_status` over many cards, plus ``duplicate-name`` across them."""
    cards = list(cards)
    counts = Counter(c.get("name") for c in cards if isinstance(c.get("name"), str))
    for card in cards:
        st = card_status(card)
        if counts.get(card.get("name"), 0) > 1 and st.state != "invalid":
            st = CardStatus(
                st.name,
                st.path,
                "duplicate-name",
                f"{counts[card['name']]} cards are named {st.name!r}",
            )
        yield st


def _atomic_write(path: Path, text: str) -> None:
    data = text.encode("utf-8")  # fail before touching the file
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _require_valid(card: Mapping) -> None:
    problems = validate_card(card)
    if problems:
        raise ValueError(f"{card['_path']}: " + "; ".join(problems))


def render_card_file(
    card: Mapping, *, render: Optional[Callable[[Mapping], str]] = None
) -> Path:
    """Write the card's SVG beside its JSON and return its path."""
    if render is None:
        from opsward.svgcard import render_card as render
    _require_valid(card)
    out = svg_path(card["_path"])
    _atomic_write(out, render(card))
    return out


def ack_card(
    card: dict,
    *,
    today: Optional[str] = None,
    render: Optional[Callable[[Mapping], str]] = None,
) -> dict:
    """Record that the card holds for its primitive as it is now, write the JSON back,
    and redraw the SVG (its footer shows the date). Raises ``ValueError`` on an invalid
    card, before writing anything."""
    _require_valid(card)
    missing = _source_problems(card)
    if missing:
        raise ValueError(f"{card['_path']}: " + "; ".join(missing))
    card["reviewed"] = {
        "fingerprint": fingerprint(card),
        "date": today or datetime.date.today().isoformat(),
    }
    data = {k: v for k, v in card.items() if not k.startswith("_")}
    _atomic_write(
        Path(card["_path"]), json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    )
    render_card_file(card, render=render)
    return card


def cards_for_source(source: str | Path, *roots: str | Path) -> Iterator[dict]:
    """The cards that list ``source`` among their sources."""
    target = Path(source).resolve()
    for card in iter_cards(*roots):
        if "_error" in card or not isinstance(card.get("sources"), list):
            continue
        base = Path(card["_path"]).parent
        if any(
            isinstance(s, str) and (base / s).resolve() == target
            for s in card["sources"]
        ):
            yield card
