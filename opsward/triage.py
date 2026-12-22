"""Skill triage: which skill should have caught a noted problem, and what to propose.

A skill-based agent system improves when each problem someone notes (a person's "that's
wrong", a failed check, a review finding) is traced to the instruction that should have
prevented it. This module does the deterministic half of that trace, over any set of
instruction roots (skill folders, ``CLAUDE.md`` / ``AGENTS.md`` files), each labelled with
its **layer** (``core``, a client's name, ``project``...):

* :func:`find_rules` answers "do we have a rule about X?": the units of guidance inside the
  instruction files (list items, paragraphs, table rows, via ``toolery.rules``), ranked by
  BM25, each with its owner, layer and ``file:line``. A client skill that declares
  ``metadata: {specialises: <core>}`` and says ``Overrides TR-3: ...`` is linked to the core
  rule it replaces, and the other way round.
* :func:`triage` places one noted problem on the **verdict ladder**: ``coverage`` (no skill
  owns the subject), ``content`` (the owner holds no rule about it), ``routing`` (the owner
  holds the rule but the session did not load it), ``adherence`` (loaded, held the rule,
  not followed: move it up a rung, never repeat it louder), or ``unknown-routing`` (the rule
  exists; no evidence whether it was loaded). Whether the problem is about instructions at
  all (rather than a code bug) is the caller's judgement, made first.
* :func:`coverage` runs :func:`triage` over many notes and counts the verdicts, the owners
  hit and the notes nothing covers; :func:`overlap` lists skill pairs whose descriptions
  share most of their subject words (candidates for routing confusion).
* :class:`Proposal` and :class:`ProposalStore` keep the proposed changes and the human
  decision on each, as append-only JSON lines. Nothing here applies a change: a person
  approves, and the host's own write-back route applies it.

Matching is lexical by default (BM25 with stemming and stopwords) and the ``search=``
keyword takes any ``toolery`` search backend (``toolery.IrBackend`` for semantic search).
Scores are reported as the **matched share**: the IDF-weighted share of the note's subject
words that a rule or a skill contains, between 0 and 1, so thresholds mean the same in a
small client corpus and a large fleet.

>>> share({"a": 1.0, "b": 3.0}, {"b", "c"})
0.75
"""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

DFLT_OWNER_SHARE = 0.4
"""A skill owns a note's subject when it holds at least this IDF-weighted share of its words."""
DFLT_RULE_SHARE = 0.5
"""A rule speaks to a note when it holds at least this IDF-weighted share of its words."""
VERDICTS = ("coverage", "content", "routing", "adherence", "unknown-routing")

PROPOSAL_FOR = {
    "coverage": (
        "new-skill",
        "No skill owns this subject: propose a section in the nearest skill, or a new skill.",
    ),
    "content": (
        "content",
        "The owning skill holds no rule about this: propose one, in the layer it belongs to.",
    ),
    "routing": (
        "routing",
        "The owning skill holds the rule but was not loaded: propose a description, trigger, "
        "index or brief change.",
    ),
    "adherence": (
        "rung-up",
        "The skill was loaded and holds the rule, which was not followed: propose a higher "
        "rung (a check, a hook, code), not a louder sentence.",
    ),
    "unknown-routing": (
        "evidence",
        "The rule exists; find out whether the session loaded its skill before proposing.",
    ),
}


def _require_toolery():
    try:
        import toolery
    except ImportError as e:  # pragma: no cover - toolery is a dependency
        raise ImportError(
            "opsward triage needs the 'toolery' package: pip install toolery"
        ) from e
    return toolery


# --- roots ---------------------------------------------------------------------------------


_LAYER = re.compile(r"[A-Za-z][\w.-]*")


