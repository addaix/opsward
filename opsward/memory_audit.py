"""Memory audit: fleet-wide rules stranded in project-local auto-memory, and who should own them.

Claude Code's auto-memory is keyed by working directory: a ``feedback`` memory written in one
project loads only in sessions started there. A rule that holds for every project is stranded
in that one. This audit lists every memory of the chosen kinds, then for each one:

- **scope**: ``project`` or ``fleet``, with the reason (:func:`classify`, a heuristic; pass
  ``classify=`` to use a judge instead);
- **duplicates**: memories in *other* directories that say nearly the same thing
  (:func:`similarity`, lexical, replaceable);
- **owner**: for a fleet-wide one, the installed skill whose description or best single rule
  holds most of its subject (:func:`opsward.triage.owner_ranker`, the measure ``opsward
  triage`` uses), else ``~/.claude/CLAUDE.md``, and whether one statement of the owner (a
  sentence, a list item, its description) says it already, with that statement and where it
  is: ``perhaps`` by its words (:func:`says`), or in the same words (:func:`same_rule`);
- **stub**: a memory that only says it moved elsewhere, listed for deletion.

Report-only: it never writes, moves or deletes a memory. The user curates the table.

>>> parse_frontmatter("---\\nname: x\\nmetadata:\\n  type: feedback\\n---\\nbody")
({'name': 'x', 'type': 'feedback'}, 'body')
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

DFLT_CLAUDE_HOME = Path("~/.claude")
DFLT_KINDS = ("feedback",)
KINDS = ("user", "feedback", "project", "reference")
INDEX_FILE = "MEMORY.md"
#: Two memories in different directories at or above this similarity are reported as duplicates.
DUPLICATE_AT = 0.45
#: A skill's description or one of its rules must hold at least this share of a fleet-wide
#: memory's subject (weighted by how rare each word is) to be proposed as its owner.
OWNER_AT = 0.4
#: The share one statement of the owner must hold to be shown as perhaps saying the rule.
COVERED_AT = 0.65
#: A text with fewer distinctive words than this is a label: too little to find a rule by.
LABEL_WORDS = 5
_WORD = re.compile(r"[a-z][a-z0-9_-]{2,}")
STOPWORDS = frozenset(
    "the and for that this with are was were not but you your they them their its into from "
    "when what which who how why use used using than then there here have has had any all "
    "one two can could should would will must may might only also more most less such each "
    "every other same over under about after before while where does did done just like "
    "user prefers prefer always never rule why apply because instead so it is be an of to in "
    "on at by as or if no do".split()
)  # fmt: skip
STUB_PATTERN = re.compile(
    r"\b(moved to|superseded|now (?:lives )?in|see instead|replaced by|lives in)\b",
    re.IGNORECASE,
)
#: Words that mark a rule as a habit for every project.
FLEET_CUES = re.compile(
    r"\b(always|never|every (?:project|repo|package|session)|in general|whenever|by default|"
    r"from now on|across (?:the )?(?:fleet|projects|repos))\b",
    re.IGNORECASE,
)


@dataclass
class Memory:
    """One memory file."""

    path: str
    project: str  # the project directory's slug
    kind: str
    name: str
    description: str
    body: str
    modified: str
    project_dir: str = ""  # the real working directory, from the folder's transcripts
    scope: str = ""
    reason: str = ""
    duplicates: list = field(default_factory=list)
    owner: str = ""
    owner_score: float = 0.0
    covered: bool = False  # one statement of the owner perhaps says it: a person checks
    verbatim: bool = False  # the owner says it in the same words
    said_at: str = ""  # where the owner says it: "<file>:<line>" of a rule, "<file>" of a description
    said: str = ""  # the statement that says it
    stub: bool = False

    @property
    def text(self) -> str:
        return f"{self.name}\n{self.description}\n{self.body}"


# --- reading --------------------------------------------------------------------------------


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """``(fields, body)``: flat ``key: value`` fields of a ``---`` block, nested ``metadata``
    keys lifted to the top (``metadata: type: feedback`` gives ``type``)."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    fields: dict = {}
    for line in text[3:end].splitlines():
        key, sep, value = line.strip().partition(":")
        if sep and value.strip() and key.strip():
            fields.setdefault(key.strip(), value.strip().strip("\"'"))
    return fields, text[end + 4 :].lstrip("\n")


