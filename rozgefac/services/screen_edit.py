"""Shared screen-editor session: armed BOB prefab and the active `.scr` editor."""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import QObject, Signal

from rozgefac.services.bob_prefabs import BobPrefab


class ScreenEditService(QObject):
    """Lets the BOB browser place prefabs onto the open Screen editor."""

    prefab_armed = Signal(object)  # BobPrefab | None
    editor_changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._prefab: Optional[BobPrefab] = None
        self._editor: Any = None

    @property
    def armed_prefab(self) -> Optional[BobPrefab]:
        return self._prefab

    @property
    def editor(self) -> Any:
        return self._editor

    def arm_prefab(self, prefab: Optional[BobPrefab]) -> None:
        self._prefab = prefab
        self.prefab_armed.emit(prefab)

    def set_active_editor(self, editor: Any) -> None:
        if editor is self._editor:
            return
        self._editor = editor
        self.editor_changed.emit()

    def clear_editor(self, editor: Any) -> None:
        if self._editor is editor:
            self._editor = None
            self.editor_changed.emit()
