"""Main window: dock host, menus, document tabs."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QWidget,
)

from rozgefac.core.plugin_api import ActionContribution, EditorContribution, PanelContribution
from rozgefac.services.ide_settings import (
    prune_missing_recent_projects,
    remove_recent_project,
)
from rozgefac.services.makefile_targets import extra_makefile_targets
from rozgefac.services.rozgefac_mk import write_rozgefac_mk
from rozgefac.services.toolchain import load_app_toolchain, save_app_toolchain

if TYPE_CHECKING:
    from rozgefac.app import AppCore

log = logging.getLogger(__name__)

AREA_MAP = {
    "left": Qt.DockWidgetArea.LeftDockWidgetArea,
    "right": Qt.DockWidgetArea.RightDockWidgetArea,
    "bottom": Qt.DockWidgetArea.BottomDockWidgetArea,
    "top": Qt.DockWidgetArea.TopDockWidgetArea,
}


class MainWindow(QMainWindow):
    def __init__(self, app_core: "AppCore") -> None:
        super().__init__()
        self._core = app_core
        self.setWindowTitle("RozGEfAC — Rozen's Game Environment for Amiga Computers")
        self.resize(1280, 800)

        self._tabs = QTabWidget()
        self._tabs.setTabsClosable(True)
        self._tabs.tabCloseRequested.connect(self._close_tab)
        self.setCentralWidget(self._tabs)

        self._docks: Dict[str, QDockWidget] = {}
        self._dock_defaults: Dict[str, bool] = {}
        self._editors_by_suffix: Dict[str, EditorContribution] = {}
        self._open_paths: Dict[str, int] = {}
        self._untitled = 0
        # Stay suppressed until bootstrap restores the saved View layout.
        self._applying_view = True

        self._status = QLabel("Ready")
        self.statusBar().addWidget(self._status, 1)

        self._menus: Dict[str, object] = {}
        self._plugin_actions: Dict[str, QAction] = {}
        self._build_menus()

    def _build_menus(self) -> None:
        mb = self.menuBar()
        file_menu = mb.addMenu("&File")
        edit_menu = mb.addMenu("&Edit")
        view_menu = mb.addMenu("&View")
        build_menu = mb.addMenu("&Build")
        run_menu = mb.addMenu("&Run")
        tools_menu = mb.addMenu("&Tools")
        help_menu = mb.addMenu("&Help")
        self._menus = {
            "File": file_menu,
            "Edit": edit_menu,
            "View": view_menu,
            "Build": build_menu,
            "Run": run_menu,
            "Tools": tools_menu,
            "Help": help_menu,
        }

        new_proj = QAction("New Project…", self)
        new_proj.triggered.connect(self._new_project)
        file_menu.addAction(new_proj)

        new_has = QAction("New HAS File", self)
        new_has.setShortcut(QKeySequence.StandardKey.New)
        new_has.triggered.connect(self._new_has_file)
        file_menu.addAction(new_has)

        file_menu.addSeparator()

        open_proj = QAction("Open Project…", self)
        open_proj.setShortcut(QKeySequence.StandardKey.Open)
        open_proj.triggered.connect(self._open_project)
        file_menu.addAction(open_proj)

        self._project_props = QAction("Project Properties…", self)
        self._project_props.triggered.connect(self._project_properties)
        file_menu.addAction(self._project_props)
        self._sync_project_properties_action()

        open_file = QAction("Open File…", self)
        open_file.setShortcut(QKeySequence("Ctrl+Shift+O"))
        open_file.triggered.connect(self._open_file_dialog)
        file_menu.addAction(open_file)

        # Recent projects are inserted after a separator, before this Save separator.
        self._file_before_save_sep = file_menu.addSeparator()
        self._recent_sep: Optional[QAction] = None
        self._recent_actions: list[QAction] = []

        save_act = QAction("Save", self)
        save_act.setShortcut(QKeySequence.StandardKey.Save)
        save_act.triggered.connect(self._save_current)
        file_menu.addAction(save_act)
        file_menu.aboutToShow.connect(self.rebuild_recent_projects_menu)

        save_as = QAction("Save As…", self)
        save_as.setShortcut(QKeySequence.StandardKey.SaveAs)
        save_as.triggered.connect(self._save_current_as)
        file_menu.addAction(save_as)

        file_menu.addSeparator()
        quit_act = QAction("Quit", self)
        quit_act.setShortcut(QKeySequence.StandardKey.Quit)
        quit_act.triggered.connect(self.close)
        file_menu.addAction(quit_act)

        prefs = QAction("Preferences…", self)
        prefs.triggered.connect(self._preferences)
        edit_menu.addAction(prefs)

        build_all = QAction("Build Project", self)
        build_all.setShortcut(QKeySequence("Ctrl+B"))
        build_all.triggered.connect(lambda: self._make_target("all"))
        build_menu.addAction(build_all)

        self._targets_menu = build_menu.addMenu("Targets")
        self._targets_menu.menuAction().setVisible(False)
        build_menu.aboutToShow.connect(self.rebuild_make_targets_menu)

        clean = QAction("Clean", self)
        clean.triggered.connect(lambda: self._make_target("clean"))
        build_menu.addAction(clean)

        build_menu.addSeparator()
        regen = QAction("Regenerate rozgefac.mk", self)
        regen.triggered.connect(self._regen_mk)
        build_menu.addAction(regen)

        theme_menu = tools_menu.addMenu("Theme")
        for name in self._core.theme.list_themes():
            act = QAction(name, self)
            act.triggered.connect(lambda checked=False, n=name: self._apply_theme(n))
            theme_menu.addAction(act)

        about = QAction("About RozGEfAC", self)
        about.triggered.connect(self._about)
        help_menu.addAction(about)

        self.rebuild_recent_projects_menu()
        self.rebuild_make_targets_menu()

    def rebuild_make_targets_menu(self) -> None:
        """Fill Build → Targets from extra Makefile .PHONY names."""
        menu = getattr(self, "_targets_menu", None)
        if menu is None:
            return
        menu.clear()
        extras: list[str] = []
        root = self._core.project.root
        if root is not None:
            extras = extra_makefile_targets(root)
        for name in extras:
            act = QAction(name, self)
            act.triggered.connect(lambda checked=False, t=name: self._make_target(t))
            menu.addAction(act)
        menu.menuAction().setVisible(bool(extras))

    def rebuild_recent_projects_menu(self) -> None:
        """Refresh File menu recent links (full paths); drop missing dirs from conf."""
        file_menu = self._menus.get("File")
        if file_menu is None:
            return
        for act in self._recent_actions:
            file_menu.removeAction(act)
        self._recent_actions.clear()
        if self._recent_sep is not None:
            file_menu.removeAction(self._recent_sep)
            self._recent_sep = None

        paths = prune_missing_recent_projects()
        if not paths:
            return

        self._recent_sep = file_menu.insertSeparator(self._file_before_save_sep)
        for path in paths:
            act = QAction(path, self)
            act.setToolTip(path)
            act.triggered.connect(
                lambda checked=False, p=path: self._open_recent_project(p)
            )
            file_menu.insertAction(self._file_before_save_sep, act)
            self._recent_actions.append(act)

    def _open_recent_project(self, path: str) -> None:
        root = Path(path)
        if not root.is_dir():
            remove_recent_project(path)
            self.rebuild_recent_projects_menu()
            QMessageBox.warning(
                self,
                "Open Recent Project",
                f"Project no longer exists:\n{path}\n\nRemoved from recent list.",
            )
            return
        try:
            self._core.open_project_dir(root)
            cfg = self._core.project.toolchain()
            self._core.services.get("build").set_toolchain(cfg)
            self.set_status(f"Project: {root}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Open Recent Project", str(exc))

    def set_status(self, text: str) -> None:
        self._status.setText(text)

    def install_panel(self, contrib: PanelContribution, host) -> None:  # noqa: ANN001
        if contrib.id in self._docks:
            return
        widget = contrib.factory(host)
        dock = QDockWidget(contrib.title, self)
        dock.setObjectName(contrib.id)
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        dock.setWidget(widget)
        area = AREA_MAP.get(contrib.default_area, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.addDockWidget(area, dock)
        self._docks[contrib.id] = dock
        self._dock_defaults[contrib.id] = bool(contrib.visible_by_default)
        view_menu = self._menus.get("View")
        if view_menu is not None:
            view_menu.addAction(dock.toggleViewAction())
        if not contrib.visible_by_default:
            dock.hide()
        dock.visibilityChanged.connect(self._on_dock_visibility_changed)

    def dock_visibility(self) -> Dict[str, bool]:
        """Return View window enabled/disabled flags keyed by dock id."""
        # isHidden() stays accurate before the main window is shown.
        return {dock_id: not dock.isHidden() for dock_id, dock in self._docks.items()}

    def reset_dock_visibility(self) -> None:
        """Restore plugin default View window flags."""
        self.apply_dock_visibility(self._dock_defaults)

    def apply_dock_visibility(self, windows: Dict[str, bool]) -> None:
        """Show or hide docks from a saved View map; unknown ids are ignored."""
        self._applying_view = True
        try:
            for dock_id, visible in windows.items():
                dock = self._docks.get(str(dock_id))
                if dock is None:
                    continue
                dock.setVisible(bool(visible))
        finally:
            self._applying_view = False

    def _on_dock_visibility_changed(self, _visible: bool = False) -> None:
        if self._applying_view:
            return
        self._core.save_view_windows()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._core.save_project_editor_state()
        self._core.save_view_windows()
        super().closeEvent(event)

    def arrange_bottom_row(self) -> None:
        """Place Build Log and Terminal side by side on the bottom dock row."""
        build = self._docks.get("build_log")
        term = self._docks.get("terminal")
        results = self._docks.get("search_results")
        if build is None or term is None:
            return
        self.splitDockWidget(build, term, Qt.Orientation.Horizontal)
        if results is not None:
            self.tabifyDockWidget(build, results)
            build.raise_()
        self.resizeDocks([build, term], [640, 640], Qt.Orientation.Horizontal)
        self.resizeDocks([build, term], [220, 220], Qt.Orientation.Vertical)

    def install_editor(self, contrib: EditorContribution) -> None:
        for suffix in contrib.suffixes:
            key = suffix.lower() if suffix.startswith(".") else f".{suffix.lower()}"
            self._editors_by_suffix[key] = contrib

    def install_action(self, contrib: ActionContribution) -> None:
        menu = self._menus.get(contrib.menu)
        if menu is None:
            menu = self.menuBar().addMenu(contrib.menu)
            self._menus[contrib.menu] = menu
        action = QAction(contrib.text, self)
        if contrib.shortcut:
            action.setShortcut(QKeySequence(contrib.shortcut))
        action.triggered.connect(contrib.callback)
        menu.addAction(action)
        self._plugin_actions[contrib.id] = action
        if contrib.toolbar:
            tb = self.addToolBar(contrib.menu)
            tb.addAction(action)

    def plugin_action(self, action_id: str) -> Optional[QAction]:
        return self._plugin_actions.get(action_id)

    def current_document(self):
        return self._tabs.currentWidget()

    def iter_document_widgets(self):
        for i in range(self._tabs.count()):
            widget = self._tabs.widget(i)
            if widget is not None:
                yield widget

    def widget_for_path(self, path: str):
        key = str(Path(path).resolve()) if Path(path).exists() else str(path)
        idx = self._open_paths.get(key)
        if idx is None:
            # Untitled or not-yet-resolved tabs may only match by widget.path.
            for widget in self.iter_document_widgets():
                widget_path = getattr(widget, "path", None)
                if widget_path is None:
                    continue
                try:
                    if str(Path(widget_path).resolve()) == key or str(widget_path) == str(path):
                        return widget
                except OSError:
                    if str(widget_path) == str(path):
                        return widget
            return None
        return self._tabs.widget(idx)

    def activate_document(self, widget) -> None:
        idx = self._tabs.indexOf(widget)
        if idx >= 0:
            self._tabs.setCurrentIndex(idx)

    def open_document(self, path: str) -> None:
        path_obj = Path(path).resolve()
        key = str(path_obj)
        if key in self._open_paths:
            self._tabs.setCurrentIndex(self._open_paths[key])
            return

        suffix = path_obj.suffix.lower()
        contrib = self._editors_by_suffix.get(suffix)
        if contrib is None:
            from rozgefac.plugins.builtin_has_editor.editor import PlainTextEditor

            widget = PlainTextEditor(self._core.host, str(path_obj))
        else:
            widget = contrib.factory(self._core.host, str(path_obj))

        idx = self._tabs.addTab(widget, path_obj.name)
        self._tabs.setCurrentIndex(idx)
        self._open_paths[key] = idx
        self.set_status(f"Opened {path_obj}")

    def _current_editor(self):
        return self._tabs.currentWidget()

    def _close_tab(self, index: int) -> None:
        widget = self._tabs.widget(index)
        if widget is not None and hasattr(widget, "is_dirty") and widget.is_dirty():
            reply = QMessageBox.question(
                self,
                "Unsaved changes",
                "Save before closing?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                return
            if reply == QMessageBox.StandardButton.Save:
                if not widget.save():
                    return

        path_to_remove = None
        for path, idx in list(self._open_paths.items()):
            if idx == index:
                path_to_remove = path
            elif idx > index:
                self._open_paths[path] = idx - 1
        if path_to_remove:
            del self._open_paths[path_to_remove]
        self._tabs.removeTab(index)
        if widget is not None:
            widget.deleteLater()

    def _new_project(self) -> None:
        from .new_project_wizard import NewProjectWizard

        wiz = NewProjectWizard(self)
        if wiz.exec():
            root = wiz.created_project_root()
            main = wiz.created_main_has()
            if root:
                self._core.open_project_dir(root)
                cfg = self._core.project.toolchain()
                self._core.services.get("build").set_toolchain(cfg)
            if main and main.is_file():
                self.open_document(str(main))

    def _new_has_file(self) -> None:
        root = self._core.project.root
        if root is not None:
            name, ok = QInputDialog.getText(self, "New HAS File", "File name:", text="new_module.has")
            if not ok or not name.strip():
                return
            filename = name.strip()
            if not filename.endswith(".has"):
                filename += ".has"
            path = root / filename
            if path.exists():
                QMessageBox.warning(self, "New HAS File", f"Already exists: {path}")
                return
            path.write_text(
                "// New module\n\ncode main:\n    proc main() -> int {\n        return 0;\n    }\n",
                encoding="utf-8",
            )
            self.open_document(str(path))
            dock = self.findChild(QDockWidget, "project")
            if dock is not None and hasattr(dock.widget(), "refresh"):
                dock.widget().refresh()
            if self._core.services.has("selection"):
                self._core.services.get("selection").notify_project_changed()
            return

        self._untitled += 1
        path = Path(f"untitled{self._untitled}.has")
        from rozgefac.plugins.builtin_has_editor.editor import PlainTextEditor

        widget = PlainTextEditor(self._core.host, str(path))
        idx = self._tabs.addTab(widget, path.name + " *")
        self._tabs.setCurrentIndex(idx)

    def _save_current(self) -> None:
        w = self._current_editor()
        if w is None or not hasattr(w, "save"):
            return
        if w.save():
            # Refresh open_paths key if path changed
            path = str(Path(w.path).resolve())
            idx = self._tabs.currentIndex()
            # Drop stale keys pointing at this index
            for k, i in list(self._open_paths.items()):
                if i == idx and k != path:
                    del self._open_paths[k]
            self._open_paths[path] = idx
            self.set_status(f"Saved {w.path}")

    def _save_current_as(self) -> None:
        w = self._current_editor()
        if w is None or not hasattr(w, "save_as"):
            return
        old_idx = self._tabs.currentIndex()
        if w.save_as():
            path = str(Path(w.path).resolve())
            for k, i in list(self._open_paths.items()):
                if i == old_idx:
                    del self._open_paths[k]
            self._open_paths[path] = old_idx
            self._tabs.setTabText(old_idx, Path(path).name)
            self.set_status(f"Saved {w.path}")

    def _open_project(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Open Project Directory")
        if directory:
            try:
                self._core.open_project_dir(Path(directory))
                cfg = self._core.project.toolchain()
                self._core.services.get("build").set_toolchain(cfg)
                self.set_status(f"Project: {directory}")
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(self, "Open Project", str(exc))

    def _open_file_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open File",
            str(self._core.project.root or Path.cwd()),
            "HAS / Screens / Scrolling screens / Animations / Assets (*.has *.scr *.sscr *.anim *.png *.iff *.wav *.mp3 *.mod);;All (*.*)",
        )
        if path:
            self.open_document(path)

    def _sync_project_properties_action(self) -> None:
        action = getattr(self, "_project_props", None)
        if action is not None:
            action.setEnabled(self._core.project.is_open)

    def _project_properties(self) -> None:
        if not self._core.project.is_open or self._core.project.root is None:
            QMessageBox.information(self, "Project Properties", "Open a project first.")
            return
        from .project_properties_dialog import ProjectPropertiesDialog

        dlg = ProjectPropertiesDialog(self._core.project, self)
        if not dlg.exec():
            return
        cfg = self._core.project.toolchain()
        self._core.services.get("build").set_toolchain(cfg)
        self.set_status("Project properties saved")

    def _preferences(self) -> None:
        from rozgefac.services.ide_settings import load_ide_settings

        from .preferences_dialog import PreferencesDialog

        initial = self._core.project.toolchain() if self._core.project.is_open else load_app_toolchain()
        ide = (
            self._core.services.get("ide_settings").settings
            if self._core.services.has("ide_settings")
            else load_ide_settings()
        )
        dlg = PreferencesDialog(self, initial_toolchain=initial, initial_ide=ide)
        if not dlg.exec():
            return

        if self._core.services.has("ide_settings"):
            self._core.services.get("ide_settings").update(dlg.ide_settings())

        cfg = dlg.toolchain_config()
        save_app_toolchain(cfg)
        if self._core.project.is_open:
            # Preserve project libs/main_has
            merged = self._core.project.toolchain()
            merged.mode = cfg.mode
            merged.python = cfg.python
            merged.has_root = cfg.has_root
            merged.lib_dir = cfg.lib_dir
            merged.tools_dir = cfg.tools_dir
            merged.vasm = cfg.vasm
            merged.vlink = cfg.vlink
            merged.make = cfg.make
            self._core.project.set_toolchain(merged)
            if self._core.project.root:
                state = self._core.project.screen_mode_state()
                write_rozgefac_mk(
                    self._core.project.root,
                    merged,
                    screen_mode=state.mode,
                    screen_mode_mixed=state.mixed,
                )
        self._core.services.get("build").set_toolchain(
            self._core.project.toolchain() if self._core.project.is_open else cfg
        )
        self.set_status("Preferences saved")

    def _make_target(self, target: str) -> None:
        if not self._core.project.is_open or self._core.project.root is None:
            QMessageBox.information(self, "Build", "Open a project first.")
            return
        # Save dirty editors under project
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if w is not None and hasattr(w, "is_dirty") and w.is_dirty():
                w.save()
        cfg = self._core.project.toolchain()
        build = self._core.services.get("build")
        build.set_toolchain(cfg)
        self.set_status(f"make {target}…")
        build.make_async(self._core.project.root, target, cfg=cfg)

    def _regen_mk(self) -> None:
        if not self._core.project.is_open or self._core.project.root is None:
            QMessageBox.information(self, "rozgefac.mk", "Open a project first.")
            return
        cfg = self._core.project.toolchain()
        state = self._core.project.screen_mode_state()
        path = write_rozgefac_mk(
            self._core.project.root,
            cfg,
            screen_mode=state.mode,
            screen_mode_mixed=state.mixed,
        )
        self.set_status(f"Wrote {path}")
        QMessageBox.information(self, "rozgefac.mk", f"Regenerated:\n{path}")

    def _apply_theme(self, name: str) -> None:
        try:
            self._core.theme.apply(name)
            self._reapply_theme_tokens()
            self.set_status(f"Theme: {name}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Theme", str(exc))

    def _reapply_theme_tokens(self) -> None:
        tokens = self._core.theme.tokens
        seen: set[int] = set()
        widgets: list[QWidget] = list(self.iter_document_widgets())
        widgets.extend(self.findChildren(QWidget))
        for widget in widgets:
            ident = id(widget)
            if ident in seen:
                continue
            seen.add(ident)
            apply = getattr(widget, "apply_theme_tokens", None)
            if callable(apply):
                apply(tokens)

    def _about(self) -> None:
        from .about import AboutDialog

        AboutDialog(self).exec()
