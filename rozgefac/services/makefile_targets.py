"""Discover extra Makefile ``.PHONY`` targets for the Build menu."""

from __future__ import annotations

import re
from pathlib import Path

# Names kept as top-level Build actions, not listed in Targets.
RESERVED_TARGETS = frozenset({"all", "clean"})

_PHONY_START = re.compile(r"^\.PHONY\s*:", re.IGNORECASE)
_TARGET_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")


def _strip_comment(line: str) -> str:
    in_single = False
    in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i]
    return line


def _join_continued_lines(text: str) -> list[str]:
    joined: list[str] = []
    buf = ""
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if buf:
            line = buf + line.lstrip()
            buf = ""
        stripped = line.rstrip()
        if stripped.endswith("\\"):
            buf = stripped[:-1] + " "
            continue
        joined.append(line)
    if buf:
        joined.append(buf)
    return joined


def parse_phony_targets(makefile_text: str) -> list[str]:
    """Return ``.PHONY`` names in Makefile order, unique, identifiers only."""
    names: list[str] = []
    seen: set[str] = set()
    for line in _join_continued_lines(makefile_text):
        body = _strip_comment(line).strip()
        if not body or not _PHONY_START.match(body):
            continue
        rest = body.split(":", 1)[1]
        for token in rest.split():
            if token in seen:
                continue
            if not _TARGET_NAME.match(token):
                continue
            seen.add(token)
            names.append(token)
    return names


def extra_makefile_targets(project_root: Path) -> list[str]:
    """``.PHONY`` targets other than ``all`` and ``clean`` from ``Makefile``."""
    makefile = Path(project_root) / "Makefile"
    if not makefile.is_file():
        return []
    try:
        text = makefile.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [name for name in parse_phony_targets(text) if name not in RESERVED_TARGETS]