def _kind_of(fields: Mapping, filename: str) -> str:
    kind = str(fields.get("type", "")).strip().lower()
    if kind in KINDS:
        return kind
    prefix = filename.split("_", 1)[0].lower()
    return prefix if prefix in KINDS else "unknown"


def project_slug(path: str) -> str:
    """Claude Code's folder name for a working directory: every non-alphanumeric is ``-``.

    >>> project_slug("/Users/me/proj/tt/tw_platform")
    '-Users-me-proj-tt-tw-platform'
    """
    return re.sub(r"[^A-Za-z0-9]", "-", path)


#: How many lines of each transcript :func:`project_dir` reads looking for a ``cwd``.
CWD_SCAN_LINES = 200


def project_dir(folder: str | os.PathLike, *, scan_lines: int = CWD_SCAN_LINES) -> str:
    """The working directory a project folder is for, read from its transcripts, else ``""``.

    The folder's name is a lossy slug (``tw_platform`` and ``tw-platform`` both give
    ``tw-platform``), but each transcript records the real ``cwd``. The first one whose
    slug is the folder's name wins, newest transcript first.
    """
    folder = Path(folder)
    try:
        transcripts = sorted(
            folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True
        )
    except OSError:
        return ""
    for path in transcripts:
        try:
            with path.open(encoding="utf-8", errors="replace") as lines:
                for _, line in zip(range(scan_lines), lines):
                    if '"cwd"' not in line:
                        continue
                    try:
                        cwd = json.loads(line).get("cwd")
                    except (ValueError, AttributeError):
                        continue
                    if isinstance(cwd, str) and project_slug(cwd) == folder.name:
                        return cwd
        except OSError:
            continue
    return ""


def project_name(slug: str, cwd: str = "") -> str:
    """The project a directory names: the last part of its real ``cwd`` when known, else
    the last part of the slug (lossy: ``tw_platform`` comes back as ``platform``).

    >>> project_name("-Users-me-Dropbox-py-proj-t-priv")
    'priv'
    >>> project_name("-Users-me-proj-tt-tw-platform", "/Users/me/proj/tt/tw_platform")
    'tw_platform'
    """
    if cwd:
        name = os.path.basename(cwd.rstrip("/\\"))
        if name:
            return name
    return slug.rstrip("-").rsplit("-", 1)[-1] or slug


def names_project(text: str, name: str) -> bool:
    """Whether ``text`` names the project ``name``, with ``-``, ``_`` and space equivalent
    and no letter or digit on either side.

    >>> names_project("Deploys of tw-platform go through deploy.py.", "tw_platform")
    True
    >>> names_project("In tw_platform, never rsync.", "platform")
    True
    >>> names_project("the iq_platformer tool", "iq_platform")
    False
    """
    parts = [re.escape(p) for p in re.split(r"[-_ ]+", name.lower()) if p]
    if not parts:
        return False
    pattern = r"(?<![a-z0-9])" + r"[-_ ]".join(parts) + r"(?![a-z0-9])"
    return re.search(pattern, text.lower()) is not None


def memories(
    home: str | os.PathLike | None = None, *, kinds: Iterable[str] = DFLT_KINDS
) -> list[Memory]:
    """Every memory of ``kinds`` under ``home``'s project folders (``MEMORY.md`` indexes excluded)."""
    base = Path(home or DFLT_CLAUDE_HOME).expanduser() / "projects"
    kinds = set(kinds)
    out = []
    dirs: dict = {}  # project folder -> its real working directory, read once
    for path in sorted(base.glob("*/memory/*.md")):
        if path.name == INDEX_FILE:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        fields, body = parse_frontmatter(text)
        kind = _kind_of(fields, path.stem)
        if kinds and kind not in kinds:
            continue
        modified = (
            datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
            .date()
            .isoformat()
        )
        folder = path.parent.parent
        if folder not in dirs:
            dirs[folder] = project_dir(folder)
        out.append(Memory(
            str(path), folder.name, kind, str(fields.get("name") or path.stem),
            str(fields.get("description") or ""), body.strip(), modified,
            project_dir=dirs[folder],
        ))  # fmt: skip
    return out