@dataclass(frozen=True)
class Root:
    """An instruction root: a folder of skills or one instruction file, and its layer."""

    path: Path
    layer: str = "core"

    @classmethod
    def parse(cls, spec: str | os.PathLike | Root) -> Root:
        """``"path"`` or ``"path:layer"`` (or a Root, returned as is).

        >>> Root.parse("~/skills:acme").layer
        'acme'
        >>> Root.parse("/a/b").layer
        'core'
        """
        if isinstance(spec, Root):
            return spec
        text = str(spec)
        path, sep, layer = text.rpartition(":")
        # a layer is a name (not "00" of a time, not the "\\x" after a drive letter)
        if sep and len(path) > 1 and _LAYER.fullmatch(layer):
            return cls(Path(path).expanduser(), layer)
        return cls(Path(text).expanduser())


def roots_of(
    specs: Iterable[str | os.PathLike | Root], *, missing: str = "raise"
) -> list[Root]:
    """Parse root specs. A root that does not exist raises (``missing="raise"``): a moved
    skills folder must not quietly turn every verdict into ``coverage``. ``"drop"`` skips it."""
    roots = list(map(Root.parse, specs))
    gone = [str(r.path) for r in roots if not r.path.exists()]
    if gone and missing == "raise":
        raise FileNotFoundError(f"instruction root(s) not found: {', '.join(gone)}")
    return [r for r in roots if r.path.exists()]


def default_roots() -> list[Root]:
    """The user's skills and ``CLAUDE.md`` (layer ``core``), the project's (layer ``project``)."""
    from opsward.scan import default_claude_config_dir

    home = default_claude_config_dir()
    return roots_of(
        missing="drop",
        specs=[
            Root(home / "skills", "core"),
            Root(home / "CLAUDE.md", "core"),
            Root(Path(".claude/skills").resolve(), "project"),
            Root(Path("CLAUDE.md").resolve(), "project"),
        ],
    )


def file_owner(path: Path) -> str:
    """The owner name ``toolery.rules`` gives an instruction file that is not a skill: ``parent/name``."""
    return f"{path.parent.name}/{path.name}" if path.parent.name else path.name


def rule_cards(roots: Iterable[Root]) -> list:
    """The rule cards of every root (``toolery.rules``), each tagged with its root's layer."""
    toolery = _require_toolery()
    return [c for r in roots for c in toolery.rules(r.path, layer=r.layer)]


def skill_cards(roots: Iterable[Root]) -> list:
    """One description-level card per skill (folder roots) or per file (file roots), with layer."""
    toolery = _require_toolery()
    out = []
    for r in roots:
        if r.path.is_file():
            # named as toolery.rules names the file's rules (its frontmatter name, if any)
            name = next(
                (c.name for c in toolery.rules(r.path, layer=r.layer)),
                file_owner(r.path),
            )
            out.append(
                toolery.Card(
                    id=f"{r.layer}/{name}",
                    kind="file",
                    name=name,
                    description="",
                    source_uri=str(r.path),
                    extra={"layer": r.layer},
                )
            )
            continue
        for c in toolery.skills(r.path):
            out.append(
                toolery.Card(
                    id=c.id,
                    kind=c.kind,
                    name=c.name,
                    description=c.description,
                    source_uri=c.source_uri,
                    content_ref=c.content_ref,
                    extra={**dict(c.extra), "layer": r.layer},
                )
            )
    return out


# --- matched share ----------------------------------------------------------------------------


def _tokens(text: str) -> list[str]:
    return _require_toolery().search.subject_tokens(text)


def _words(card) -> list[str]:
    """What a card says: a rule's own text; a skill's name and description."""
    return _tokens(card.description if card.kind == "rule" else card.text)


DFLT_UNSEEN = 0.5
"""A note word found in no instruction weighs this fraction of the rarest seen word."""


