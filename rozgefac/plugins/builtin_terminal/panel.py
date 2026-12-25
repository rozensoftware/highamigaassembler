"""Terminal dock: interactive host shell at the project path."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI
from rozgefac.services.terminal_session import TerminalSession, terminal_cwd

from .widget import TerminalView


class TerminalPanel(QWidget):
    def __init__(self, host: HostAPI, parent=None) -> None:
        super().__init__(parent)
        self._host = host
        self._session_cwd: Optional[Path] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        toolbar = QHBoxLayout()
        self._restart_btn = QPushButton("Restart")
        self._restart_btn.setToolTip("Restart the shell in the current project folder")
        self._restart_btn.clicked.connect(self.restart)
        toolbar.addWidget(self._restart_btn)
        self._status = QLabel("")
        toolbar.addWidget(self._status, 1)
        layout.addLayout(toolbar)

        self._view = TerminalView(host, self)
        self._view.session_exited.connect(self._on_session_exited)
        layout.addWidget(self._view, 1)

        selection = host.services.get("selection") if host.services.has("selection") else None
        if selection is not None:
            selection.project_changed.connect(self._on_project_changed)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

        self.restart()

    def restart(self) -> None:
        cwd = terminal_cwd(self._host.project.root)
        self._session_cwd = cwd
        cols, rows = self._view.grid_size()
        session = TerminalSession(cwd, cols=cols, rows=rows)
        self._view.start_session(session)
        self._status.setText(str(cwd))
        self._view.setFocus()

    def shutdown(self) -> None:
        self._view.stop_session()

    def closeEvent(self, event) -> None:  # noqa: ANN001, N802
        self.shutdown()
        super().closeEvent(event)

    def _on_project_changed(self) -> None:
        cwd = terminal_cwd(self._host.project.root)
        if self._session_cwd is not None and cwd == self._session_cwd:
            return
        self.restart()

    def _on_session_exited(self, code: int) -> None:
        self._status.setText(f"Shell exited ({code}) — Restart to open a new session")