def skills(dirs: Iterable[str | os.PathLike]) -> dict[str, str]:
    """``{name: "name description"}`` of the skills under ``dirs`` (``*/SKILL.md``)."""
    out = {}
    for d in dirs:
        for path in sorted(Path(d).expanduser().glob("*/SKILL.md")):
            fields, _ = parse_frontmatter(
                path.read_text(encoding="utf-8", errors="replace")
            )
            name = str(fields.get("name") or path.parent.name)
            out.setdefault(path.parent.name, f"{name} {fields.get('description', '')}")
    return out


# --- judging --------------------------------------------------------------------------------


def words(text: str) -> set[str]:
    """The distinctive words of ``text``: lowercase, three letters or more, no stopwords.

    >>> sorted(words("Always route LLM calls through aix, never directly."))
    ['aix', 'calls', 'directly', 'llm', 'route', 'through']
    """
    return {w for w in _WORD.findall(text.lower()) if w not in STOPWORDS}


def similarity(a: str, b: str) -> float:
    """Jaccard similarity of two texts' distinctive words.

    >>> similarity("prefer the storage facade dol", "the dol storage facade, always")
    1.0
    >>> similarity("route calls through aix", "route storage through dol")
    0.333
    """
    x, y = words(a), words(b)
    return round(len(x & y) / len(x | y), 3) if x and y else 0.0


def classify(memory: Memory) -> tuple[str, str]:
    """``(scope, reason)``: ``project`` when the memory names its own project (and is not
    phrased as a habit), else ``fleet`` or ``project`` by its wording.

    >>> m = Memory("p", "-x-t-priv", "feedback", "n", "", "Always route LLM calls through aix.", "")
    >>> classify(m)
    ('fleet', "worded as a habit ('Always') and does not name priv")
    >>> classify(Memory("p", "-x-t-priv", "feedback", "n", "", "In priv, the CLI golden must be re-recorded.", ""))
    ('project', 'names its own project (priv)')
    """
    own = project_name(memory.project, memory.project_dir).lower()
    mentions_own = len(own) >= 3 and names_project(memory.text, own)
    cue = FLEET_CUES.search(memory.text)
    if mentions_own and not cue:
        return "project", f"names its own project ({own})"
    if cue and not mentions_own:
        return "fleet", f"worded as a habit ({cue.group(0)!r}) and does not name {own}"
    if cue:
        return (
            "fleet",
            f"worded as a habit ({cue.group(0)!r}), though it names {own}: check",
        )
    return "project", "no habit wording; kept with its project unless you say otherwise"


def is_stub(memory: Memory, *, short: int = 400, head: int = 200) -> bool:
    """A memory that says it moved: the marker in its name or opening, or anywhere in a short one.

    >>> is_stub(Memory("p", "x", "feedback", "old-rule-SUPERSEDED", "", "x " * 400, ""))
    True
    >>> is_stub(Memory("p", "x", "feedback", "rule", "", "Prefer dol. " * 50 + "It replaced by hand.", ""))
    False
    """
    opening = f"{memory.name}\n{memory.description}\n{memory.body[:head]}"
    return bool(STUB_PATTERN.search(opening)) or (
        len(memory.body) < short and bool(STUB_PATTERN.search(memory.text))
    )


_WHY = re.compile(r"\W*(?:why|how to apply)\b", re.IGNORECASE)


def _before_why(body: str) -> list[str]:
    """The paragraphs of ``body`` before its "Why" or "How to apply", without headings."""
    out = []
    for block in re.split(r"\n\s*\n|\n(?=\s*\*\*)", body):
        if _WHY.match(block):
            break
        lines = [s for line in block.splitlines() if (s := line.strip())]
        out.append("\n".join(s for s in lines if not s.startswith("#")))
    return [b for b in out if words(b)]


def _is_lead_in(line: str) -> bool:
    """A line that only announces the next ("Feedback from the user:"), not one that rules on it
    ("Never do any of these on the server:")."""
    return line.endswith(":") and len(words(line)) < LABEL_WORDS and not re.search(rf"\b(?:{_NOT}|always|only|must)\b", line, re.I)  # fmt: skip


def _rule_text(body: str) -> str:
    """The first paragraph of ``body`` that states something, without a mere lead-in."""
    for block in _before_why(body):
        kept = " ".join(s for s in block.splitlines() if not _is_lead_in(s))
        if words(kept):
            return kept
    return ""


