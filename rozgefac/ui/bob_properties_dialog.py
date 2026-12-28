"""Dialog for one placed screen BOB instance."""

from __future__ import annotations

import re
from collections.abc import Iterable

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QPaintEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SPOT_PRESETS = (
    ("tl", "Top-left"),
    ("tr", "Top-right"),
    ("bl", "Bottom-left"),
    ("br", "Bottom-right"),
    ("center", "Center"),
)


def resolve_spot(kind: str, spot_x: int, spot_y: int, width: int, height: int) -> tuple[int, int]:
    """Resolve a Spot to pixels. Matches ``tools.scr_export.resolve_spot``."""
    w = max(1, int(width))
    h = max(1, int(height))
    name = (kind or "tl").strip().lower()
    if name == "tr":
        return w - 1, 0
    if name == "bl":
        return 0, h - 1
    if name == "br":
        return w - 1, h - 1
    if name == "center":
        return w // 2, h // 2
    if name == "custom":
        return max(0, min(int(spot_x), w - 1)), max(0, min(int(spot_y), h - 1))
    return 0, 0


class SpotPreview(QWidget):
    """Small BOB preview. Click or drag to place a custom Spot."""

    spot_changed = Signal()

    def __init__(
        self,
        image: QImage | None,
        width: int,
        height: int,
        kind: str,
        spot_x: int,
        spot_y: int,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._image = image
        self._bob_w = max(1, int(width))
        self._bob_h = max(1, int(height))
        self._kind = (kind or "tl").strip().lower() or "tl"
        self._spot_x = int(spot_x)
        self._spot_y = int(spot_y)
        scale = max(4, min(8, 128 // max(self._bob_w, self._bob_h, 1)))
        self._scale = max(2, scale)
        self.setFixedSize(self._bob_w * self._scale + 2, self._bob_h * self._scale + 2)
        self.setMouseTracking(True)

    def spot(self) -> tuple[str, int, int]:
        kind = self._kind if self._kind in {item[0] for item in _SPOT_PRESETS} | {"custom"} else "tl"
        sx, sy = resolve_spot(kind, self._spot_x, self._spot_y, self._bob_w, self._bob_h)
        if kind == "custom":
            return kind, sx, sy
        return kind, 0, 0

    def set_preset(self, kind: str) -> None:
        self._kind = kind
        self._spot_x, self._spot_y = resolve_spot(kind, 0, 0, self._bob_w, self._bob_h)
        self.update()
        self.spot_changed.emit()

    def set_custom(self, x: int, y: int) -> None:
        self._kind = "custom"
        self._spot_x = max(0, min(int(x), self._bob_w - 1))
        self._spot_y = max(0, min(int(y), self._bob_h - 1))
        self.update()
        self.spot_changed.emit()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(24, 24, 32))
        target = self.rect().adjusted(1, 1, -1, -1)
        if self._image is not None and not self._image.isNull():
            painter.drawImage(target, self._image)
        else:
            painter.fillRect(target, QColor(80, 80, 96))
        sx, sy = resolve_spot(self._kind, self._spot_x, self._spot_y, self._bob_w, self._bob_h)
        cx = 1 + sx * self._scale + self._scale // 2
        cy = 1 + sy * self._scale + self._scale // 2
        painter.setPen(QPen(QColor(255, 220, 40), 1))
        painter.drawLine(cx - 6, cy, cx + 6, cy)
        painter.drawLine(cx, cy - 6, cx, cy + 6)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pick(event.position().toPoint())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._pick(event.position().toPoint())
        super().mouseMoveEvent(event)

    def _pick(self, pos: QPoint) -> None:
        x = (pos.x() - 1) // self._scale
        y = (pos.y() - 1) // self._scale
        self.set_custom(x, y)


class BobPropertiesDialog(QDialog):
    """Edit name / visible / priority / opaque / spot for one BobInstance."""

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

        width = int(getattr(instance, "width", 16) or 16)
        height = int(getattr(instance, "height", 16) or 16)
        image = getattr(instance, "image", None)
        kind = str(getattr(instance, "spot_kind", "tl") or "tl")
        spot_x = int(getattr(instance, "spot_x", 0) or 0)
        spot_y = int(getattr(instance, "spot_y", 0) or 0)
        self._spot = SpotPreview(image, width, height, kind, spot_x, spot_y, self)
        layout.addWidget(QLabel("Spot (rendering origin)"))
        layout.addWidget(self._spot)
        presets = QHBoxLayout()
        for key, label in _SPOT_PRESETS:
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, name=key: self._spot.set_preset(name))
            presets.addWidget(button)
        layout.addLayout(presets)
        self._spot_label = QLabel()
        layout.addWidget(self._spot_label)
        self._spot.spot_changed.connect(self._refresh_spot_label)
        self._refresh_spot_label()

        hint = QLabel(
            "Name is a unique HAS identifier used by BobFind. "
            "X and Y are the Spot on the screen. "
            "Unchecked Visible still creates the BOB at init, but does not paste it. "
            "Higher priority draws on top. "
            "Click the preview to place a custom Spot."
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

    def _refresh_spot_label(self) -> None:
        kind, sx, sy = self._spot.spot()
        px, py = resolve_spot(kind, sx, sy, self._spot._bob_w, self._spot._bob_h)
        if kind == "custom":
            self._spot_label.setText(f"Spot: custom {px}, {py}")
        else:
            self._spot_label.setText(f"Spot: {kind} ({px}, {py})")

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
        kind, spot_x, spot_y = self._spot.spot()
        return {
            "name": self._name.text().strip(),
            "x": int(self._x.value()),
            "y": int(self._y.value()),
            "visible": self._visible.isChecked(),
            "priority": int(self._priority.value()),
            "opaque": bool(self._opaque.currentData()),
            "spot_kind": kind,
            "spot_x": spot_x,
            "spot_y": spot_y,
        }
