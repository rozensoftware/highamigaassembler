"""Musashi CPU sandbox debugger plugin."""

from __future__ import annotations

from rozgefac.core.plugin_api import ActionContribution, HostAPI, PanelContribution, Plugin

from .panel import CpuDebugPanel


class CpuDebugPlugin(Plugin):
    id = "builtin_cpu_debug"
    name = "CPU Debug (Musashi)"
    version = "0.2.0"

    def activate(self, host: HostAPI) -> None:
        self._host = host
        host.register_panel(
            PanelContribution(
                id="cpu_debug",
                title="CPU Debug",
                factory=lambda h: CpuDebugPanel(h),
                default_area="right",
                visible_by_default=True,
            )
        )
        host.register_action(
            ActionContribution(
                id="run.musashi",
                text="Run in Musashi…",
                callback=self._run,
                menu="Run",
                shortcut="Ctrl+F5",
                toolbar=False,
            )
        )
        host.register_action(
            ActionContribution(
                id="run.musashi_step_over",
                text="Step Over (HAS)",
                callback=self._step_over,
                menu="Run",
                shortcut="F10",
            )
        )
        host.register_action(
            ActionContribution(
                id="run.musashi_step",
                text="Step Instruction",
                callback=self._step,
                menu="Run",
                shortcut="Shift+F10",
            )
        )
        host.register_action(
            ActionContribution(
                id="run.musashi_continue",
                text="Continue",
                callback=self._cont,
                menu="Run",
                shortcut="F5",
            )
        )
        host.register_action(
            ActionContribution(
                id="run.musashi_stop",
                text="Stop Musashi Session",
                callback=self._stop,
                menu="Run",
            )
        )

    def _panel(self) -> CpuDebugPanel | None:
        from PySide6.QtWidgets import QDockWidget

        dock = self._host.main_window.findChild(QDockWidget, "cpu_debug")
        if dock is None:
            return None
        w = dock.widget()
        return w if isinstance(w, CpuDebugPanel) else None

    def _run(self) -> None:
        from PySide6.QtWidgets import QDockWidget

        panel = self._panel()
        if panel is not None:
            panel.run_current_has()
            dock = self._host.main_window.findChild(QDockWidget, "cpu_debug")
            if dock is not None:
                dock.show()
                dock.raise_()

    def _step_over(self) -> None:
        dbg = self._host.services.get("debug")
        if not dbg.is_active:
            self._run()
            return
        panel = self._panel()
        if panel is not None:
            panel._step_over_has()
            return
        try:
            dbg.step_over_has()
        except Exception as exc:  # noqa: BLE001
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(self._host.main_window, "Musashi", str(exc))

    def _step(self) -> None:
        dbg = self._host.services.get("debug")
        if not dbg.is_active:
            self._run()
            return
        try:
            dbg.step()
        except Exception as exc:  # noqa: BLE001
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(self._host.main_window, "Musashi", str(exc))

    def _cont(self) -> None:
        dbg = self._host.services.get("debug")
        if not dbg.is_active:
            return
        try:
            dbg.cont()
        except Exception as exc:  # noqa: BLE001
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(self._host.main_window, "Musashi", str(exc))

    def _stop(self) -> None:
        self._host.services.get("debug").stop()


plugin_class = CpuDebugPlugin