def subject(memory: Memory) -> str:
    """The text that states the memory's rule: its description, or, when that is only a label
    (under :data:`LABEL_WORDS` distinctive words), the first paragraph of its body.

    The rest of a body tells the incident and the reasons, whose words no instruction holds.

    >>> subject(Memory("p", "x", "feedback", "n", "storage", "# Files\\nUse dol for storage.\\n**Why:** it grew.", ""))
    'Use dol for storage.'
    >>> subject(Memory("p", "x", "feedback", "n", "Keep exported ledgers under the user data folder", "In May one was lost.", ""))
    'Keep exported ledgers under the user data folder'
    """
    if len(words(memory.description)) >= LABEL_WORDS:
        return memory.description
    return _rule_text(memory.body) or memory.description or memory.name


_NOT = r"(?:never|not|no|nor|don't|dont|doesn't|without|avoid|stop|cannot|can't|mustn't|shouldn't|instead of|rather than)"  # fmt: skip
#: Where a clause may end: punctuation, and in front of the words that turn a rule round.
#: A colon in front of list items ends none: what it forbids, it forbids of each.
_CLAUSE = re.compile(rf"[,;.!?()\u2014]|:(?!\s*[-*+]\s)|\b(?={_NOT}\b)|\b(?=(?:always|but|except|unless)\b)", re.I)  # fmt: skip


def _signed(text: str) -> dict[str, set[bool]]:
    """Each word of ``text`` (as ``opsward.triage`` counts words) with whether the clauses it is
    in forbid something; "always" and "never" themselves say only that.

    >>> _signed("Always squash, never rebase")
    {'squash': {False}, 'rebas': {True}}
    """
    from opsward.triage import _tokens

    out: dict[str, set[bool]] = {}
    for clause in _CLAUSE.split(text.replace("\u2019", "'")):
        forbids = bool(re.match(rf"\W*{_NOT}\b", clause, re.IGNORECASE))
        for t in _tokens(re.sub(r"\b(?:always|never)\b", " ", clause, flags=re.I)):
            out.setdefault(t, set()).add(forbids)
    return out


def _opposed(a: str, b: str) -> bool:
    """Whether most words that ``a`` and ``b`` share are asked for in one and forbidden in the other."""
    x, y = _signed(a), _signed(b)
    shared = set(x) & set(y)
    return sum(not x[t] & y[t] for t in shared) * 2 > len(shared)


def says(
    statement: str, rule: str, *, weigh: Callable[[str], float] | None = None
) -> bool:
    """Whether one ``statement`` perhaps says ``rule``: it holds the rule's numbers and
    :data:`COVERED_AT` of its words (each weighing ``weigh(word)``, default the same). A word
    counts when both ask for it or both forbid it. A rule of a few words is never found this way.

    A hint for a person, never a proof: words alone cannot tell "A before B" from "B before A",
    nor "French" from "German" in an otherwise equal line (see :func:`same_rule`).

    >>> says("Never squash commits before merging a branch.", "Always squash commits before merging a branch")
    False
    >>> says("Wait 7 days before deleting old backups.", "Wait 30 days before deleting old backups")
    False
    >>> says("Always wait 30 days before deleting any old backups.", "Wait 30 days before deleting old backups")
    True
    """
    if len(words(rule)) < LABEL_WORDS or not _numbers(rule) <= _numbers(statement):
        return False
    mine, theirs = _signed(rule), _signed(statement)
    weights = {t: weigh(t) if weigh else 1.0 for t in mine}
    held = sum(w for t, w in weights.items() if mine[t] & theirs.get(t, set()))
    return held > 0 and held >= COVERED_AT * sum(weights.values())


def same_rule(statement: str, rule: str) -> bool:
    """Whether two texts are one rule: the same words in the same order, whatever the marks,
    the articles and an "always".

    >>> same_rule("- **Always** squash the commits before merging a feature branch.", "Squash commits before merging a feature branch")
    True
    >>> same_rule("Merge a feature branch before squashing the commits", "Squash the commits before merging a feature branch")
    False
    """
    drop = {"always", "please", "the", "a", "an"}
    a, b = (
        [
            w
            for w in re.findall(r"\w+", re.sub(r"['\u2019]", "", t.lower()))
            if w not in drop
        ]
        for t in (statement, rule)
    )
    return a == b and len(words(rule)) >= LABEL_WORDS


#: A heading under which an instruction file may say what not to do, or what no longer holds.
_NOT_A_RULE = re.compile(rf"\b(?:{_NOT}|wrong|bad|anti\w*|mistakes?|myths?|old|former\w*|retired|examples?)\b", re.I)  # fmt: skip


