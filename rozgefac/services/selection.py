"""Shared selection bus between Project and Properties docks."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal


class SelectionService(QObject):
    """Notifies docks when the user selects a project file."""

    path_selected = Signal(object)  # Path | None
    project_changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._path: Optional[Path] = None

    @property
    def path(self) -> Optional[Path]:
        return self._path

    def select(self, path: Optional[Path]) -> None:
        self._path = Path(path) if path is not None else None
        self.path_selected.emit(self._path)

    def notify_project_changed(self) -> None:
        self.project_changed.emit()