def idf_table(
    cards: Sequence, *, tokenize: Callable | None = None, unseen: float = DFLT_UNSEEN
) -> Callable[[str], float]:
    """An IDF function over ``cards``' texts.

    A word no card contains gets ``unseen`` times the IDF of a word only one card contains:
    it still counts (a subject the instructions never mention is a coverage signal), but
    less than a word that tells the instructions apart.

    >>> from toolery import Card
    >>> idf = idf_table([Card("a", "rule", "x", "dates"), Card("b", "rule", "y", "maps")])
    >>> idf("dat") == idf("map") > idf("zebra") > 0
    True
    """
    n = len(cards) or 1
    df: dict[str, int] = {}
    for c in cards:
        for t in set(tokenize(c.text) if tokenize else _words(c)):
            df[t] = df.get(t, 0) + 1

    def _idf(k: int) -> float:
        return math.log(1 + (n - k + 0.5) / (k + 0.5))

    rare = _idf(1)
    return lambda t: _idf(df[t]) if t in df else unseen * rare


def share(weights: Mapping[str, float], present: Iterable[str]) -> float:
    """The weighted share of ``weights``' words found in ``present``."""
    total = sum(weights.values())
    if not total:
        return 0.0
    present = set(present)
    return round(sum(w for t, w in weights.items() if t in present) / total, 3)


# --- rule lookup ---------------------------------------------------------------------------------


@dataclass
class RuleHit:
    """A rule found for a query: where it is, how much of the query it holds, its layer links."""

    owner: str
    layer: str
    text: str
    source: str
    share: float
    score: float
    rule_id: str | None = None
    overrides: tuple[str, ...] = ()
    overridden_by: list[str] = field(default_factory=list)
    core: str | None = None

    @classmethod
    def of(cls, card, *, score: float, share_: float) -> RuleHit:
        x = card.extra
        return cls(
            owner=card.name,
            layer=x.get("layer", "core"),
            text=card.description,
            source=card.source_uri or "",
            share=share_,
            score=round(score, 3),
            rule_id=x.get("rule_id"),
            overrides=tuple(x.get("overrides") or ()),
            core=x.get("specialises"),
        )


def _link_layers(hits: list[RuleHit], cards: Sequence) -> None:
    """Link a core rule to the specialisations that override it, and an override to its core."""
    overrides: dict[tuple[str, str], list[str]] = {}
    for c in cards:
        x = c.extra
        for rid in (x.get("overrides") or ()) if x.get("specialises") else ():
            overrides.setdefault((x["specialises"], rid), []).append(
                f"{c.name} ({x.get('layer', '?')}): {c.source_uri}"
            )
    for h in hits:
        if h.rule_id:
            h.overridden_by = overrides.get((h.owner, h.rule_id), [])


def find_rules(
    query: str,
    *,
    roots: Iterable[Root] | None = None,
    cards: Sequence | None = None,
    limit: int = 5,
    search: Callable | None = None,
    min_share: float = 0.0,
    idf: Callable[[str], float] | None = None,
    link_cards: Sequence | None = None,
) -> list[RuleHit]:
    """The rules about ``query`` across ``roots`` (or prebuilt rule ``cards``), best first.

    Each hit carries its owner, layer, ``file:line``, matched share and, across layers,
    the specialisations that override it (``overridden_by``) or the core it specialises
    (``core``, with the overridden ``overrides`` rule ID). ``idf`` weighs the query's words
    (default: over ``cards``); pass a wider corpus's to compare shares across calls, and
    ``link_cards`` (default ``cards``) to find the overrides among more cards than are searched.
    """
    toolery = _require_toolery()
    cards = (
        cards
        if cards is not None
        else rule_cards(default_roots() if roots is None else roots)
    )
    search = search or toolery.rule_search
    idf = idf or idf_table(cards)
    weights = {t: idf(t) for t in dict.fromkeys(_tokens(query))}
    hits = []
    for card, score in search(query, cards, limit=max(limit * 4, 20)):
        s = share(weights, _words(card))
        if s >= min_share:
            hits.append(RuleHit.of(card, score=score, share_=s))
    hits.sort(key=lambda h: (-h.share, -h.score))
    hits = hits[:limit]
    _link_layers(hits, cards if link_cards is None else link_cards)
    return hits


# --- triage ------------------------------------------------------------------------------------------


