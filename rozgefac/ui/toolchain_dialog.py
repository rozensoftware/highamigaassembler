"""Toolchain preferences form and standalone dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from rozgefac.services.toolchain import (
    ToolchainConfig,
    load_app_toolchain,
    save_app_toolchain,
    validate_toolchain,
)


class ToolchainForm(QWidget):
    """Reusable HAS toolchain fields (Preferences tab / standalone dialog)."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        initial: ToolchainConfig | None = None,
    ) -> None:
        super().__init__(parent)
        cfg = initial or load_app_toolchain()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()

        self._mode = QComboBox()
        self._mode.addItem("Source tree (hasc/ + lib/ + tools/)", "source")
        self._mode.addItem("Wheel (pip hasc + HAS data root for lib/)", "wheel")
        idx = self._mode.findData(cfg.mode)
        self._mode.setCurrentIndex(max(0, idx))

        self._python = QLineEdit(cfg.python)
        self._has_root = QLineEdit(cfg.has_root)
        self._lib_dir = QLineEdit(cfg.lib_dir)
        self._tools_dir = QLineEdit(cfg.tools_dir)
        self._vasm = QLineEdit(cfg.vasm)
        self._vlink = QLineEdit(cfg.vlink)
        self._make = QLineEdit(cfg.make)

        form.addRow("Mode", self._mode)
        form.addRow("Python", self._row_with_browse(self._python, self._browse_python))
        form.addRow("HAS root", self._row_with_browse(self._has_root, self._browse_has_root))
        form.addRow("lib/ override", self._row_with_browse(self._lib_dir, lambda: self._browse_dir(self._lib_dir)))
        form.addRow(
            "tools/ override",
            self._row_with_browse(self._tools_dir, lambda: self._browse_dir(self._tools_dir)),
        )
        form.addRow("vasm", self._vasm)
        form.addRow("vlink", self._vlink)
        form.addRow("make", self._make)
        layout.addLayout(form)

        hint = QLabel(
            "Source mode: HAS root must contain hasc/, lib/, tools/.\n"
            "Wheel mode: hasc comes from the selected Python; HAS root still needs lib/ on disk."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        test_row = QHBoxLayout()
        test_btn = QPushButton("Test toolchain")
        test_btn.clicked.connect(self._test)
        test_row.addWidget(test_btn)
        test_row.addStretch(1)
        layout.addLayout(test_row)

        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setMaximumHeight(160)
        layout.addWidget(self._log)

    @staticmethod
    def _row_with_browse(edit: QLineEdit, browse) -> QWidget:  # noqa: ANN001
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(edit, 1)
        btn = QPushButton("…")
        btn.setFixedWidth(32)
        btn.clicked.connect(browse)
        row.addWidget(btn)
        return w

    def _browse_python(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Python interpreter", self._python.text())
        if path:
            self._python.setText(path)

    def _browse_has_root(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "HAS root", self._has_root.text())
        if path:
            self._has_root.setText(path)

    def _browse_dir(self, edit: QLineEdit) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select directory", edit.text())
        if path:
            edit.setText(path)

    def current_config(self) -> ToolchainConfig:
        return ToolchainConfig(
            mode=str(self._mode.currentData()),
            python=self._python.text().strip(),
            has_root=self._has_root.text().strip(),
            lib_dir=self._lib_dir.text().strip(),
            tools_dir=self._tools_dir.text().strip(),
            vasm=self._vasm.text().strip() or "vasmm68k_mot",
            vlink=self._vlink.text().strip() or "vlink",
            make=self._make.text().strip() or "make",
        )

    def _test(self) -> None:
        result = validate_toolchain(self.current_config())
        self._log.setPlainText("\n".join(result.messages))
        if not result.ok:
            QMessageBox.warning(self, "Toolchain", "Toolchain check reported problems (see log).")


class ToolchainDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        initial: ToolchainConfig | None = None,
        save_as_app_default: bool = True,
        title: str = "HAS Toolchain",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(640, 480)
        self._save_as_app_default = save_as_app_default

        layout = QVBoxLayout(self)
        self._form = ToolchainForm(self, initial=initial)
        layout.addWidget(self._form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._result: ToolchainConfig | None = None

    def current_config(self) -> ToolchainConfig:
        return self._form.current_config()

    def _accept(self) -> None:
        cfg = self.current_config()
        self._result = cfg
        if self._save_as_app_default:
            save_app_toolchain(cfg)
        self.accept()

    def result_config(self) -> ToolchainConfig | None:
        return self._result
