"""Keep a single FIRST yes screen across `.scr` and `.sscr` documents."""

from __future__ import annotations

import re
from pathlib import Path

from rozgefac.services.project_screen_mode import iter_project_scr_files

_FIRST_RE = re.compile(r"^(\s*)FIRST\s+(yes|no)\s*(//.*)?$", re.IGNORECASE)
_MODE_RE = re.compile(r"^\s*MODE\s+\S+", re.IGNORECASE)


def screen_file_is_first(path: Path) -> bool:
    """Return True when the screen document has `FIRST yes`."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return False
    for raw in text.splitlines():
        match = _FIRST_RE.match(raw)
        if match:
            return match.group(2).lower() == "yes"
    return False


def project_has_first_screen(project_root: Path) -> bool:
    return any(screen_file_is_first(path) for path in iter_project_scr_files(project_root))


def new_screen_is_first(project_root: Path) -> bool:
    """The first screen created in an empty project starts the game."""
    return not iter_project_scr_files(project_root)


def set_screen_first_flag(path: Path, first: bool) -> bool:
    """Write `FIRST yes` or `FIRST no`. Return True when the file changed."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    newline = "\n" if text.endswith("\n") or not text else ""
    lines = text.splitlines()
    wanted = f"FIRST {'yes' if first else 'no'}"
    for index, raw in enumerate(lines):
        if _FIRST_RE.match(raw):
            if raw.strip().split("//", 1)[0].strip() == wanted:
                return False
            lines[index] = wanted
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return True
    insert_at = 0
    for index, raw in enumerate(lines):
        if _MODE_RE.match(raw):
            insert_at = index + 1
            break
    lines.insert(insert_at, wanted)
    path.write_text("\n".join(lines) + ("\n" if newline or lines else ""), encoding="utf-8")
    return True


def release_first_checkbox(editor) -> None:
    """Uncheck another editor's First screen box without claiming again."""
    box = getattr(editor, "_first", None)
    if box is None or not box.isChecked():
        return
    was_dirty = bool(getattr(editor, "_dirty", False))
    blocked = box.blockSignals(True)
    box.setChecked(False)
    box.blockSignals(blocked)
    setter = getattr(editor, "_set_dirty", None)
    if setter is not None:
        setter(was_dirty)


def release_other_first_screens(editor) -> None:
    """Uncheck First screen on every other open screen editor."""
    host = getattr(editor, "_host", None)
    window = getattr(host, "main_window", None) if host is not None else None
    tabs = getattr(window, "_tabs", None)
    if tabs is None:
        return
    winner = Path(editor.path).resolve()
    for index in range(tabs.count()):
        widget = tabs.widget(index)
        if widget is editor:
            continue
        path = getattr(widget, "path", None)
        if path is None or Path(path).suffix.lower() not in {".scr", ".sscr"}:
            continue
        if Path(path).resolve() == winner:
            continue
        release_first_checkbox(widget)


def claim_first_screen(project_root: Path, winner: Path) -> list[Path]:
    """Clear `FIRST yes` on every project screen except `winner`."""
    winner = Path(winner).resolve()
    cleared: list[Path] = []
    for path in iter_project_scr_files(project_root):
        if path.resolve() == winner:
            continue
        if screen_file_is_first(path):
            set_screen_first_flag(path, False)
            cleared.append(path)
    return cleared
