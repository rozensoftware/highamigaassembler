"""Visual editor for `.scr` screen documents."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI
from rozgefac.services.bob_prefabs import BOB_MIME, BobPrefab, list_bob_prefabs, prefab_from_mime
from rozgefac.ui.bob_properties_dialog import BobPropertiesDialog

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MODE_LORES = "320x256x32"
MODE_HIRES = "640x256x16"


def screen_name_from_filename(text: str) -> Optional[str]:
    name = Path(text).name
    if name.lower().endswith(".scr"):
        name = name[:-4]
    if _NAME_RE.match(name):
        return name
    return None


def default_scr_text(name: str) -> str:
    return (
        f"SCREEN {name}\n"
        "FORMAT 1\n"
        f"MODE {MODE_LORES}\n"
        "BACKGROUND COLOR $000\n"
    )


def _import_scr_export(host: HostAPI):
    try:
        from tools import scr_export
        return scr_export
    except ImportError:
        roots = []
        try:
            cfg = host.project.toolchain()
            has_root = cfg.resolved_has_root()
            if has_root:
                roots.append(Path(has_root))
        except Exception:  # noqa: BLE001
            pass
        roots.append(Path(__file__).resolve().parents[3])
        for root in roots:
            root_s = str(root)
            if root_s not in sys.path:
                sys.path.insert(0, root_s)
            try:
                from tools import scr_export
                return scr_export
            except ImportError:
                continue
        raise


def _rgb4_to_qcolor(value: int) -> QColor:
    r = ((value >> 8) & 0xF) * 17
    g = ((value >> 4) & 0xF) * 17
    b = (value & 0xF) * 17
    return QColor(r, g, b)


@dataclass
class PlacedBob:
    name: str
    prefab: str
    source_path: str
    frame: Optional[str] = None
    x: int = 0
    y: int = 0
    visible: bool = True
    priority: int = 0
    opaque: bool = False
    width: int = 16
    height: int = 16
    image: Optional[QImage] = None


def _parse_rgb4_text(text: str) -> int:
    raw = text.strip()
    if raw.startswith("$"):
        value = int(raw[1:], 16)
    elif raw.lower().startswith("0x"):
        value = int(raw, 16)
    else:
        value = int(raw, 10)
    if value < 0 or value > 0xFFF:
        raise ValueError("COLOR must be $000..$FFF")
    return value


class ScreenCanvas(QWidget):
    cell_painted = Signal(int, int)
    pointer_pressed = Signal(int, int)
    pointer_moved = Signal(int, int)
    pointer_released = Signal(int, int)
    prefab_dropped = Signal(object, int, int)
    delete_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scale = 2
        self._width = 320
        self._height = 256
        self._image = QImage(self._width, self._height, QImage.Format.Format_RGB32)
        self._image.fill(QColor(0, 0, 0))
        self._overlays: list[tuple[QRect, bool, bool]] = []
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._update_size()

    def set_mode_size(self, width: int, height: int) -> None:
        self._width = width
        self._height = height
        self._scale = 2 if width <= 320 else 1
        self._image = QImage(self._width, self._height, QImage.Format.Format_RGB32)
        self._image.fill(QColor(0, 0, 0))
        self._update_size()
        self.update()

    def set_image(self, image: QImage) -> None:
        self._image = image.convertToFormat(QImage.Format.Format_RGB32)
        self.update()

    def set_overlays(self, overlays: list[tuple[QRect, bool, bool]]) -> None:
        """Each overlay is (playfield rect, selected, invisible)."""
        self._overlays = overlays
        self.update()

    def image(self) -> QImage:
        return self._image

    def _update_size(self) -> None:
        self.setFixedSize(self._width * self._scale, self._height * self._scale)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(self.rect(), self._image)
        for rect, selected, invisible in self._overlays:
            mapped = QRect(
                rect.x() * self._scale,
                rect.y() * self._scale,
                max(1, rect.width() * self._scale),
                max(1, rect.height() * self._scale),
            )
            if invisible:
                painter.setPen(QPen(QColor(255, 220, 80), 1, Qt.PenStyle.DashLine))
                painter.drawRect(mapped)
            if selected:
                painter.setPen(QPen(QColor(80, 200, 255), 2, Qt.PenStyle.SolidLine))
                painter.drawRect(mapped)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.setFocus()
        pos = self._playfield_pos(event.position().toPoint())
        if pos is None:
            return
        self.pointer_pressed.emit(pos.x(), pos.y())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = self._playfield_pos(event.position().toPoint())
        if pos is None:
            return
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.pointer_moved.emit(pos.x(), pos.y())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = self._playfield_pos(event.position().toPoint())
        if pos is None:
            return
        self.pointer_released.emit(pos.x(), pos.y())

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_requested.emit()
            return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasFormat(BOB_MIME):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        if not event.mimeData().hasFormat(BOB_MIME):
            event.ignore()
            return
        payload = bytes(event.mimeData().data(BOB_MIME)).decode("utf-8")
        prefab = prefab_from_mime(payload)
        pos = self._playfield_pos(event.position().toPoint())
        if prefab is None or pos is None:
            event.ignore()
            return
        self.prefab_dropped.emit(prefab, pos.x(), pos.y())
        event.acceptProposedAction()

    def _playfield_pos(self, pos: QPoint) -> Optional[QPoint]:
        x = pos.x() // self._scale
        y = pos.y() // self._scale
        if 0 <= x < self._width and 0 <= y < self._height:
            return QPoint(x, y)
        return None

    def _emit_cell(self, pos: QPoint) -> None:
        mapped = self._playfield_pos(pos)
        if mapped is not None:
            self.cell_painted.emit(mapped.x(), mapped.y())


class ScrEditor(QWidget):
    def __init__(self, host: HostAPI, path: str) -> None:
        super().__init__()
        self._host = host
        self.path = Path(path)
        self._scr = _import_scr_export(host)
        self._dirty = False
        self._loading = False
        self._assets = host.services.get("assets") if host.services.has("assets") else None
        self._bg_image: Optional[QImage] = None
        self._bg_dither = "fs"
        self._tileset_image: Optional[QImage] = None
        self._tile_pixmaps: list[QPixmap] = []
        self._map: list[list[int]] = []
        self._selected_cell = 1
        self._erase = False
        self._double_buffer = True
        self._bobs: list[PlacedBob] = []
        self._selected_bob: Optional[str] = None
        self._drag_bob: Optional[str] = None
        self._drag_offset = QPoint(0, 0)
        self._press_pos: Optional[QPoint] = None
        self._bob_moved = False
        self._maze_painting = False
        self._screen_edit = (
            host.services.get("screen_edit") if host.services.has("screen_edit") else None
        )

        root = QHBoxLayout(self)
        side = QVBoxLayout()
        root.addLayout(side, 0)

        self._error = QLabel("")
        self._error.setWordWrap(True)
        self._error.setStyleSheet("color: #e07070;")
        side.addWidget(self._error)

        form_box = QGroupBox("Screen")
        form = QFormLayout(form_box)
        self._name = QLineEdit()
        self._mode = QComboBox()
        self._mode.addItem(MODE_LORES, MODE_LORES)
        self._mode.addItem(MODE_HIRES, MODE_HIRES)
        self._bg_kind = QComboBox()
        self._bg_kind.addItem("Color", "color")
        self._bg_kind.addItem("Image", "image")
        self._color = QLineEdit("$000")
        self._image_path = QLineEdit()
        image_row = QHBoxLayout()
        image_row.addWidget(self._image_path, 1)
        browse_image = QPushButton("Browse…")
        browse_image.clicked.connect(self._browse_image)
        image_row.addWidget(browse_image)
        form.addRow("Name", self._name)
        form.addRow("Mode", self._mode)
        form.addRow("Background", self._bg_kind)
        form.addRow("Color", self._color)
        form.addRow("Image", image_row)
        self._double_buf = QCheckBox("Double buffered")
        self._double_buf.setChecked(True)
        form.addRow(self._double_buf)
        self._bob_warning = QLabel("")
        self._bob_warning.setWordWrap(True)
        self._bob_warning.setStyleSheet("color: #d0b060;")
        form.addRow(self._bob_warning)
        side.addWidget(form_box)

        self._tile_box = QGroupBox("Tileset / maze")
        tile_form = QFormLayout(self._tile_box)
        self._tileset_path = QLineEdit()
        tileset_row = QHBoxLayout()
        tileset_row.addWidget(self._tileset_path, 1)
        browse_tiles = QPushButton("Load…")
        browse_tiles.clicked.connect(self._browse_tileset)
        tileset_row.addWidget(browse_tiles)
        self._tile_size = QComboBox()
        self._tile_size.addItem("16", 16)
        self._tile_size.addItem("32", 32)
        self._palette = QListWidget()
        self._palette.setViewMode(QListWidget.ViewMode.IconMode)
        from PySide6.QtCore import QSize

        self._palette.setIconSize(QSize(32, 32))
        self._palette.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._palette.setMaximumHeight(180)
        erase_btn = QPushButton("Empty / erase")
        erase_btn.clicked.connect(self._select_erase)
        clear_tiles = QPushButton("Clear tileset")
        clear_tiles.clicked.connect(self._clear_tileset)
        tile_form.addRow("Tileset", tileset_row)
        tile_form.addRow("Tile", self._tile_size)
        tile_form.addRow(self._palette)
        tile_form.addRow(erase_btn)
        tile_form.addRow(clear_tiles)
        side.addWidget(self._tile_box)
        side.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(False)
        self._canvas = ScreenCanvas()
        self._canvas.pointer_pressed.connect(self._on_canvas_pressed)
        self._canvas.pointer_moved.connect(self._on_canvas_moved)
        self._canvas.pointer_released.connect(self._on_canvas_released)
        self._canvas.prefab_dropped.connect(self._on_prefab_dropped)
        self._canvas.delete_requested.connect(self.delete_selected_bob)
        scroll.setWidget(self._canvas)
        root.addWidget(scroll, 1)

        self._name.editingFinished.connect(self._on_changed)
        self._mode.currentIndexChanged.connect(self._on_mode_changed)
        self._bg_kind.currentIndexChanged.connect(self._on_changed)
        self._color.editingFinished.connect(self._on_changed)
        self._image_path.editingFinished.connect(self._on_changed)
        self._tileset_path.editingFinished.connect(self._on_tileset_edited)
        self._tile_size.currentIndexChanged.connect(self._on_tile_size_changed)
        self._palette.currentRowChanged.connect(self._on_palette_row)
        self._double_buf.toggled.connect(self._on_changed)

        self._load_from_disk()
        if self._screen_edit is not None:
            self._screen_edit.set_active_editor(self)

    def is_dirty(self) -> bool:
        return self._dirty

    def source_path(self) -> Path:
        return self.path

    def save(self) -> bool:
        try:
            text = self._scr.dump_scr(self._build_doc())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(text, encoding="utf-8")
            self._set_dirty(False)
            self._error.setText("")
            return True
        except (self._scr.ScrError, ValueError, OSError) as exc:
            QMessageBox.critical(self, "Save", str(exc))
            return False

    def save_as(self) -> bool:
        start = str(self._host.project.root or self.path.parent or Path.cwd())
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Screen As",
            str(Path(start) / self.path.name),
            "Screen (*.scr);;All (*.*)",
        )
        if not path:
            return False
        self.path = Path(path)
        return self.save()

    def paint_cell(self, col: int, row: int, cell: Optional[int] = None) -> None:
        """Paint one maze cell. Used by the canvas and by tests."""
        if not self._map:
            return
        if row < 0 or col < 0 or row >= len(self._map) or col >= len(self._map[0]):
            return
        value = 0 if self._erase else self._selected_cell
        if cell is not None:
            value = cell
        if self._map[row][col] == value:
            return
        self._map[row][col] = value
        self._rebuild_preview()
        self._set_dirty(True)

    def _load_from_disk(self) -> None:
        self._loading = True
        try:
            if self.path.is_file():
                doc = self._scr.load_scr(self.path)
            else:
                ident = screen_name_from_filename(self.path.name) or "new_screen"
                doc = self._scr.parse_scr_text(default_scr_text(ident), self.path)
            self._apply_doc(doc)
            self._error.setText("")
        except self._scr.ScrError as exc:
            self._error.setText(str(exc))
        finally:
            self._loading = False
            self._set_dirty(False)

    def _apply_doc(self, doc) -> None:
        self._name.setText(doc.name)
        self._mode.setCurrentIndex(0 if doc.mode == MODE_LORES else 1)
        self._bg_kind.setCurrentIndex(0 if doc.background_kind == "color" else 1)
        if doc.color is not None:
            self._color.setText(f"${doc.color:03X}")
        self._image_path.setText(doc.image_path or "")
        self._bg_dither = doc.dither or "fs"
        self._tileset_path.setText(doc.tileset_path or "")
        if doc.tile_size == 32:
            self._tile_size.setCurrentIndex(1)
        else:
            self._tile_size.setCurrentIndex(0)
        if doc.map_cells:
            self._map = [list(row) for row in doc.map_cells]
        else:
            self._map = []
        self._double_buffer = bool(getattr(doc, "double_buffer", True))
        self._double_buf.setChecked(self._double_buffer)
        self._bobs = []
        for instance in getattr(doc, "bob_instances", ()):
            placed = PlacedBob(
                name=instance.name,
                prefab=instance.prefab,
                source_path=instance.source_path,
                frame=instance.frame,
                x=instance.x,
                y=instance.y,
                visible=instance.visible,
                priority=instance.priority,
                opaque=instance.opaque,
            )
            self._hydrate_bob(placed)
            self._bobs.append(placed)
        self._selected_bob = None
        self._reload_images()
        self._sync_tile_controls()
        self._rebuild_preview()

    def _current_mode(self) -> str:
        return str(self._mode.currentData())

    def _current_tile(self) -> int:
        return int(self._tile_size.currentData())

    def _lores(self) -> bool:
        return self._current_mode() == MODE_LORES

    def _has_tileset(self) -> bool:
        return bool(self._tileset_path.text().strip()) and self._lores()

    def _resolve_rel(self, rel: str) -> Path:
        path = Path(rel)
        if path.is_absolute():
            return path
        return (self.path.parent / path).resolve()

    def _rel_to_scr(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.path.parent.resolve()).as_posix()
        except ValueError:
            return path.as_posix()

    def _converted_background(self, width: int, height: int) -> QImage:
        from rozgefac.services.tool_loader import load_tool

        mode = "lores" if width <= 320 else "hires"
        importer = load_tool("image_importer", "image_importer.py")
        rgb = importer.preview_picture_rgb(
            str(self._resolve_rel(self._image_path.text().strip())),
            mode=mode,
            dither=self._bg_dither,
        )
        if rgb.size != (width, height):
            raise RuntimeError(
                f"Converted background is {rgb.size[0]}x{rgb.size[1]}, expected {width}x{height}"
            )
        raw = rgb.convert("RGB").tobytes("raw", "RGB")
        converted = QImage(raw, width, height, width * 3, QImage.Format.Format_RGB888)
        return converted.copy().convertToFormat(QImage.Format.Format_RGB32)

    def _load_qimage(self, path: Path) -> QImage:
        if self._assets is None:
            raise RuntimeError("Asset preview service is not available")
        preview = self._assets.load_image(path)
        return self._assets.to_qimage(preview)

    def _reload_images(self) -> None:
        self._bg_image = None
        self._tileset_image = None
        self._tile_pixmaps = []
        self._palette.clear()
        if self._bg_kind.currentData() == "image" and self._image_path.text().strip():
            try:
                self._bg_image = self._load_qimage(self._resolve_rel(self._image_path.text().strip()))
            except Exception as exc:  # noqa: BLE001
                self._error.setText(str(exc))
        if self._has_tileset():
            try:
                image = self._load_qimage(self._resolve_rel(self._tileset_path.text().strip()))
                self._tileset_image = image
                self._slice_tiles(image, self._current_tile())
            except Exception as exc:  # noqa: BLE001
                self._error.setText(str(exc))

    def _slice_tiles(self, image: QImage, tile: int) -> None:
        self._tile_pixmaps = []
        self._palette.clear()
        if image.width() % tile or image.height() % tile:
            self._error.setText(
                f"Tileset size {image.width()}x{image.height()} is not a multiple of {tile}"
            )
            return
        cols = image.width() // tile
        rows = image.height() // tile
        for index in range(cols * rows):
            tx = (index % cols) * tile
            ty = (index // cols) * tile
            pix = QPixmap.fromImage(image.copy(QRect(tx, ty, tile, tile))).scaled(
                32, 32, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation
            )
            self._tile_pixmaps.append(pix)
            item = QListWidgetItem(str(index + 1))
            item.setIcon(pix)
            self._palette.addItem(item)
        if self._palette.count():
            self._palette.setCurrentRow(0)
            self._selected_cell = 1
            self._erase = False

    def _ensure_map(self) -> None:
        tile = self._current_tile()
        cols, rows = self._scr.map_size_for_tile(tile)
        if (
            len(self._map) == rows
            and self._map
            and len(self._map[0]) == cols
        ):
            return
        self._map = [[0 for _ in range(cols)] for _ in range(rows)]

    def _rebuild_preview(self) -> None:
        mode = self._current_mode()
        width = 320 if mode == MODE_LORES else 640
        height = 256
        self._canvas.set_mode_size(width, height)
        image = QImage(width, height, QImage.Format.Format_RGB32)
        if self._bg_kind.currentData() == "image" and self._bg_image is not None:
            try:
                image = self._converted_background(width, height)
            except Exception as exc:  # noqa: BLE001
                self._error.setText(str(exc))
                image.fill(QColor(0, 0, 0))
        else:
            try:
                color = _parse_rgb4_text(self._color.text())
            except ValueError:
                color = 0
            image.fill(_rgb4_to_qcolor(color))
        if self._has_tileset() and self._tileset_image is not None and self._map:
            tile = self._current_tile()
            painter = QPainter(image)
            cols = self._tileset_image.width() // tile
            for row_i, row in enumerate(self._map):
                for col_i, cell in enumerate(row):
                    if cell <= 0:
                        continue
                    index = cell - 1
                    tx = (index % cols) * tile
                    ty = (index // cols) * tile
                    painter.drawImage(
                        QPoint(col_i * tile, row_i * tile),
                        self._tileset_image,
                        QRect(tx, ty, tile, tile),
                    )
            painter.end()
        if self._has_tileset() and self._map:
            painter = QPainter(image)
            painter.setPen(QPen(QColor(255, 255, 255, 40)))
            tile = self._current_tile()
            for x in range(0, width, tile):
                painter.drawLine(x, 0, x, height)
            for y in range(0, height, tile):
                painter.drawLine(0, y, width, y)
            painter.end()
        self._paint_bobs(image)
        self._canvas.set_image(image)
        self._sync_overlays()
        self._refresh_bob_warning()

    def _build_doc(self):
        name = self._name.text().strip()
        mode = self._current_mode()
        bg_kind = str(self._bg_kind.currentData())
        tiles = self._has_tileset()
        double_buffer = self._double_buf.isChecked()
        format3 = bool(self._bobs) or not double_buffer
        if format3:
            fmt = 3
        elif tiles:
            fmt = 2
        else:
            fmt = 1
        lines = [
            f"SCREEN {name}",
            f"FORMAT {fmt}",
            f"MODE {mode}",
        ]
        if bg_kind == "color" or tiles:
            lines.append(f"BACKGROUND COLOR {self._color.text().strip()}")
        else:
            lines.append(f'BACKGROUND IMAGE "{self._image_path.text().strip()}"')
            if self._bg_dither and self._bg_dither != "fs":
                lines.append(f"DITHER {self._bg_dither}")
        if format3:
            lines.append(f"DOUBLEBUFFER {'yes' if double_buffer else 'no'}")
            for bob in self._bobs:
                lines.append(self._scr.format_bob_line(self._bob_to_instance(bob)))
        if tiles:
            self._ensure_map()
            lines.append(f'TILESET "{self._tileset_path.text().strip()}"')
            lines.append(f"TILE {self._current_tile()}")
            lines.append("MAP")
            for row in self._map:
                lines.append(" ".join(str(cell) for cell in row))
        return self._scr.parse_scr_text("\n".join(lines) + "\n", self.path)

    def _sync_tile_controls(self) -> None:
        enabled = self._lores()
        self._tile_box.setEnabled(enabled)
        if not enabled:
            self._bg_kind.setEnabled(True)
        color_mode = self._bg_kind.currentData() == "color" or self._has_tileset()
        self._color.setEnabled(color_mode)
        self._image_path.setEnabled(self._bg_kind.currentData() == "image" and not self._has_tileset())

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        parent = self.parent()
        from PySide6.QtWidgets import QTabWidget

        tabs = self.window().findChild(QTabWidget) if self.window() else None
        if isinstance(tabs, QTabWidget):
            idx = tabs.indexOf(self)
            if idx >= 0:
                tabs.setTabText(idx, self.path.name + (" *" if dirty else ""))
        _ = parent

    def _on_changed(self) -> None:
        if self._loading:
            return
        self._reload_images()
        self._sync_tile_controls()
        self._rebuild_preview()
        self._set_dirty(True)

    def _on_mode_changed(self) -> None:
        if self._loading:
            return
        if not self._lores() and self._tileset_path.text().strip():
            self._tileset_path.clear()
            self._map = []
            self._error.setText("Hires screens keep mode and background only; tileset cleared.")
        self._on_changed()

    def _on_tile_size_changed(self) -> None:
        if self._loading:
            return
        if self._has_tileset():
            self._map = []
            self._ensure_map()
            self._reload_images()
        self._on_changed()

    def _on_tileset_edited(self) -> None:
        if self._loading:
            return
        if self._has_tileset():
            self._ensure_map()
        else:
            self._map = []
        self._on_changed()

    def _browse_image(self) -> None:
        start = str(self._host.project.root or self.path.parent)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Background image",
            start,
            "Images (*.png *.iff *.ilbm *.lbm);;All (*.*)",
        )
        if not path:
            return
        self._bg_kind.setCurrentIndex(1)
        self._image_path.setText(self._rel_to_scr(Path(path)))
        self._on_changed()

    def _browse_tileset(self) -> None:
        if not self._lores():
            return
        start = str(self._host.project.root or self.path.parent)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Tileset image",
            start,
            "Images (*.png *.iff *.ilbm *.lbm);;All (*.*)",
        )
        if not path:
            return
        self._bg_kind.setCurrentIndex(0)
        self._tileset_path.setText(self._rel_to_scr(Path(path)))
        self._ensure_map()
        self._on_changed()

    def _clear_tileset(self) -> None:
        self._tileset_path.clear()
        self._map = []
        self._on_changed()

    def _select_erase(self) -> None:
        self._erase = True
        self._palette.clearSelection()

    def _on_palette_row(self, row: int) -> None:
        if row < 0:
            return
        self._erase = False
        self._selected_cell = row + 1

    def _paint_at(self, x: int, y: int) -> None:
        if not self._has_tileset():
            return
        self._ensure_map()
        tile = self._current_tile()
        self.paint_cell(x // tile, y // tile)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._screen_edit is not None:
            self._screen_edit.set_active_editor(self)

    def hideEvent(self, event) -> None:  # noqa: N802
        if self._screen_edit is not None:
            self._screen_edit.clear_editor(self)
        super().hideEvent(event)

    def bob_instances(self) -> list[PlacedBob]:
        return list(self._bobs)

    def place_prefab(self, prefab: BobPrefab, x: int, y: int) -> Optional[PlacedBob]:
        names = [bob.name for bob in self._bobs]
        placed = PlacedBob(
            name=self._scr.unique_bob_name(prefab.label, names),
            prefab=prefab.label,
            source_path=self._scr_rel_from_project(prefab.source_path),
            frame=prefab.frame,
            x=x,
            y=y,
        )
        self._hydrate_bob(placed)
        placed.x, placed.y = self._clamp_bob(placed, x, y)
        self._bobs.append(placed)
        self._selected_bob = placed.name
        self._rebuild_preview()
        self._set_dirty(True)
        return placed

    def delete_selected_bob(self) -> None:
        if not self._selected_bob:
            return
        self._bobs = [bob for bob in self._bobs if bob.name != self._selected_bob]
        self._selected_bob = None
        self._rebuild_preview()
        self._set_dirty(True)

    def open_bob_properties(self, name: Optional[str] = None) -> None:
        target = name or self._selected_bob
        bob = self._bob_by_name(target) if target else None
        if bob is None:
            return
        taken = [item.name for item in self._bobs]
        dialog = BobPropertiesDialog(bob, self, taken_names=taken)
        dialog._x.setRange(0, max(0, self._canvas._width - 1))
        dialog._y.setRange(0, max(0, self._canvas._height - 1))
        if dialog.exec() != BobPropertiesDialog.DialogCode.Accepted:
            return
        if dialog.deleted:
            self._selected_bob = bob.name
            self.delete_selected_bob()
            return
        values = dialog.values()
        bob.name = values["name"]
        bob.visible = values["visible"]
        bob.priority = values["priority"]
        bob.opaque = values["opaque"]
        self._selected_bob = bob.name
        self._hydrate_bob(bob)
        bob.x, bob.y = self._clamp_bob(bob, values["x"], values["y"])
        self._rebuild_preview()
        self._set_dirty(True)

    def _on_prefab_dropped(self, prefab, x: int, y: int) -> None:
        resolved = self._resolve_dropped_prefab(prefab)
        if resolved is None:
            self._error.setText("Dropped BOB prefab is not a linked bob or atlas frame.")
            return
        self.place_prefab(resolved, x, y)

    def _on_canvas_pressed(self, x: int, y: int) -> None:
        self._press_pos = QPoint(x, y)
        self._bob_moved = False
        armed = self._screen_edit.armed_prefab if self._screen_edit is not None else None
        if armed is not None:
            self.place_prefab(armed, x, y)
            if self._screen_edit is not None:
                self._screen_edit.arm_prefab(None)
            return
        hit = self._hit_bob(x, y)
        if hit is not None:
            self._selected_bob = hit.name
            self._drag_bob = hit.name
            self._drag_offset = QPoint(x - hit.x, y - hit.y)
            self._maze_painting = False
            self._sync_overlays()
            return
        self._selected_bob = None
        self._drag_bob = None
        self._maze_painting = True
        self._paint_at(x, y)
        self._sync_overlays()

    def _on_canvas_moved(self, x: int, y: int) -> None:
        if self._drag_bob:
            bob = self._bob_by_name(self._drag_bob)
            if bob is None:
                return
            nx, ny = self._clamp_bob(bob, x - self._drag_offset.x(), y - self._drag_offset.y())
            if nx != bob.x or ny != bob.y:
                bob.x, bob.y = nx, ny
                self._bob_moved = True
                self._rebuild_preview()
                self._set_dirty(True)
            return
        if self._maze_painting:
            self._paint_at(x, y)

    def _on_canvas_released(self, x: int, y: int) -> None:
        if self._drag_bob and not self._bob_moved:
            self.open_bob_properties(self._drag_bob)
        self._drag_bob = None
        self._maze_painting = False
        self._press_pos = None

    def _bob_by_name(self, name: Optional[str]) -> Optional[PlacedBob]:
        if not name:
            return None
        for bob in self._bobs:
            if bob.name == name:
                return bob
        return None

    def _hit_bob(self, x: int, y: int) -> Optional[PlacedBob]:
        ordered = sorted(
            enumerate(self._bobs),
            key=lambda item: (item[1].priority, item[0]),
            reverse=True,
        )
        for _, bob in ordered:
            if bob.x <= x < bob.x + bob.width and bob.y <= y < bob.y + bob.height:
                return bob
        return None

    def _clamp_bob(self, bob: PlacedBob, x: int, y: int) -> tuple[int, int]:
        max_x = max(0, self._canvas._width - max(1, bob.width))
        max_y = max(0, self._canvas._height - max(1, bob.height))
        return max(0, min(int(x), max_x)), max(0, min(int(y), max_y))

    def _paint_bobs(self, image: QImage) -> None:
        ordered = sorted(
            enumerate(self._bobs),
            key=lambda item: (item[1].priority, item[0]),
        )
        painter = QPainter(image)
        for _, bob in ordered:
            if not bob.visible or bob.image is None:
                continue
            painter.drawImage(QPoint(bob.x, bob.y), bob.image)
        painter.end()

    def _sync_overlays(self) -> None:
        overlays = []
        for bob in self._bobs:
            rect = QRect(bob.x, bob.y, bob.width, bob.height)
            overlays.append((rect, bob.name == self._selected_bob, not bob.visible))
        self._canvas.set_overlays(overlays)

    def _hydrate_bob(self, bob: PlacedBob) -> None:
        image = self._load_bob_image(bob)
        bob.image = image
        if image is not None and not image.isNull():
            bob.width = max(1, image.width())
            bob.height = max(1, image.height())
        if not bob.opaque and bob.image is not None:
            bob.image = self._mask_transparent(bob.image)

    def _mask_transparent(self, image: QImage) -> QImage:
        converted = image.convertToFormat(QImage.Format.Format_ARGB32)
        for y in range(converted.height()):
            for x in range(converted.width()):
                color = converted.pixelColor(x, y)
                if color.alpha() == 0:
                    continue
                if color.red() == 0 and color.green() == 0 and color.blue() == 0:
                    color.setAlpha(0)
                    converted.setPixelColor(x, y, color)
        return converted

    def _load_bob_image(self, bob: PlacedBob) -> Optional[QImage]:
        path = self._resolve_rel(bob.source_path)
        try:
            if bob.frame:
                prefab = self._prefab_for_bob(bob)
                if prefab is not None and prefab.sheet_path:
                    sheet = self._load_qimage(Path(prefab.sheet_path))
                    cropped = sheet.copy(
                        prefab.sheet_x, prefab.sheet_y, prefab.sheet_w, prefab.sheet_h
                    )
                    if prefab.rotated:
                        from PySide6.QtGui import QTransform

                        cropped = cropped.transformed(QTransform().rotate(-90))
                    return cropped
            if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".iff", ".ilbm", ".lbm"}:
                return self._load_qimage(path)
        except Exception as exc:  # noqa: BLE001
            self._error.setText(str(exc))
        return None

    def _prefab_for_bob(self, bob: PlacedBob) -> Optional[BobPrefab]:
        root = self._project_root()
        for prefab in list_bob_prefabs(root):
            if prefab.label == bob.prefab:
                return prefab
        return None

    def _resolve_dropped_prefab(self, prefab: BobPrefab) -> Optional[BobPrefab]:
        for item in list_bob_prefabs(self._project_root()):
            if item.label == prefab.label and item.source_path == prefab.source_path:
                return item
            if item.label == prefab.label:
                return item
        return prefab if prefab.label else None

    def _project_root(self) -> Optional[Path]:
        if self._host.project.root is not None:
            return Path(self._host.project.root)
        if self.path.parent.name == "assets":
            return self.path.parent.parent
        return self.path.parent

    def _scr_rel_from_project(self, project_rel: str) -> str:
        root = self._project_root()
        if root is None:
            return project_rel
        return self._rel_to_scr((root / project_rel).resolve())

    def _bob_to_instance(self, bob: PlacedBob):
        return self._scr.BobInstance(
            name=bob.name,
            prefab=bob.prefab,
            source_path=bob.source_path,
            frame=bob.frame,
            x=bob.x,
            y=bob.y,
            visible=bob.visible,
            priority=bob.priority,
            opaque=bob.opaque,
        )

    def _refresh_bob_warning(self) -> None:
        if not self._bobs:
            self._bob_warning.setText("")
            return
        notes = []
        if self._bg_kind.currentData() == "image":
            notes.append("BOB colors follow the picture palette.")
        if self._has_tileset():
            notes.append("BOB colors follow the tileset palette.")
        prefabs = [self._prefab_for_bob(bob) for bob in self._bobs]
        palettes = {item.palette_label for item in prefabs if item is not None}
        if len(palettes) > 1:
            notes.append("Placed BOBs use more than one palette; the first prefab palette is loaded.")
        mode_planes = 5 if self._lores() else 4
        for item in prefabs:
            if item is not None and item.planes != mode_planes:
                notes.append(
                    f"Prefab {item.label} uses planes={item.planes}; this mode expects {mode_planes}."
                )
                break
        self._bob_warning.setText(" ".join(notes))


def create_scr_editor(host: HostAPI, path: str) -> QWidget:
    return ScrEditor(host, path)
