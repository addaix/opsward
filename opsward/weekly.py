"""The weekly look: the agent setup's five numbers, against last week, and one proposed change.

The ``setup-self-improvement`` loop asks for one improvement a week, chosen from five numbers
and passed through a human gate. This module prints the numbers; the user picks the change.
It only reads, and the only thing it writes is its own history (one JSON file per run).

The five numbers, over the last ``days`` (30 by default), each a share whose good side is up:

1. **Search before write**: of the new source files an agent wrote, the share written after
   the session had searched what the fleet already has (an Explore or prior-art agent, a search skill
   such as ``fleet-protocol``, or ``ir``/``projreg``/``priv find``/``gh search`` in Bash).
   Local greps are counted beside it as context: agents run them in nearly every session.
   A file counts as new when the session writes it without having read or edited it first.
2. **Installed skills used**: the share of installed skills a session loaded, by the Skill
   tool or by reading its SKILL.md (with the count per skill and per way). Never-invoked skills are candidates for name-only or
   deletion, not for a longer description.
3. **CLAUDE.md before edit**: of the packages a session edited, the share whose nearest
   ``CLAUDE.md`` the session had loaded first (it started or sits in the package, read the
   file, or opened another file there from a folder above: :func:`package_first_edits`).
4. **Component issues resolved**: of the issues titled ``Component: ...`` the owner filed in the
   window and at least a week old, the share since closed. How many are filed a week is its guard,
   not the number: more of them can mean more gaps or better reporting. Beside it,
   :func:`components_reused`: of those closed as completed, for how many a later use could
   be checked, and how many of these a later session used.
5. **Corrections that held**: of the folders with a write-back at least a week old, the share where
   no correction was prompted again (:func:`corrections_held`), from the fix-at-source hook's event
   log. The share of corrections written back (:func:`corrections`: ``writeback-seen`` events over
   the triggers that can be written back, :func:`resolvable`) is its guard.

Each number is paired with a **guard**: the figure that moves when the number is gamed
(:data:`GUARDS`). The page shows them beside the numbers, and the scheduled job
(:mod:`opsward.scheduled`) reports them in the standing issue.

Only metadata is read: tool names, file paths, skill names, timestamps, and Bash command text,
matched and never stored. Never prompt or file text. Every source is a keyword argument (``sessions``, ``skills_dirs``, ``search``,
``events``, ``history``), so a caller or a test can point it elsewhere.

>>> NUMBERS[0].key, {n.better for n in NUMBERS}
('search_before_write', {'higher'})
"""

from __future__ import annotations

import bisect
import json
import os
import posixpath
import re
import subprocess
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import lru_cache, partial
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePath, PurePosixPath

DFLT_DAYS = 30
DFLT_CLAUDE_HOME = Path("~/.claude")
DFLT_EVENTS = Path("~/.local/state/fix-at-source/events.jsonl")
EVENTS_ENVVAR = "FIX_AT_SOURCE_LOG"
HISTORY_ENVVAR = "OPSWARD_WEEKLY_DIR"
DFLT_HISTORY = Path("~/.local/share/opsward/weekly")
SOURCE_SUFFIXES = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".rs", ".swift", ".go",
    ".kt", ".java", ".rb", ".sh", ".c", ".cc", ".cpp", ".h",
)  # fmt: skip
#: A search of what the fleet already has (the fleet-protocol meaning): an Explore agent, a
#: search skill, or a fleet search command at the start of a Bash command (not after a pipe).
SEARCH_AGENTS = ("Explore", "prior-art", "pkg-gate", "fleet-navigator", "navigator")
SEARCH_SKILLS = (
    "fleet-protocol",
    "do-research",
    "components-and-combinators",
    "my-packages",
    "projreg",
    "fleet-search",
    "ir-search",
    "prior-art",
    "pkg-gate",
)
FLEET_SEARCH_COMMAND = re.compile(
    r"(?:^|[;&(]|&&)\s*(?:ir|projreg|portulan|gh\s+search|priv\s+(?:find|where|show-dependents))(?:\s|$)"
)
#: A local search: Grep and Glob, or rg/grep/find/fd starting a Bash command. Agents do this
#: in nearly every session, so it is reported as context, not as the number.
LOCAL_SEARCH_TOOLS = ("Grep", "Glob")
LOCAL_SEARCH_COMMAND = re.compile(r"(?:^|[;&(]|&&)\s*(?:rg|grep|find|fd)(?:\s|$)")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
TRIGGERS = ("trigger-prompt", "trigger-fix-commit")
#: The ``strength`` the fix-at-source hook gives a ``trigger-prompt`` that never arms its Stop
#: check (a standing-instruction phrasing): no ``writeback-seen`` can follow it.
WEAK = "weak"
#: The ``strength`` of a ``trigger-prompt`` that arms the hook's Stop check: a write-back can follow it.
STRONG = "strong"
#: How :func:`corrections` counts its triggers. A past result without it counted every prompt,
#: so its values are not compared with this one (:func:`comparable`).
CORRECTIONS_BASIS = "resolvable"
#: The basis of a window that still holds prompts logged before the hook rated strength: some
#: of them were weak, so its ratio is compared with no other window's (#126).
MIXED_BASIS = "mixed"
COMPONENT_TITLE = "Component:"

#: One transcript: ``(session_id, records)``.
Session = tuple[str, list]


# --- sources ----------------------------------------------------------------------------------


def transcripts(
    home: str | os.PathLike | None = None, *, days: float = DFLT_DAYS
) -> Iterator[Session]:
    """Top-level Claude Code transcripts under ``home`` (default ``~/.claude``) modified within
    ``days``, as ``(session_id, records)``; a session found twice is read once. Of the records,
    only the tool calls are kept (:func:`_tool_records`)."""
    base = Path(home or DFLT_CLAUDE_HOME).expanduser() / "projects"
    if not base.is_dir():
        return
    cutoff = datetime.now().timestamp() - days * 86400
    seen: set[str] = set()
    dated = [(_mtime(p), p) for p in base.glob("*/*.jsonl")]
    for mtime, path in sorted(dated, reverse=True):
        if mtime < cutoff or path.stem in seen:
            continue
        try:
            records = _tool_records(path)
        except OSError:  # gone since it was listed: a mirror being synced
            continue
        seen.add(path.stem)
        yield path.stem, records


def _mtime(path: Path) -> float:
    """When ``path`` last changed (0.0 when it is gone)."""
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


#: What the numbers read of a tool call's input. The rest (the text written, the prompts) is most
#: of a transcript, and is dropped at once: a month of them does not fit in memory.
_INPUTS_READ = ("command", "file_path", "notebook_path", "skill", "subagent_type")


def _tool_records(path: Path) -> list[dict]:
    """The records of a transcript that call a tool, with only what the numbers read of them; the
    first record that says how the session was started comes too, and the first prompt (its time,
    never its text)."""
    out, started, asked = [], False, False
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            calls = '"tool_use"' in line
            opens = not asked and '"user"' in line
            if not calls and not opens and (started or '"entrypoint"' not in line):
                continue
            obj = _json_or_none(line)
            if not isinstance(obj, dict):
                continue
            opens = opens and _is_prompt(obj)
            asked = asked or opens
            starts = not started and bool(obj.get("entrypoint"))
            started = started or starts
            kept = {
                k: obj[k]
                for k in ("type", "timestamp", "cwd", "entrypoint")
                if k in obj
            }
            content = (obj.get("message") or {}).get("content") if calls else None
            kept["message"] = {
                "content": [
                    {
                        **{k: b.get(k) for k in ("type", "id", "name")},
                        "input": {k: v for k, v in (b.get("input") or {}).items() if k in _INPUTS_READ},
                    }
                    for b in (content if isinstance(content, list) else ())
                    if isinstance(b, dict) and b.get("type") == "tool_use"
                ]
            }  # fmt: skip
            if opens:
                kept["opens"] = True
            if opens or starts or kept["message"]["content"]:
                out.append(kept)
    return out


def _is_prompt(record: Mapping) -> bool:
    """Whether a record is a dated prompt: not a tool's result, nor what the harness added, nor a
    command that asks nothing (``/clear``).

    >>> at = {"type": "user", "timestamp": "2026-11-20T10:00:00Z"}
    >>> [_is_prompt({**at, "message": {"content": text}}) for text in (
    ...     "do it", "<command-name>/clear</command-name>", "<command-name>/review</command-name>",
    ...     "<bash-input>ls</bash-input>")]
    [True, False, True, False]
    """
    if (
        record.get("type") != "user"
        or not record.get("timestamp")
        or record.get("isMeta")
    ):
        return False
    content = (record.get("message") or {}).get("content")
    blocks = content if isinstance(content, list) else [{"text": content}]
    blocks = [b for b in blocks if isinstance(b, dict)]
    if any(b.get("type") == "tool_result" for b in blocks):
        return False
    text = " ".join(str(b.get("text") or "") for b in blocks).lstrip()
    if text.startswith("<command-"):
        named = re.search(r"<command-name>/?([\w:-]+)", text)
        return not named or named[1] not in ASK_NOTHING
    return not text.startswith(("<local-command", "<bash-"))


#: Commands that set up a session and ask nothing of it. Any other command is a prompt.
ASK_NOTHING = frozenset(
    "clear compact config context cost effort exit fast help hooks ide login logout mcp memory model "
    "permissions plugin remote-control rename resume status statusline theme usage vim".split()
)


def subagent_transcripts(
    home: str | os.PathLike | None = None, *, days: float = DFLT_DAYS
) -> Iterator[Session]:
    """The subagents' transcripts under ``home`` (``projects/<project>/<session>/subagents/*.jsonl``) modified
    within ``days``, each as ``(parent session id, records)``; read apart from :func:`transcripts`, so the
    other numbers keep counting the main transcripts alone."""
    base = Path(home or DFLT_CLAUDE_HOME).expanduser() / "projects"
    if not base.is_dir():
        return
    cutoff = datetime.now().timestamp() - days * 86400
    for path in sorted(base.glob("*/*/subagents/*.jsonl")):
        try:
            if path.stat().st_mtime < cutoff:
                continue
            records = _tool_records(path)
        except OSError:
            continue
        yield path.parent.parent.name, records


def _json_or_none(line: str):
    try:
        return json.loads(line)
    except ValueError:
        return None


def _with_subagents(
    sessions: list[Session], subagents: Iterable[Session]
) -> list[Session]:
    """``sessions`` with each subagent's records added to its parent session's (a subagent whose parent is
    not among them is a session of its own), so the session that built a component is one session with its
    subagents. A subagent whose parent's transcript is outside the window is its own session, so its use of
    what its parent built counts from the close, not after ``builder_span`` (rare: subagents end with their
    parent)."""
    merged = {sid: list(records) for sid, records in sessions}
    for parent, records in subagents:
        merged.setdefault(parent, []).extend(records)
    return list(merged.items())


def all_homes() -> list[Path]:
    """Every Claude home astern knows on this machine (its accounts, and the mirrors of other machines'),
    through astern, an optional dependency imported only here."""
    try:
        from astern.sources import homes  # optional dependency
    except ImportError as e:
        raise RuntimeError("homes='all' needs astern (pip install astern)") from e
    try:
        return [Path(getattr(h, "path", h)) for h in homes("all")]
    except (
        Exception
    ) as e:  # astern is another package: any failure of it is a reading error here
        raise RuntimeError(
            f"astern could not list the homes: {type(e).__name__}: {e}"
        ) from e


@dataclass(frozen=True)
class Use:
    """One tool call: when (ISO, UTC), its id, the session's cwd, the tool, its input."""

    ts: str
    id: str
    cwd: str
    name: str
    args: Mapping


