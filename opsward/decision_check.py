r"""Are a repository's decision records linked soundly? A pass-or-fail check for CI.

``opsward decision check`` reads the tracked files and fails on, with file and line:

- **two records with one id** in one folder;
- **a supersession told on one side only**: 0007 says "Superseded by [0012](0012-x.md)", or
  its status is "Superseded by ADR-0012", and 0012 does not name 0007 (and the same for
  "Supersedes");
- **a link that leads nowhere**: an inline Markdown link to a file, in a record, or to a
  record, in any document; and a record's path in code that git's history shows was once here.

A build that fails for nothing costs more than a missed hint, so a finding fails only when the
repository itself proves it. What another repository may explain is a **note**, printed and never
failing: a record's path or an id (``ADR-0042``) in code that was never here. Not looked at:
reference-style links, link targets without a file extension, outside the repository, in a
submodule or ignored by git, fenced blocks, tests, and lines marked ``opsward: ignore-path``.

Records are the files of folders named ``decisions``, ``adr`` or ``adrs`` with an id of three or
four digits (``0007-x.md``, ``ADR-007-x.md``). :func:`opsward.decisions.check_decisions` is the
wider, heuristic look that ``maintain`` takes.
"""

from __future__ import annotations

import posixpath
import re
import subprocess
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from opsward.util import numbered_checked_lines

#: Folder names that hold decision records.
FOLDERS = ("decisions", "adr", "adrs")
#: Folders whose records and references are examples, not the repository's own.
EXAMPLE_FOLDERS = frozenset(
    "test tests __tests__ fixtures testdata examples templates".split()
)
#: Files read for references to a record. Anything else is data or binary.
CODE_SUFFIXES = frozenset(
    ".py .pyi .js .mjs .cjs .ts .tsx .jsx .sh .toml .yml .yaml .css .html .rs .go".split()
)
#: A larger file, or a longer line, is generated or data; reading it buys nothing.
MAX_BYTES = 1_000_000
MAX_LINE = 4_000
#: Where a record says what it is: the status part, not the discussion further down.
HEAD_LINES = 30

# An id of four digits that reads as a year is a date, not an id.
_RECORD = re.compile(r"^(?:adr[-_]?)?(?!(?:19|20)\d\d)(\d{3,4})[-_]([^/]*)\.md$", re.I)
_RECORD_PATH = re.compile(
    r"(?<![\w./@$~:-])((?:[\w.@-]{1,100}/){0,12}(?:%s)/(?:adr[-_]?)?\d{3,4}[-_][\w.-]{0,200}?\.md)\b"
    % "|".join(FOLDERS),
    re.I,
)
_BARE_ID = re.compile(r"\bADR[-\s]?(\d{3,4})\b")
_LINK = (
    r"(?<!\\)\]\([ \t]?(?:<([^<>\n]{1,500})>|([^\s()<>]{1,500}(?:\([^\s()<>]{0,100}\)[^\s()<>]{0,100})?))"
    r"(?:[ \t]{1,3}[\"'(][^\n]{0,300}?[\"')])?[ \t]?\)"
)
_ANY_LINK = re.compile(_LINK)
_PHRASE = (
    r"\b(?:superseded(?:[-_ ]in[-_ ]part)?[-_ ]by|supersedes(?:[-_ ]in[-_ ]part)?)\b"
)
_LINKED = re.compile(
    _PHRASE + r"[\s:*_]{0,6}(?:ADR[-\s]?)?\[[^\[\]\n]{0,200}" + _LINK, re.I
)
#: Without a link the words must be the status itself, and the number look like an id.
_STATED = re.compile(
    r"^[\s>*_-]{0,6}(?:status[\s:*_]{1,6})?"
    + _PHRASE
    + r"[\s:*_\"']{0,6}(?:ADR[-\s]?(\d{1,4})|(0\d{2,3}))\b(?![-./]\d)",
    re.I,
)
_UNSAID = re.compile(
    r"\b(?:not|never|if|when|unless|until|may be|would be)\s{1,3}$", re.I
)
_CODE_SPAN = re.compile(r"(`{2,3})[^\n]{1,400}?\1|`[^`\n]{1,400}(?:\n[^`\n]{1,400})?`")
_FENCE = re.compile(r"^[\s>]*(?:[-*+]\s+|\d{1,3}[.)]\s+)?(`{3,}|~{3,})(.*)$")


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


def record_id(path: str) -> str | None:
    """The id of the decision record at *path*, without leading zeros; ``None`` for any other file.

    >>> record_id("docs/adr/007-the-seams.md"), record_id("misc/docs/decisions/0012-x.md")
    ('7', '12')
    >>> record_id("docs/adr/0000-template.md"), record_id("notes/0007-x.md"), record_id("adr/2026-12-28-x.md")
    (None, None, None)
    """
    p = PurePosixPath(path)
    m = _RECORD.match(p.name)
    if not m or p.parent.name.lower() not in FOLDERS or _is_example(path):
        return None
    return None if "template" in p.name.lower() else _bare(m.group(1))


