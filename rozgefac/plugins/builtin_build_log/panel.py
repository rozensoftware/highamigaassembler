"""Build log panel."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QTextCursor, QTextOption
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI


class BuildLogPanel(QWidget):
    def __init__(self, host: HostAPI, parent=None) -> None:
        super().__init__(parent)
        self._host = host
        self._ide = host.services.get("ide_settings")

        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self.clear)
        toolbar.addWidget(clear_btn)
        self._wrap_cb = QCheckBox("Wrap lines")
        self._wrap_cb.setToolTip("Toggle text wrap (also in Edit → Preferences → General)")
        self._wrap_cb.toggled.connect(self._on_wrap_toggled)
        toolbar.addWidget(self._wrap_cb)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)

        self._log = QPlainTextEdit()
        self._log.setReadOnly(True)
        font = QFont(host.theme.tokens.get("font_mono", "monospace"))
        font.setPointSize(10)
        self._log.setFont(font)
        self._log.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        layout.addWidget(self._log)

        wrap = False
        if self._ide is not None:
            wrap = bool(self._ide.settings.build_log_word_wrap)
            self._ide.changed.connect(self._apply_from_settings)
        self._wrap_cb.blockSignals(True)
        self._wrap_cb.setChecked(wrap)
        self._wrap_cb.blockSignals(False)
        self._apply_wrap(wrap)

        build = host.services.get("build")
        build.build_output.connect(self.append)
        build.build_started.connect(lambda cmd: self.append(f"\n=== {cmd} ===\n"))
        build.build_finished.connect(self._on_finished)

    def _apply_wrap(self, enabled: bool) -> None:
        if enabled:
            self._log.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
            self._log.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        else:
            self._log.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            self._log.setWordWrapMode(QTextOption.WrapMode.NoWrap)

    def _apply_from_settings(self) -> None:
        if self._ide is None:
            return
        enabled = bool(self._ide.settings.build_log_word_wrap)
        self._wrap_cb.blockSignals(True)
        self._wrap_cb.setChecked(enabled)
        self._wrap_cb.blockSignals(False)
        self._apply_wrap(enabled)

    def _on_wrap_toggled(self, checked: bool) -> None:
        self._apply_wrap(checked)
        if self._ide is not None:
            self._ide.set_build_log_word_wrap(checked)

    def append(self, text: str) -> None:
        self._log.moveCursor(QTextCursor.MoveOperation.End)
        self._log.insertPlainText(text)
        self._log.moveCursor(QTextCursor.MoveOperation.End)

    def clear(self) -> None:
        self._log.clear()

    def _on_finished(self, result) -> None:  # noqa: ANN001
        code = getattr(result, "exit_code", "?")
        self.append(f"\n--- finished (exit {code}) ---\n")
