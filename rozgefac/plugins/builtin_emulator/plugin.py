"""Run / Stop FS-UAE or WinUAE for the open project or current .has file."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QTabWidget

from rozgefac.core.plugin_api import ActionContribution, HostAPI, Plugin
from rozgefac.services.emulator_launch import EmulatorLaunchError, emulator_display_name
from rozgefac.services.toolchain import load_app_toolchain


class EmulatorPlugin(Plugin):
    id = "builtin_emulator"
    name = "Emulator Launcher"
    version = "0.2.0"

    def activate(self, host: HostAPI) -> None:
        self._host = host
        host.register_action(
            ActionContribution(
                id="run.emulator",
                text="Run in Emulator",
                callback=self._run,
                menu="Run",
                shortcut="Ctrl+Shift+F5",
            )
        )
        host.register_action(
            ActionContribution(
                id="run.emulator_stop",
                text="Stop Emulator",
                callback=self._stop,
                menu="Run",
            )
        )

    def _run(self) -> None:
        host = self._host
        win = host.main_window
        emu = host.services.get("emulator")
        ide = host.services.get("ide_settings").settings
        build = host.services.get("build")
        label = emulator_display_name(ide.emulator_backend)

        try:
            if host.project.is_open and host.project.root is not None:
                cfg = host.project.toolchain()
                build.set_toolchain(cfg)
                adf = emu.prepare_project_adf(host.project.root, cfg=cfg, build=build)
            else:
                path = self._current_has_path()
                if path is None:
                    QMessageBox.information(
                        win,
                        "Run in Emulator",
                        "Open a project or a .has file tab first.",
                    )
                    return
                cfg = load_app_toolchain()
                build.set_toolchain(cfg)
                out_dir = path.parent / "build"
                adf = emu.prepare_has_adf(path, cfg=cfg, out_dir=out_dir)
            emu.run_adf(adf, ide)
            win.set_status(f"{label} running: {adf.name}")
        except EmulatorLaunchError as exc:
            QMessageBox.warning(win, "Run in Emulator", str(exc))
            win.set_status(f"{label} launch failed")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(win, "Run in Emulator", str(exc))
            win.set_status(f"{label} launch failed")

    def _stop(self) -> None:
        emu = self._host.services.get("emulator")
        emu.stop()
        self._host.main_window.set_status("Emulator stopped")

    def _current_has_path(self) -> Path | None:
        tabs = self._host.main_window.findChild(QTabWidget)
        if tabs is None or tabs.currentWidget() is None:
            return None
        widget = tabs.currentWidget()
        raw = getattr(widget, "path", None) or (
            widget.source_path() if hasattr(widget, "source_path") else None
        )
        if raw is None:
            return None
        path = Path(raw)
        if path.suffix.lower() != ".has":
            return None
        if hasattr(widget, "is_dirty") and widget.is_dirty():
            widget.save()
        return path


plugin_class = EmulatorPlugin