def _stands_alone(source: str, heading: str) -> bool:
    """Whether the rule at ``source`` (``<file>:<line>``) is one by itself: nothing above it in its
    list or section leads in with a colon ("Never do these:"), and its heading does not turn it round."""
    path, _, line = source.rpartition(":")
    if _NOT_A_RULE.search(heading) or not line.isdigit():
        return False
    above = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    for text in reversed(above[: int(line) - 1]):
        if text.lstrip().startswith("#"):
            break
        if text.rstrip(" *_").endswith(":"):
            return False
    return True


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)*", text))


def _statements(text: str) -> list[str]:
    """The sentences and list items of ``text``, each to be read on its own."""
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+|\s\|\s|\n\s*\n|\n(?=\s*(?:[-*+]|\d+\.)\s)", text) if s.strip()]  # fmt: skip


def _owner_finder(skills_dirs: Iterable[Path], claude_md: Path) -> Callable:
    """``find(memory, at) -> (owner, share, where, statement, verbatim)`` over the installed skills and the
    global ``CLAUDE.md``. The owner is a skill's folder name when it holds at least ``at`` of the
    memory's subject, else ``CLAUDE.md``; ``where`` and ``statement`` are empty when none of its
    statements :func:`says` it. ``verbatim``: a rule of the owner is all the memory rules
    (:func:`same_rule`)."""
    from opsward.triage import Root, idf_table, owner_ranker, rule_cards, skill_cards

    roots = [Root(p) for p in (*skills_dirs, claude_md) if p.exists()]
    rules, cards = rule_cards(roots), skill_cards(roots)

    def file_of(
        card,
    ) -> tuple[str, str]:  # names may repeat, or be read two ways: a file is one owner
        return os.path.realpath(card.content_ref or card.source_uri), "core"

    files = {file_of(c)[0]: c for c in cards}
    rules = [r for r in rules if file_of(r)[0] in files]
    glob = next((f for f, c in files.items() if c.kind == "file"), "")
    rank = owner_ranker(rules, cards, key=file_of)
    weigh = idf_table(
        [*rules, *cards], unseen=1.0
    )  # a word nobody uses is what a rule is about
    own_rules: dict[str, list] = {}
    for c in rules:
        own_rules.setdefault(file_of(c)[0], []).append(c)

    def find(memory: Memory, at: float) -> tuple[str, float, str, str, bool]:
        rule, stated = subject(memory), _rule_text(memory.body)
        shares = {f: s for f, _, s in rank(rule)}
        owner = next(iter(shares), "")
        if shares.get(owner, 0.0) < at or owner == glob:
            owner, name = glob, "CLAUDE.md"
        else:
            name = Path(files[owner].content_ref or files[owner].source_uri).parent.name
        score, own = shares.get(owner, 0.0), own_rules.get(owner, [])
        whole = "\n".join(_before_why(memory.body)) or memory.description
        for c in own:
            heading = str(c.extra.get("heading") or "")
            if same_rule(c.description, whole) and _stands_alone(c.source_uri, heading):
                return name, score, c.source_uri, c.description, True
        tried = [(s, c.source_uri) for c in own for s in _statements(c.description)]
        if owner in files and (rule == stated or not stated):
            # a memory's description may be a title: another description is no proof of its body
            tried.append((files[owner].description, files[owner].source_uri))
        for statement, where in tried:
            if says(statement, rule, weigh=weigh) and not _opposed(stated, statement):
                return name, score, where, statement, False
        return name, score, "", "", False

    return find


# --- the audit ------------------------------------------------------------------------------


