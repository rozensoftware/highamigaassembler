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

from rozgefac.services.emulator_launch import (
    discover_emulator_binary_on_path,
    emulator_default_binary_name,
)
from rozgefac.services.ide_settings import (
    CHIP_MEMORY_KB_CHOICES,
    FAST_MEMORY_KB_CHOICES,
    SLOW_MEMORY_KB_CHOICES,
    IdeSettings,
    default_chip_memory_kb,
    load_ide_settings,
    memory_kb_label,
    normalize_chip_memory_kb,
    normalize_emulator_backend,
    normalize_fast_memory_kb,
    normalize_slow_memory_kb,
)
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
        self._backend = QComboBox()
        self._backend.addItem("FS-UAE", "fs-uae")
        self._backend.addItem("WinUAE", "winuae")
        backend = normalize_emulator_backend(ide.emulator_backend)
        self._emu_paths = {
            "fs-uae": (ide.emulator_fs_uae or "").strip(),
            "winuae": (ide.emulator_winuae or "").strip(),
        }
        self._active_backend = backend
        self._emu_path = QLineEdit()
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
        model_name = self._model.currentText().strip() or "A600"
        self._chip_memory = self._memory_combo(
            CHIP_MEMORY_KB_CHOICES,
            normalize_chip_memory_kb(ide.emulator_chip_memory_kb, model_name),
        )
        self._slow_memory = self._memory_combo(
            SLOW_MEMORY_KB_CHOICES,
            normalize_slow_memory_kb(ide.emulator_slow_memory_kb),
        )
        self._fast_memory = self._memory_combo(
            FAST_MEMORY_KB_CHOICES,
            normalize_fast_memory_kb(ide.emulator_fast_memory_kb),
        )
        self._chip_memory.setToolTip("Chip RAM used by the custom chips and the CPU.")
        self._slow_memory.setToolTip("Slow RAM (bogo RAM) at $C00000, typically trapdoor memory.")
        self._fast_memory.setToolTip("Zorro II Fast RAM. The CPU can use it without chipset contention.")
        self._kbd_joy = QCheckBox("Cursor keys + Ctrl as joystick (port 1)")
        self._kbd_joy.setChecked(bool(ide.emulator_keyboard_joystick))
        self._kbd_joy.setToolTip(
            "FS-UAE: joystick_port_1=keyboard\n"
            "WinUAE: joyport1=kbd2 (cursors; Right Ctrl / Right Alt = fire)\n"
            "Port 0 stays as mouse."
        )
        self._extra = QLineEdit(ide.emulator_extra_args)
        self._extra.setPlaceholderText("Optional extra CLI args for the selected emulator")
        e_form.addRow("Emulator", self._backend)
        e_form.addRow(
            "Path",
            _browse_row(
                self._emu_path,
                self,
                caption="Select emulator binary",
                filter="All (*);;Executable (*)",
            ),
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
        e_form.addRow("Chip RAM", self._chip_memory)
        e_form.addRow("Slow RAM", self._slow_memory)
        e_form.addRow("Fast RAM", self._fast_memory)
        e_form.addRow("Keyboard joystick", self._kbd_joy)
        e_form.addRow("Extra args", self._extra)
        e_layout.addLayout(e_form)
        e_hint = QLabel(
            "Linux: FS-UAE or native WinUAE (deb / PATH). Switching Emulator updates Path "
            "from the saved value or the system install on PATH. Chip, Slow, and Fast RAM "
            "are passed to the emulator when the machine starts. Changing Amiga model sets "
            "Chip RAM to that model's stock size. Run → Run in Emulator builds an ADF and "
            "kill-and-relaunches the IDE-owned process. Keyboard joystick uses host cursor "
            "keys and Right Ctrl/Alt as fire (not Left Ctrl on most layouts)."
        )
        e_hint.setWordWrap(True)
        e_layout.addWidget(e_hint)
        e_layout.addStretch(1)
        tabs.addTab(emu, "Emulator")

        bidx = self._backend.findData(backend)
        self._backend.setCurrentIndex(bidx if bidx >= 0 else 0)
        self._apply_emu_path(backend, discover=True)
        self._backend.currentIndexChanged.connect(self._on_emulator_backend_changed)
        self._model.currentTextChanged.connect(self._on_emulator_model_changed)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_emulator_backend_changed(self, _index: int = 0) -> None:
        self._stash_emu_path()
        backend = normalize_emulator_backend(self._backend.currentData())
        self._active_backend = backend
        self._apply_emu_path(backend, discover=True)

    def _stash_emu_path(self) -> None:
        self._emu_paths[self._active_backend] = self._emu_path.text().strip()

    def _apply_emu_path(self, backend: str, *, discover: bool) -> None:
        path = (self._emu_paths.get(backend) or "").strip()
        if not path and discover:
            path = discover_emulator_binary_on_path(backend)
            if path:
                self._emu_paths[backend] = path
        name = emulator_default_binary_name(backend)
        self._emu_path.setPlaceholderText(f"{name} (from PATH if empty)")
        self._emu_path.setText(path)

    def ide_settings(self) -> IdeSettings:
        self._stash_emu_path()
        backend = normalize_emulator_backend(self._backend.currentData())
        return IdeSettings(
            build_log_word_wrap=self._wrap.isChecked(),
            musashi_runner=self._musashi_runner.text().strip(),
            musashi_cpu=self._musashi_cpu.currentText().strip() or "68000",
            musashi_cycle_budget=int(self._musashi_cycles.value()),
            emulator_backend=backend,
            emulator_fs_uae=self._emu_paths.get("fs-uae", "").strip(),
            emulator_winuae=self._emu_paths.get("winuae", "").strip(),
            emulator_kickstart=self._kickstart.text().strip(),
            emulator_amiga_model=(self._model.currentText().strip() or "A600"),
            emulator_chip_memory_kb=int(self._chip_memory.currentData()),
            emulator_slow_memory_kb=int(self._slow_memory.currentData()),
            emulator_fast_memory_kb=int(self._fast_memory.currentData()),
            emulator_keyboard_joystick=self._kbd_joy.isChecked(),
            emulator_extra_args=self._extra.text().strip(),
        )

    def _memory_combo(self, choices: tuple[int, ...], selected_kb: int) -> QComboBox:
        combo = QComboBox()
        for kb in choices:
            combo.addItem(memory_kb_label(kb), kb)
        index = combo.findData(selected_kb)
        combo.setCurrentIndex(index if index >= 0 else 0)
        return combo

    def _on_emulator_model_changed(self, text: str) -> None:
        key = (text or "").strip().upper()
        if key not in {"A500", "A600", "A1200", "A4000"}:
            return
        chip = default_chip_memory_kb(key)
        index = self._chip_memory.findData(chip)
        if index >= 0:
            self._chip_memory.setCurrentIndex(index)

    def toolchain_config(self) -> ToolchainConfig:
        return self._toolchain.current_config()