@dataclass
class Verdict:
    """Where a noted problem sits on the ladder, the evidence, and what to propose."""

    verdict: str
    owner: str | None
    layer: str | None
    owner_share: float
    rule: RuleHit | None
    loaded: bool | None
    candidates: list[tuple[str, float]]
    proposal_kind: str
    proposal: str

    def to_dict(self) -> dict:
        return asdict(self)


def _named(card) -> tuple[str, str]:
    """An owner is a name in a layer: one name may live in two."""
    return card.name, card.extra.get("layer", "core")


def owner_ranker(
    rules: Sequence, skills: Sequence, *, key: Callable = _named
) -> Callable[[str], list[tuple]]:
    """A function of a note giving ``(*owner, share)`` per owner, best first, for many notes
    over the same cards. ``key(card)`` is the owner a card belongs to (default ``(name, layer)``).

    An owner's share is the larger of its description's share of the note's words and its
    best single rule's share: never the share of its whole body, which a long file wins on
    any subject. Ties go to the owner whose description and best rule together hold more,
    then to the core layer: a note that does not name the client is a core subject first.
    """
    idf = idf_table(list(rules) + list(skills))
    owners = [
        (key(c), kind) for kind, cards in enumerate((skills, rules)) for c in cards
    ]
    holding: dict[str, list[int]] = {}
    for i, c in enumerate([*skills, *rules]):
        for t in set(_words(c)):
            holding.setdefault(t, []).append(i)

    def rank(note: str) -> list[tuple]:
        weights = {t: idf(t) for t in dict.fromkeys(_tokens(note))}
        total = sum(weights.values())
        if not total:
            return []
        held: dict[int, float] = {}
        for t, w in weights.items():
            for i in holding.get(t, ()):
                held[i] = held.get(i, 0.0) + w
        best = {k: [0.0, 0.0] for k, _ in owners}  # by description, by rule
        for i, w in held.items():
            k, kind = owners[i]
            best[k][kind] = max(best[k][kind], round(w / total, 3))
        ranked = sorted(
            best.items(),
            key=lambda x: (-max(x[1]), -sum(x[1]), x[0][1] != "core", x[0][0]),
        )
        return [(*k, max(shares)) for k, shares in ranked]

    return rank


def triage(
    note: str,
    *,
    roots: Iterable[Root] | None = None,
    rules: Sequence | None = None,
    skills: Sequence | None = None,
    loaded: Iterable[str] | None = None,
    owner_share: float = DFLT_OWNER_SHARE,
    rule_share: float = DFLT_RULE_SHARE,
    search: Callable | None = None,
    candidates: int = 5,
) -> Verdict:
    """Place one noted problem on the verdict ladder (see the module docstring).

    ``loaded`` is the set of skill names the session that made the mistake had loaded (from
    its transcript: :func:`loaded_skills`), or ``None`` when unknown; a file root (a
    ``CLAUDE.md``) counts as loaded whenever ``loaded`` is given, since it is always in context. Owners are ranked by the
    matched share of the note's words held by its description or by its best single rule;
    the rule is the best rule of the top owner by the same measure.
    """
    roots = list(roots) if roots is not None else None
    if rules is None or skills is None:
        roots = roots if roots is not None else default_roots()
        rules = rule_cards(roots) if rules is None else rules
        skills = skill_cards(roots) if skills is None else skills
    ranked = owner_ranker(rules, skills)(note)
    top = ranked[:candidates]
    cands = [(o, s) for o, _, s in top]
    if not top or top[0][2] < owner_share:
        return _verdict(
            "coverage", None, None, top[0][2] if top else 0.0, None, None, cands
        )
    owner, layer, oshare = top[0]
    own_rules = [
        c for c in rules if c.name == owner and c.extra.get("layer", "core") == layer
    ]
    idf = idf_table(list(rules) + list(skills))
    hits = (
        find_rules(
            note, cards=own_rules, limit=1, search=search, idf=idf, link_cards=rules
        )
        if own_rules
        else []
    )
    rule = hits[0] if hits and hits[0].share >= rule_share else None
    if rule is None:
        return _verdict("content", owner, layer, oshare, None, None, cands)
    if loaded is None:
        return _verdict("unknown-routing", owner, layer, oshare, rule, None, cands)
    always = {c.name for c in skills if c.kind == "file"}
    loaded = {
        str(n).rpartition(":")[2] for n in loaded
    }  # "plugin:skill" names the skill
    was_loaded = owner in loaded or owner in always
    kind = "adherence" if was_loaded else "routing"
    return _verdict(kind, owner, layer, oshare, rule, was_loaded, cands)