def _bare(digits: str) -> str:
    return digits.lstrip("0") or "0"


def _is_example(path: str) -> bool:
    *folders, name = PurePosixPath(path).parts
    return bool(EXAMPLE_FOLDERS & {f.lower() for f in folders}) or bool(
        re.match(r"test_|conftest\.|.*(?:_test|\.test|\.spec)\.\w+$", name)
    )


# --- the lines that count -----------------------------------------------------------------------


def _without_comments(text: str) -> str:
    r"""*text* with every closed HTML comment blanked, its line breaks kept; linear in the text.

    >>> _without_comments("a<!-- b\nc -->d <!-- open")
    'a\nd <!-- open'
    """
    out, at = [], 0
    while (start := text.find("<!--", at)) >= 0 and (
        end := text.find("-->", start)
    ) >= 0:
        out += text[at:start], "\n" * text.count("\n", start, end)
        at = end + len("-->")
    return "".join([*out, text[at:]])


def _markdown_lines(text: str) -> Iterator[tuple[int, str]]:
    """Numbered lines of prose: no comment, code span, fenced block or ignored line."""
    kept = {number for number, _ in numbered_checked_lines(text)}

    def blank(m: re.Match) -> str:  # same number of lines, nothing on them
        return "\n" * m.group().count("\n")

    fence, prose, after_blank = "", [], True
    for line in _without_comments(text).split("\n"):
        mark = _FENCE.match(line) if len(line) <= MAX_LINE else None
        if fence:
            if mark and mark.group(1).startswith(fence) and not mark.group(2).strip():
                fence = ""
            line = ""
        elif mark and "`" not in mark.group(2):
            fence, line = mark.group(1), ""
        elif after_blank and re.match(r" {4}|\t", line):
            # indented code (or a list's second paragraph: a miss, not an error)
            prose.append("")
            continue
        after_blank = not line.strip()
        prose.append(line if len(line) <= MAX_LINE else "")
    for number, line in enumerate(
        _CODE_SPAN.sub(blank, "\n".join(prose)).split("\n"), 1
    ):
        if line and number in kept:
            yield number, line


def _code_lines(text: str) -> Iterator[tuple[int, str]]:
    return (
        (n, line) for n, line in numbered_checked_lines(text) if len(line) <= MAX_LINE
    )


# --- the checks ---------------------------------------------------------------------------------


def _nothing(path: str) -> bool:
    return False


class _Checker:
    def __init__(self, texts, names, *, was_here, is_ignored):
        self.texts, self.names = texts, frozenset(names)
        self.was_here, self.is_ignored = was_here, is_ignored
        self.folders = {
            parent.as_posix() for n in self.names for parent in PurePosixPath(n).parents
        }
        self.records = defaultdict(lambda: defaultdict(list))
        for name in sorted(self.names):
            if (rid := record_id(name)) is not None:
                self.records[posixpath.dirname(name)][rid].append(name)
        self.ids = {rid for by_id in self.records.values() for rid in by_id}

    def run(self) -> Iterator[Finding]:
        if not self.records:
            return
        yield from self.duplicates()
        for path, text in self.texts.items():
            if path.endswith(".md"):
                yield from self.document(path, text)
            elif not _is_example(path):
                yield from self.code(path, text)

    def duplicates(self) -> Iterator[Finding]:
        for by_id in self.records.values():
            for rid, paths in by_id.items():
                # its translation or its appendix (a longer name) is not a second record
                first, *others = sorted(
                    (_slug(p), p) for p in paths if p in self.texts
                ) or [("", "")]
                for slug, path in others:
                    if not slug.startswith(first[0]):
                        yield Finding(
                            path, 1, f"id {rid} is already taken by {first[1]}"
                        )

    def document(self, path: str, text: str) -> Iterator[Finding]:
        is_record = record_id(path) is not None
        for number, line in _markdown_lines(text):
            if is_record and number <= HEAD_LINES:
                yield from self.supersession(path, number, line)
            for m in _ANY_LINK.finditer(line):
                shown = m.group(1) or m.group(2)
                target = _local_file(path, shown)
                if target and (is_record or record_id(target) is not None):
                    if not self.exists(target):
                        yield Finding(
                            path, number, f"links to {shown}, which does not exist"
                        )

    def code(self, path: str, text: str) -> Iterator[Finding]:
        for number, line in _code_lines(text):
            for named in sorted({m.group(1) for m in _RECORD_PATH.finditer(line)}):
                here = [
                    posixpath.normpath(posixpath.join(d, named)) for d in _above(path)
                ]
                if "template" in named.lower() or any(map(self.exists, here)):
                    continue
                gone = any(map(self.was_here, here))
                yield Finding(
                    path,
                    number,
                    f"names the record {named}, which "
                    + ("is gone" if gone else "is not here (another repository's?)"),
                    fails=gone,
                )
            for m in {m.group(): m for m in _BARE_ID.finditer(line)}.values():
                if _bare(m.group(1)) not in self.ids:
                    problem = f"names {m.group()}, and there is no such record here (another repository's?)"
                    yield Finding(path, number, problem, fails=False)

    def supersession(self, path: str, number: int, line: str) -> Iterator[Finding]:
        for m in _LINKED.finditer(line):
            other = _local_file(path, m.group(1) or m.group(2))
            if other and not _UNSAID.search(line[: m.start()][-20:]):
                yield from self.answered(path, number, other)
        if m := _STATED.match(line):
            siblings = self.records[posixpath.dirname(path)]
            for other in siblings.get(_bare(m.group(1) or m.group(2)), ())[:1]:
                yield from self.answered(path, number, other)

    def answered(self, path: str, number: int, other: str) -> Iterator[Finding]:
        """A finding when the record *other* was read and does not name *path*."""
        if other != path and record_id(other) is not None and other in self.texts:
            if not _names(self.texts[other], path):
                yield Finding(
                    path,
                    number,
                    f"tells of a supersession that {other} does not mention",
                )

    def exists(self, target: str) -> bool:
        """Is *target* here, or somewhere this check cannot see (a submodule, a built file)?"""
        if target in self.names or target in self.folders:
            return True
        if any(p.as_posix() in self.names for p in PurePosixPath(target).parents):
            return True  # below a submodule, which git lists as one name
        return self.is_ignored(target)


