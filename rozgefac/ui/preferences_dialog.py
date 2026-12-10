"""Edit → Preferences: General UI + HAS toolchain + Musashi + Emulator tabs."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from rozgefac.services.ide_settings import IdeSettings, load_ide_settings
from rozgefac.services.toolchain import ToolchainConfig, load_app_toolchain
from rozgefac.ui.toolchain_dialog import ToolchainForm


def _browse_row(edit: QLineEdit, parent: QWidget, *, caption: str, filter: str) -> QWidget:
    row = QWidget(parent)
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(edit, 1)
    btn = QPushButton("Browse…")

    def _pick() -> None:
        start = edit.text().strip() or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(parent, caption, start, filter)
        if path:
            edit.setText(path)

    btn.clicked.connect(_pick)
    layout.addWidget(btn)
    return row


class PreferencesDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        initial_toolchain: ToolchainConfig | None = None,
        initial_ide: IdeSettings | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.resize(720, 600)

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)

        general = QWidget()
        g_layout = QVBoxLayout(general)
        form = QFormLayout()
        ide = initial_ide or load_ide_settings()
        self._wrap = QCheckBox("Wrap long lines")
        self._wrap.setChecked(ide.build_log_word_wrap)
        self._wrap.setToolTip(
            "When off, Build Log uses horizontal scrolling (no wrap).\n"
            "When on, lines wrap to the panel width."
        )
        form.addRow("Build Log", self._wrap)
        g_layout.addLayout(form)
        hint = QLabel(
            "Default is no wrap so long compiler/make lines stay readable with a horizontal scrollbar."
        )
        hint.setWordWrap(True)
        g_layout.addWidget(hint)
        g_layout.addStretch(1)
        tabs.addTab(general, "General")

        self._toolchain = ToolchainForm(
            initial=initial_toolchain or load_app_toolchain(),
            parent=self,
        )
        tabs.addTab(self._toolchain, "HAS Toolchain")

        musashi = QWidget()
        m_layout = QVBoxLayout(musashi)
        m_form = QFormLayout()
        self._musashi_runner = QLineEdit(ide.musashi_runner)
        self._musashi_runner.setPlaceholderText("<has_root>/build/has-musashi-runner")
        self._musashi_cpu = QComboBox()
        self._musashi_cpu.addItems(["68000", "68010", "68EC020", "68020"])
        idx = self._musashi_cpu.findText(ide.musashi_cpu)
        self._musashi_cpu.setCurrentIndex(idx if idx >= 0 else 0)
        self._musashi_cycles = QSpinBox()
        self._musashi_cycles.setRange(1_000, 200_000_000)
        self._musashi_cycles.setSingleStep(100_000)
        self._musashi_cycles.setValue(int(ide.musashi_cycle_budget))
        m_form.addRow("Runner path", self._musashi_runner)
        m_form.addRow("CPU", self._musashi_cpu)
        m_form.addRow("Cycle budget", self._musashi_cycles)
        m_layout.addLayout(m_form)
        m_hint = QLabel(
            "CPU sandbox (Musashi): no Amiga chipset. Build the runner with "
            "./scripts/build_musashi_runner.sh when the path is empty."
        )
        m_hint.setWordWrap(True)
        m_layout.addWidget(m_hint)
        m_layout.addStretch(1)
        tabs.addTab(musashi, "Musashi")

        emu = QWidget()
        e_layout = QVBoxLayout(emu)
        e_form = QFormLayout()
        self._fs_uae = QLineEdit(ide.emulator_fs_uae)
        self._fs_uae.setPlaceholderText("fs-uae (from PATH if empty)")
        self._kickstart = QLineEdit(ide.emulator_kickstart)
        self._kickstart.setPlaceholderText("Required Kickstart ROM path")
        self._model = QComboBox()
        self._model.setEditable(True)
        self._model.addItems(["A600", "A500", "A1200", "A4000"])
        midx = self._model.findText(ide.emulator_amiga_model)
        if midx >= 0:
            self._model.setCurrentIndex(midx)
        else:
            self._model.setEditText(ide.emulator_amiga_model or "A600")
        self._extra = QLineEdit(ide.emulator_extra_args)
        self._extra.setPlaceholderText("Optional extra FS-UAE CLI args")
        e_form.addRow(
            "FS-UAE",
            _browse_row(self._fs_uae, self, caption="Select FS-UAE", filter="All (*);;Executable (*)"),
        )
        e_form.addRow(
            "Kickstart ROM",
            _browse_row(
                self._kickstart,
                self,
                caption="Select Kickstart ROM",
                filter="ROM (*.rom *.bin);;All (*)",
            ),
        )
        e_form.addRow("Amiga model", self._model)
        e_form.addRow("Extra args", self._extra)
        e_layout.addLayout(e_form)
        e_hint = QLabel(
            "Linux FS-UAE launcher only (WinUAE later). Run → Run in FS-UAE builds an ADF "
            "and kill-and-relaunches the IDE-owned emulator process."
        )
        e_hint.setWordWrap(True)
        e_layout.addWidget(e_hint)
        e_layout.addStretch(1)
        tabs.addTab(emu, "Emulator")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def ide_settings(self) -> IdeSettings:
        return IdeSettings(
            build_log_word_wrap=self._wrap.isChecked(),
            musashi_runner=self._musashi_runner.text().strip(),
            musashi_cpu=self._musashi_cpu.currentText().strip() or "68000",
            musashi_cycle_budget=int(self._musashi_cycles.value()),
            emulator_fs_uae=self._fs_uae.text().strip(),
            emulator_kickstart=self._kickstart.text().strip(),
            emulator_amiga_model=(self._model.currentText().strip() or "A600"),
            emulator_extra_args=self._extra.text().strip(),
        )

    def toolchain_config(self) -> ToolchainConfig:
        return self._toolchain.current_config()
