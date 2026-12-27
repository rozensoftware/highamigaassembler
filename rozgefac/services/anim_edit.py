"""Shared animation-editor session: the open `.anim` editor."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import QObject, Signal


class AnimEditService(QObject):
    """Lets the BOB browser add frames to the open Animation editor."""

    editor_changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._editor: Any = None

    @property
    def editor(self) -> Any:
        return self._editor

    def set_active_editor(self, editor: Any) -> None:
        if editor is self._editor:
            return
        self._editor = editor
        self.editor_changed.emit()

    def clear_editor(self, editor: Any) -> None:
        if self._editor is editor:
            self._editor = None
            self.editor_changed.emit()
