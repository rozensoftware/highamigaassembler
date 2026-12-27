"""Application bootstrap and AppCore."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import QApplication

from rozgefac.core.plugin_api import (
    ActionContribution,
    EditorContribution,
    HostAPI,
    PanelContribution,
)
from rozgefac.core.project import ProjectModel
from rozgefac.core.registry import PluginRegistry
from rozgefac.core.services import ServiceLocator
from rozgefac.core.theme import ThemeEngine
from rozgefac.services.assets import AssetPreviewService
from rozgefac.services.audio import AudioPlaybackService
from rozgefac.services.has_build import HasBuildService
from rozgefac.services.emulator_launch import EmulatorLaunchService
from rozgefac.services.ide_settings import IdeSettingsService, remember_recent_project
from rozgefac.services.musashi_debug import DebugSessionService
from rozgefac.services.anim_edit import AnimEditService
from rozgefac.services.screen_edit import ScreenEditService
from rozgefac.services.selection import SelectionService
from rozgefac.services.toolchain import load_app_toolchain
from rozgefac.ui.main_window import MainWindow

log = logging.getLogger(__name__)


class AppCore:
    """Owns window, services, plugins, and document routing."""

    def __init__(self) -> None:
        self.services = ServiceLocator()
        self.theme = ThemeEngine()
        self.project = ProjectModel()
        self.registry = PluginRegistry()
        self.window: Optional[MainWindow] = None
        self.host: Optional[HostAPI] = None

        self.services.register("assets", AssetPreviewService())
        self.services.register("project", self.project)

    def bootstrap(self, app: QApplication, theme_name: str = "rozgefac-dark") -> MainWindow:
        self.window = MainWindow(self)
        audio = AudioPlaybackService(self.window)
        build = HasBuildService(self.window)
        selection = SelectionService(self.window)
        screen_edit = ScreenEditService(self.window)
        anim_edit = AnimEditService(self.window)
        ide_settings = IdeSettingsService(self.window)
        debug = DebugSessionService(self.window)
        emulator = EmulatorLaunchService(self.window)
        build.set_toolchain(load_app_toolchain())
        self.services.register("audio", audio)
        self.services.register("build", build)
        self.services.register("selection", selection)
        self.services.register("screen_edit", screen_edit)
        self.services.register("anim_edit", anim_edit)
        self.services.register("ide_settings", ide_settings)
        self.services.register("debug", debug)
        self.services.register("emulator", emulator)
        self.services.register("toolchain", load_app_toolchain)
        audio.status_changed.connect(self.window.set_status)
        build.build_finished.connect(self._on_build_finished)
        emulator.output.connect(build.build_output.emit)
        emulator.started.connect(
            lambda cmd: self.window.set_status(f"Emulator: {cmd}") if self.window else None
        )
        emulator.finished.connect(
            lambda code: self.window.set_status(f"Emulator stopped (exit {code})")
            if self.window
            else None
        )
        emulator.error.connect(
            lambda msg: self.window.set_status(f"Emulator error: {msg}") if self.window else None
        )

        self.host = HostAPI(
            main_window=self.window,
            services=self.services,
            theme=self.theme,
            project=self.project,
            app_core=self,
        )

        try:
            self.theme.apply(theme_name, app)
        except FileNotFoundError:
            log.warning("Theme %s missing; continuing without stylesheet", theme_name)

        self.registry.activate_all(self.host)
        self.window.arrange_bottom_row()
        self.window.set_status("RozGEfAC ready")
        return self.window

    def install_panel(self, contribution: PanelContribution) -> None:
        assert self.window and self.host
        self.window.install_panel(contribution, self.host)

    def install_editor(self, contribution: EditorContribution) -> None:
        assert self.window
        self.window.install_editor(contribution)

    def install_action(self, contribution: ActionContribution) -> None:
        assert self.window
        self.window.install_action(contribution)

    def open_document(self, path: str) -> None:
        assert self.window
        self.window.open_document(path)

    def open_project_dir(self, directory: Path) -> None:
        self.project.open_directory(directory)
        cfg = self.project.toolchain()
        if self.services.has("build"):
            self.services.get("build").set_toolchain(cfg)
        if self.project.root is not None:
            remember_recent_project(self.project.root)
        if self.window:
            self.window.setWindowTitle(f"RozGEfAC — {self.project.name}")
            self.window.set_status(f"Opened project {directory}")
            self.window.rebuild_recent_projects_menu()
            self.window.rebuild_make_targets_menu()
            self.window._sync_project_properties_action()
            from PySide6.QtWidgets import QDockWidget

            dock = self.window.findChild(QDockWidget, "project")
            if dock is not None and hasattr(dock.widget(), "refresh"):
                dock.widget().refresh()
            if self.services.has("selection"):
                self.services.get("selection").notify_project_changed()

    def open_project_file(self, rozproj: Path) -> None:
        self.project.open_file(rozproj)
        cfg = self.project.toolchain()
        if self.services.has("build"):
            self.services.get("build").set_toolchain(cfg)
        if self.project.root is not None:
            remember_recent_project(self.project.root)
        if self.window:
            self.window.setWindowTitle(f"RozGEfAC — {self.project.name}")
            self.window.set_status(f"Opened project {self.project.root}")
            self.window.rebuild_recent_projects_menu()
            self.window.rebuild_make_targets_menu()
            self.window._sync_project_properties_action()
            from PySide6.QtWidgets import QDockWidget

            dock = self.window.findChild(QDockWidget, "project")
            if dock is not None and hasattr(dock.widget(), "refresh"):
                dock.widget().refresh()
            if self.services.has("selection"):
                self.services.get("selection").notify_project_changed()

    def _on_build_finished(self, result) -> None:  # noqa: ANN001
        if self.window is None:
            return
        code = getattr(result, "exit_code", 1)
        if code == 0:
            self.window.set_status("Build succeeded")
        else:
            self.window.set_status(f"Build failed (exit {code})")


def run_app(
    project: Optional[Path] = None,
    theme: Optional[str] = None,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    app = QApplication(sys.argv)
    app.setApplicationName("RozGEfAC")
    app.setOrganizationName("Rozensoftware")

    core = AppCore()
    window = core.bootstrap(app, theme_name=theme or "rozgefac-dark")
    window.show()

    if project is not None:
        path = Path(project)
        try:
            if path.is_dir():
                core.open_project_dir(path)
            elif path.suffix.lower() == ".rozproj":
                core.open_project_file(path)
            else:
                core.open_document(str(path))
        except Exception as exc:  # noqa: BLE001
            log.error("Failed to open %s: %s", project, exc)

    return app.exec()