def timed_tool_uses(records: Iterable[Mapping]) -> Iterator[Use]:
    """Every tool call in a transcript, in order, with its time and id (``""`` when absent)."""
    for r in records:
        if r.get("type") != "assistant":
            continue
        content = (r.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                yield Use(
                    str(r.get("timestamp") or ""),
                    str(block.get("id") or ""),
                    str(r.get("cwd") or ""),
                    str(block.get("name") or ""),
                    block.get("input") or {},
                )


def is_headless(records: Iterable[Mapping]) -> bool:
    """Whether a program started the session (``claude -p``, the SDK), not a person or another
    session: an exam, an eval or a job that starts hundreds of short runs would otherwise decide
    the week's numbers.

    >>> is_headless([{"type": "mode"}, {"type": "user", "entrypoint": "sdk-cli"}]), is_headless([{}])
    (True, False)
    """
    first = next((r["entrypoint"] for r in records if r.get("entrypoint")), "")
    return str(first).startswith("sdk")


def opened_at(sessions: Iterable[Session]) -> dict[str, str]:
    """When each session's first prompt came (UTC), for the sessions of :func:`transcripts`, whose
    reader marks it."""
    first = (
        (sid, next((r for r in records if r.get("opens")), None))
        for sid, records in sessions
    )
    return {sid: r["timestamp"] for sid, r in first if r}


def tool_uses(records: Iterable[Mapping]) -> Iterator[tuple[str, str, Mapping]]:
    """``(cwd, tool name, input)`` for every tool call in a transcript, in order.

    >>> rec = {"type": "assistant", "cwd": "/w", "message": {"content": [
    ...     {"type": "tool_use", "name": "Grep", "input": {"pattern": "x"}}]}}
    >>> list(tool_uses([rec]))
    [('/w', 'Grep', {'pattern': 'x'})]
    """
    for use in timed_tool_uses(records):
        yield use.cwd, use.name, use.args


def installed_skills(dirs: Iterable[str | os.PathLike]) -> list[str]:
    """Skill names: the folders holding a ``SKILL.md`` directly under each of ``dirs``."""
    names = set()
    for d in dirs:
        base = Path(d).expanduser()
        if base.is_dir():
            names.update(p.parent.name for p in base.glob("*/SKILL.md"))
    return sorted(names)


def gh_component_issues(
    *,
    since: str,
    title: str = COMPONENT_TITLE,
    limit: int = 500,
    state: str | None = None,
    until: str | None = None,
) -> int:
    """How many issues the ``gh`` user filed since ``since`` (a date) whose title has ``title``.

    ``state="closed"`` counts only those closed, however (completed, a duplicate, not planned);
    ``until`` ends the window at that date.
    """
    created = f">={since}" if not until else f"{since}..{until}"
    done = subprocess.run(
        ["gh", "search", "issues", f'"{title}" in:title', "--author", "@me", "--created", created,
         "--limit", str(limit), "--json", "title", *(["--state", "closed"] if state == "closed" else [])],
        capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    if done.returncode:
        raise RuntimeError(
            f"gh search failed: {(done.stderr or done.stdout).strip()[-300:]}"
        )
    return sum(
        1 for i in json.loads(done.stdout or "[]") if title in str(i.get("title", ""))
    )


_CLOSED_COMPONENTS_QUERY = """
query($q: String!, $n: Int!, $after: String) { search(query: $q, type: ISSUE, first: $n, after: $after) {
  issueCount pageInfo { hasNextPage endCursor } nodes { ... on Issue {
  url title closedAt timelineItems(itemTypes: [CLOSED_EVENT], last: 1) { nodes { ... on ClosedEvent {
    closer { __typename ... on PullRequest { id changedFiles
      files(first: 100) { pageInfo { hasNextPage endCursor } nodes { path changeType } } } } } } } } } } }
"""
_MORE_FILES_QUERY = """
query($id: ID!, $after: String) { node(id: $id) { ... on PullRequest {
  files(first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { path changeType } } } } }
"""
#: The most pages read for one search or one pull request's files: past it, the list says it was cut.
MAX_PAGES = 20


class Listed(list):
    """A list that says whether its source cut it short (more issues, or a pull request's files, than were read)."""

    truncated = False


def _graphql(
    query: str, *, run: Callable | None = None, **variables
) -> tuple[dict, str]:
    """One ``gh api graphql`` call: its ``data`` (``{}`` when none came back) and, when ``gh`` failed, why."""
    argv = ["gh", "api", "graphql", "-f", f"query={query}"]
    for name, value in variables.items():
        if value is not None:
            argv += ["-F" if isinstance(value, int) else "-f", f"{name}={value}"]
    done = (run or subprocess.run)(
        argv, capture_output=True, text=True, timeout=120, check=False
    )
    try:
        answer = json.loads(done.stdout or "{}")
    except ValueError:
        answer = {}
    data = (answer.get("data") if isinstance(answer, dict) else None) or {}
    return data, (
        (done.stderr or done.stdout or "").strip()[-300:] if done.returncode else ""
    )


def _walk(
    fetch: Callable[[str | None], tuple[dict, str]],
    *,
    cursor: str | None = None,
    max_pages: int = MAX_PAGES,
) -> tuple[list, bool]:
    """The nodes of a GraphQL connection, page after page from ``cursor`` (``fetch(cursor)`` gives one page and
    why ``gh`` failed, if it did), and whether pages were left unread: past ``max_pages``, or after a failed
    page. A first page that failed with nothing in it raises ``RuntimeError``."""
    nodes: list = []
    for n in range(max_pages):
        try:
            page, failed = fetch(cursor)
        except (OSError, subprocess.SubprocessError) as e:  # gh missing, or a timeout
            page, failed = {}, f"{type(e).__name__}: {e}"
        if failed and not page and n == 0:
            raise RuntimeError(f"gh api graphql failed: {failed}")
        nodes += [x for x in page.get("nodes") or [] if x]
        info = page.get("pageInfo") or {}
        more = bool(info.get("hasNextPage") and info.get("endCursor"))
        if failed and (
            more or not page.get("nodes")
        ):  # a partial answer, or nothing: pages left unread
            return nodes, True
        if not more:
            return nodes, False
        cursor = info["endCursor"]
    return nodes, True


def gh_closed_components(
    *,
    since: str,
    until: str,
    title: str = COMPONENT_TITLE,
    limit: int = 100,
    run: Callable | None = None,
) -> Listed:
    """The ``gh`` user's ``title`` issues closed as completed between ``since`` and ``until`` (dates):
    ``{url, closed_at, added}``, where ``added`` lists the files the closing pull request added, or is
    ``None`` when no pull request closed it (a commit, or by hand). Issues are read ``limit`` a page and a
    pull request's files 100 a page, up to :data:`MAX_PAGES` pages each; ``truncated`` is set when some
    were left unread. A partial answer (an issue whose closing pull request the token cannot read) keeps
    what came back; ``run`` is injectable."""
    q = f'"{title}" in:title author:@me is:issue is:closed reason:completed closed:{since}..{until}'
    counted = []

    def search_page(after):
        data, failed = _graphql(
            _CLOSED_COMPONENTS_QUERY, run=run, q=q, n=limit, after=after
        )
        page = data.get("search") or {}
        counted.append(page.get("issueCount") or 0)
        return page, failed

    def files_page(pr):
        def fetch(after):
            data, failed = _graphql(_MORE_FILES_QUERY, run=run, id=pr, after=after)
            return (data.get("node") or {}).get("files") or {}, failed

        return fetch

    out = Listed()
    issues, out.truncated = _walk(search_page)
    out.truncated |= max(counted, default=0) > len(issues)
    for issue in issues:
        if title not in str(issue.get("title", title)):
            continue
        events = (issue.get("timelineItems") or {}).get("nodes") or [{}]
        closer = (events[-1] or {}).get("closer") or {}
        connection = closer.get("files")
        added = None
        if closer.get("__typename") == "PullRequest" and connection is not None:
            files = [f for f in connection.get("nodes") or [] if f]
            info = connection.get("pageInfo") or {}
            if info.get("hasNextPage") and info.get("endCursor") and closer.get("id"):
                try:
                    more, left = _walk(
                        files_page(closer["id"]), cursor=info["endCursor"]
                    )
                except RuntimeError:
                    more, left = [], True
                files += more
                out.truncated |= left
            out.truncated |= (closer.get("changedFiles") or 0) > len(files)
            added = [f["path"] for f in files if f.get("changeType") == "ADDED"]
        out.append(
            {
                "url": issue.get("url"),
                "closed_at": issue.get("closedAt"),
                "added": added,
            }
        )
    return out


def read_events(path: str | os.PathLike | None = None) -> list[dict]:
    """The fix-at-source hook's events (``$FIX_AT_SOURCE_LOG``, else its default path)."""
    p = Path(path or os.environ.get(EVENTS_ENVVAR) or DFLT_EVENTS).expanduser()
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


# --- the five numbers ---------------------------------------------------------------------------


def _ratio(k: int, n: int) -> float | None:
    return round(k / n, 3) if n else None


def _search_kind(
    name: str,
    args: Mapping,
    *,
    agents: tuple[str, ...] = SEARCH_AGENTS,
    skills: tuple[str, ...] = SEARCH_SKILLS,
) -> str | None:
    """``'fleet'``, ``'local'`` or ``None``.

    >>> _search_kind("Bash", {"command": "cd x && projreg find dol"}), _search_kind("Bash", {"command": "rg foo"})
    ('fleet', 'local')
    >>> _search_kind("Bash", {"command": "git log | grep x"}) is None
    True
    """
    if name in ("Agent", "Task"):
        return "fleet" if args.get("subagent_type") in agents else None
    if name == "Skill":
        return "fleet" if str(args.get("skill", "")).split(":")[-1] in skills else None
    if name in LOCAL_SEARCH_TOOLS:
        return "local"
    if name == "Bash":
        command = str(args.get("command", ""))
        if FLEET_SEARCH_COMMAND.search(command):
            return "fleet"
        if LOCAL_SEARCH_COMMAND.search(command):
            return "local"
    return None


#: A file under one of these folders is thrown away, not kept.
SCRATCH = re.compile(
    r"(^|[\\/])(tmp|temp|scratch|scratchpad)[\\/]|[\\/]var[\\/]folders[\\/]",
    re.IGNORECASE,
)


def new_source_files(
    records: Iterable[Mapping],
    *,
    suffixes: tuple[str, ...] = SOURCE_SUFFIXES,
    kind_of: Callable[[str, Mapping], str | None] = _search_kind,
) -> Iterator[tuple[Use, bool, bool]]:
    """Each new source file one session writes: ``(the Write, after a fleet search, after any
    search)``. New: the session had not read or edited it. A scratch file (:data:`SCRATCH`) is not
    counted: it is thrown away, and needs no search. ``kind_of`` says which calls are a
    search."""
    fleet = near = False
    touched: set[str] = set()
    for use in timed_tool_uses(records):
        kind = kind_of(use.name, use.args)
        fleet = fleet or kind == "fleet"
        near = near or kind is not None
        path = str(use.args.get("file_path") or use.args.get("notebook_path") or "")
        new = use.name == "Write" and path.endswith(suffixes) and path not in touched
        if new and not SCRATCH.search(path):
            yield use, fleet, near
        if path and use.name in ("Read", *EDIT_TOOLS):
            touched.add(path)


def search_before_write(
    sessions: Iterable[Session], *, suffixes: tuple[str, ...] = SOURCE_SUFFIXES
) -> dict:
    """Number 1: new source files written after a fleet search, over all new source files.

    ``local_first`` (after at least a Grep, a Glob or an ``rg``) is context.

    >>> def use(name, **args):
    ...     return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": args}]}}
    >>> s = [use("Write", file_path="/a.py"), use("Grep", pattern="x"), use("Write", file_path="/b.py"),
    ...      use("Bash", command="projreg find x"), use("Write", file_path="/c.py"), use("Write", file_path="/c.py")]
    >>> search_before_write([("s", s)])
    {'new_source_files': 3, 'searched_first': 1, 'ratio': 0.333, 'local_first': 2, 'scratch': 'left out'}
    """
    n = k = local = 0
    for _, records in sessions:
        for _, fleet, near in new_source_files(records, suffixes=suffixes):
            n += 1
            k += fleet
            local += near
    return {
        "new_source_files": n,
        "searched_first": k,
        "ratio": _ratio(k, n),
        "local_first": local,
        "scratch": "left out",  # tells this record from an older version's
    }


#: A session that reads this many distinct SKILL.md files is an audit or census, not a use.
CENSUS_THRESHOLD = 20
_SKILL_MD = re.compile(r"(?:^|/)skills/([^/\s'\"]+)/SKILL\.md$")
#: A SKILL.md named by a reading command (``sed -i`` or ``--in-place`` writes it, so it is no read); the
#: path, then the skill. A path that is a redirect's target is written, not read: :func:`_bash_skill_reads`.
_SKILL_MD_IN_COMMAND = re.compile(
    r"\b(?:cat|head|tail|sed(?![^|;&\n]*\s(?:-[a-zA-Z]*i|--in-place))|less|bat|nl)\b[^|;&\n]*?"
    r"((?<![^\s'\"=<>])[^\s'\"|;&<>]*skills/([^/\s'\"<>]+)/SKILL\.md)"
)


def _bash_skill_reads(command: str) -> list[tuple[str, str]]:
    """``(path, skill)`` for each SKILL.md a ``cat``-like command reads, leaving out a path that a ``>`` or
    ``>>`` redirect writes (``cat > SKILL.md <<EOF``, ``cat x >> SKILL.md``). Known limits: a SKILL.md named in a
    heredoc's body counts, and so does none behind ``sed`` with `` -i`` anywhere in its arguments, quoted or not.

    >>> _bash_skill_reads("cat <<'EOF' > ~/.claude/skills/a/SKILL.md"), _bash_skill_reads("cat >~/.claude/skills/a/SKILL.md")
    ([], [])
    >>> _bash_skill_reads("cat ~/.claude/skills/a/SKILL.md > /tmp/copy.md")
    [('~/.claude/skills/a/SKILL.md', 'a')]
    """
    return [
        m.groups()
        for m in _SKILL_MD_IN_COMMAND.finditer(command)
        if not command[: m.start(1)].rstrip(" \t'\"").endswith(">")
    ]


def _skills_read(name: str, args: Mapping) -> set[str]:
    """The skill names a Read or a ``cat``-like Bash call loads by opening their SKILL.md.

    >>> _skills_read("Read", {"file_path": "/h/.claude/skills/landing/SKILL.md"})
    {'landing'}
    >>> _skills_read("Bash", {"command": "cat ~/.claude/skills/a/SKILL.md | head"})
    {'a'}
    >>> _skills_read("Read", {"file_path": "/h/.claude/skills/landing/notes.md"})
    set()
    """
    if name == "Read":
        found = _SKILL_MD.search(str(args.get("file_path") or ""))
        return {found.group(1)} if found else set()
    if name == "Bash":
        return {skill for _, skill in _bash_skill_reads(str(args.get("command") or ""))}
    return set()


def _skill_paths_read(name: str, args: Mapping) -> list[tuple[str, str]]:
    """``(path, skill)`` for each SKILL.md a Read or a ``cat``-like Bash call opens (:func:`_skills_read`)."""
    if name == "Read":
        path = str(args.get("file_path") or "")
        found = _SKILL_MD.search(path)
        return [(path, found.group(1))] if found else []
    if name == "Bash":
        return _bash_skill_reads(str(args.get("command") or ""))
    return []


def _installed_skill_path(path: PurePosixPath) -> bool:
    """Whether ``path`` goes through a folder of installed skills: ``.claude/skills`` (a home's or a
    project's, ``.claude-<account>`` for another account's home), or a plugin's under ``plugins``. Any folder
    named ``.claude-<something>`` counts, a backup of a home too."""
    parts = path.parts
    return any(
        (x == ".claude" or x.startswith(".claude-"))
        and i + 1 < len(parts)
        and parts[i + 1] in ("skills", "plugins")
        for i, x in enumerate(parts)
    )


@dataclass(frozen=True)
class SkillCounts:
    """What a counts provider returns: Skill-tool calls per skill, sessions that read each SKILL.md, audit sessions."""

    invoked: Mapping[str, int]
    read: Mapping[str, int]
    census_sessions: int = 0


def transcript_counts(
    sessions: Iterable[Session], *, census_threshold: int = CENSUS_THRESHOLD
) -> SkillCounts:
    """The default counts provider: one pass over the transcripts' tool calls.

    >>> def use(tool, **args):
    ...     return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": tool, "input": args}]}}
    >>> c = transcript_counts([("s", [use("Skill", skill="p:b"), use("Read", file_path="/h/skills/a/SKILL.md")])])
    >>> dict(c.invoked), dict(c.read)
    ({'b': 1}, {'a': 1})
    """
    counts: Counter = Counter()
    read: Counter = Counter()
    census = 0
    for _, records in sessions:
        opened: set[str] = set()
        for _, name, args in tool_uses(records):
            if name == "Skill" and args.get("skill"):
                counts[str(args["skill"]).split(":")[-1]] += 1
            opened |= _skills_read(name, args)
        if len(opened) >= census_threshold:
            census += 1
        else:
            read.update(opened)
    return SkillCounts(counts, read, census)


def astern_counts(
    store=None, *, lens: str = "tooling"
) -> Callable[[Iterable[Session]], SkillCounts]:
    """A counts provider that reads astern's ``tooling`` findings instead of the transcripts.

    Only the sessions in the window are counted (astern keys findings ``<lens>/<session id>``).
    astern's ``tooling`` lens counts Skill-tool calls; it does not see a SKILL.md opened with
    Read or ``cat``, so ``read`` is empty and a setup that reads skills by path looks less used
    than the transcript pass says (compare before switching the default, #100). ``store`` is an
    astern store, a directory, or None for astern's default; astern is imported only here, so
    opsward does not depend on it.

    >>> class S:  # a stand-in store
    ...     findings = {"tooling/s1": [{"evidence": {"skills": {"p:a": 2}}}]}
    >>> c = astern_counts(S())([("s1", []), ("s2", [])])
    >>> dict(c.invoked), dict(c.read)
    ({'a': 2}, {})
    """

    def provider(sessions: Iterable[Session]) -> SkillCounts:
        nonlocal store
        if store is None or isinstance(store, (str, os.PathLike)):
            from astern.store import mk_store  # optional dependency

            store = mk_store(store)
        counts: Counter = Counter()
        for session_id, _ in sessions:
            key = f"{lens}/{session_id}"
            if key not in store.findings:
                continue
            for found in store.findings[key]:
                for skill, n in (found.get("evidence") or {}).get("skills", {}).items():
                    counts[str(skill).split(":")[-1]] += int(n)
        return SkillCounts(counts, {}, 0)

    return provider


def skill_use(
    sessions: Iterable[Session],
    *,
    installed: Iterable[str],
    census_threshold: int = CENSUS_THRESHOLD,
    counts: Callable[[Iterable[Session]], SkillCounts] | None = None,
) -> dict:
    """Number 2: how each skill was loaded, and the installed skills no session loaded at all.

    A skill is loaded when the Skill tool names it (``invoked``: calls) or a session reads
    its SKILL.md with Read or ``cat`` (``read``: sessions). Setups that tell sessions to
    read a skill by path would otherwise look unused. A session that reads
    ``census_threshold`` or more distinct SKILL.md files is an audit, counted in
    ``census_sessions`` and left out of ``read``. ``never_invoked`` lists the installed
    skills with neither; ``never_by_skill_tool`` those the Skill tool never named.

    ``counts`` is the seam for where the counts come from: a callable from the sessions to
    :class:`SkillCounts`. The default is :func:`transcript_counts`; :func:`astern_counts`
    reads astern's lens findings instead. The default is not switched (see #100).

    >>> def use(tool, **args):
    ...     return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": tool, "input": args}]}}
    >>> r = skill_use([("s", [use("Read", file_path="/h/skills/a/SKILL.md"), use("Skill", skill="b")])], installed=["a", "b", "c"])
    >>> r["never_invoked"], r["never_by_skill_tool"], r["read"]
    (['c'], ['a', 'c'], {'a': 1})
    """
    sessions = list(sessions)
    provider = counts or partial(transcript_counts, census_threshold=census_threshold)
    found = provider(sessions)
    counts_, read = Counter(found.invoked), Counter(found.read)
    installed = sorted(set(installed))
    never = [s for s in installed if not counts_[s] and not read[s]]
    return {
        "installed": len(installed), "invoked": dict(counts_.most_common()),
        "read": dict(read.most_common()), "census_sessions": found.census_sessions,
        "never_invoked": never,
        "never_by_skill_tool": [s for s in installed if not counts_[s]],
        "used_share": _ratio(len(installed) - len(never), len(installed)),
    }  # fmt: skip


def _nearest_claude_md(
    path: str, *, is_file: Callable[[Path], bool], stop: Path
) -> Path | None:
    for parent in Path(path).parents:
        if parent == stop or parent == parent.parent:
            return None
        if is_file(parent / "CLAUDE.md"):
            return parent
    return None


@lru_cache(maxsize=4096)
def _folders_down_to(folder: str, cwd: str) -> tuple[Path, ...]:
    """The folders from ``folder`` up to ``cwd``, ``cwd`` left out; none if it is not below it.

    >>> [p.as_posix() for p in _folders_down_to("/w/pkg/sub", "/w")], _folders_down_to("/x", "/w")
    (['/w/pkg/sub', '/w/pkg'], ())
    """
    path, top = Path(os.path.normpath(folder)), Path(os.path.normpath(cwd or "."))
    chain = (path, *path.parents)
    return chain[: chain.index(top)] if top in chain else ()


def package_first_edits(
    records: Iterable[Mapping], *, root_of: Callable[[str], Path | None]
) -> Iterator[tuple[Use, Path, bool]]:
    """The first edit one session makes in each package: ``(the edit, the package's folder,
    its CLAUDE.md was loaded before)``. ``root_of`` says which folder holds a file's nearest
    ``CLAUDE.md`` (``None``: none does).

    Loaded: the session started in the package or its cwd is inside it, the session read the file, or it had made
    a file call in the package, below the folder it started in or its cwd: Claude Code then loads
    the CLAUDE.md of each folder on the way down. The read of a file before its edit is such a
    call. Not seen here: a file read through Bash (``cat``), which loads it too, and a compaction,
    after which it is gone until the next file call there."""
    read, done = set(), set()
    # the folders whose CLAUDE.md a file call below cwd loaded
    entered: set[Path] = set()
    start = ""  # the cwd of the first call
    for use in timed_tool_uses(records):
        start = start or use.cwd
        path = str(use.args.get("file_path") or use.args.get("notebook_path") or "")
        if not path:
            continue
        path = os.path.normpath(path)
        if use.name == "Read":
            read.add(PurePath(path).as_posix())
        elif use.name not in EDIT_TOOLS:
            continue
        elif (root := root_of(path)) is not None and root not in done:
            done.add(root)
            inside = any(
                cwd and root in (Path(cwd), *Path(cwd).parents)
                for cwd in (start, use.cwd)
            )
            opened = (root / "CLAUDE.md").as_posix() in read
            yield use, root, inside or opened or root in entered
        for top in {start, use.cwd}:
            entered.update(_folders_down_to(os.path.dirname(path), top))


def claude_md_before_edit(
    sessions: Iterable[Session],
    *,
    is_file: Callable[[Path], bool] | None = None,
    stop: str | os.PathLike = "~",
) -> dict:
    """Number 3: (session, package) pairs whose nearest ``CLAUDE.md`` was loaded before the first edit.

    Loaded as :func:`package_first_edits` says. ``stop`` is where the search for a ``CLAUDE.md``
    ends (default: home).
    """
    stop = Path(stop).expanduser()
    is_file = is_file or Path.is_file
    roots: dict[str, Path | None] = {}

    def root_of(path: str) -> Path | None:
        if path not in roots:
            roots[path] = _nearest_claude_md(path, is_file=is_file, stop=stop)
        return roots[path]

    n = k = 0
    for _, records in sessions:
        for _, _, loaded in package_first_edits(records, root_of=root_of):
            n += 1
            k += loaded
    return {
        "packages_edited": n, "claude_md_first": k, "ratio": _ratio(k, n),
        "nested": "counted",  # tells this record from an older version's
    }  # fmt: skip


def component_issues(
    *, days: float, now: datetime, search: Callable[..., int] = gh_component_issues
) -> dict:
    """``Component:`` issues filed in the window, and per week: the guard of number 4."""
    since = (now - timedelta(days=days)).date().isoformat()
    filed = search(since=since)
    return {"filed": filed, "per_week": round(filed / (days / 7), 2)}


def resolvable(event: Mapping) -> bool:
    """Whether a fix-at-source event is a trigger a write-back can resolve: a fix commit, or a
    prompt that armed the hook's Stop check. The event says so itself (``armed``); one logged
    before the hook wrote that is judged by its ``strength``: :data:`STRONG` arms it.

    A prompt logged before the hook rated strength (no ``strength`` key) counts, as all
    prompts did, and makes the window's basis :data:`MIXED_BASIS` (:func:`corrections`). Any
    other strength (``weak``, a misspelling, a value a later hook adds) does not count: an
    allow-list, so a strength that does not arm the Stop check never returns to the
    denominator. ``unknown_strength`` in :func:`corrections` counts the unrecognised ones.

    >>> [resolvable({"event": "trigger-prompt", "strength": s}) for s in ("strong", "weak", None, "WEAK")]
    [True, False, False, False]
    >>> resolvable({"event": "trigger-prompt"}), resolvable({"event": "trigger-fix-commit"})
    (True, True)
    >>> resolvable({"event": "stop-block"})
    False
    >>> resolvable({"event": "trigger-prompt", "strength": "firm", "armed": True})
    True
    """
    kind = event.get("event")
    if kind == "trigger-prompt" and "armed" in event:
        return event["armed"] is True
    if kind == "trigger-prompt":
        return "strength" not in event or event["strength"] == STRONG
    return kind in TRIGGERS


def _is_unrated(event: Mapping) -> bool:
    """Whether it is a prompt logged before the hook rated strength: counted, and maybe a weak one."""
    return (
        event.get("event") == "trigger-prompt"
        and "strength" not in event
        and "armed" not in event
    )


def corrections_basis(result: Mapping | None) -> str | None:
    """The basis ``result``'s corrections were counted on; a window with unrated prompts is
    :data:`MIXED_BASIS` whatever its label says (#121's records said ``resolvable`` for it)."""
    stored = (result or {}).get("corrections")
    if not isinstance(stored, Mapping):
        return None
    if stored.get("unrated"):
        return MIXED_BASIS
    return stored.get("basis")


def comparable(
    previous: Mapping | None, current: Mapping | None = None
) -> Mapping | None:
    """``previous`` (a stored result) without what it counted on another basis (#117, #126).

    The two corrections shares (:func:`corrections_held` and its guard) are compared only between two
    windows on :data:`CORRECTIONS_BASIS`: they are left out when ``previous`` is not (an older version,
    or a :data:`MIXED_BASIS` window), or ``current`` (this run's result) is not. The value
    the scheduled job last reported is kept whenever ``previous`` says its basis (resolvable
    or mixed), so the same ratio is not posted again each week a window stays mixed, nor when
    it turns resolvable (for the same events, unrated prompts only add to the denominator,
    so a mixed ratio is never above the resolvable one); a basis that flips back and forth
    is posted again only below what the last run held it to. It is left out only for a record from before the
    basis was recorded. ``current`` ``None`` stands for a
    run on :data:`CORRECTIONS_BASIS`. A record of a version whose skill number was the share
    *never* invoked, whose component number was a count per week, whose search number counted scratch files,
    or whose CLAUDE.md number did not count a nested one loaded by a file call, loses that number too.

    >>> comparable({"numbers": {"corrections": 0.2, "x": 1}, "reported": {"corrections": 0.2}})
    {'numbers': {'x': 1}, 'reported': {}}
    >>> clean = {"corrections": {"basis": CORRECTIONS_BASIS}, "numbers": {"corrections": 0.2}}
    >>> comparable(clean)["numbers"]
    {'corrections': 0.2}
    >>> comparable(clean, {"corrections": {"basis": MIXED_BASIS}})["numbers"]
    {}
    >>> mixed = {"corrections": {"basis": MIXED_BASIS}, "numbers": {"corrections": 0.2},
    ...          "reported": {"corrections": 0.2}}
    >>> kept = comparable(mixed, {"corrections": {"basis": MIXED_BASIS}})
    >>> kept["numbers"], kept["reported"]
    ({}, {'corrections': 0.2})
    >>> comparable(mixed)["reported"]  # then a resolvable run: same 0.2, not news again
    {'corrections': 0.2}
    """
    if not previous:
        return previous
    before = corrections_basis(previous)
    now = CORRECTIONS_BASIS if current is None else corrections_basis(current)
    drop = []
    if "used_share" not in (previous.get("skill_use") or {"used_share": None}):
        # an older version stored the share never invoked, whose good side was the other one
        drop += [("numbers", "skill_use"), ("reported", "skill_use")]
    if "scratch" not in (previous.get("search_before_write") or {"scratch": None}):
        # an older version counted scratch files, and fewer tools as a search
        drop += [
            ("numbers", "search_before_write"),
            ("reported", "search_before_write"),
        ]
    if "nested" not in (previous.get("claude_md_before_edit") or {"nested": None}):
        # an older version did not count a CLAUDE.md that a file call below cwd loaded
        drop += [
            ("numbers", "claude_md_before_edit"),
            ("reported", "claude_md_before_edit"),
        ]
    if "resolved_share" not in (previous.get("component_issues") or {}):
        # nor a count per week with a share
        drop += [("numbers", "component_issues"), ("reported", "component_issues")]
    if not (before == now == CORRECTIONS_BASIS):
        drop += [
            ("numbers", "corrections"),
            ("numbers", "corrections_held"),
            ("guards", "corrections"),
            ("guards", "corrections_recurred"),  # the guard of an older version
        ]
    if before is None:
        drop.append(("reported", "corrections"))
    drop = [(part, key) for part, key in drop if key in (previous.get(part) or {})]
    if not drop:
        return previous
    out = dict(previous)
    for part, key in drop:
        if isinstance(out.get(part), Mapping):
            out[part] = {k: v for k, v in out[part].items() if k != key}
    return out


def _has_corrections(stored: Mapping) -> bool:
    """Whether a stored result holds a corrections share, as a number or as a guard."""
    return any(
        key in (stored.get(part) or {})
        for part, key in (
            ("numbers", "corrections_held"),
            ("guards", "corrections"),
            ("numbers", "corrections"),  # where an older version kept it
        )
    )


def corrections(events: Iterable[Mapping], *, days: float, now: datetime) -> dict:
    """Guard of number 5: corrections written back (``writeback-seen``) over the triggers a write-back
    can resolve (:func:`resolvable`), in the window. ``weak`` counts the prompts left out,
    ``unknown_strength`` the others left out (a strength the hook does not write, or one it
    says did not arm its Stop check), ``unrated`` the prompts with neither a strength nor
    ``armed`` (logged before the hook rated strength: counted, which makes ``basis``
    :data:`MIXED_BASIS`), and
    ``surplus`` the write-backs beyond the triggers, which the ratio leaves out."""
    since = (
        (now - timedelta(days=days)).replace(tzinfo=None).isoformat(timespec="seconds")
    )
    window = [e for e in events if str(e.get("ts", "")) >= since]
    kinds = Counter(str(e.get("event")) for e in window)
    prompts = [e for e in window if e.get("event") == "trigger-prompt"]
    triggers = sum(map(resolvable, window))
    unrated = sum(map(_is_unrated, prompts))
    return {
        "triggers": triggers, "writebacks": kinds["writeback-seen"], "stop_blocks": kinds["stop-block"],
        "weak": sum(e.get("strength") == WEAK and not resolvable(e) for e in prompts),
        "unknown_strength": sum(e.get("strength") != WEAK and not resolvable(e) for e in prompts),
        "unrated": unrated,
        "surplus": max(0, kinds["writeback-seen"] - triggers),
        "basis": MIXED_BASIS if unrated else CORRECTIONS_BASIS,
        "ratio": _ratio(min(kinds["writeback-seen"], triggers), triggers),
    }  # fmt: skip


#: A write-back is judged only when it is this old: a recent one has had no time to recur.
RECURRENCE_AFTER_DAYS = 7
#: How long after the close the session that built a component is still finishing it: its calls before
#: then are not a reuse, its later ones are.
BUILDER_SPAN = timedelta(days=1)
#: Under this many components that can be traced, :func:`components_reused` gives no ratio.
MIN_TRACEABLE = 5


def corrections_recurred(
    events: Iterable[Mapping], *, days: float, now: datetime
) -> dict:
    """What number 5 counts: of the folders (``cwd``) whose first write-back in the window is at
    least :data:`RECURRENCE_AFTER_DAYS` old, the share where the user *prompted a correction*
    (a ``trigger-prompt`` that :func:`resolvable` counts) again afterwards.

    A write-back that holds does not bring the same trigger back; padding the count of
    write-backs with notes that fix nothing does. Fix commits are not counted: they are routine.
    ``None`` as the ratio when no write-back is old enough.

    >>> ev = [{"ts": "2026-11-01T10:00:00", "event": "writeback-seen", "cwd": "/a"},
    ...       {"ts": "2026-11-10T10:00:00", "event": "trigger-prompt", "cwd": "/a"},
    ...       {"ts": "2026-11-01T11:00:00", "event": "writeback-seen", "cwd": "/b"},
    ...       {"ts": "2026-11-21T11:00:00", "event": "writeback-seen", "cwd": "/new"}]
    >>> corrections_recurred(ev, days=30, now=datetime(2026, 11, 22))["ratio"]
    0.5
    """
    judged, last_prompt = _judged_folders(events, days=days, now=now)
    recurred = sum(last_prompt.get(c, "") > ts for c, ts in judged.items())
    return {
        "folders_with_writeback": len(judged),
        "recurred": recurred,
        "ratio": _ratio(recurred, len(judged)),
    }


def _judged_folders(
    events: Iterable[Mapping], *, days: float, now: datetime
) -> tuple[dict[str, str], dict[str, str]]:
    """The folders whose first write-back in the window is old enough, with its time, and the last
    prompt that :func:`resolvable` counts in each folder."""
    now = now.replace(tzinfo=None)
    since = (now - timedelta(days=days)).isoformat(timespec="seconds")
    mature = (now - timedelta(days=RECURRENCE_AFTER_DAYS)).isoformat(timespec="seconds")
    first_writeback: dict[str, str] = {}
    last_prompt: dict[str, str] = {}
    for e in sorted(events, key=lambda e: str(e.get("ts", ""))):
        ts, cwd, kind = str(e.get("ts", "")), str(e.get("cwd", "")), e.get("event")
        if ts < since or not cwd:
            continue
        if kind == "writeback-seen":
            first_writeback.setdefault(cwd, ts)
        elif kind == "trigger-prompt" and resolvable(e):
            last_prompt[cwd] = ts
    return {c: ts for c, ts in first_writeback.items() if ts <= mature}, last_prompt


#: How far a prompt's time in the hook's log may be from its time in the transcript.
OPENING_SECONDS = 5


def _same_moment(local: str, utc: str) -> bool:
    """Whether a time in the hook's log is a transcript's. The log writes local time without its
    zone, on a machine that may have travelled since, so whole quarter hours (what zones differ
    by) are left aside. A session's first prompt in the log that is not its first prompt, and comes
    a whole number of quarter hours after it, is taken for it: about one in a hundred of them.

    >>> _same_moment("2026-11-20T11:00:02", "2026-11-20T10:00:01.500Z")
    True
    >>> _same_moment("2026-11-20T11:07:00", "2026-11-20T10:00:00Z")
    False
    """
    try:
        gap = datetime.fromisoformat(local[:19]) - datetime.fromisoformat(utc[:19])
    except ValueError:
        return False
    seconds, quarter = gap.total_seconds(), 15 * 60
    return (
        abs(seconds) <= 15 * 3600
        and abs(seconds - quarter * round(seconds / quarter)) <= OPENING_SECONDS
    )


def _without_openings(
    events: Iterable[Mapping], opened: Mapping[str, str]
) -> tuple[list[Mapping], list[Mapping]]:
    """``events`` without the prompts that open their session (``opened``: when each did), and
    those prompts. Only a session's first prompt in the log can be one."""
    kept, left_out, met = [], [], set()
    for e in sorted(events, key=lambda e: str(e.get("ts", ""))):
        sid = e.get("session")
        if e.get("event") == "trigger-prompt" and sid and sid not in met:
            met.add(sid)
            if sid in opened and _same_moment(str(e.get("ts", "")), opened[sid]):
                left_out.append(e)
                continue
        kept.append(e)
    return kept, left_out


def corrections_held(
    events: Iterable[Mapping],
    *,
    days: float,
    now: datetime,
    opened: Mapping[str, str] | None = None,
) -> dict:
    """Number 5: of the folders with a write-back at least :data:`RECURRENCE_AFTER_DAYS` old, the
    share where no correction was prompted again (:func:`corrections_recurred`).

    A prompt that opens its session is not a correction given again: it is the task, most often
    a brief that says "fix it at the source". It is left out when ``opened`` (:func:`opened_at`)
    knows when the session's first prompt came; ``opening_prompts`` counts those that came after a write-back. The price: a
    session opened with a repeated correction is not seen either, and a session of a Claude home
    that is not read keeps its opening prompt. ``again_for_certain`` leaves out the
    prompts logged before the hook rated strength, which may be weak ones: in a
    :data:`MIXED_BASIS` window the true share is between the two.

    **This is the measure of repeated corrections** (opsward#118), because it needs the log alone and
    has a value for every week with enough folders. It is approximate: a folder is not a rule, so two unrelated corrections
    in one folder count as one that came again. ``astern corrections`` is the reading behind it: it
    groups the typed prompts by subject and dates the rule that covers each, so it says *which*
    rule came back, not how often that happens. When they disagree, this number says that
    something moved and that one says what.

    >>> ev = [{"ts": "2026-11-01T10:00:00", "event": "writeback-seen", "cwd": "/a", "session": "s1"},
    ...       {"ts": "2026-11-10T11:00:00", "event": "trigger-prompt", "cwd": "/a", "session": "s2"}]
    >>> at = {"days": 30, "now": datetime(2026, 11, 22)}
    >>> corrections_held(ev, **at)["ratio"]
    0.0
    >>> corrections_held(ev, **at, opened={"s2": "2026-11-10T10:00:00Z"})["ratio"]
    1.0
    """
    kept, left_out = _without_openings(events, opened or {})
    found = corrections_recurred(kept, days=days, now=now)
    judged, again = found["folders_with_writeback"], found["recurred"]
    rated = [e for e in kept if not _is_unrated(e)]
    writebacks, _ = _judged_folders(kept, days=days, now=now)
    openings = sum(
        resolvable(e) and str(e["ts"]) > writebacks.get(str(e.get("cwd", "")), "~")
        for e in left_out
    )
    return {
        "folders_with_writeback": judged,
        "corrected_again": again,
        "again_for_certain": corrections_recurred(rated, days=days, now=now)[
            "recurred"
        ],
        "opening_prompts": openings,
        "ratio": _ratio(judged - again, judged),
    }


def component_issues_acted_on(
    *,
    days: float,
    now: datetime,
    search: Callable[..., int] = gh_component_issues,
) -> dict:
    """Number 4: of the ``Component:`` issues filed in the window and at least
    :data:`RECURRENCE_AFTER_DAYS` old, the share since closed (completed, or closed as a
    duplicate or not planned because the component already existed).

    ``search`` must take ``state`` and ``until`` as :func:`gh_component_issues` does.
    """
    since = (now - timedelta(days=days)).date().isoformat()
    until = (now - timedelta(days=RECURRENCE_AFTER_DAYS)).date().isoformat()
    filed = search(since=since, until=until)
    closed = search(since=since, until=until, state="closed")
    return {"filed": filed, "closed": closed, "ratio": _ratio(closed, filed)}


_TEST_FILE = re.compile(
    r"(?:^|/)(?:tests?|__tests__)/|(?:^|/)test_[^/]*$|_test\.py$|\.(?:test|spec)\.[jt]sx?$"
)
_SCRIPT_DIRS = frozenset({"scripts", "bin", "tools"})
_INTERPRETERS = {
    ".py": r"(?:python[\d.]*|uv\s+run(?:\s+python[\d.]*)?)",
    ".sh": r"(?:bash|sh|zsh|source|\.)",
    ".js": r"(?:node|bun)",
    ".mjs": r"(?:node|bun)",
    ".ts": r"(?:tsx|bun|node(?:\s+--experimental-strip-types)?)",
}
#: A command segment that only reads, searches, prints or records text is no use.
_NOT_A_USE = re.compile(
    r"^\s*\(?\s*(?:rg|grep|egrep|ag|ack|git|gh|echo|printf|cat|less|head|tail|sed|awk|ls|wc|diff|vim?|nano)(?=\s|$)"
)
_SEGMENT = re.compile(r"\n|;|&&|\|\||\|")
#: What may come before the program a segment runs: assignments, wrappers, and the shell words that start a
#: command inside a loop or a condition (``for …; do bash x.sh``, ``if …; then``, ``! cmd``).
_KEYWORD = r"(?:do|then|else|elif|if|while|until)"
#: An option's value: a word that is neither an option, a shell keyword nor an assignment. Only the options
#: that take one (``sudo -u``, ``env -u``, ``watch -n``) read it, so each word of a prefix is read one way only
#: (``sudo -u nohup …`` read both ways would be tried exponentially).
_VALUE = rf"(?!-|{_KEYWORD}\s)[^\s|;&()=]+"
_OPTION = r"-[^\s|;&()]+"
_PREFIXES = (
    rf"(?:\w+=(?:\$\([^()\n]*\)|[^\s|;&()])*\s+|timeout\s+[^\s|;&()]+\s+"
    rf"|sudo(?:\s+-[A-Za-z]*[ugCDhprtUT]\s+{_VALUE}|\s+-(?![A-Za-z]*[ugCDhprtUT]\s)[A-Za-z]+){{0,4}}\s+"
    rf"|nohup\s+|time\s+|exec\s+|nice(?:\s+-n\s+-?\d+|\s+-\d+)?\s+|xargs(?:\s+{_OPTION})*\s+"
    rf"|(?:(?!-)[^\s|;&()=]*/)?env(?:\s+-[uSC]\s+{_VALUE}|\s+-(?![uSC]\s)[^\s|;&()]+)*\s+|watch(?:\s+-n\s+{_VALUE}|\s+-(?!n\s)[^\s|;&()]+)*\s+"
    rf"|{_KEYWORD}\s+|!\s+|\{{\s+)*"
)
#: ``uv run`` with up to six options (``--with pandas``, ``--no-project``), or ``uvx``.
_UV_RUN = (
    r"(?:uv\s+run(?:\s+--?[\w-]+(?:=[^\s|;&()]+|\s+(?!-)[^\s|;&()]+)?){0,6}\s+|uvx\s+)"
)
_LAUNCH = rf"(?:\(\s*)?{_PREFIXES}{_UV_RUN}?"
#: A heredoc's opening (``<<EOF``, ``<<-'EOF'``, ``<< "EOF"``), matched where a ``<<`` stands outside quotes.
_HEREDOC_OPEN = re.compile(r"<<(-?)\s*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([\w.-]+))")
_PYTHON_C = re.compile(
    r"(?<![\w-])python[\d.]*(?:\s+-[^\s|;&()'\"]+)*\s+-c\s+(?:'([^']*)'|\"((?:\\.|[^\"\\])*)\")"
)
#: A command of a pipeline that gives Python its code on standard input: ``python - <<EOF``,
#: ``cat <<EOF | python -``, ``uv run python - <<EOF``, ``python <<EOF`` (not ``echo python -``).
_PYTHON_READER = re.compile(
    rf"(?:^|\|&?|\()\s*{_LAUNCH}(?:[^\s|;&()]*/)?python[\d.]*(?:\s+-[^\s|;&()]+)*(?:\s+-(?=\s|$|<)|\s*<<)"
)
#: What :func:`_scan` stops at in code: an escape, the openings and closings of quotes, substitutions,
#: arithmetic and subshells, a comment, a heredoc or here-string, the ends of a pipeline, ``case``/``esac``.
_TOKEN = re.compile(
    r"\\[\s\S]|\$\(\(|\$\(|\$'|\(\(|\)\)|<<<|<<|&&|\|\||\|&|[|&;'\"()#]|(?<![\w-])(?:case|esac)(?![\w-])"
)
_LAST_KEYWORD = re.compile(rf"{_KEYWORD}$")


def _command_starts(line: str, at: int) -> bool:
    """Whether a word at ``at`` stands where a command starts (``case`` is a keyword only there): at the
    line's start, or after ``;``, ``&``, ``|``, ``(``, ``{``, ``!`` or a keyword such as ``do``. It looks back
    over the blanks before it and one word only, so a line is still read in linear time."""
    j = at
    while j and line[j - 1] in " \t":
        j -= 1
    if j == 0 or line[j - 1] in ";&|({!":
        return True
    m = _LAST_KEYWORD.search(line, max(0, j - 5), j)
    return bool(m) and (m.start() == 0 or line[m.start() - 1] in " \t;&|(")


_IN_DOUBLE = re.compile(r'\\[\s\S]|"|\$\(\(|\$\(')
_IN_ANSI = re.compile(r"(?:\\[\s\S]|[^'\\])*")
#: What :func:`_mask` hides: an escaped character (kept), a quoted string (to its end when never closed;
#: ``$'…'`` with its escapes), or a ``#`` comment, which starts a word.
_FILL = {'"': "\0", "'": "\1"}
_HIDDEN = re.compile(
    r"\\[\s\S]|\$'(?:\\[\s\S]|[^'\\])*(?P<c>')?|'[^']*(?P<s>')?|\"(?:\\[\s\S]|[^\"\\])*(?P<d>\")?"
    r"|(?<![^\s;&|(])#[^\n]*"
)


def _package_parts(path: PurePath) -> list[str]:
    """The parts of a file's path below a monorepo's ``packages/<name>/``, without ``src`` or ``python``."""
    parts = list(path.parts)
    if len(parts) > 2 and parts[0] == "packages":
        parts = parts[2:]
    return [x for x in parts if x not in ("src", "python")]


def component_handles(added: Iterable[str]) -> dict[str, list]:
    """How a later call would show it uses a component, from the files its pull request added
    (tests and hidden folders left out, but for ``.claude/skills``), in two kinds.

    ``commands`` and ``skills``: what is only used by a command or a skill load, so a miss means unused:
    a script in a top-level ``scripts/``, ``bin/`` or ``tools/`` folder, or any ``.sh`` in a folder, run
    by its interpreter or directly, always named with its folder (``scripts/run.sh``; a bare ``run.sh``
    only after ``cd`` into that folder, or from a call made in it); a new ``skills/<name>/SKILL.md``.
    ``words``: plain names one of which a command must hold to use any of them (a cheap look first).
    ``imports``: what is mostly used from code, so a match means used and a miss says nothing: a new
    Python module or package imported or run with ``-m`` in a command's code (``python -c``, a Python
    heredoc), or its package's CLI verb ``<package> <module>``.

    >>> h = component_handles(["src/pkg/tool.py", "tests/test_tool.py", "skills/use-it/SKILL.md", "scripts/go.sh"])
    >>> h["skills"], len(h["commands"]), len(h["imports"]) > 0
    (['use-it'], 1, True)
    """
    commands, imports, skills, words = [], [], [], set()
    for path in added:
        p = PurePath(path)
        hidden = any(x.startswith(".") for x in p.parts)
        if _TEST_FILE.search(path) or (hidden and ".claude/skills/" not in path):
            continue  # tests, and hidden folders (hooks a harness runs, not a command)
        if p.name == "SKILL.md" and len(p.parts) >= 3 and p.parts[-3] == "skills":
            skills.append(p.parts[-2])
            continue
        parts = _package_parts(p)
        if (
            p.suffix in _INTERPRETERS
            and len(parts) >= 2
            and (p.suffix == ".sh" or parts[0] in _SCRIPT_DIRS)
        ):
            folder, name = re.escape(p.parent.name), re.escape(p.name)
            named = rf"(?:{_INTERPRETERS[p.suffix]}(?:\s+-\S+)*\s+)?(?:\.?\.?/|~/)?(?:\S*/)?{folder}/{name}"
            bare = rf"(?:{_INTERPRETERS[p.suffix]}(?:\s+-\S+)*\s+(?:\./)?|\./){name}"
            words.add(p.name)
            commands.append(
                {
                    "named": re.compile(rf"^{_LAUNCH}{named}(?:\s|$|\))"),
                    "bare": re.compile(rf"^{_LAUNCH}{bare}(?:\s|$|\))"),
                    "folder": p.parent.name,
                    "name": p.name,
                }
            )
            continue
        if p.suffix != ".py":
            continue
        module = [x for x in PurePath(*parts).with_suffix("").parts] if parts else []
        if module and module[-1] in ("__init__", "__main__"):
            module = module[:-1]
        if not module or not all(x.isidentifier() for x in module):
            continue
        words.update({module[-1], module[-1].replace("_", "-")})
        dotted = re.escape(".".join(module))
        imports.append(re.compile(rf"(?:\bimport\s+|\bfrom\s+|-m\s+){dotted}(?![\w.])"))
        if len(module) >= 2:
            parent, name = re.escape(".".join(module[:-1])), re.escape(module[-1])
            imports.append(
                re.compile(
                    rf"\bfrom\s+{parent}\s+import\s+\(?\s*(?:\w+(?:\s+as\s+\w+)?\s*,\s*)*{name}\b(?!\s*\.)"
                )
            )
        if len(module) == 2 and not module[-1].startswith("_"):
            program, verb = (re.escape(x).replace("_", "[-_]") for x in module)
            imports.append(
                re.compile(
                    rf"^{_LAUNCH}(?:{program}|python[\d.]*\s+-m\s+{re.escape(module[0])})\s+{verb}(?:\s|$|\))"
                )
            )
    return {
        "commands": commands,
        "imports": imports,
        "skills": sorted(set(skills)),
        "words": sorted(words),
    }


def _mask(text: str, *, inside: str = "") -> tuple[str, str]:
    """``text`` with the inside of each quoted string hidden (``\\0`` in double quotes, ``\\1`` in single
    quotes; the quotes kept, so positions hold) and each ``#`` comment turned to spaces: what is left is what
    the shell reads as words. An escaped character (``\\'``) opens no quote. ``inside`` is the quote ``text``
    starts in (a string opened on an earlier line); the quote it ends in is returned with it.

    >>> _mask("a 'b c' d # e")
    ("a '\\x01\\x01\\x01' d    ", '')
    >>> _mask('x" y "z', inside='"')
    ('\\x00" y "\\x00', '"')
    >>> _mask("don\\\\'t 'x")
    ("don\\\\'t '\\x01", "'")
    """
    head = ""
    if inside:
        closing = re.compile(
            r"[^']*'" if inside == "'" else r"(?:\\[\s\S]|[^\"\\])*\""
        ).match(text)
        if not closing:
            return _FILL[inside] * len(text), inside
        head, text = _FILL[inside] * (closing.end() - 1) + inside, text[closing.end() :]
    state = [""]

    def hide(m: re.Match) -> str:
        found = m.group(0)
        if found[0] == "\\":
            return found
        if found[0] == "#":
            return " " * len(found)
        opening = "$'" if found[0] == "$" else found[0]
        quote = opening[-1]
        closed = bool(m.group("c") or m.group("s") or m.group("d"))
        state[0] = "" if closed else quote
        return (
            opening
            + _FILL[quote] * (len(found) - len(opening) - closed)
            + (quote if closed else "")
        )

    return head + _HIDDEN.sub(hide, text), state[0]


class _Frame:
    """A context the shell reads a line in: ``code`` (the top), ``subst`` (``$( … )``), ``paren`` (a subshell),
    ``arith`` and ``aparen`` (``$(( … ))``), or a quote (``'``, ``$'``, ``"``). ``substs`` counts the ``$( … )``
    around it, itself included; ``opened`` is where its text starts on the current line (0 when it was opened
    on an earlier one); ``cases`` counts the ``case`` it is inside, whose patterns end with a ``)``."""

    __slots__ = ("kind", "substs", "opened", "line", "cases")

    def __init__(
        self,
        kind: str,
        *,
        parent: "_Frame | None" = None,
        opened: int = 0,
        line: int = 0,
    ):
        self.kind, self.opened, self.line, self.cases = kind, opened, line, 0
        self.substs = (parent.substs if parent else 0) + (kind == "subst")


def _assigned(line: str, at: int) -> bool:
    """Whether the ``$(`` at ``at`` is the value of an assignment word (``X=$(pwd)``, not ``--x=$(…)``)."""
    if line[at - 1 : at] != "=":
        return False
    k = at - 1
    while k and (line[k - 1].isalnum() or line[k - 1] == "_"):
        k -= 1
    return k < at - 1 and not line[k].isdigit() and (k == 0 or line[k - 1] in " \t;&|(")


def _scan(
    line: str, stack: list, lineno: int = 0
) -> tuple[str, list, dict, dict, list]:
    """Read line ``lineno`` of shell from the contexts ``stack`` (carried from the line before, changed in
    place).

    Returns ``(masked, heredocs, ends, closes, opens)``: the line with quoted text hidden (``\\0`` in double,
    ``\\1`` in single quotes) and comments blanked; each ``<<`` the shell reads as a heredoc's opening, as
    ``(position, frame)``; per frame, where its pipelines end (``(start, end)`` spans) and where it closes; and
    where each ``$(`` or subshell opens. Linear in the line: it jumps from token to token."""
    out, n, i = list(line), len(line), 0
    heredocs: list = []
    ends: dict = {}
    closes: dict = {}
    opens: list = []

    def fill(a: int, b: int, ch: str) -> None:
        out[a:b] = ch * (b - a)

    def push(kind: str, opened: int, token: int) -> None:
        stack.append(_Frame(kind, parent=stack[-1], opened=opened, line=lineno))
        if kind in ("subst", "paren") and not _assigned(
            line, token
        ):  # an assignment's value (X=$(pwd)) is not
            opens.append(token)  # another context the reader's span stops at

    while i < n:
        frame = stack[-1]
        kind = frame.kind
        if kind == "'":
            j = line.find("'", i)
            fill(i, n if j < 0 else j, "\1")
            if j < 0:
                break
            stack.pop()
            i = j + 1
            continue
        if kind == "$'":
            j = _IN_ANSI.match(line, i).end()
            fill(i, j, "\1")
            if j >= n:
                break
            stack.pop()
            i = j + 1
            continue
        if kind == '"':
            m = _IN_DOUBLE.search(line, i)
            fill(i, n if m is None else m.start(), "\0")
            if m is None:
                break
            tok, i = m.group(), m.end()
            if tok[0] == "\\":
                fill(m.start(), i, "\0")
            elif tok == '"':
                stack.pop()
            else:
                push("arith" if tok == "$((" else "subst", i, m.start())
            continue
        m = _TOKEN.search(line, i)
        if m is None:
            break
        tok, at, i = m.group(), m.start(), m.end()
        if kind in ("arith", "aparen"):
            if tok == "))" and kind == "arith":
                stack.pop()
            elif tok[0] == ")":
                stack.pop()
                i = at + 1  # one ")" at a time
            elif tok in ("(", "(("):
                push("aparen", at + 1, at)
                i = at + 1
            elif tok in ("$(", "$(("):
                push("subst" if tok == "$(" else "arith", i, at)
            continue
        if tok[0] == "\\" or tok in ("|", "|&", "<<<"):
            continue
        if tok in ("'", "$'", '"'):
            push(tok, i, at)
        elif tok in ("$((", "(("):
            push("arith", i, at)
        elif tok in ("$(", "("):
            push("subst" if tok == "$(" else "paren", at if tok == "(" else i, at)
        elif tok[0] == ")":
            i = at + 1  # one ")" at a time
            if kind == "paren" or (kind == "subst" and not frame.cases):
                closes[frame] = at
                stack.pop()
            elif frame.cases:  # a case pattern ends: a command starts after it
                ends.setdefault(frame, []).append((at, at + 1))
        elif tok == "#":
            if at == 0 or line[at - 1] in " \t;&|(":
                fill(at, n, " ")
                break
        elif tok == "<<":
            heredocs.append((at, frame))
        elif tok in ("case", "esac") and _command_starts(line, at):
            frame.cases = frame.cases + 1 if tok == "case" else max(0, frame.cases - 1)
        elif tok == "&" and (
            line[at - 1 : at] in ("<", ">") or line[at + 1 : at + 2] == ">"
        ):
            continue  # a redirection: 2>&1, &>f, <&3
        else:  # ;  &&  ||  &
            ends.setdefault(frame, []).append((at, i))
    return "".join(out), heredocs, ends, closes, opens


def _heredocs(command: str) -> tuple[str, list[str]]:
    """``command`` with each heredoc body taken out (its lines left empty), and the bodies a Python reader in
    the opening's pipeline takes as code (:data:`_PYTHON_READER`). A ``<<`` opens a heredoc where the shell
    reads code (:func:`_scan`): outside quotes and comments, or inside a ``$( … )``, even one in double
    quotes; never in ``$(( … ))``. The body ends at a line that is its word (after leading tabs, for
    ``<<-``), or, in a ``$( … )``, the word and a ``)``; a body never closed runs to the end, as the shell
    reads it. The pipeline searched for a reader runs from the last pipeline end before the ``<<`` in its own
    context to the next one, the context's end, or the next ``$(`` or subshell opened after it. Each line
    is read once, each pipeline searched once."""
    if "<<" not in command:
        return command, []
    lines, code, out, i, stack = command.split("\n"), [], [], 0, [_Frame("code")]
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        lineno = (
            i  # this line's own number (``i`` moves on through the bodies it opens)
        )
        masked, heredocs, ends, closes, opens = _scan(line, stack, lineno)
        readers: dict = {}
        for at, frame in heredocs:
            opening = _HEREDOC_OPEN.match(line, at)
            if not opening:
                continue
            word, body = opening.group(2) or opening.group(3) or opening.group(4), []
            while i < len(lines):
                candidate = (
                    lines[i].lstrip("\t") if opening.group(1) else lines[i]
                ).rstrip("\r")
                if candidate == word or (
                    frame.substs and re.match(rf"{re.escape(word)}\s*\)", candidate)
                ):
                    break
                body.append(lines[i])
                out.append("")
                i += 1
            spans = ends.get(frame, [])
            k = bisect.bisect_left(spans, (at, at))
            start = (
                spans[k - 1][1] if k else frame.opened if frame.line == lineno else 0
            )
            stops = [spans[k][0]] if k < len(spans) else []
            stops.append(closes.get(frame, len(line)))
            later = bisect.bisect_right(opens, at)
            if later < len(opens):
                stops.append(opens[later])  # a "$(" or subshell opened after it
            stop = min(stops)
            if (frame, start) not in readers:
                readers[(frame, start)] = bool(
                    _PYTHON_READER.search(masked[start:stop])
                )
            if readers[(frame, start)]:
                code.append("\n".join(body))
            if (
                i < len(lines)
            ):  # the terminator: what follows its word (a closing ")") is read as a line
                rest = candidate[len(word) :]
                if rest.strip():
                    lines[i] = rest
                else:
                    out.append("")
                    i += 1
    return "\n".join(out), code


def _command_parts(command: str) -> tuple[list[str], list[str]]:
    """A Bash command as what it runs and what it says: ``(segments, code)``.

    Heredoc bodies, quoted text and ``#`` comments are not run (a commit message, a PR body, a file written
    with ``cat > f <<EOF``, a grep pattern), so they are taken out before the command is split; only the code
    given to Python (``python -c '...'`` outside quotes, ``python - <<EOF``) is kept, as ``code``. Segments
    that only read, search, print or record text are dropped. Not read: what ``find -exec`` or ``ssh host
    '…'`` runs. Known limits: a reader inside an earlier ``$( … )`` or ``<( … )`` of the same pipeline, or
    inside an assignment-shaped argument (``make CC=$(python - …) <<EOF``), is taken as the heredoc's reader;
    and contexts nested hundreds deep, each with a heredoc, are read in quadratic time.

    >>> _command_parts('rg "from pkg import x|y" . && python -m pkg.tool; git commit -m "pkg tool"')
    (['python -m pkg.tool'], [])
    >>> _command_parts("python -c 'import pkg.tool'")[1]
    ['import pkg.tool']
    >>> _command_parts("git commit -m \\"run python -c 'import pkg.tool'\\"")
    ([], [])
    """
    text, code = _heredocs(command)
    masked = _mask(text)[0]
    for m in _PYTHON_C.finditer(
        masked
    ):  # found where the shell reads words; its argument read from the text
        start, end = m.span(1) if m.group(1) is not None else m.span(2)
        code.append(text[start:end])
    words = re.sub("[\0\1]+", "", masked)  # each quoted string is now '' or ""
    segments = [
        s.strip()
        for s in _SEGMENT.split(words)
        if s.strip() and not _NOT_A_USE.match(s)
    ]
    return segments, code


def _moment(text) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _posix(path) -> PurePosixPath:
    """A transcript's path as a POSIX path, whatever the machine (a Windows cwd's backslashes become slashes)."""
    return PurePosixPath(str(path).replace("\\", "/"))


def _in_repo(path: str, repo: str | None) -> bool:
    """Whether ``path`` goes through a checkout of ``repo``: a folder named ``repo``, or ``repo-<x>`` inside a
    ``worktrees`` folder (``reelee-web`` beside ``reelee`` is another repository, not a worktree of it)."""
    if repo is None:
        return True
    parts = _posix(path).parts
    return any(
        x == repo or (x.startswith(f"{repo}-") and "worktrees" in parts[:i])
        for i, x in enumerate(parts)
    )


_CD = re.compile(r"^\(?\s*(?:cd|pushd)\s+(\S+?)/?$")


_HOME = PurePosixPath(
    "/~"
)  # where ~ points: a folder of no repository, below which ~/x keeps its names
_UNKNOWN = PurePosixPath("/?")  # after cd -, or to a quoted target: no repository


def _go(here: PurePosixPath, target: str) -> PurePosixPath:
    """The folder ``cd target`` leads to from ``here``."""
    if target in ("-", "''") or "''" in target:
        return _UNKNOWN
    if target == "~" or target.startswith("~/"):
        return (
            _posix(posixpath.normpath(str(_HOME / target[2:])))
            if target != "~"
            else _HOME
        )
    return _posix(posixpath.normpath(str(here / _posix(target))))


def _runs(handle: Mapping, segments: list[str], cwd: str, repo: str | None) -> bool:
    """Whether a script handle is run in ``segments`` from the component's own repository: the script's
    path, joined to the call's folder (its cwd, followed through ``cd``; a ``cd`` inside ``( … )`` ends
    with it), goes through a checkout of it; another repository's ``scripts/run.sh`` is not this one.
    With no ``repo`` known, any run counts."""
    here = _posix(cwd or "/")
    saved: list[PurePosixPath] = []
    for s in segments:
        opens = s.lstrip().startswith("(")
        if opens:
            saved.append(here)
        moved = _CD.match(s.rstrip(")").rstrip())
        if moved:
            here = _go(here, moved.group(1))
        else:
            named = handle["named"].search(s)
            bare = here.name == handle["folder"] and handle["bare"].search(s)
            tokens = (
                re.findall(
                    rf"\S*{re.escape(handle['folder'])}/{re.escape(handle['name'])}",
                    named.group(0),
                )
                if named
                else []
            )
            if named or bare:
                path = (
                    tokens[-1] if tokens else ""
                )  # the script comes last in the match, after any VAR=value
                ran_from = _go(here, path.lstrip("(")) if path else here
                if _in_repo(str(ran_from), repo):
                    return True
        closes = (
            s.count(")") - s.count("(") + (1 if opens else 0)
        )  # a subshell's own ")" (not a $( … ))
        while closes > 0 and saved:
            here, closes = saved.pop(), closes - 1
    return False


#: One tool call, parsed once: ``(moment, cwd, name, args, segments, code)``.
Call = tuple


def _calls(records: Iterable[Mapping]) -> list[Call]:
    """A transcript's timed tool calls, each Bash command split once (:func:`_command_parts`)."""
    out = []
    for r in records:
        moment = _moment(r.get("timestamp"))
        if moment is None:
            continue
        for cwd, name, args in tool_uses([r]):
            segments, code = (
                _command_parts(str(args.get("command", "")))
                if name == "Bash"
                else ([], [])
            )
            out.append((moment, cwd, name, args, segments, code))
    return out


def _used_after(
    handles: Mapping,
    calls: Iterable[Call],
    closed_at: datetime,
    *,
    repo: str | None = None,
) -> bool:
    """Whether a call made after ``closed_at`` (its own time) uses one of ``handles``. A namespaced Skill
    call (``plugin:name``) counts only when the namespace is ``repo``."""
    words = handles.get("words") or ()
    for moment, cwd, name, args, segments, code in calls:
        if moment <= closed_at:
            continue
        if name == "Skill":
            space, _, skill = str(args.get("skill", "")).rpartition(":")
            if skill in handles["skills"] and (not space or space == repo):
                return True
            continue
        if any(
            skill in handles["skills"]
            and (
                _installed_skill_path(_go(_posix(cwd or "/"), path))
                or _in_repo(str(_go(_posix(cwd or "/"), path)), repo)
            )
            for path, skill in _skill_paths_read(name, args)
        ):
            return True  # its SKILL.md opened, through its repository or an installed skills folder
        command = str(args.get("command", "")).replace("-", "_")
        if name != "Bash" or (
            words and not any(w.replace("-", "_") in command for w in words)
        ):
            continue  # a cheap look first: none of the handles' names is in the command
        if any(_runs(h, segments, cwd, repo) for h in handles["commands"]):
            return True
        if any(p.search(s) for s in [*segments, *code] for p in handles["imports"]):
            return True
    return False


def _repo_name(url: str | None) -> str | None:
    found = re.search(r"github\.com/[^/]+/([^/]+)/issues/", str(url or ""))
    return found.group(1) if found else None


def _traced(added: Iterable[str]) -> list[str]:
    """The added files a component is traced by: a script, a skill, a module (not a README or a test)."""
    return [
        a
        for a in added
        if a
        and any(component_handles([a])[k] for k in ("commands", "imports", "skills"))
    ]


def _built_it(
    calls: Iterable[Call], traced: list[str], closed_at: datetime, repo: str | None
) -> bool:
    """Whether a session wrote, before the close, one of the ``traced`` files (:func:`_traced`) in a checkout
    of the component's repository: the session that built it. Files written through Bash or by a subagent
    are not seen."""
    for moment, _, name, args, _, _ in calls:
        if moment > closed_at or name not in EDIT_TOOLS:
            continue
        path = str(args.get("file_path") or args.get("notebook_path") or "")
        if _in_repo(path, repo) and any(
            path == a or path.endswith("/" + a) for a in traced
        ):
            return True
    return False


def components_reused(
    *,
    days: float,
    now: datetime,
    sessions: Iterable[Session] | Callable[[], Iterable[Session]],
    closed: Callable[..., list[dict]] = gh_closed_components,
    builder_span: timedelta = BUILDER_SPAN,
    min_traceable: int = MIN_TRACEABLE,
) -> dict:
    """Beside number 4: of the ``Component:`` issues closed as completed between ``days`` and
    :data:`RECURRENCE_AFTER_DAYS` ago, how many a later session used: a tool call made after the close, in
    a session (with its subagents) ran or imported what the closing pull request added, or loaded the skill
    it added (:func:`component_handles`; a script only from its own repository, a SKILL.md only through it or
    an installed skills folder, and only read; read from Bash commands, Skill calls and SKILL.md reads in the
    transcripts of the homes read). The session that wrote the component's files before the close built it:
    its calls count only from ``builder_span`` after the close. ``sessions`` may be a function of no argument, called only when
    some component closed.

    A component counts as unused only when all it added is used by commands or skill loads (scripts,
    skills, no module) and no call used it. So an unused one may have been used where the look does not
    read. The rest cannot be told: closed by a commit or by hand, adding nothing a command names, or adding
    a module no command showed in use (its imports are written in files, which are not read). Each
    traceable component carries ``days_since_close``, and ``untraced`` lists the others.

    ``ratio`` is ``reused / traceable``, ``None`` under ``min_traceable`` of them, and ``traced_share`` is
    ``traceable / closed_completed``. The ratio can read high: a component that adds a module is traceable only
    once a use was seen, so an unused one lowers ``traced_share`` and not the ratio.
    """
    since = (now - timedelta(days=days)).date().isoformat()
    until = (now - timedelta(days=RECURRENCE_AFTER_DAYS)).date().isoformat()
    listed = closed(since=since, until=until)
    if callable(
        sessions
    ):  # read only when something closed (a home's subagents are many)
        sessions = sessions() if listed else []
    parsed = [
        _calls(records) for _, records in sessions
    ]  # once, whatever the number of components
    truncated = bool(getattr(listed, "truncated", False))
    components, untraced = [], []
    editors = [any(call[2] in EDIT_TOOLS for call in calls) for calls in parsed]
    for c in listed:
        added = c.get("added") or []
        handles = component_handles(added)
        traced_files = _traced(added)
        closed_at = _moment(c.get("closed_at"))
        repo = _repo_name(c.get("url"))
        traceable = bool(handles["commands"] or handles["skills"] or handles["imports"])
        used = (
            traceable
            and closed_at is not None
            and any(
                _used_after(
                    handles,
                    calls,
                    closed_at + builder_span if built else closed_at,
                    repo=repo,
                )
                for calls, edits in zip(parsed, editors)
                for built in [edits and _built_it(calls, traced_files, closed_at, repo)]
            )
        )
        only_commands = (
            bool(handles["commands"] or handles["skills"]) and not handles["imports"]
        )
        if closed_at is None or not (used or only_commands):
            untraced.append(c.get("url"))
            continue
        components.append(
            {
                "url": c.get("url"),
                "reused": used,
                "days_since_close": (now - closed_at).days,
            }
        )
    reused = sum(1 for c in components if c["reused"])
    n_closed = len(components) + len(untraced)
    out = {
        "closed_completed": n_closed,
        "traceable": len(components),
        "reused": reused,
        "cannot_tell": len(untraced),
        "traced_share": _ratio(len(components), n_closed),
        "ratio": (
            _ratio(reused, len(components))
            if len(components) >= min_traceable
            else None
        ),
        "min_traceable": min_traceable,
        "window": [since, until],
        "components": components,
        "untraced": untraced,
    }
    if truncated:
        out["truncated"] = True
    return out


# --- the look -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Number:
    """One of the five: where its value is in the result, which way is better, and the change it suggests."""

    key: str
    label: str
    field: str
    better: str  # 'higher' or 'lower'
    target: str  # one target condition, as a sentence with {value}


NUMBERS = (
    Number("search_before_write", "Search before write (new source files)", "ratio", "higher",
           "Raise the share of new source files written after a search from {value} (a rung-2 hook line at the first Write of a new source file, per setup-self-improvement section 1)."),
    Number("skill_use", "Installed skills used", "used_share", "higher",
           "Raise the share of installed skills a session used from {value}: make the unused ones name-only or retire them, rather than lengthen their descriptions."),
    Number("claude_md_before_edit", "Package CLAUDE.md loaded before edit", "ratio", "higher",
           "Raise the share of edited packages whose CLAUDE.md was loaded first from {value} (a hook line naming the package's CLAUDE.md at the first edit outside the cwd)."),
    Number("component_issues", "Component issues resolved (a week old or more)", "resolved_share", "higher",
           "Raise the share of component issues resolved from {value}: build, merge or close with a reason the oldest open ones before new ad hoc code is filed."),
    Number("corrections_held", "Corrections that held (folders not corrected again after a write-back)", "ratio", "higher",
           "Raise the share of folders not corrected again from {value}: read what came again in the others (`astern corrections` groups it by subject) and move each rule that had to be given twice up a rung, a check or a hook instead of a sentence."),
)  # fmt: skip


@dataclass(frozen=True)
class Guard:
    """The figure that catches one number being gamed: where it is in the result, which way is healthy."""

    number: str  # the Number.key it guards
    key: str
    label: str
    field: str
    better: str  # 'higher', 'lower' or 'stable'
    gamed_by: str  # how the number is gamed, so the reader knows what a bad guard means


GUARDS = (
    Guard("search_before_write", "local_only_share", "New source files whose only prior search was local",
          "local_share", "lower", "a token grep before every Write is not a look at what the fleet has"),
    Guard("skill_use", "skills_installed_change", "Change in installed skills since last time (same homes)",
          "installed_change", "stable", "skills deleted unread (a drop) raise the share without retiring anything on purpose"),
    Guard("claude_md_before_edit", "packages_edited", "Packages edited in the window (sample size)",
          "packages_edited", "higher", "a ratio over very few packages swings on one session; it cannot see a token read"),
    Guard("component_issues", "component_issues_per_week", "Component issues filed per week",
          "per_week", "stable", "fewer gaps reported, or issues closed with nothing built (see the components reused)"),
    Guard("corrections_held", "corrections", "Corrections written back",
          "ratio", "higher", "corrections never written back: a folder without a write-back is not judged"),
)  # fmt: skip


def guard_values(result: Mapping, previous: Mapping | None = None) -> dict:
    """Each guard's value in ``result`` (``None`` when it cannot be computed), by guard key.

    ``local_only_share`` is the share of new source files written after a search that was not a
    fleet search (``local_first`` counts every search, ``searched_first`` the fleet ones). The
    installed-skills change is only compared with a previous run over the same homes.

    >>> r = {"homes": ["/h"], "search_before_write": {"new_source_files": 8, "searched_first": 3, "local_first": 5},
    ...      "skill_use": {"installed": 8}, "claude_md_before_edit": {"packages_edited": 4},
    ...      "component_issues": {"per_week": 3}, "corrections": {"ratio": 0.5}}
    >>> guard_values(r, {"homes": ["/h"], "skill_use": {"installed": 10}})
    {'local_only_share': 0.25, 'skills_installed_change': -2, 'packages_edited': 4, 'component_issues_per_week': 3, 'corrections': 0.5}
    >>> guard_values(r, {"homes": ["/other"], "skill_use": {"installed": 10}})["skills_installed_change"] is None
    True
    """
    sbw = result.get("search_before_write") or {}
    local_only = max(sbw.get("local_first", 0) - sbw.get("searched_first", 0), 0)
    prev = previous or {}
    before = (prev.get("skill_use") or {}).get("installed")
    now = (result.get("skill_use") or {}).get("installed")
    same_homes = prev.get("homes") == result.get("homes")
    return {
        "local_only_share": _ratio(local_only, sbw.get("new_source_files", 0)),
        "skills_installed_change": (
            now - before
            if same_homes and before is not None and now is not None
            else None
        ),
        "packages_edited": (result.get("claude_md_before_edit") or {}).get(
            "packages_edited"
        ),
        "component_issues_per_week": (result.get("component_issues") or {}).get(
            "per_week"
        ),
        "corrections": (result.get("corrections") or {}).get("ratio"),
    }


def _value(result: Mapping, number: Number):
    return (result.get(number.key) or {}).get(number.field)


def _previous(history: Path, today: str) -> dict | None:
    if not history.is_dir():
        return None
    earlier = sorted(p for p in history.glob("*.json") if p.stem < today)
    for p in reversed(earlier):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


def propose(result: Mapping, previous: Mapping | None) -> dict:
    """One target condition: the number that got worse the most since last time. When none did,
    the weakest share, if ``previous`` holds no value of it (one counted on another basis,
    :func:`comparable`, or new), and with no history the weakest of all the shares: a share's
    weakness is its distance from its best value.

    >>> r = {"search_before_write": {"ratio": 0.9}, "corrections_held": {"ratio": 0.4}}
    >>> propose(r, None)["key"]
    'corrections_held'
    >>> propose(r, {"numbers": {"search_before_write": 1.0, "corrections_held": 0.4}})["key"]
    'search_before_write'
    >>> out = propose(r, {"numbers": {"search_before_write": 0.9}})
    >>> out["key"], out["text"].startswith("No number that can be compared got worse.")
    ('corrections_held', True)
    """
    scored, uncompared, weakest = [], [], 0.0
    for num in NUMBERS:
        value = _value(result, num)
        if value is None:
            continue
        sign = 1 if num.better == "higher" else -1
        distance = (1 - value) if sign > 0 else value
        if previous:
            before = (previous.get("numbers") or {}).get(num.key)
            if before is None:
                uncompared.append((distance, num, value))
                continue
            weakest = max(weakest, distance)
            scored.append((sign * (before - value), num, value))
        else:
            scored.append((distance, num, value))
    if not scored and not uncompared:
        return {"key": None, "text": "Nothing to compare yet: no number has a value."}
    score, num, value = max(scored, key=lambda t: t[0], default=(0, None, None))
    lead = ""
    if previous and score <= 0:
        score, num, value = max(uncompared, key=lambda t: t[0], default=(0, None, None))
        if score <= 0 or score < weakest:  # a share that did not move is weaker still
            return {
                "key": None,
                "text": "No number got worse since the last look: keep last week's change, or pick one yourself.",
            }
        lead = (
            "No number that can be compared got worse. The last look has no value to "
            "compare this one with, and it is the furthest from its best: "
        )
    return {
        "key": num.key,
        "label": num.label,
        "value": value,
        "text": lead + num.target.format(value=value),
    }


def weekly(
    *,
    days: float = DFLT_DAYS,
    home: str | None = None,
    homes: Iterable[str | os.PathLike] | str | None = None,
    sessions: Iterable[Session] | None = None,
    skills_dirs: Iterable[str | os.PathLike] | None = None,
    search: Callable[..., int] = gh_component_issues,
    closed_components: Callable[..., list[dict]] | None = None,
    events: Iterable[Mapping] | None = None,
    history: str | os.PathLike | None = None,
    save: bool = True,
    now: datetime | None = None,
) -> dict:
    """The five numbers over the last ``days``, last time's values, and one proposed change.

    Saves this run's numbers to ``history`` (``$OPSWARD_WEEKLY_DIR``, else
    ``~/.local/share/opsward/weekly``) as ``YYYY-MM-DD.json`` unless ``save=False``.

    Sessions a program started (:func:`is_headless`) are counted apart and left out of the numbers.

    ``homes`` reads several Claude homes at once (transcripts and skills of each; a session
    found in two is read once), ``"all"`` every home astern knows (:func:`all_homes`); ``home`` is the
    single-home form and ``homes`` wins. The reuse look also reads the homes' subagent transcripts.

    ``closed_components`` is the source of :func:`components_reused`. Left out, it is
    :func:`gh_closed_components` when ``search`` is the ``gh`` one too, and nothing otherwise: a caller
    that replaced the GitHub source is never sent to ``gh`` behind its back.
    """
    now = now or datetime.now(timezone.utc)
    homes_note = None
    if isinstance(homes, str) and homes == "all":
        try:
            homes = all_homes()
        except RuntimeError as e:
            homes, homes_note = None, str(e)[:300]
        if not homes:
            homes_note = homes_note or "astern knows no Claude home"
            homes_note += f"; read {home or DFLT_CLAUDE_HOME} only"
    elif isinstance(homes, (str, os.PathLike)):
        homes = [homes] if str(homes) else None
    claude_homes = [Path(h).expanduser() for h in (homes or [home or DFLT_CLAUDE_HOME])]
    read_subagents = sessions is None
    if sessions is None:
        seen: set[str] = set()
        sessions = []
        for h in claude_homes:
            for sid, records in transcripts(h, days=days):
                if sid not in seen:
                    seen.add(sid)
                    sessions.append((sid, records))
    sessions = list(sessions)
    headless = {sid for sid, records in sessions if is_headless(records)}
    if headless:  # counted, and left out of every number
        sessions = [s for s in sessions if s[0] not in headless]
    skills_dirs = (
        list(skills_dirs)
        if skills_dirs is not None
        else [h / "skills" for h in claude_homes]
    )
    result: dict = {
        "window_days": days,
        "homes": [str(h) for h in claude_homes],
        **({"homes_error": homes_note} if homes_note else {}),
        "at": now.isoformat(timespec="seconds"),
        "sessions": len(sessions),
        "headless_sessions": len(headless),
        "search_before_write": search_before_write(sessions),
        "skill_use": skill_use(sessions, installed=installed_skills(skills_dirs)),
        "claude_md_before_edit": claude_md_before_edit(sessions),
    }
    try:
        result["component_issues"] = component_issues(days=days, now=now, search=search)
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as e:
        result["component_issues"] = {"error": str(e)[:300]}
    all_events = [
        e
        for e in (read_events() if events is None else events)
        if e.get("session") not in headless
    ]
    result["corrections"] = corrections(all_events, days=days, now=now)
    result["corrections_held"] = corrections_held(
        all_events, days=days, now=now, opened=opened_at(sessions)
    )
    try:
        result["component_issues_acted_on"] = component_issues_acted_on(
            days=days, now=now, search=search
        )
    except TypeError:
        result["component_issues_acted_on"] = {
            "error": "the search seam takes no state/until: it cannot count closed issues"
        }
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as e:
        result["component_issues_acted_on"] = {"error": str(e)[:300]}
    result["component_issues"]["resolved_share"] = result[
        "component_issues_acted_on"
    ].get("ratio")
    result["numbers"] = {num.key: _value(result, num) for num in NUMBERS}
    if closed_components is None and search is gh_component_issues:
        closed_components = gh_closed_components
    if (
        closed_components is None
    ):  # a search wrapped in partial() is "replaced" too: pass closed_components then
        result["components_reused"] = {
            "error": "no source of closed components (the GitHub search was replaced)"
        }
    else:
        try:
            with_subagents = (
                (
                    lambda: _with_subagents(
                        sessions,
                        (
                            s
                            for h in claude_homes
                            for s in subagent_transcripts(h, days=days)
                        ),
                    )
                )
                if read_subagents
                else sessions
            )
            result["components_reused"] = components_reused(
                days=days, now=now, sessions=with_subagents, closed=closed_components
            )
        except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as e:
            result["components_reused"] = {"error": str(e)[:300]}
    folder = Path(
        history or os.environ.get(HISTORY_ENVVAR) or DFLT_HISTORY
    ).expanduser()
    today = now.date().isoformat()
    stored = _previous(folder, today)
    previous = comparable(stored, result)
    if stored and _has_corrections(stored):
        # say on the page when last week's ratio was left out for its basis
        result["corrections"]["compared"] = _has_corrections(previous)
    result["previous"] = (
        {
            "at": previous.get("at"),
            "numbers": previous.get("numbers"),
            "guards": previous.get("guards"),
        }
        if previous
        else None
    )
    result["guards"] = guard_values(result, previous)
    result["proposal"] = propose(result, previous)
    if save:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{today}.json").write_text(
            json.dumps(result, indent=1), encoding="utf-8"
        )
    return result


def _not_counted(label: str, key: str) -> str:
    """The page's line for a count that failed; the reason is in the result."""
    return (
        f"{label}: not counted; the JSON result says why, under `{key}.error` "
        "(`opsward weekly --format json` counts again)."
    )


def _reuse_line(reuse: Mapping) -> str:
    """What the page says of :func:`components_reused`. It names no issue: the page is also posted
    in an issue that may be public (:mod:`opsward.scheduled`), and an issue may be of a private repository."""
    n, traceable, reused = (
        reuse[k] for k in ("closed_completed", "traceable", "reused")
    )
    window = (
        f"closed as completed between {reuse['window'][0]} and {reuse['window'][1]}"
    )
    cut = (
        " The list was cut short: some issues or files were not read."
        if reuse.get("truncated")
        else ""
    )
    if not n:
        return f"Components reused: no component issue was {window}.{cut}"
    line = f"Components reused: of {n} component issues {window}, "
    if traceable:
        ratio = (
            f"no ratio under {reuse['min_traceable']} of them"
            if reuse["ratio"] is None
            else f"a ratio of {reuse['ratio']:g}"
        )
        if reuse["ratio"] is not None and reuse["cannot_tell"]:
            ratio += ", which can read high: a module is left out until a use was seen"
        line += (
            f"a later use could be checked for {traceable}, and {reused} of these {traceable} were used "
            f"afterwards, by another session or by their own more than a day later ({ratio}). A use is a script run from its own "
            "repository, a module imported in a command, or a skill loaded; an unused one may have been used where "
            "this look does not read (another home: the Python call weekly(homes='all') reads every one astern knows)."
        )
    else:
        line += "a later use could be checked for none, so their reuse is not known."
    if reuse["cannot_tell"]:
        line += (
            f" {reuse['cannot_tell']} cannot be told (closed by a commit, nothing a command names, or a module no "
            "command showed in use: imports written into files are not read); `opsward weekly --format json` lists "
            "this machine's under `components_reused.untraced`. To settle one, search for what imports the module it added: a "
            "closing comment that names package and function makes that possible when no pull request closed it."
        )
    return line + cut


def render(result: Mapping) -> str:
    """The weekly look as a markdown page: the numbers, the change since last time, one proposal."""
    prev = ((result.get("previous") or {}).get("numbers")) or {}
    lines = [
        f"# Weekly look: the setup's five numbers (last {result['window_days']:g} days, {result['sessions']} sessions)",
        "",
    ]
    if result.get("homes_error"):
        lines += [f"Homes: not every home was read ({result['homes_error']}).", ""]
    lines += ["| # | Number | Now | Last time | Better |", "|---|---|---|---|---|"]
    for i, num in enumerate(NUMBERS, 1):
        now_v = result["numbers"].get(num.key)
        shown = "n/a" if now_v is None else f"{now_v:g}"
        before = prev.get(num.key)
        lines.append(
            f"| {i} | {num.label} | {shown} | {'' if before is None else f'{before:g}'} | {num.better} |"
        )
    guards = result.get("guards")
    if guards:
        before = ((result.get("previous") or {}).get("guards")) or {}
        lines += [
            "",
            "Each number next to what catches it being gamed (a number that improves while its guard worsens has not improved):",
            "",
            "| Number | Caught by | Now | Last time | Healthy | Gamed by |",
            "|---|---|---|---|---|---|",
        ]
        labels = {n.key: n.label for n in NUMBERS}
        for g in GUARDS:
            now_v, was = guards.get(g.key), before.get(g.key)
            lines.append(
                f"| {labels[g.number]} | {g.label} | {'n/a' if now_v is None else f'{now_v:g}'} | "
                f"{'' if was is None else f'{was:g}'} | {g.better} | {g.gamed_by} |"
            )
    skills = result["skill_use"]
    if skills["never_invoked"]:
        listed = ", ".join(skills["never_invoked"][:20])
        more = (
            f" and {len(skills['never_invoked']) - 20} more"
            if len(skills["never_invoked"]) > 20
            else ""
        )
        lines += [
            "",
            f"Never loaded, by the Skill tool or by reading SKILL.md ({len(skills['never_invoked'])} of {skills['installed']}): {listed}{more}.",
        ]
    if "error" in result["component_issues"]:
        lines += [
            "",
            _not_counted("Component issues", "component_issues"),
        ]
    reuse = result.get("components_reused") or {}
    if "error" in reuse:
        lines += ["", _not_counted("Components reused", "components_reused")]
    elif reuse:
        lines += ["", _reuse_line(reuse)]
    c = result["corrections"]
    notes = [
        f"{label}: {c[key]}"
        for key, label in (
            ("weak", "weak prompts, not counted"),
            (
                "unknown_strength",
                "prompts that did not arm the Stop check, or with a strength the hook does not write, not counted",
            ),
            ("unrated", "prompts logged before the hook rated strength, counted"),
            ("surplus", "write-backs beyond the triggers"),
        )
        if c.get(key)
    ]
    lines += [
        "",
        f"Corrections: {c['triggers']} triggers, {c['writebacks']} written back, {c['stop_blocks']} stop blocks"
        + (f" ({'; '.join(notes)})." if notes else ".")
        + (
            " Unrated prompts may include weak ones, so this ratio is approximate (it can only read low)"
            " and is compared with no other week's."
            if c.get("basis") == MIXED_BASIS
            else (
                " Last week's ratio was counted on another basis, so it is not compared with this one."
                if c.get("compared") is False
                else ""
            )
        )
        + (
            " The log holds no trigger in this window: check that the fix-at-source hook is"
            " installed and writes the log this page reads."
            if not any(
                c.get(k)
                for k in (
                    "triggers",
                    "weak",
                    "unknown_strength",
                    "writebacks",
                    "stop_blocks",
                )
            )
            else ""
        ),
    ]
    held = result.get("corrections_held")
    if held:
        unsure = held["corrected_again"] - held["again_for_certain"]
        lines += [
            "",
            f"Corrected again: {held['corrected_again']} of the {held['folders_with_writeback']} folders with a "
            f"write-back {RECURRENCE_AFTER_DAYS} days old or more"
            + (
                f" ({unsure} only by unrated prompts, which may be weak)"
                if unsure
                else ""
            )
            + ". It may have been about another rule: read them before acting."
            + (
                f" Prompts after a write-back that only opened a session, left out: {held['opening_prompts']}."
                if held["opening_prompts"]
                else ""
            ),
        ]
    lines += ["", "## One proposed target condition", "", result["proposal"]["text"], "",
              "The change is yours to pick: make one, at the highest rung of the mechanism ladder that fits, and measure it next week."]  # fmt: skip
    return "\n".join(lines) + "\n"
