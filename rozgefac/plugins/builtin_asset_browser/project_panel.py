"""Project dock: file tree for the open project."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QAction, QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI
from rozgefac.services.asset_registry import load_registry, project_relative
from rozgefac.services.project_tree_filter import (
    FILTER_ALL,
    FILTER_ASSEMBLY,
    FILTER_CHOICES,
    dir_may_contain_matches,
    file_matches_filter,
    skip_dirs_for_filter,
)
from rozgefac.ui.add_asset_dialog import run_add_asset
from rozgefac.ui.remove_asset_dialog import run_remove_asset


class ProjectPanel(QWidget):
    def __init__(self, host: HostAPI, parent=None) -> None:
        super().__init__(parent)
        self._host = host
        self._selection = host.services.get("selection")
        self._filter = FILTER_ALL

        root = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self._refresh_project)
        add_btn = QPushButton("Add…")
        add_btn.setToolTip("Copy into assets/ if needed and register #import")
        add_btn.clicked.connect(self._add_asset)
        remove_btn = QPushButton("Remove…")
        remove_btn.clicked.connect(self._remove_asset)
        self._filter_combo = QComboBox()
        for fid, label in FILTER_CHOICES:
            self._filter_combo.addItem(label, fid)
        self._filter_combo.setToolTip(
            "All: full tree including build/ (generated .s).\n"
            "Sources: .has, .scr, .sscr, and .anim files.\n"
            "Assembly: .s files only (includes build/).\n"
            "Assets: assets/ and ★-linked files."
        )
        self._filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        toolbar.addWidget(refresh_btn)
        toolbar.addWidget(add_btn)
        toolbar.addWidget(remove_btn)
        toolbar.addWidget(self._filter_combo)
        toolbar.addStretch(1)
        root.addLayout(toolbar)

        self._tree = QTreeView()
        self._tree.setHeaderHidden(True)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._context_menu)
        self._model = QStandardItemModel()
        self._tree.setModel(self._model)
        self._tree.doubleClicked.connect(self._on_activated)
        self._tree.clicked.connect(self._on_clicked)
        root.addWidget(self._tree)

        self._selected: Path | None = None
        self._linked: set[str] = set()
        if self._selection is not None:
            self._selection.project_changed.connect(self.refresh)
        self.refresh()

    def _on_filter_changed(self, _index: int = 0) -> None:
        data = self._filter_combo.currentData()
        self._filter = str(data) if data else FILTER_ALL
        self.refresh()

    def _refresh_project(self) -> None:
        """Reload the tree and notify docks that list imported BOBs."""
        self.refresh()
        if self._selection is not None:
            self._selection.notify_project_changed()

    def apply_theme_tokens(self, _tokens: dict | None = None) -> None:
        self.refresh()

    def refresh(self) -> None:
        self._model.clear()
        project = self._host.project
        self._linked = set()
        if not project.is_open or project.root is None:
            root_item = QStandardItem("(no project — File → Open Project)")
            root_item.setEditable(False)
            self._model.appendRow(root_item)
            return
        try:
            reg = load_registry(project.root)
            self._linked = reg.linked_paths()
        except OSError:
            self._linked = set()

        root_item = QStandardItem(project.root.name)
        root_item.setEditable(False)
        root_item.setData(str(project.root), Qt.ItemDataRole.UserRole)
        self._populate(root_item, project.root)
        self._model.appendRow(root_item)
        self._tree.expand(self._model.indexFromItem(root_item))
        for row in range(root_item.rowCount()):
            child = root_item.child(row)
            if child is None:
                continue
            text = child.text()
            if text.startswith("assets") or text.startswith("build"):
                self._tree.expand(self._model.indexFromItem(child))

    def _populate(self, parent_item: QStandardItem, directory: Path, depth: int = 0) -> None:
        if depth > 8:
            return
        skip = skip_dirs_for_filter(self._filter)
        try:
            entries = sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return
        project = self._host.project
        assert project.root is not None
        for entry in entries:
            if entry.name.startswith(".") and not entry.name.endswith(".rozproj"):
                continue
            if entry.name in skip:
                continue
            if entry.is_dir():
                if self._filter != FILTER_ALL and not dir_may_contain_matches(
                    entry,
                    filter_id=self._filter,
                    project_root=project.root,
                    linked_paths=self._linked,
                    depth=depth + 1,
                ):
                    continue
                item = QStandardItem(entry.name)
                item.setEditable(False)
                item.setData(str(entry), Qt.ItemDataRole.UserRole)
                parent_item.appendRow(item)
                self._populate(item, entry, depth + 1)
                # Drop empty dirs after filtered populate
                if self._filter != FILTER_ALL and item.rowCount() == 0:
                    parent_item.removeRow(item.row())
                continue

            if not file_matches_filter(
                entry,
                filter_id=self._filter,
                project_root=project.root,
                linked_paths=self._linked,
            ):
                continue

            label = entry.name
            linked = False
            rel = project_relative(project.root, entry)
            if rel in self._linked:
                label = f"{entry.name} ★"
                linked = True
            item = QStandardItem(label)
            item.setEditable(False)
            item.setData(str(entry), Qt.ItemDataRole.UserRole)
            if linked:
                item.setForeground(QColor(self._host.theme.color("accent", "#e8a838")))
            parent_item.appendRow(item)

    def _path_from_index(self, index: QModelIndex) -> Path | None:
        if not index.isValid():
            return None
        item = self._model.itemFromIndex(index)
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return Path(data) if data else None

    def _on_clicked(self, index: QModelIndex) -> None:
        path = self._path_from_index(index)
        if path is None or not path.is_file():
            return
        self._selected = path
        if self._selection is not None:
            self._selection.select(path)

    def _on_activated(self, index: QModelIndex) -> None:
        path = self._path_from_index(index)
        if path is None or path.is_dir():
            return
        self._selected = path
        if self._selection is not None:
            self._selection.select(path)
        assets = self._host.services.get("assets")
        kind = assets.classify(path)
        suffix = path.suffix.lower()
        editors = getattr(self._host.main_window, "_editors_by_suffix", {})
        if suffix in editors or kind in {"has", "text"}:
            self._host.open_document(str(path))
        elif kind == "other" and suffix in {
            ".s",
            ".scr",
            ".sscr",
            ".anim",
            ".json",
            ".toml",
            ".md",
            ".txt",
            ".has",
        }:
            self._host.open_document(str(path))

    def _add_asset(self) -> None:
        initial = self._selected if self._selected and self._selected.is_file() else None
        if run_add_asset(self._host, initial=initial):
            self.refresh()
            if self._selection is not None:
                self._selection.notify_project_changed()
            self._host.main_window.set_status("Asset added")

    def _remove_asset(self) -> None:
        if run_remove_asset(self._host, self._selected):
            self._selected = None
            if self._selection is not None:
                self._selection.select(None)
                self._selection.notify_project_changed()
            self.refresh()
            self._host.main_window.set_status("Asset removed")

    def _context_menu(self, pos) -> None:  # noqa: ANN001
        index = self._tree.indexAt(pos)
        path = self._path_from_index(index)
        menu = QMenu(self)
        if path is not None and path.is_file():
            self._selected = path
            add_act = QAction("Add Asset…", self)
            add_act.triggered.connect(self._add_asset)
            menu.addAction(add_act)
            rem_act = QAction("Remove Asset…", self)
            rem_act.triggered.connect(self._remove_asset)
            menu.addAction(rem_act)
        else:
            add_act = QAction("Add Asset…", self)
            add_act.triggered.connect(self._add_asset)
            menu.addAction(add_act)
        menu.exec(self._tree.viewport().mapToGlobal(pos))