def _verdict(kind, owner, layer, oshare, rule, loaded, cands) -> Verdict:
    pkind, text = PROPOSAL_FOR[kind]
    return Verdict(kind, owner, layer, oshare, rule, loaded, cands, pkind, text)


def loaded_skills(records: Iterable[Mapping]) -> set[str]:
    """The skills a Claude Code transcript loaded: by the Skill tool, or by reading a SKILL.md.

    >>> rec = {"type": "assistant", "message": {"content": [
    ...     {"type": "tool_use", "name": "Skill", "input": {"skill": "plugin:dates"}},
    ...     {"type": "tool_use", "name": "Read", "input": {"file_path": "/s/skills/maps/SKILL.md"}}]}}
    >>> sorted(loaded_skills([rec]))
    ['dates', 'maps', 'plugin:dates']
    """
    from opsward.weekly import _skills_read, tool_uses

    names: set[str] = set()
    for _, tool, args in tool_uses(records):
        if tool == "Skill" and args.get("skill"):
            name = str(args["skill"])
            names.update({name, name.rpartition(":")[2]})
        names |= _skills_read(tool, args)
    return names


def read_transcript(path: str | os.PathLike) -> list[dict]:
    """The JSON records of a Claude Code transcript file (bad lines skipped)."""
    out = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                out.append(obj)
    return out


# --- many notes: coverage and overlap ---------------------------------------------------------------


def read_notes(
    path: str | os.PathLike, *, text_field: str = "text", recursive: bool = False
) -> Iterator[dict]:
    """Notes from a JSON-lines file (one object per line, its text under ``text_field``), a
    JSON file (one object, or a list of them), or a folder of such files (``*.jsonl``,
    ``*.json``; ``recursive`` for subfolders). Each note keeps its fields; ``id`` defaults to
    the file and line. Lines that are not JSON objects with text are skipped."""
    p = Path(path).expanduser()
    if p.is_dir():
        files = sorted(
            f
            for f in (p.rglob("*") if recursive else p.glob("*"))
            if f.suffix in (".jsonl", ".json")
        )
    else:
        files = [p]
    for f in files:
        raw = f.read_text(encoding="utf-8-sig", errors="replace")
        if f.suffix == ".json":
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            items = obj if isinstance(obj, list) else [obj]
            entries = list(enumerate(items, 1))
        else:
            entries = []
            for i, line in enumerate(raw.splitlines(), 1):
                try:
                    entries.append((i, json.loads(line)))
                except ValueError:
                    continue
        for i, obj in entries:
            if isinstance(obj, dict) and obj.get(text_field):
                yield {"id": f"{f.name}:{i}", **obj, "text": str(obj[text_field])}


def coverage(
    notes: Iterable[Mapping],
    *,
    roots: Iterable[Root] | None = None,
    **triage_kwargs,
) -> dict:
    """Triage every note and summarise: verdict counts, owners hit, the notes nothing covers.

    The summary carries note ids, never note text: a note may quote a client.
    """
    roots = list(roots) if roots is not None else default_roots()
    rules, skills = rule_cards(roots), skill_cards(roots)
    per_note, counts, owners = [], {k: 0 for k in VERDICTS}, {}
    for note in notes:
        v = triage(note["text"], rules=rules, skills=skills, **triage_kwargs)
        counts[v.verdict] += 1
        if v.owner:
            owners[v.owner] = owners.get(v.owner, 0) + 1
        per_note.append({"id": note.get("id"), **v.to_dict()})
    return {
        "notes": len(per_note),
        "verdicts": counts,
        "owners": dict(sorted(owners.items(), key=lambda kv: -kv[1])),
        "uncovered": [n["id"] for n in per_note if n["verdict"] == "coverage"],
        "per_note": per_note,
    }


