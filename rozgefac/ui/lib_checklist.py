"""Shared library checklist for the New Project wizard and Project Properties."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QScrollArea, QVBoxLayout, QWidget

from rozgefac.services.toolchain import ToolchainConfig, ordered_lib_names


class LibChecklist(QWidget):
    """Scrollable checkboxes for `lib/*.s` names."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        cfg: ToolchainConfig,
        selected: list[str] | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        self._checks: dict[str, QCheckBox] = {}
        chosen = set(selected or [])
        for name in ordered_lib_names(cfg):
            box = QCheckBox(name)
            box.setChecked(name in chosen)
            self._checks[name] = box
            inner_layout.addWidget(box)
        inner_layout.addStretch(1)
        scroll.setWidget(inner)
        layout.addWidget(scroll)

    def selected_libs(self) -> list[str]:
        return [name for name, box in self._checks.items() if box.isChecked()]

    def set_selected(self, selected: list[str]) -> None:
        chosen = set(selected)
        for name, box in self._checks.items():
            box.setChecked(name in chosen)
