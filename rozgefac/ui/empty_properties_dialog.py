"""Dialog for one placed screen Empty rectangle."""

from __future__ import annotations

import re
from collections.abc import Iterable

from PySide6.QtWidgets import (
    QCheckBox,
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


class EmptyPropertiesDialog(QDialog):
    """Edit name / active / box for one Empty instance."""

    def __init__(
        self,
        instance,
        parent=None,
        taken_names: Iterable[str] | None = None,
        *,
        max_x: int = 319,
        max_y: int = 255,
        max_w: int = 320,
        max_h: int = 256,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Empty {instance.name}")
        self._deleted = False
        self._original_name = str(instance.name)
        self._taken = {str(name) for name in (taken_names or ()) if str(name) != self._original_name}
        self._max_w = max(1, int(max_w))
        self._max_h = max(1, int(max_h))

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._name = QLineEdit(instance.name)
        self._x = QSpinBox()
        self._x.setRange(0, max(0, int(max_x)))
        self._x.setValue(int(instance.x))
        self._y = QSpinBox()
        self._y.setRange(0, max(0, int(max_y)))
        self._y.setValue(int(instance.y))
        self._w = QSpinBox()
        self._w.setRange(1, self._max_w)
        self._w.setValue(max(1, int(instance.width)))
        self._h = QSpinBox()
        self._h.setRange(1, self._max_h)
        self._h.setValue(max(1, int(instance.height)))
        self._active = QCheckBox("Active")
        self._active.setChecked(bool(instance.active))

        form.addRow("Name", self._name)
        form.addRow("X", self._x)
        form.addRow("Y", self._y)
        form.addRow("W", self._w)
        form.addRow("H", self._h)
        form.addRow(self._active)
        layout.addLayout(form)

        hint = QLabel(
            "Name is a unique HAS identifier used by EmptyFind. "
            "X and Y are the top-left of the rectangle. "
            "Inactive rectangles stay in the table; EmptyHit skips them. "
            "The Amiga program never draws this box."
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

    def box_error(self) -> str | None:
        x = int(self._x.value())
        y = int(self._y.value())
        w = int(self._w.value())
        h = int(self._h.value())
        if x + w > self._max_w or y + h > self._max_h:
            return "The rectangle must stay on the screen."
        return None

    def accept(self) -> None:
        if self._deleted:
            super().accept()
            return
        error = self.name_error() or self.box_error()
        if error:
            QMessageBox.warning(self, "Empty", error)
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
            "width": int(self._w.value()),
            "height": int(self._h.value()),
            "active": self._active.isChecked(),
        }