_SPEC = re.compile(r"specialises\s*:\s*['\"]?([\w.-]+)")


def _specialises(card) -> str:
    """The core skill a card declares it specialises (``metadata: {specialises: x}``), or ''."""
    spec = card.extra.get("specialises")
    if spec:
        return str(spec)
    m = _SPEC.search(str(card.extra.get("metadata", "")))
    return m.group(1) if m else ""


def overlap(
    *,
    roots: Iterable[Root] | None = None,
    skills: Sequence | None = None,
    min_share: float = 0.5,
) -> list[tuple[str, str, float]]:
    """Skill pairs whose descriptions share at least ``min_share`` of their subject words
    (IDF-weighted, the smaller description's view): candidates for routing confusion.

    A specialisation and the core it declares are expected to overlap and are skipped.
    """
    skills = (
        skills
        if skills is not None
        else skill_cards(default_roots() if roots is None else roots)
    )
    skills = [s for s in skills if s.description]
    idf = idf_table(skills)
    twice = {
        n for n in (s.name for s in skills) if sum(t.name == n for t in skills) > 1
    }

    def label(s):
        return (
            f"{s.name} ({s.extra.get('layer', 'core')})" if s.name in twice else s.name
        )

    bags = {label(s): set(_words(s)) for s in skills}
    spec = {label(s): _specialises(s) for s in skills}
    base = {label(s): s.name for s in skills}
    out = []
    names = sorted(bags)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            if spec[a] == base[b] or spec[b] == base[a]:
                continue
            small, big = sorted((bags[a], bags[b]), key=len)
            s = share({t: idf(t) for t in small}, big)
            if s >= min_share:
                out.append((a, b, s))
    return sorted(out, key=lambda x: -x[2])


# --- proposals and the human decision ---------------------------------------------------------------

