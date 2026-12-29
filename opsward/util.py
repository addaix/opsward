"""Shared helpers for opsward."""

import json
import re
from pathlib import Path
from typing import Optional


def read_text_safe(path: Path) -> str:
    """Read a text file, returning '' if it doesn't exist or can't be decoded.

    >>> from pathlib import Path
    >>> read_text_safe(Path('/nonexistent/file.txt'))
    ''
    """
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def read_json_safe(path: Path) -> Optional[dict]:
    """Read a JSON file, returning None on any failure."""
    text = read_text_safe(path)
    if not text:
        return None
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None


def iter_subdirs(directory: Path):
    """Yield immediate subdirectories of *directory*, sorted by name."""
    if not directory.is_dir():
        return
    yield from sorted(
        (p for p in directory.iterdir() if p.is_dir()),
        key=lambda p: p.name,
    )


def iter_files(
    directory: Path,
    *,
    suffix: str = "",
    recursive: bool = False,
    _seen: set | None = None,
):
    """Yield files in *directory*, optionally filtered by suffix.

    ``recursive=True`` walks subdirectories too, depth-first in name order. Hidden
    folders are skipped (opsward's choice: ``.trash`` and the like are not agents),
    a folder already visited through a symlink is not re-entered, and a folder that
    cannot be read is skipped rather than raised.
    """
    if not directory.is_dir():
        return
    seen = _seen if _seen is not None else set()
    try:
        seen.add(directory.resolve())
        entries = sorted(directory.iterdir(), key=lambda p: p.name)
    except OSError:
        return
    for p in entries:
        if p.is_file() and (not suffix or p.suffix == suffix):
            yield p
        elif recursive and p.is_dir() and not p.name.startswith("."):
            try:
                real = p.resolve()
            except OSError:
                continue
            if real in seen:
                continue
            yield from iter_files(p, suffix=suffix, recursive=True, _seen=seen)


#: Put this on a line (as ``<!-- opsward: ignore-path -->`` or ``# opsward: ignore-path``)
#: and the paths on it are not checked; alone on its line, it covers the next line too.
IGNORE_PATH_MARKER = "opsward: ignore-path"

_PATH_PATTERN = re.compile(
    r"(?:^|[\s`(])(\./)?(\w[\w\-.]*/[\w\-./]+\.\w+)", re.MULTILINE
)


def checked_lines(content: str, *, marker: str = IGNORE_PATH_MARKER) -> str:
    """``content`` without the lines an ignore-path marker covers.

    A marker quoted in backticks (prose *about* the marker) is not a marker.

    >>> checked_lines("a/b.py\\nold/c.py <!-- opsward: ignore-path -->\\n# opsward: ignore-path\\ntmp/d.py\\ne/f.py")
    'a/b.py\\ne/f.py'
    >>> checked_lines("<!-- opsward: ignore-path -->\\n<!-- opsward: ignore-path -->\\nx/y.py\\nz/w.py")
    'z/w.py'
    >>> checked_lines("Use `<!-- opsward: ignore-path -->` on src/a.py")
    'Use `<!-- opsward: ignore-path -->` on src/a.py'
    """
    return "\n".join(line for _, line in numbered_checked_lines(content, marker=marker))


def numbered_checked_lines(content: str, *, marker: str = IGNORE_PATH_MARKER):
    """The lines :func:`checked_lines` keeps, each with its number from 1.

    >>> list(numbered_checked_lines("a\\nb  # opsward: ignore-path\\nc"))
    [(1, 'a'), (3, 'c')]
    """
    skip_next = False
    for number, line in enumerate(content.splitlines(), 1):
        unquoted = _BACKTICKED.sub("", line)
        if marker in unquoted:
            alone = bool(
                re.fullmatch(rf"\s*(<!--|#)?\s*{re.escape(marker)}\s*(-->)?\s*", line)
            )
            skip_next = (
                alone  # a marker alone on its line covers the next one (and chains)
            )
            continue
        if skip_next:
            skip_next = False
            continue
        yield number, line


_BACKTICKED = re.compile(r"`[^`\n]*`")

#: A region a tool regenerates between two marker lines, ``<!-- tool:name:begin -->`` and
#: ``<!-- tool:name:end -->``, each alone on its line (quiresmith's map tables in AGENTS.md
#: are one). Its paths are the generator's to keep right, often relative to a table row,
#: so they are not checked. A marker quoted inside a sentence is not a marker.
_REGION_MARKER = re.compile(
    r"[ \t]*<!--\s*([\w.-]+(?::[\w.-]+)+):(begin|end)\s*-->[ \t\r]*"
)


def without_generated_regions(content: str) -> str:
    r"""``content`` with every generated region (its marker lines included) removed.

    A begin marker with no end marker after it removes nothing. Linear in the lines.

    >>> without_generated_regions("a/b.py\n<!-- q:map:begin -->\nx/y.md\n<!-- q:map:end -->\nc/d.py")
    'a/b.py\nc/d.py'
    >>> without_generated_regions("Between `<!-- q:map:begin -->` and the end\nsrc/real.py")
    'Between `<!-- q:map:begin -->` and the end\nsrc/real.py'
    >>> without_generated_regions("<!-- q:map:begin -->\nkept/a.py")
    '<!-- q:map:begin -->\nkept/a.py'
    """
    lines = content.split("\n")
    markers = [(i, _REGION_MARKER.fullmatch(line)) for i, line in enumerate(lines)]
    markers = [(i, m.group(1), m.group(2)) for i, m in markers if m]
    if not markers:
        return content
    # the last end line of each name, so a begin knows at once whether it closes
    last_end = {name: i for i, name, kind in markers if kind == "end"}
    drop: set[int] = set()
    open_at: dict[str, int] = {}
    for i, name, kind in markers:
        if kind == "begin" and name not in open_at and last_end.get(name, -1) > i:
            open_at[name] = i
        elif kind == "end" and name in open_at:
            drop.update(range(open_at.pop(name), i + 1))
    return "\n".join(line for i, line in enumerate(lines) if i not in drop)


def extract_paths(content: str) -> list[str]:
    """Plausible repo-relative file paths cited in markdown, minus URLs and ignored lines.

    The one extractor behind the currency score, the cross-reference check, the stale-path
    finding and the ADR drift check, so ``opsward: ignore-path`` silences all of them. Paths
    inside a generated region (:func:`without_generated_regions`) are not cited by hand.

    >>> extract_paths("See `src/a.py`, https://x.io/b.html and ./docs/c.md")
    ['src/a.py', './docs/c.md']
    """
    paths = []
    for m in _PATH_PATTERN.finditer(checked_lines(without_generated_regions(content))):
        path = (m.group(1) or "") + m.group(2)
        if "://" not in path and not path.startswith("http"):
            paths.append(path)
    return paths
