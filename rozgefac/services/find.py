"""Document and project text search for the RozGEfAC Find command."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence

from PySide6.QtCore import QObject, Signal

from rozgefac.services.project_tree_filter import DEFAULT_SKIP_DIRS

TEXT_SUFFIXES = frozenset({".has", ".s", ".md", ".txt", ".json", ".toml", ".mk"})
SKIP_SEARCH_DIRS = DEFAULT_SKIP_DIRS


@dataclass(frozen=True)
class FindMatch:
    """One substring hit in a text document."""

    path: str
    line: int
    column: int
    start: int
    length: int
    line_text: str


def is_project_text_file(path: Path) -> bool:
    """True for files the IDE opens as text, including Makefile."""
    if path.name == "Makefile":
        return True
    return path.suffix.lower() in TEXT_SUFFIXES


def phrase_from_selection(selected: str) -> str:
    """Use the first line of a selection as the Find phrase."""
    text = (selected or "").replace("\u2029", "\n")
    if not text:
        return ""
    return text.splitlines()[0]


def find_in_text(text: str, phrase: str, path: str) -> list[FindMatch]:
    """Return every non-overlapping case-sensitive occurrence of phrase."""
    if not phrase:
        return []
    matches: list[FindMatch] = []
    start = 0
    plen = len(phrase)
    while True:
        idx = text.find(phrase, start)
        if idx < 0:
            break
        line = text.count("\n", 0, idx) + 1
        last_nl = text.rfind("\n", 0, idx)
        line_start = 0 if last_nl < 0 else last_nl + 1
        line_end = text.find("\n", idx)
        if line_end < 0:
            line_end = len(text)
        matches.append(
            FindMatch(
                path=path,
                line=line,
                column=idx - line_start + 1,
                start=idx,
                length=plen,
                line_text=text[line_start:line_end],
            )
        )
        start = idx + plen
    return matches


def iter_project_text_files(root: Path) -> list[Path]:
    """Walk project text files, skipping heavy dirs and hidden names."""
    root = Path(root)
    found: list[Path] = []
    if not root.is_dir():
        return found
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            name
            for name in dirnames
            if name not in SKIP_SEARCH_DIRS and not name.startswith(".")
        ]
        for name in filenames:
            if name.startswith("."):
                continue
            path = Path(dirpath) / name
            if is_project_text_file(path) and path.is_file():
                found.append(path)
    found.sort(key=lambda p: str(p.resolve()).lower())
    return found


def read_text_file(path: Path) -> Optional[str]:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def collect_matches(
    documents: Sequence[tuple[str, str]],
    phrase: str,
) -> list[FindMatch]:
    """Search documents in the given order: list of (path, text)."""
    matches: list[FindMatch] = []
    for path, text in documents:
        matches.extend(find_in_text(text, phrase, path))
    return matches


def order_project_documents(
    documents: Iterable[tuple[str, str]],
    current_path: Optional[str],
) -> list[tuple[str, str]]:
    """Put the current document first; keep the rest in the incoming order."""
    items = list(documents)
    if not current_path:
        return items
    current = str(Path(current_path).resolve()) if Path(current_path).exists() else current_path
    first: list[tuple[str, str]] = []
    rest: list[tuple[str, str]] = []
    for path, text in items:
        key = str(Path(path).resolve()) if Path(path).exists() else path
        if key == current or path == current_path:
            first.append((path, text))
        else:
            rest.append((path, text))
    return first + rest


class FindService(QObject):
    """Shared Find session: phrase, scope, match list, and last index."""

    results_changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.phrase = ""
        self.project_wide = False
        self.matches: list[FindMatch] = []
        self.index = -1

    def session_matches(self, phrase: str, project_wide: bool) -> bool:
        return self.phrase == phrase and self.project_wide == bool(project_wide)

    def set_results(
        self,
        phrase: str,
        project_wide: bool,
        matches: Sequence[FindMatch],
        *,
        index: int = -1,
    ) -> None:
        self.phrase = phrase
        self.project_wide = bool(project_wide)
        self.matches = list(matches)
        if not self.matches:
            self.index = -1
        elif 0 <= index < len(self.matches):
            self.index = index
        else:
            self.index = 0
        self.results_changed.emit()

    def clear_results(self) -> None:
        self.matches = []
        self.index = -1
        self.results_changed.emit()

    def current_match(self) -> Optional[FindMatch]:
        if 0 <= self.index < len(self.matches):
            return self.matches[self.index]
        return None

    def select_index(self, index: int) -> Optional[FindMatch]:
        if not self.matches:
            self.index = -1
            return None
        self.index = int(index) % len(self.matches)
        return self.current_match()

    def next_match(self) -> Optional[FindMatch]:
        if not self.matches:
            return None
        if self.index < 0:
            self.index = 0
        else:
            self.index = (self.index + 1) % len(self.matches)
        return self.current_match()
