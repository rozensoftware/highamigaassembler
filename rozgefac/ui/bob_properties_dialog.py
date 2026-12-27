"""Dialog for one placed screen BOB instance."""

from __future__ import annotations

import re
from collections.abc import Iterable

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class BobPropertiesDialog(QDialog):
    """Edit name / visible / priority / opaque for one BobInstance."""

    def __init__(self, instance, parent=None, taken_names: Iterable[str] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"BOB {instance.name}")
        self._deleted = False
        self._original_name = str(instance.name)
        self._taken = {str(name) for name in (taken_names or ()) if str(name) != self._original_name}

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._name = QLineEdit(instance.name)
        self._prefab = QLabel(instance.prefab)
        self._x = QSpinBox()
        self._x.setRange(0, 639)
        self._x.setValue(int(instance.x))
        self._y = QSpinBox()
        self._y.setRange(0, 255)
        self._y.setValue(int(instance.y))
        self._visible = QCheckBox("Visible")
        self._visible.setChecked(bool(instance.visible))
        self._priority = QSpinBox()
        self._priority.setRange(-32768, 32767)
        self._priority.setValue(int(instance.priority))
        self._opaque = QComboBox()
        self._opaque.addItem("Transparent", False)
        self._opaque.addItem("Opaque", True)
        self._opaque.setCurrentIndex(1 if instance.opaque else 0)

        form.addRow("Name", self._name)
        form.addRow("Prefab", self._prefab)
        form.addRow("X", self._x)
        form.addRow("Y", self._y)
        form.addRow(self._visible)
        form.addRow("Priority", self._priority)
        form.addRow("Opaque", self._opaque)
        layout.addLayout(form)

        hint = QLabel(
            "Name is a unique HAS identifier used by BobFind. "
            "Unchecked Visible still creates the BOB at init, but does not paste it. "
            "Higher priority draws on top."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        delete_btn = QPushButton("Delete")
        delete_btn.clicked.connect(self._on_delete)
        layout.addWidget(delete_btn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        base_width = self.sizeHint().width()
        self.setMinimumWidth(base_width * 3)
        self.resize(base_width * 3, self.sizeHint().height())

    def _on_delete(self) -> None:
        self._deleted = True
        super().accept()

    def name_error(self) -> str | None:
        name = self._name.text().strip()
        if not name:
            return "Name cannot be empty."
        if not _NAME_RE.match(name):
            return "Name must be a HAS identifier."
        if name in self._taken:
            return f"Name {name!r} is already used on this screen."
        return None

    def accept(self) -> None:
        if self._deleted:
            super().accept()
            return
        error = self.name_error()
        if error:
            QMessageBox.warning(self, "BOB name", error)
            return
        super().accept()

    @property
    def deleted(self) -> bool:
        return self._deleted

    def values(self) -> dict:
        return {
            "name": self._name.text().strip(),
            "x": int(self._x.value()),
            "y": int(self._y.value()),
            "visible": self._visible.isChecked(),
            "priority": int(self._priority.value()),
            "opaque": bool(self._opaque.currentData()),
        }
