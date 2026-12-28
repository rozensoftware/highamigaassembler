"""BOBs dock: list linked bob/atlas prefabs for the Screen editor."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QByteArray, QMimeData, QSize, Qt
from PySide6.QtGui import QColor, QDrag, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI
from rozgefac.services.bob_prefabs import (
    BOB_MIME,
    BobPrefab,
    empty_prefab,
    list_bob_prefabs,
    prefab_to_mime,
)


class BobPrefabList(QListWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(48, 48))
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setDragEnabled(True)
        self.setSelectionMode(QListWidget.SelectionMode.SingleSelection)

    def startDrag(self, supportedActions) -> None:  # noqa: N802
        item = self.currentItem()
        if item is None:
            return
        prefab = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(prefab, BobPrefab):
            return
        mime = QMimeData()
        mime.setData(BOB_MIME, QByteArray(prefab_to_mime(prefab).encode("utf-8")))
        drag = QDrag(self)
        drag.setMimeData(mime)
        if not item.icon().isNull():
            drag.setPixmap(item.icon().pixmap(48, 48))
        drag.exec(Qt.DropAction.CopyAction)


class BobBrowserPanel(QWidget):
    def __init__(self, host: HostAPI, parent=None) -> None:
        super().__init__(parent)
        self._host = host
        self._assets = host.services.get("assets") if host.services.has("assets") else None
        self._screen_edit = (
            host.services.get("screen_edit") if host.services.has("screen_edit") else None
        )
        layout = QVBoxLayout(self)
        self._hint = QLabel(
            "Drag Empty, a BOB, or an animation onto the Screen editor, or click a prefab and then click the screen. With the Animation editor open, click a BOB to arm Add frame."
        )
        self._hint.setWordWrap(True)
        layout.addWidget(self._hint)
        self._list = BobPrefabList()
        layout.addWidget(self._list, 1)
        self._list.itemClicked.connect(self._on_clicked)
        if self._screen_edit is not None:
            self._screen_edit.prefab_armed.connect(self._on_prefab_armed)

        selection = host.services.get("selection") if host.services.has("selection") else None
        if selection is not None:
            selection.project_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        self._list.clear()
        root = self._host.project.root
        prefabs = [empty_prefab(), *list_bob_prefabs(root)]
        if len(prefabs) == 1:
            self._hint.setText(
                "Empty is always available. Add a #import bob or atlas in Add Asset…, then refresh. Saved .anim clips also appear here."
            )
        else:
            self._hint.setText(
                "Drag Empty, a BOB, or an animation onto the Screen editor, or click a prefab and then click the screen. With the Animation editor open, click a BOB to arm Add frame."
            )
        for prefab in prefabs:
            item = QListWidgetItem(prefab.display_name)
            item.setData(Qt.ItemDataRole.UserRole, prefab)
            icon = self._icon_for(prefab, root)
            if icon is not None:
                item.setIcon(icon)
            self._list.addItem(item)

    def _on_clicked(self, item: QListWidgetItem) -> None:
        prefab = item.data(Qt.ItemDataRole.UserRole)
        if self._screen_edit is not None and isinstance(prefab, BobPrefab):
            self._screen_edit.arm_prefab(prefab)

    def _on_prefab_armed(self, prefab) -> None:
        if prefab is not None:
            return
        self._list.clearSelection()
        self._list.setCurrentRow(-1)

    def _icon_for(self, prefab: BobPrefab, root: Optional[Path]) -> Optional[QIcon]:
        if prefab.kind == "empty":
            pix = QPixmap(48, 48)
            pix.fill(QColor(24, 24, 32))
            painter = QPainter(pix)
            painter.setPen(QPen(QColor(80, 200, 255), 2))
            painter.drawRect(8, 12, 32, 24)
            painter.end()
            return QIcon(pix)
        image = self._image_for(prefab, root)
        if image is None or image.isNull():
            return None
        pix = QPixmap.fromImage(image).scaled(
            48,
            48,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        return QIcon(pix)

    def _image_for(self, prefab: BobPrefab, root: Optional[Path]) -> Optional[QImage]:
        if self._assets is None or root is None:
            return None
        try:
            if prefab.kind == "anim":
                first = None
                for item in list_bob_prefabs(root, include_anims=False):
                    if item.label == prefab.frame:
                        first = item
                        break
                if first is None:
                    return None
                return self._image_for(first, root)
            if prefab.kind == "bob":
                preview = self._assets.load_image(root / prefab.source_path)
                return self._assets.to_qimage(preview)
            if prefab.sheet_path:
                preview = self._assets.load_image(Path(prefab.sheet_path))
                sheet = self._assets.to_qimage(preview)
                cropped = sheet.copy(
                    prefab.sheet_x, prefab.sheet_y, prefab.sheet_w, prefab.sheet_h
                )
                if prefab.rotated:
                    from PySide6.QtGui import QTransform

                    cropped = cropped.transformed(QTransform().rotate(-90))
                return cropped
        except Exception:  # noqa: BLE001
            return None
        return None
