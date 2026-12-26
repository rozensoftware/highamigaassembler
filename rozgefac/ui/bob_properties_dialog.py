"""Dialog for one placed screen BOB instance."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)


class BobPropertiesDialog(QDialog):
    """Edit visible / priority / opaque for one BobInstance."""

    def __init__(self, instance, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"BOB {instance.name}")
        self._deleted = False

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._name = QLabel(instance.name)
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

    def _on_delete(self) -> None:
        self._deleted = True
        self.accept()

    @property
    def deleted(self) -> bool:
        return self._deleted

    def values(self) -> dict:
        return {
            "x": int(self._x.value()),
            "y": int(self._y.value()),
            "visible": self._visible.isChecked(),
            "priority": int(self._priority.value()),
            "opaque": bool(self._opaque.currentData()),
        }
