"""Search Results dock: every match from the last Find."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from rozgefac.core.plugin_api import HostAPI
from rozgefac.services.find import FindMatch


class SearchResultsPanel(QWidget):
    def __init__(self, host: HostAPI, parent=None) -> None:
        super().__init__(parent)
        self._host = host
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._list = QListWidget()
        self._list.itemClicked.connect(self._on_item)
        self._list.itemActivated.connect(self._on_item)
        layout.addWidget(self._list)

        find = host.services.get("find")
        find.results_changed.connect(self._reload)
        self._reload()

    def _reload(self) -> None:
        self._list.clear()
        find = self._host.services.get("find")
        root = self._host.project.root
        for i, match in enumerate(find.matches):
            item = QListWidgetItem(self._label(match, root))
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setToolTip(match.path)
            self._list.addItem(item)
        if 0 <= find.index < self._list.count():
            self._list.setCurrentRow(find.index)

    def _label(self, match: FindMatch, root: Path | None) -> str:
        display = match.path
        if root is not None:
            try:
                display = str(Path(match.path).resolve().relative_to(Path(root).resolve()))
            except (OSError, ValueError):
                display = match.path
        snippet = match.line_text.strip()
        return f"{display}:{match.line}: {snippet}"

    def _on_item(self, item: QListWidgetItem) -> None:
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None:
            return
        plugin = getattr(self._host, "_search_plugin", None)
        if plugin is not None:
            plugin.jump_to_index(int(index))
