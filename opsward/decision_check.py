r"""Are a repository's decision records linked soundly? A pass-or-fail check for CI.

``opsward decision check`` reads the tracked files and reports, with file and line:

- **two records with one id** in one folder;
- **a supersession told on one side only**: "Superseded by 0012" where 0012 does not exist or
  does not name the old record, and "Supersedes 0007" where 0007 does not name the new one;
- **a link that leads nowhere**: a Markdown link from a record to another file, or to a record
  from any document, and a record's path in code or config that is gone from its folder.

A red build costs more than a missed hint, so what may be right is a **note**, printed and never
failing: a path or an id (``ADR-0042``) that this repository does not have and another one may,
and any path in a test, where it is usually made up.
Folders named ``decisions``,
``adr`` or ``adrs`` are read, with ids of three or four digits (``0007-x.md``, ``ADR-007-x.md``).
A line marked ``opsward: ignore-path`` is not checked, nor is a fenced block.

:func:`opsward.decisions.check_decisions` is the wider, heuristic look that ``maintain`` takes
(paths in prose, a missing status); this one is the subset a build may fail on.
"""

from __future__ import annotations

import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable, Mapping, Optional

from opsward.util import IGNORE_PATH_MARKER, checked_lines, read_text_safe

#: Folder names that hold decision records.
FOLDERS = ("decisions", "adr", "adrs")
#: Files read for references to a record. Anything else is data or binary.
READ_SUFFIXES = frozenset(
    ".md .py .pyi .js .mjs .cjs .ts .tsx .jsx .sh .toml .yml .yaml .css .html .rs .go".split()
)
#: A larger file is generated or data; reading it buys nothing.
MAX_BYTES = 1_000_000

_RECORD = re.compile(r"^(?:adr[-_]?)?(?!\d{4}-\d\d-\d\d)(\d{3,4})[-_][^/]*\.md$", re.I)
_RECORD_PATH = re.compile(
    r"(?<![\w./@$~-])((?:[\w.@-]+/)*(?:%s)/(?:adr[-_]?)?\d{3,4}[-_][\w.-]*?\.md)\b"
    % "|".join(FOLDERS),
    re.I,
)
_BARE_ID = re.compile(r"\bADR[-\s]?(\d{3,4})\b")
_LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")
_CODE_SPAN = re.compile(r"`[^`\n]*`")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
#: "Superseded by [0012](0012-x.md)", "superseded in part by ADR-012", "Supersedes 0007".
_SUPERSESSION = re.compile(
    r"\b(superseded(?:\s+in\s+part)?\s+by|supersedes(?:\s+(?:in\s+part|parts?\s+of))?)"
    r"\s*:?\s*[*_]*\s*\[?(?:ADR[-\s]?)?(\d{3,4})\b(?![-\s]\d)",
    re.I,
)
#: Where a record says what it is: the status part, not the discussion further down.
_HEAD_LINES = 30


@dataclass(frozen=True)
class Finding:
    """One broken link: where, what, and whether a build should fail on it."""

    path: str
    line: int
    problem: str
    fails: bool = True

    def __str__(self) -> str:
        kind = "" if self.fails else "note: "
        return f"{self.path}:{self.line}: {kind}{self.problem}"


def tracked_files(root: Path) -> list[str]:
    """The files git tracks under *root*, as posix paths relative to it."""
    done = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True
    )
    return [p for p in done.stdout.decode("utf-8", "replace").split("\0") if p]


def record_id(path: str) -> Optional[str]:
    """The id of the decision record at *path*, without leading zeros; ``None`` for any other file.

    >>> record_id("docs/adr/007-the-seams.md"), record_id("misc/docs/decisions/0012-x.md")
    ('7', '12')
    >>> record_id("docs/adr/0000-template.md"), record_id("notes/0007-x.md"), record_id("adr/2026-12-28-x.md")
    (None, None, None)
    """
    p = PurePosixPath(path)
    m = _RECORD.match(p.name)
    if not m or p.parent.name.lower() not in FOLDERS or "template" in p.name.lower():
        return None
    return _bare(m.group(1))


def _bare(digits: str) -> str:
    return digits.lstrip("0") or "0"


def _lines(text: str) -> Iterable[tuple[int, str]]:
    """Numbered lines outside fenced blocks and not under an ignore-path marker."""
    fence = ""
    ignored = IGNORE_PATH_MARKER in text
    kept = set(checked_lines(text).split("\n")) if ignored else ()
    for number, line in enumerate(text.splitlines(), 1):
        mark = _FENCE.match(line)
        if mark and (not fence or mark.group(1).startswith(fence)):
            fence = "" if fence else mark.group(1)
            continue
        if not fence and (not ignored or line in kept):
            yield number, line