STATUSES = ("proposed", "approved", "rejected", "applied", "withdrawn")
PROPOSAL_KINDS = frozenset({"content", "routing", "new-skill", "rung-up", "pattern"})
"""What a proposal may change: a skill's content or routing, a new skill, a rule moved up a rung,
or a pattern kept as data (:mod:`opsward.datarules`). A host may pass its own ``kinds``."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Proposal:
    """A proposed change to the instructions, waiting on (or carrying) a person's decision.

    ``kind``: ``content`` | ``routing`` | ``new-skill`` | ``rung-up`` | ``pattern``; ``target``:
    the skill, file, or pattern set; ``layer``: where the change belongs (``core`` when it can
    be stated without naming the client, else the client's layer); ``text``: the proposed rule
    or change, with invented examples (a ``pattern`` proposal may quote the host's own lines
    when the store sits with the host's data); ``evidence``: note ids, transcript ids, links
    (never a note's text); ``approver``: who was asked, recorded from the store's approvers
    when the proposal was added (deciding checks the store's map again, not this field);
    ``extra``: fields a host adds, kept as they are.
    """

    kind: str
    target: str
    layer: str
    text: str
    evidence: list[str] = field(default_factory=list)
    approver: str = ""
    id: str = ""
    status: str = "proposed"
    created: str = ""
    decided_by: str = ""
    decided_at: str = ""
    reason: str = ""
    applied_in: str = ""
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: Mapping) -> Proposal:
        """A proposal from a stored line; fields this version does not know go to ``extra``."""
        known = {f for f in cls.__dataclass_fields__}
        p = cls(**{k: v for k, v in d.items() if k in known})
        p.extra = {
            **dict(d.get("extra") or {}),
            **{k: v for k, v in d.items() if k not in known},
        }
        return p


def _norm(name: str) -> str:
    return " ".join(str(name).split()).casefold()


def _people(value) -> list[str]:
    if not value:
        return []
    return [value] if isinstance(value, str) else [str(v) for v in value]


class ProposalStore:
    """Proposals as append-only JSON lines: each line a full snapshot; the last one per id wins.

    Safe for several writers on one machine: each add or decision reads, checks and appends
    under an exclusive lock, and ids are random. The gate fails closed: approving or rejecting
    needs a person the store's ``approvers`` map names for the proposal's layer (``*`` for the
    rest; one name or a list; names compared without case or extra spaces), or ``may_decide``
    when a host injects its own rule (``may_decide(by, proposal, status) -> bool``).
    ``overriders`` may decide in an approver's place, with a reason that is kept.

    >>> import tempfile, os
    >>> store = ProposalStore(os.path.join(tempfile.mkdtemp(), "p.jsonl"), approvers={"*": "Ana"})
    >>> p = store.add(Proposal("content", "dates", "core", "Check every date against the trip's span."))
    >>> store.decide(p.id, "approved", by=" ana ").status
    'approved'
    >>> store.pending()
    []
    """

    #: The moves a decision may make: a person decides a proposal; only an approved one is applied.
    MOVES = {
        "proposed": {"approved", "rejected", "withdrawn"},
        "approved": {"applied", "withdrawn"},
    }

    def __init__(
        self,
        path: str | os.PathLike,
        *,
        approvers: Mapping[str, str | Sequence[str]] | None = None,
        overriders: Iterable[str] = (),
        may_decide: Callable[[str, Proposal, str], bool] | None = None,
        kinds: Iterable[str] = PROPOSAL_KINDS,
    ):
        self.path = Path(path).expanduser()
        self.approvers = dict(approvers or {})
        self.overriders = {_norm(o) for o in overriders}
        self.may_decide = may_decide
        self.kinds = frozenset(kinds)
        self.skipped = 0  #: unreadable lines met by the last read

    # --- storage ---

    def _locked(self):
        import contextlib

        @contextlib.contextmanager
        def lock():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path.with_name(self.path.name + ".lock"), "a") as fh:
                try:
                    import fcntl

                    fcntl.flock(fh, fcntl.LOCK_EX)
                except (
                    ImportError
                ):  # pragma: no cover - Windows: msvcrt locks a byte range
                    import msvcrt

                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                yield

        return lock()

    def _append(self, p: Proposal) -> Proposal:
        line = json.dumps(asdict(p), ensure_ascii=False) + "\n"
        torn = (
            self.path.is_file()
            and self.path.stat().st_size > 0
            and not self.path.read_bytes().endswith(b"\n")
        )
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(("\n" if torn else "") + line)
        return p

    def _latest(self) -> dict[str, Proposal]:
        latest: dict[str, Proposal] = {}
        self.skipped = 0
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    p = Proposal.from_dict(json.loads(line))
                    latest[p.id] = p
                except (ValueError, TypeError, AttributeError):
                    self.skipped += 1
        return latest

    def __iter__(self) -> Iterator[Proposal]:
        return iter(self._latest().values())

    def __getitem__(self, pid: str) -> Proposal:
        return self._latest()[pid]

    # --- the gate ---

    def approvers_for(self, layer: str) -> list[str]:
        """The people the map names for ``layer`` (else for ``*``)."""
        return _people(self.approvers.get(layer, self.approvers.get("*")))

    def _allowed(self, by: str, p: Proposal, status: str) -> bool:
        if self.may_decide is not None:
            return bool(self.may_decide(by, p, status))
        return _norm(by) in {_norm(a) for a in self.approvers_for(p.layer)}

    # --- operations ---

    def add(self, p: Proposal) -> Proposal:
        """Record a new proposal (status ``proposed``), asked of its layer's approvers."""
        import uuid

        if p.kind not in self.kinds:
            raise ValueError(
                f"unknown proposal kind {p.kind!r} (known: {sorted(self.kinds)})"
            )
        with self._locked():
            existing = self._latest()
            p.id = p.id or f"P-{uuid.uuid4().hex[:8]}"
            if p.id in existing:
                raise ValueError(f"proposal {p.id} exists")
            p.created = p.created or _now()
            p.status = "proposed"
            p.approver = ", ".join(self.approvers_for(p.layer))
            return self._append(p)

    def decide(
        self,
        pid: str,
        status: str,
        *,
        by: str,
        reason: str = "",
        applied_in: str = "",
        override: bool = False,
    ) -> Proposal:
        """Record a person's decision (or that an approved change was applied, and where).

        Only the moves in :attr:`MOVES` are allowed. Approving or rejecting needs ``by`` to be
        one of the layer's approvers (or allowed by ``may_decide``); with ``override``, one of
        ``overriders``, with a ``reason`` that is kept. With no approver for the layer, nobody
        may approve: the gate fails closed. ``applied`` needs ``applied_in`` (a PR, a commit, a
        version); anyone who applied it may record it.
        """
        if status not in STATUSES[1:]:
            raise ValueError(f"status must be one of {STATUSES[1:]}")
        if not str(by).strip():
            raise ValueError("a decision names who made it (by=)")
        with self._locked():
            p = self._latest()[pid]
            if status not in self.MOVES.get(p.status, set()):
                raise ValueError(f"{pid} is {p.status}: it cannot become {status}")
            if status == "applied" and not applied_in:
                raise ValueError("applied needs where it landed (applied_in=)")
            if status in {"approved", "rejected"} and not self._allowed(by, p, status):
                who = ", ".join(self.approvers_for(p.layer))
                if not override:
                    who = who or "nobody (no approver set for this layer)"
                    raise ValueError(f"{pid} is for {who} to decide, not {by}")
                if _norm(by) not in self.overriders:
                    raise ValueError(f"{by} may not override an approver")
                if not reason:
                    raise ValueError("an override names its reason (reason=)")
                reason = f"override of {who or 'no approver'}: {reason}"
            p.status, p.decided_by, p.decided_at = status, by, _now()
            p.reason = reason or p.reason
            p.applied_in = applied_in or p.applied_in
            return self._append(p)

    def pending(self) -> list[Proposal]:
        """Proposals waiting on a decision."""
        return [p for p in self if p.status == "proposed"]


# --- settings ---------------------------------------------------------------------------------------


def load_settings(path: str | os.PathLike | None = None) -> dict:
    """A host's triage settings (YAML or JSON): ``roots`` (``[{path, layer}]`` or ``"path:layer"``),
    ``approvers`` (layer -> who decides; ``*`` for the rest), ``proposals`` (the store's path),
    ``thresholds`` (``owner``, ``rule``), ``notes`` (feedback sources, for the host's own use).

    Default file: ``$OPSWARD_TRIAGE_SETTINGS``, else ``~/.config/opsward/triage.yaml``; none is fine.
    """
    import yaml

    p = Path(
        path
        or os.environ.get("OPSWARD_TRIAGE_SETTINGS")
        or "~/.config/opsward/triage.yaml"
    ).expanduser()
    if not p.is_file():
        return {}
    data = yaml.safe_load(p.read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{p}: triage settings must be a mapping")
    return data


def layer_of(target: str, roots: Iterable[Root]) -> str | None:
    """The layer of the root that holds skill or file ``target`` (None when no root holds it)."""
    for c in skill_cards(roots):
        if c.name == target or c.id == target:
            return c.extra.get("layer")
    return None


def roots_from_settings(settings: Mapping) -> list[Root]:
    """The settings' ``roots`` as :class:`Root` s (default roots when there are none)."""
    specs = settings.get("roots") or []
    if not specs:
        return default_roots()
    return roots_of(
        Root(Path(s["path"]).expanduser(), s.get("layer", "core"))
        if isinstance(s, Mapping)
        else s
        for s in specs
    )
