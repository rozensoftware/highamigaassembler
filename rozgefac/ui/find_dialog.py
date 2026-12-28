"""Modeless Find dialog for text editors."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class FindDialog(QDialog):
    find_requested = Signal()
    next_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Find")
        self.setModal(False)
        self.resize(420, 140)

        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Find:"))
        self._phrase = QLineEdit()
        self._phrase.setPlaceholderText("Phrase to find")
        self._phrase.returnPressed.connect(self.find_requested.emit)
        row.addWidget(self._phrase, 1)
        layout.addLayout(row)

        self._project_wide = QCheckBox("Search in all text files in the project")
        layout.addWidget(self._project_wide)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        find_btn = QPushButton("Find")
        find_btn.setDefault(True)
        find_btn.clicked.connect(self.find_requested.emit)
        next_btn = QPushButton("Next")
        next_btn.clicked.connect(self.next_requested.emit)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        buttons.addWidget(find_btn)
        buttons.addWidget(next_btn)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

    def phrase(self) -> str:
        return self._phrase.text()

    def project_wide(self) -> bool:
        return self._project_wide.isChecked()

    def set_phrase(self, text: str, *, select: bool = True) -> None:
        self._phrase.setText(text)
        if select and text:
            self._phrase.selectAll()
        self._phrase.setFocus()

    def focus_phrase(self) -> None:
        self._phrase.setFocus()
        if self._phrase.text():
            self._phrase.selectAll()