def _exists(target: str, *, source: str, names: frozenset[str], root: Path) -> bool:
    """Is *target* a file or folder, read from *source*'s folder or from the root?"""
    if target in names:
        return True
    return any((base / target).exists() for base in (root, (root / source).parent))


def check_texts(
    texts: Mapping[str, str], *, names: Iterable[str], root: Path
) -> list[Finding]:
    """The findings for *texts* (path to content), given every tracked file in *names*."""
    names = frozenset(names)
    records: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for name in sorted(names):
        if (rid := record_id(name)) is not None:
            records[PurePosixPath(name).parent.as_posix()][rid].append(name)
    if not records:
        return []
    out = []
    for by_id in records.values():
        for rid, paths in by_id.items():
            for extra in paths[1:]:
                out.append(
                    Finding(extra, 1, f"id {rid} is already taken by {paths[0]}")
                )
    every_id = {rid for by_id in records.values() for rid in by_id}
    for path, text in texts.items():
        rid = record_id(path)
        siblings = records.get(PurePosixPath(path).parent.as_posix(), {})
        for number, line in _lines(text):
            if rid is not None and number <= _HEAD_LINES:
                out += _supersession(path, number, line, rid, siblings, texts)
            linked = set()
            if path.endswith(".md"):
                for target in _LINK.findall(_CODE_SPAN.sub("", line)):
                    linked.add(target)
                    if "://" in target or target.startswith(("mailto:", "/")):
                        continue
                    if rid is None and not _RECORD_PATH.fullmatch(target.lstrip("./")):
                        continue
                    if not _exists(target, source=path, names=names, root=root):
                        out.append(
                            Finding(
                                path, number, f"links to {target}, which does not exist"
                            )
                        )
            if rid is not None:
                continue
            for m in _RECORD_PATH.finditer(line):
                named = m.group(1)
                if "template" in named.lower() or any(named in t for t in linked):
                    continue
                if _exists(named, source=path, names=names, root=root):
                    continue
                ours = PurePosixPath(named).parent.as_posix() in records
                out.append(
                    Finding(
                        path,
                        number,
                        f"names the record {named}, which does not exist"
                        + ("" if ours else " here (another repository's?)"),
                        fails=ours and not path.endswith(".md") and not _is_test(path),
                    )
                )
            if path.endswith(".md"):
                continue
            for m in _BARE_ID.finditer(line):
                if _bare(m.group(1)) not in every_id:
                    out.append(
                        Finding(
                            path,
                            number,
                            f"names {m.group(0)}, and there is no such record here (another repository's?)",
                            fails=False,
                        )
                    )
    return out


def _supersession(
    path: str,
    number: int,
    line: str,
    rid: str,
    siblings: Mapping[str, list[str]],
    texts: Mapping[str, str],
) -> Iterable[Finding]:
    for m in _SUPERSESSION.finditer(line):
        other = _bare(m.group(2))
        if other not in siblings:
            yield Finding(
                path,
                number,
                f'says "{m.group(0).strip()}", and there is no such record here',
            )
        elif other != rid and not any(
            _names(texts.get(p, ""), rid) for p in siblings[other]
        ):
            yield Finding(
                path,
                number,
                f'says "{m.group(0).strip()}", and {siblings[other][0]} does not name {rid} back',
            )


def _is_test(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return bool({"test", "tests", "__tests__", "fixtures"} & set(parts[:-1])) or (
        parts[-1].startswith("test_") or ".test." in parts[-1]
    )


def _names(text: str, rid: str) -> bool:
    """Does *text* name the record *rid*, as ``0007``, ``ADR-7`` or the start of its file name?"""
    return bool(
        re.search(rf"(?:\b0+|ADR[-\s]?0*){rid}(?!\d)|\b{rid}[-_]\w", text, re.I)
    )


def check(root: Path) -> list[Finding]:
    """The findings for the repository at *root*, by path and line."""
    root = Path(root)
    names = tracked_files(root)
    texts = {}
    for name in names:
        p = root / name
        if p.suffix.lower() not in READ_SUFFIXES or p.is_symlink() or not p.is_file():
            continue
        if p.stat().st_size <= MAX_BYTES:
            texts[name] = read_text_safe(p)
    return sorted(
        check_texts(texts, names=names, root=root), key=lambda f: (f.path, f.line)
    )