def _slug(path: str) -> str:
    return _RECORD.match(PurePosixPath(path).name).group(2).split(".")[0].lower()


def _above(path: str) -> list[str]:
    return [p.as_posix() for p in PurePosixPath(path).parents]


def _local_file(source: str, target: str) -> str | None:
    """The file of this repository a link points at, from its root; ``None`` for any other target.

    >>> _local_file("docs/adr/0001-a.md", "../my%20plan.md#why"), _local_file("a.md", "/docs/b.md")
    ('docs/my plan.md', 'docs/b.md')
    >>> [_local_file("a.md", t) for t in ("https://x.org/b.md", "tel:123", "../out.md", "#top", "issues/3")]
    [None, None, None, None, None]
    """
    target = unquote(re.split(r"[?#]", target, maxsplit=1)[0])
    if not re.search(r"\.[A-Za-z0-9]{1,8}$", target) or re.match(
        r"[\w+.-]*:|//|~|www\.|.*\\", target
    ):
        return None
    found = posixpath.normpath(posixpath.join(posixpath.dirname(source), target))
    found = posixpath.normpath(target.lstrip("/")) if target.startswith("/") else found
    return None if found.startswith("..") else found


def _names(text: str, path: str) -> bool:
    """Does *text* name the record at *path*: by file name, padded number, or "ADR 7"?"""
    name = PurePosixPath(path).name
    digits = _RECORD.match(name).group(1)
    return name in text or bool(
        re.search(
            rf"(?<![\w$]){digits}\b|\b(?:ADR|decision|record)s?\W{{0,3}}0*{_bare(digits)}\b",
            text,
            re.I,
        )
    )


def check_texts(
    texts: Mapping[str, str],
    *,
    names: Iterable[str],
    was_here: Callable[[str], bool] = _nothing,
    is_ignored: Callable[[str], bool] = _nothing,
) -> list[Finding]:
    """The findings for *texts* (path to content), given every tracked name.

    *was_here* says whether a path was ever tracked, *is_ignored* whether git ignores it.
    """
    checker = _Checker(texts, names, was_here=was_here, is_ignored=is_ignored)
    return sorted(set(checker.run()), key=lambda f: (f.path, f.line, f.problem))


# --- the repository -----------------------------------------------------------------------------


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True)


def check(root: Path) -> list[Finding]:
    """The findings for the git repository at *root*; ``ValueError`` when git cannot read it."""
    root = Path(root)
    listed = _git(root, "ls-files", "-z")
    if listed.returncode:
        raise ValueError(listed.stderr.decode("utf-8", "replace").strip())
    names = [n for n in listed.stdout.decode("utf-8", "replace").split("\0") if n]
    texts = {}
    for name in names:
        suffix = PurePosixPath(name).suffix.lower()
        path = root / name
        if suffix != ".md" and suffix not in CODE_SUFFIXES:
            continue
        try:
            if not path.is_symlink() and path.is_file():
                if path.stat().st_size <= MAX_BYTES:
                    texts[name] = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue  # not read, so nothing is said of it
    return check_texts(
        texts,
        names=names,
        was_here=lambda p: bool(
            _git(
                root,
                "--literal-pathspecs",
                "log",
                "--all",
                "-1",
                "--format=%h",
                "--",
                p,
            ).stdout.strip()
        ),
        is_ignored=lambda p: _git(root, "check-ignore", "-q", "--", p).returncode == 0,
    )