def audit(
    *,
    home: str | os.PathLike | None = None,
    kinds: Iterable[str] = DFLT_KINDS,
    found: Iterable[Memory] | None = None,
    skills_dirs: Iterable[str | os.PathLike] | None = None,
    global_claude_md: str | os.PathLike | None = None,
    read_owner: Callable[[str], str] | None = None,
    classify: Callable[[Memory], tuple[str, str]] = classify,
    similarity: Callable[[str, str], float] = similarity,
    duplicate_at: float = DUPLICATE_AT,
    owner_at: float = OWNER_AT,
) -> dict:
    """Audit the memories (``found``, default: :func:`memories` of ``home`` and ``kinds``).

    A fleet-wide memory's owner is found as ``opsward triage`` finds one. ``read_owner(owner)``
    returns the text to look for the rule in instead of the owner's own files (one of its
    statements must say it); ``said_at`` then stays empty.

    ``covered`` is a hint: one statement (``said``, at ``said_at``) holds most of the rule's words.
    Only ``verbatim`` says that nothing is lost when the memory goes.
    """
    claude_home = Path(home or DFLT_CLAUDE_HOME).expanduser()
    mems = list(found) if found is not None else memories(claude_home, kinds=kinds)
    dirs = [claude_home / "skills"] if skills_dirs is None else skills_dirs
    claude_md = Path(global_claude_md or claude_home / "CLAUDE.md").expanduser()
    find_owner = (
        None  # reading every instruction takes a second: only when a memory needs it
    )
    for i, m in enumerate(mems):
        m.stub = is_stub(m)
        m.scope, m.reason = classify(m)
        for other in mems[i + 1 :]:
            if (
                other.project != m.project
                and similarity(m.text, other.text) >= duplicate_at
            ):
                m.duplicates.append(other.path)
                other.duplicates.append(m.path)
        if m.scope == "fleet" and not m.stub:
            find_owner = find_owner or _owner_finder(
                [Path(d).expanduser() for d in dirs], claude_md
            )
            name, m.owner_score, m.said_at, m.said, m.verbatim = find_owner(m, owner_at)
            m.owner = name if name == "CLAUDE.md" else f"skill:{name}"
            if read_owner is not None:
                texts, m.verbatim = _statements(read_owner(name)), False
                m.said_at, m.said = (
                    "",
                    next((s for s in texts if says(s, subject(m))), ""),
                )
            m.covered = bool(m.said)
    projects = {m.project for m in mems}
    return {
        "memories": [asdict(m) for m in mems],
        "counts": {
            "memories": len(mems), "projects": len(projects),
            "fleet": sum(m.scope == "fleet" for m in mems), "with_duplicates": sum(bool(m.duplicates) for m in mems),
            "stubs": sum(m.stub for m in mems), "covered": sum(m.covered for m in mems),
        },
    }  # fmt: skip


def render(result: Mapping, *, home: str | os.PathLike | None = None) -> str:
    """The audit as a markdown page: fleet-wide memories and their proposed owner first."""
    claude_home = Path(home or DFLT_CLAUDE_HOME).expanduser()
    base = str(claude_home / "projects") + os.sep

    def already(m: Mapping) -> str:
        if not m["covered"]:
            return ""
        at, said = (
            str(m.get("said_at") or ""),
            " ".join(str(m.get("said") or "").split()),
        )
        inside = at.removeprefix(str(claude_home) + os.sep)
        # a file outside the Claude home is named by its last two parts: no path of this machine
        at = inside if inside != at else os.sep.join(at.split(os.sep)[-2:])
        said = said.replace(str(claude_home), "~/.claude").replace("|", "\\|")
        said = f": {said[:160]}{'…' if len(said) > 160 else ''}" if said else ""
        sure = "yes" if m.get("verbatim") else "perhaps"
        return f"{sure}, {at.replace(os.sep, '/')}{said}" if at else f"{sure}{said}"

    c = result["counts"]
    lines = [
        f"# Memory audit: {c['memories']} memories in {c['projects']} project folders",
        "",
        f"{c['fleet']} read as fleet-wide, {c['with_duplicates']} have a near-duplicate in another folder, "
        f"{c['stubs']} are stubs, {c['covered']} are perhaps said already by their proposed owner (compare the line shown). Report-only: nothing was changed.",
        "",
        "| Memory | Folder | Scope | Proposed owner | Already there | Duplicates | Why |",
        "|---|---|---|---|---|---|---|",
    ]
    order = {"fleet": 0, "project": 1}
    for m in sorted(
        result["memories"],
        key=lambda m: (m["stub"], order.get(m["scope"], 2), m["project"], m["name"]),
    ):
        owner = "delete (stub)" if m["stub"] else (m["owner"] or "")
        dups = ", ".join(Path(d).stem for d in m["duplicates"]) or ""
        lines.append(
            f"| {m['name']} | {project_name(m['project'])} | {m['scope']} | {owner} | "
            f"{already(m)} | {dups} | {m['reason']} |"
        )
    return "\n".join(lines).replace(base, "") + "\n"
