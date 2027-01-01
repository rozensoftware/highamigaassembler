"""Visual editor for `.scr` screen documents."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QDragEnterEvent,
    QDropEvent,
    QIcon,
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
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI
from rozgefac.core.theme import token_str
from rozgefac.services.atlas_xml import list_atlas_sprites, resolve_atlas_companion_png
from rozgefac.services.bob_prefabs import (
    BOB_MIME,
    BobPrefab,
    empty_prefab,
    list_bob_prefabs,
    prefab_from_mime,
)
from rozgefac.services.project_screen_mode import (
    MODE_HIRES,
    MODE_LORES,
    MODE_MISMATCH_MESSAGE,
    resolve_project_screen_mode,
)
from rozgefac.ui.bob_properties_dialog import BobPropertiesDialog
from rozgefac.ui.empty_properties_dialog import EmptyPropertiesDialog

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PAL_TICK_MS = 20


def sheet_scale_for_tile(tile: int) -> int:
    """Nearest-neighbor scale so a tile stays about 32 pixels in the picker."""
    return max(1, 32 // max(int(tile), 1))


def screen_name_from_filename(text: str) -> Optional[str]:
    name = Path(text).name
    if name.lower().endswith(".scr"):
        name = name[:-4]
    if _NAME_RE.match(name):
        return name
    return None


def default_scr_text(name: str, mode: str = MODE_LORES) -> str:
    return (
        f"SCREEN {name}\n"
        "FORMAT 1\n"
        f"MODE {mode}\n"
        "FIRST no\n"
        "BACKGROUND COLOR 0\n"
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


def _import_anim_export(host: HostAPI):
    try:
        from tools import anim_export
        return anim_export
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
                from tools import anim_export
                return anim_export
            except ImportError:
                continue
        raise


# Default SetGraphicsMode copper palettes from lib/graphics.s.
DEFAULT_PALETTE_LORES = (
    0x000, 0xFFF, 0xF00, 0x0F0, 0x00F, 0xFF0, 0xF0F, 0x0FF,
    0x888, 0xAAA, 0x800, 0x080, 0x008, 0x880, 0x808, 0x088,
    0xFCC, 0xCFC, 0xCCF, 0xFC0, 0xC0F, 0x0CF, 0x640, 0x046,
    0x604, 0x460, 0x206, 0x620, 0x062, 0x444, 0xCCC, 0xEEE,
)
DEFAULT_PALETTE_HIRES = DEFAULT_PALETTE_LORES[:16]


def _rgb4_to_qcolor(value: int) -> QColor:
    r = ((value >> 8) & 0xF) * 17
    g = ((value >> 4) & 0xF) * 17
    b = (value & 0xF) * 17
    return QColor(r, g, b)


def _palette_swatch(value: int) -> QIcon:
    pix = QPixmap(16, 16)
    pix.fill(_rgb4_to_qcolor(value))
    return QIcon(pix)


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
    spot_kind: str = "tl"
    spot_x: int = 0
    spot_y: int = 0
    width: int = 16
    height: int = 16
    image: Optional[QImage] = None
    kind: str = "bob"


EMPTY_DEFAULT_SIZE = 32
EMPTY_HANDLE = 3
EMPTY_HANDLES = ("nw", "n", "ne", "e", "se", "s", "sw", "w")


@dataclass
class PlacedEmpty:
    name: str
    x: int = 0
    y: int = 0
    width: int = EMPTY_DEFAULT_SIZE
    height: int = EMPTY_DEFAULT_SIZE
    active: bool = True


@dataclass
class _AnimPlayback:
    """Canvas playback for one placed clip. Not stored in the `.scr`."""

    raw: list[QImage]
    frames: list[QImage]
    index: int = 0
    remaining: int = 1
    delay: int = 1
    loop: bool = True
    mtime_ns: int = -1
    opaque: bool = False
    finished: bool = False


def _default_palette(lores: bool) -> tuple[int, ...]:
    return DEFAULT_PALETTE_LORES if lores else DEFAULT_PALETTE_HIRES


class TileSheetView(QWidget):
    """Packed tileset sheet: PNG grid or TexturePacker companion, no icon gaps."""

    currentRowChanged = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._image = QImage()
        self._pixmap = QPixmap()
        self._scale = 1
        self._rects: list[QRect] = []
        self._current = -1
        self.setMinimumSize(1, 1)

    def count(self) -> int:
        return len(self._rects)

    def currentRow(self) -> int:
        return self._current

    def scale(self) -> int:
        return self._scale

    def tile_rect(self, row: int) -> QRect:
        if row < 0 or row >= len(self._rects):
            return QRect()
        src = self._rects[row]
        return QRect(
            src.x() * self._scale,
            src.y() * self._scale,
            src.width() * self._scale,
            src.height() * self._scale,
        )

    def clear(self) -> None:
        self._image = QImage()
        self._pixmap = QPixmap()
        self._rects = []
        self._scale = 1
        self.setFixedSize(1, 1)
        self._set_current(-1)
        self.update()

    def clearSelection(self) -> None:
        self.setCurrentRow(-1)

    def setCurrentRow(self, row: int) -> None:
        if row < 0 or row >= len(self._rects):
            self._set_current(-1)
            return
        self._set_current(row)

    def set_grid(self, image: QImage, tile: int) -> None:
        tile = max(int(tile), 1)
        rects: list[QRect] = []
        if not image.isNull() and image.width() % tile == 0 and image.height() % tile == 0:
            cols = image.width() // tile
            rows = image.height() // tile
            for index in range(cols * rows):
                rects.append(
                    QRect((index % cols) * tile, (index // cols) * tile, tile, tile)
                )
        self._set_sheet(image, rects, tile)

    def set_sheet(self, image: QImage, rects: list[QRect], tile: int) -> None:
        self._set_sheet(image, rects, tile)

    def _set_sheet(self, image: QImage, rects: list[QRect], tile: int) -> None:
        self._image = image if image is not None else QImage()
        self._rects = list(rects)
        self._scale = sheet_scale_for_tile(tile)
        if self._image.isNull() or not self._rects:
            self._pixmap = QPixmap()
            self.setFixedSize(1, 1)
        else:
            self._pixmap = QPixmap.fromImage(self._image).scaled(
                self._image.width() * self._scale,
                self._image.height() * self._scale,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            self.setFixedSize(self._pixmap.size())
        if self._current >= len(self._rects):
            self._set_current(-1)
        self.update()

    def _set_current(self, row: int) -> None:
        if row == self._current:
            self.update()
            return
        self._current = row
        self.update()
        if not self.signalsBlocked():
            self.currentRowChanged.emit(self._current)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(24, 24, 28))
        if not self._pixmap.isNull():
            painter.drawPixmap(0, 0, self._pixmap)
        if 0 <= self._current < len(self._rects):
            painter.setPen(QPen(QColor(255, 220, 80), 2))
            highlight = self.tile_rect(self._current).adjusted(1, 1, -1, -1)
            painter.drawRect(highlight)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton or self._scale <= 0:
            return
        src_x = int(event.position().x()) // self._scale
        src_y = int(event.position().y()) // self._scale
        for index, rect in enumerate(self._rects):
            if rect.contains(src_x, src_y):
                self.setCurrentRow(index)
                return


class ScreenCanvas(QWidget):
    cell_painted = Signal(int, int)
    pointer_pressed = Signal(int, int)
    pointer_moved = Signal(int, int)
    pointer_released = Signal(int, int)
    context_requested = Signal(int, int, QPoint)
    prefab_dropped = Signal(object, int, int)
    delete_requested = Signal()
    clear_selection_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scale = 2
        self._width = 320
        self._height = 256
        self._image = QImage(self._width, self._height, QImage.Format.Format_RGB32)
        self._image.fill(QColor(0, 0, 0))
        self._overlays: list[tuple[QRect, bool, bool, bool, bool]] = []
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

    def set_overlays(self, overlays: list[tuple[QRect, bool, bool, bool, bool]]) -> None:
        """Each overlay is (playfield rect, selected, dashed, stroke, handles)."""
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
        for rect, selected, dashed, stroke, handles in self._overlays:
            mapped = QRect(
                rect.x() * self._scale,
                rect.y() * self._scale,
                max(1, rect.width() * self._scale),
                max(1, rect.height() * self._scale),
            )
            if stroke:
                color = QColor(255, 160, 60) if dashed else QColor(80, 220, 140)
                style = Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine
                painter.setPen(QPen(color, 2 if selected else 1, style))
                painter.drawRect(mapped)
            elif dashed:
                painter.setPen(QPen(QColor(255, 220, 80), 1, Qt.PenStyle.DashLine))
                painter.drawRect(mapped)
            if selected:
                painter.setPen(QPen(QColor(80, 200, 255), 2, Qt.PenStyle.SolidLine))
                painter.drawRect(mapped)
            if handles:
                painter.setPen(QPen(QColor(80, 200, 255), 1, Qt.PenStyle.SolidLine))
                painter.setBrush(QColor(80, 200, 255))
                size = max(4, EMPTY_HANDLE * self._scale)
                half = size // 2
                for hx, hy in (
                    (mapped.left(), mapped.top()),
                    (mapped.center().x(), mapped.top()),
                    (mapped.right(), mapped.top()),
                    (mapped.right(), mapped.center().y()),
                    (mapped.right(), mapped.bottom()),
                    (mapped.center().x(), mapped.bottom()),
                    (mapped.left(), mapped.bottom()),
                    (mapped.left(), mapped.center().y()),
                ):
                    painter.drawRect(hx - half, hy - half, size, size)
                painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.setFocus()
        if event.button() != Qt.MouseButton.LeftButton:
            return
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
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = self._playfield_pos(event.position().toPoint())
        if pos is None:
            return
        self.pointer_released.emit(pos.x(), pos.y())

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        pos = self._playfield_pos(event.pos())
        if pos is None:
            event.ignore()
            return
        # Right-click hook: the editor opens properties now and can later
        # show a floating menu at event.globalPos().
        self.context_requested.emit(pos.x(), pos.y(), event.globalPos())
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_requested.emit()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.clear_selection_requested.emit()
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
        self._anim = _import_anim_export(host)
        self._dirty = False
        self._anim_clips: dict[int, _AnimPlayback] = {}
        self._backdrop: Optional[QImage] = None
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(PAL_TICK_MS)
        self._anim_timer.timeout.connect(self._step_anim_preview)
        self._loading = False
        self._assets = host.services.get("assets") if host.services.has("assets") else None
        self._bg_image: Optional[QImage] = None
        self._bg_dither = "fs"
        self._tileset_image: Optional[QImage] = None
        self._tile_frames: list[QImage] = []
        self._tile_pixmaps: list[QPixmap] = []
        self._map: list[list[int]] = []
        self._selected_cell = 1
        self._erase = False
        self._tile_choice: Optional[object] = None  # None, "erase", or map cell
        self._double_buffer = True
        self._bobs: list[PlacedBob] = []
        self._empties: list[PlacedEmpty] = []
        self._selected_bob: Optional[str] = None
        self._selected_empty: Optional[str] = None
        self._drag_bob: Optional[str] = None
        self._drag_empty: Optional[str] = None
        self._resize_empty: Optional[str] = None
        self._resize_handle: Optional[str] = None
        self._resize_origin: Optional[tuple[int, int, int, int]] = None
        self._drag_offset = QPoint(0, 0)
        self._press_pos: Optional[QPoint] = None
        self._maze_painting = False
        self._screen_edit = (
            host.services.get("screen_edit") if host.services.has("screen_edit") else None
        )

        root = QHBoxLayout(self)
        side = QVBoxLayout()
        root.addLayout(side, 0)

        self._error = QLabel("")
        self._error.setWordWrap(True)
        side.addWidget(self._error)

        self._selection = QLabel("Selected: nothing")
        self._selection.setWordWrap(True)
        side.addWidget(self._selection)

        form_box = QGroupBox("Screen")
        form = QFormLayout(form_box)
        self._name = QLineEdit()
        self._mode = QComboBox()
        self._mode.addItem(MODE_LORES, MODE_LORES)
        self._mode.addItem(MODE_HIRES, MODE_HIRES)
        self._mode.setEnabled(False)
        self._mode.setToolTip(
            "Screen mode is locked for this project. "
            "Create a new project to use a different playfield."
        )
        self._mode_mismatch = False
        self._bg_kind = QComboBox()
        self._bg_kind.addItem("Color", "color")
        self._bg_kind.addItem("Image", "image")
        self._color = QComboBox()
        self._image_path = QLineEdit()
        image_row = QHBoxLayout()
        image_row.addWidget(self._image_path, 1)
        browse_image = QPushButton("Browse…")
        browse_image.clicked.connect(self._browse_image)
        image_row.addWidget(browse_image)
        form.addRow("Name", self._name)
        form.addRow("Mode", self._mode)
        form.addRow("Background", self._bg_kind)
        form.addRow("Color register", self._color)
        form.addRow("Image", image_row)
        self._double_buf = QCheckBox("Double buffered")
        self._double_buf.setChecked(True)
        form.addRow(self._double_buf)
        self._first = QCheckBox("First screen")
        self._first.setToolTip(
            "Show this screen when the game starts. Only one screen can be first."
        )
        form.addRow(self._first)
        self._show_anim = QCheckBox("Show Animation")
        self._show_anim.setChecked(True)
        self._show_anim.setToolTip(
            "Play placed animations on the canvas. Uncheck to stop them while editing."
        )
        form.addRow(self._show_anim)
        self._bob_warning = QLabel("")
        self._bob_warning.setWordWrap(True)
        self.apply_theme_tokens(host.theme.tokens)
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
        self._palette = TileSheetView()
        self._palette_scroll = QScrollArea()
        self._palette_scroll.setWidget(self._palette)
        self._palette_scroll.setWidgetResizable(False)
        self._palette_scroll.setMaximumHeight(180)
        self._palette_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self._palette_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        erase_btn = QPushButton("Empty / erase")
        erase_btn.clicked.connect(self._select_erase)
        clear_tiles = QPushButton("Clear tileset")
        clear_tiles.clicked.connect(self._clear_tileset)
        tile_form.addRow("Tileset", tileset_row)
        tile_form.addRow("Tile", self._tile_size)
        tile_form.addRow(self._palette_scroll)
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
        self._canvas.context_requested.connect(self._on_canvas_context)
        self._canvas.prefab_dropped.connect(self._on_prefab_dropped)
        self._canvas.delete_requested.connect(self.delete_selected_object)
        self._canvas.clear_selection_requested.connect(self.clear_selection)
        scroll.setWidget(self._canvas)
        root.addWidget(scroll, 1)

        self._name.editingFinished.connect(self._on_changed)
        self._mode.currentIndexChanged.connect(self._on_mode_changed)
        self._bg_kind.currentIndexChanged.connect(self._on_changed)
        self._color.currentIndexChanged.connect(self._on_changed)
        self._image_path.editingFinished.connect(self._on_changed)
        self._tileset_path.editingFinished.connect(self._on_tileset_edited)
        self._tile_size.currentIndexChanged.connect(self._on_tile_size_changed)
        self._palette.currentRowChanged.connect(self._on_palette_row)
        self._double_buf.toggled.connect(self._on_changed)
        self._first.toggled.connect(self._on_first_toggled)
        self._show_anim.toggled.connect(self._on_show_animation_toggled)

        if self._screen_edit is not None:
            self._screen_edit.prefab_armed.connect(self._on_prefab_armed)
        self._load_from_disk()
        if self._screen_edit is not None:
            self._screen_edit.set_active_editor(self)
        self._refresh_selection_label()

    def apply_theme_tokens(self, tokens: dict | None = None) -> None:
        tokens = tokens or {}
        error = token_str(tokens, "fg_error", token_str(tokens, "danger", "#e07070"))
        status = token_str(tokens, "fg_status", "#8ec8ff")
        warning = token_str(tokens, "fg_warning", "#d0b060")
        self._error.setStyleSheet(f"color: {error};")
        self._selection.setStyleSheet(f"color: {status};")
        self._bob_warning.setStyleSheet(f"color: {warning};")

    def is_dirty(self) -> bool:
        return self._dirty

    def source_path(self) -> Path:
        return self.path

    def save(self) -> bool:
        if self._mode_mismatch:
            self._error.setText(MODE_MISMATCH_MESSAGE)
            return False
        try:
            text = self._scr.dump_scr(self._build_doc())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(text, encoding="utf-8")
            if self._first.isChecked():
                self._claim_first_screen()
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
                doc = self._scr.parse_scr_text(
                    default_scr_text(ident, self._locked_project_mode() or MODE_LORES),
                    self.path,
                )
            self._apply_doc(doc)
            locked = self._locked_project_mode()
            if locked and doc.mode != locked:
                self._mode_mismatch = True
                self._error.setText(MODE_MISMATCH_MESSAGE)
            else:
                self._mode_mismatch = False
                self._error.setText("")
        except self._scr.ScrError as exc:
            self._error.setText(str(exc))
        finally:
            self._loading = False
            self._set_dirty(False)

    def _apply_doc(self, doc) -> None:
        self._name.setText(doc.name)
        locked = self._locked_project_mode()
        mode = doc.mode
        if locked and doc.mode == locked:
            mode = locked
        self._mode.setCurrentIndex(0 if mode == MODE_LORES else 1)
        self._bg_kind.setCurrentIndex(0 if doc.background_kind == "color" else 1)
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
        self._first.setChecked(bool(getattr(doc, "first", False)))
        self._bobs = []
        self._empties = []
        self._anim_clips.clear()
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
                spot_kind=getattr(instance, "spot_kind", "tl"),
                spot_x=int(getattr(instance, "spot_x", 0)),
                spot_y=int(getattr(instance, "spot_y", 0)),
                kind="atlas" if instance.frame else "bob",
            )
            self._hydrate_bob(placed)
            self._bobs.append(placed)
        for instance in getattr(doc, "anim_instances", ()):
            placed = PlacedBob(
                name=instance.name,
                prefab=instance.prefab,
                source_path=instance.source_path,
                x=instance.x,
                y=instance.y,
                visible=instance.visible,
                priority=instance.priority,
                opaque=instance.opaque,
                spot_kind=getattr(instance, "spot_kind", "tl"),
                spot_x=int(getattr(instance, "spot_x", 0)),
                spot_y=int(getattr(instance, "spot_y", 0)),
                kind="anim",
            )
            self._hydrate_bob(placed)
            self._bobs.append(placed)
        for instance in getattr(doc, "empty_instances", ()):
            self._empties.append(
                PlacedEmpty(
                    name=instance.name,
                    x=instance.x,
                    y=instance.y,
                    width=instance.width,
                    height=instance.height,
                    active=instance.active,
                )
            )
        self._selected_bob = None
        self._selected_empty = None
        self._tile_choice = None
        self._erase = False
        self._reload_images()
        self._rebuild_color_choices(doc.color if doc.color is not None else 0)
        self._sync_tile_controls()
        self._rebuild_preview()

    def _project_screen_state(self):
        project = getattr(self._host, "project", None)
        if project is None or not getattr(project, "is_open", False):
            return None
        return resolve_project_screen_mode(project.root, getattr(project, "settings", None))

    def _locked_project_mode(self) -> Optional[str]:
        state = self._project_screen_state()
        if state is not None and state.locked:
            return state.mode
        return None

    def _current_mode(self) -> str:
        locked = self._locked_project_mode()
        if locked and not self._mode_mismatch:
            return locked
        return str(self._mode.currentData())

    def _current_tile(self) -> int:
        return int(self._tile_size.currentData())

    def _lores(self) -> bool:
        return self._current_mode() == MODE_LORES

    def _has_tileset(self) -> bool:
        return bool(self._tileset_path.text().strip()) and self._lores()

    def _selected_color_index(self) -> int:
        data = self._color.currentData()
        if data is None:
            return 0
        return int(data)

    def _convert_palette_words(self, path: Path, *, colors: int, index0: str) -> list[int]:
        from rozgefac.services.tool_loader import load_tool

        palette = load_tool("amiga_palette", "amiga_palette.py")
        result = palette.convert_image(
            path,
            colors=colors,
            dither="none",
            index0=index0,
        )
        return [int(word) & 0xFFF for word in result["palette_words"]]

    def _prefab_palette_path(self, prefab: BobPrefab) -> Optional[Path]:
        root = self._project_root()
        rel = prefab.sheet_path or prefab.source_path
        if not rel:
            return None
        path = Path(rel)
        if path.is_file():
            return path
        if root is not None:
            candidate = (root / rel).resolve()
            if candidate.is_file():
                return candidate
        resolved = self._resolve_rel(rel)
        return resolved if resolved.is_file() else None

    def _object_palette_path(self) -> Optional[Path]:
        if not self._bobs:
            return None
        bob = self._bobs[0]
        if bob.kind == "anim":
            root = self._project_root()
            for prefab in list_bob_prefabs(root):
                if prefab.kind == "anim" and prefab.label == bob.prefab and prefab.frame:
                    for item in list_bob_prefabs(root, include_anims=False):
                        if item.label == prefab.frame:
                            return self._prefab_palette_path(item)
            return None
        prefab = self._prefab_for_bob(bob)
        if prefab is None:
            path = self._resolve_rel(bob.source_path)
            return path if path.is_file() else None
        return self._prefab_palette_path(prefab)

    def _shared_palette_name(self) -> Optional[str]:
        root = self._project_root()
        if root is None:
            return None
        if self._has_tileset():
            path = self._resolve_rel(self._tileset_path.text().strip())
            if path.is_file():
                try:
                    doc = self._scr.ScreenDoc(
                        name="preview",
                        mode=self._current_mode(),
                        background_kind="color",
                        tileset_path=self._tileset_path.text().strip(),
                        tileset_resolved=path,
                        source_path=self.path,
                    )
                    shared = self._scr.registry_shared_tileset(doc)
                    if shared is not None:
                        return shared[0]
                except Exception:  # noqa: BLE001
                    return None
            return None
        prefabs = [self._prefab_for_bob(bob) for bob in self._bobs]
        names = {
            item.palette_label
            for item in prefabs
            if item is not None and item.palette_label
        }
        if len(names) == 1:
            name = next(iter(names))
            try:
                self._scr.shared_palette_words(root, name)
                return name
            except Exception:  # noqa: BLE001
                return None
        return None

    def _active_palette_words(self) -> list[int]:
        lores = self._lores()
        colors = 32 if lores else 16
        words = list(_default_palette(lores))
        try:
            root = self._project_root()
            shared_name = self._shared_palette_name()
            if shared_name and root is not None:
                words = self._scr.shared_palette_words(root, shared_name)
            elif self._has_tileset():
                path = self._resolve_rel(self._tileset_path.text().strip())
                if path.is_file() and path.suffix.lower() == ".xml":
                    words = self._scr.tileset_palette_words(path, self._current_tile())
                elif path.is_file():
                    words = self._convert_palette_words(path, colors=32, index0="backdrop")
            else:
                path = self._object_palette_path()
                if path is not None:
                    words = self._convert_palette_words(
                        path, colors=colors, index0="transparent"
                    )
        except Exception:  # noqa: BLE001
            words = list(_default_palette(lores))
        while len(words) < colors:
            words.append(0)
        return words[:colors]

    def _remap_preview_image(self, image: QImage, *, reserve_zero: bool = False) -> QImage:
        """Map preview pixels onto the active RGB4 palette."""
        if image is None or image.isNull():
            return image
        words = self._active_palette_words()
        colors = [_rgb4_to_qcolor(word) for word in words]
        src = image.convertToFormat(QImage.Format.Format_ARGB32)
        out = QImage(src.size(), QImage.Format.Format_ARGB32)
        for y in range(src.height()):
            for x in range(src.width()):
                color = src.pixelColor(x, y)
                if color.alpha() < 128:
                    out.setPixelColor(x, y, QColor(0, 0, 0, 0))
                    continue
                start = 1 if reserve_zero and len(colors) > 1 else 0
                best = start
                best_d = 1 << 30
                for index in range(start, len(colors)):
                    pal = colors[index]
                    dist = (
                        (color.red() - pal.red()) ** 2
                        + (color.green() - pal.green()) ** 2
                        + (color.blue() - pal.blue()) ** 2
                    )
                    if dist < best_d:
                        best_d = dist
                        best = index
                pal = colors[best] if colors else QColor(0, 0, 0)
                out.setPixelColor(
                    x, y, QColor(pal.red(), pal.green(), pal.blue(), color.alpha())
                )
        return out

    def _pil_to_qimage(self, image) -> QImage:
        rgba = image.convert("RGBA")
        raw = rgba.tobytes("raw", "RGBA")
        qimage = QImage(
            raw,
            rgba.width,
            rgba.height,
            rgba.width * 4,
            QImage.Format.Format_RGBA8888,
        )
        return qimage.copy()

    def _rebuild_color_choices(self, index: int) -> None:
        palette = self._active_palette_words()
        count = 32 if self._lores() else 16
        if index < 0 or index >= count:
            index = 0
        self._color.blockSignals(True)
        try:
            self._color.clear()
            for i in range(count):
                self._color.addItem(_palette_swatch(palette[i]), f"COLOR {i}", i)
            self._color.setCurrentIndex(index)
        finally:
            self._color.blockSignals(False)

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
        self._tile_frames = []
        self._tile_pixmaps = []
        self._palette.clear()
        if self._bg_kind.currentData() == "image" and self._image_path.text().strip():
            try:
                self._bg_image = self._load_qimage(self._resolve_rel(self._image_path.text().strip()))
            except Exception as exc:  # noqa: BLE001
                self._error.setText(str(exc))
        if self._has_tileset():
            try:
                path = self._resolve_rel(self._tileset_path.text().strip())
                tile = self._current_tile()
                if path.suffix.lower() == ".xml":
                    frames = [
                        self._pil_to_qimage(frame)
                        for frame in self._scr.load_screen_tile_images(path, tile)
                    ]
                    if self._shared_palette_name():
                        frames = [
                            self._remap_preview_image(frame, reserve_zero=True)
                            for frame in frames
                        ]
                    self._tile_frames = frames
                    self._slice_tile_frames(frames)
                    if frames:
                        self._show_xml_sheet(path, tile, len(frames))
                else:
                    image = self._load_qimage(path)
                    self._tileset_image = image
                    self._slice_tiles(image, tile)
            except Exception as exc:  # noqa: BLE001
                self._error.setText(str(exc))

    def _slice_tiles(self, image: QImage, tile: int) -> None:
        self._tile_pixmaps = []
        self._palette.blockSignals(True)
        try:
            self._palette.clear()
            if image.width() % tile or image.height() % tile:
                self._error.setText(
                    f"Tileset size {image.width()}x{image.height()} is not a multiple of {tile}"
                )
                self._tile_choice = None
                self._erase = False
                return
            cols = image.width() // tile
            rows = image.height() // tile
            for index in range(cols * rows):
                tx = (index % cols) * tile
                ty = (index // cols) * tile
                piece = image.copy(QRect(tx, ty, tile, tile))
                if self._shared_palette_name():
                    piece = self._remap_preview_image(piece, reserve_zero=True)
                pix = QPixmap.fromImage(piece).scaled(
                    32, 32, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation
                )
                self._tile_pixmaps.append(pix)
            display = image
            if self._shared_palette_name():
                display = self._remap_preview_image(image, reserve_zero=True)
            self._palette.set_grid(display, tile)
        finally:
            self._palette.blockSignals(False)
        self._restore_tile_choice()

    def _slice_tile_frames(self, frames: list[QImage]) -> None:
        self._tile_pixmaps = []
        self._palette.blockSignals(True)
        try:
            self._palette.clear()
            if not frames:
                self._error.setText("Tileset contains no tiles")
                self._tile_choice = None
                self._erase = False
                return
            for _index, frame in enumerate(frames):
                pix = QPixmap.fromImage(frame).scaled(
                    32,
                    32,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.FastTransformation,
                )
                self._tile_pixmaps.append(pix)
        finally:
            self._palette.blockSignals(False)
        if not frames:
            self._restore_tile_choice()

    def _show_xml_sheet(self, xml_path: Path, tile: int, frame_count: int) -> None:
        companion = resolve_atlas_companion_png(xml_path)
        if companion is None:
            self._error.setText(f"Tileset XML {xml_path.name} companion PNG not found")
            self._palette.clear()
            self._restore_tile_choice()
            return
        sheet = self._load_qimage(companion)
        if self._shared_palette_name():
            sheet = self._remap_preview_image(sheet, reserve_zero=True)
        rects = [
            QRect(int(sprite["x"]), int(sprite["y"]), int(sprite["w"]), int(sprite["h"]))
            for sprite in list_atlas_sprites(xml_path)
        ]
        if len(rects) != frame_count:
            rects = rects[:frame_count]
        self._palette.blockSignals(True)
        try:
            self._palette.set_sheet(sheet, rects, tile)
        finally:
            self._palette.blockSignals(False)
        self._restore_tile_choice()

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
            palette = self._active_palette_words()
            index = self._selected_color_index()
            rgb = palette[index] if 0 <= index < len(palette) else 0
            image.fill(_rgb4_to_qcolor(rgb))
        if self._has_tileset() and self._map and (
            self._tileset_image is not None or self._tile_frames
        ):
            tile = self._current_tile()
            painter = QPainter(image)
            remap = bool(self._shared_palette_name())
            if self._tile_frames:
                for row_i, row in enumerate(self._map):
                    for col_i, cell in enumerate(row):
                        if cell <= 0 or cell > len(self._tile_frames):
                            continue
                        frame = self._tile_frames[cell - 1]
                        painter.drawImage(QPoint(col_i * tile, row_i * tile), frame)
            elif self._tileset_image is not None:
                cols = self._tileset_image.width() // tile
                for row_i, row in enumerate(self._map):
                    for col_i, cell in enumerate(row):
                        if cell <= 0:
                            continue
                        index = cell - 1
                        tx = (index % cols) * tile
                        ty = (index // cols) * tile
                        piece = self._tileset_image.copy(QRect(tx, ty, tile, tile))
                        if remap:
                            piece = self._remap_preview_image(piece, reserve_zero=True)
                        painter.drawImage(QPoint(col_i * tile, row_i * tile), piece)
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
        self._refresh_anim_clips()
        self._backdrop = image.copy()
        self._paint_bobs(image)
        self._canvas.set_image(image)
        self._sync_overlays()
        self._refresh_bob_warning()
        self._refresh_selection_label()
        self._sync_anim_timer()

    def _build_doc(self):
        name = self._name.text().strip()
        mode = self._current_mode()
        bg_kind = str(self._bg_kind.currentData())
        tiles = self._has_tileset()
        double_buffer = self._double_buf.isChecked()
        format3 = bool(self._bobs) or bool(self._empties) or not double_buffer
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
            f"FIRST {'yes' if self._first.isChecked() else 'no'}",
        ]
        if bg_kind == "color" or tiles:
            lines.append(f"BACKGROUND COLOR {self._selected_color_index()}")
        else:
            lines.append(f'BACKGROUND IMAGE "{self._image_path.text().strip()}"')
            if self._bg_dither and self._bg_dither != "fs":
                lines.append(f"DITHER {self._bg_dither}")
        if format3:
            lines.append(f"DOUBLEBUFFER {'yes' if double_buffer else 'no'}")
            for bob in self._bobs:
                if bob.kind == "anim":
                    lines.append(self._scr.format_anim_line(self._anim_to_instance(bob)))
                else:
                    lines.append(self._scr.format_bob_line(self._bob_to_instance(bob)))
            for empty in self._empties:
                lines.append(self._scr.format_empty_line(self._empty_to_instance(empty)))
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

    def _on_first_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        if checked:
            self._claim_first_screen()
        self._set_dirty(True)

    def _claim_first_screen(self) -> None:
        from rozgefac.services.screen_first import (
            claim_first_screen,
            release_other_first_screens,
        )

        root = self._project_root()
        if root is not None:
            claim_first_screen(root, self.path)
        release_other_first_screens(self)

    def release_first_screen(self) -> None:
        from rozgefac.services.screen_first import release_first_checkbox

        release_first_checkbox(self)

    def _on_changed(self) -> None:
        if self._loading:
            return
        self._reload_images()
        self._rebuild_color_choices(self._selected_color_index())
        self._sync_tile_controls()
        self._rebuild_preview()
        self._set_dirty(True)

    def _on_show_animation_toggled(self, _checked: bool) -> None:
        self._sync_anim_timer()

    def _on_mode_changed(self) -> None:
        if self._loading:
            return
        locked = self._locked_project_mode()
        combo_mode = str(self._mode.currentData())
        if locked and combo_mode != locked:
            self._mode.blockSignals(True)
            self._mode.setCurrentIndex(0 if locked == MODE_LORES else 1)
            self._mode.blockSignals(False)
            self._error.setText(MODE_MISMATCH_MESSAGE)
            return
        if not self._lores() and self._tileset_path.text().strip():
            self._tileset_path.clear()
            self._map = []
            self._error.setText("Hires screens keep mode and background only; tileset cleared.")
        self._rebuild_color_choices(self._selected_color_index())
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
            "Tilesets (*.png *.iff *.ilbm *.lbm *.xml);;All (*.*)",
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
        self._tile_choice = None
        self._erase = False
        self._on_changed()

    def selection_text(self) -> str:
        return self._selection.text()

    def clear_selection(self) -> None:
        """Leave no tile, placed object, or armed prefab selected."""
        self._selected_bob = None
        self._selected_empty = None
        self._tile_choice = None
        self._erase = False
        self._clear_palette_selection()
        if self._screen_edit is not None and self._screen_edit.armed_prefab is not None:
            self._screen_edit.arm_prefab(None)
        self._sync_overlays()
        self._refresh_selection_label()

    def _armed_prefab(self):
        if self._screen_edit is None:
            return None
        return self._screen_edit.armed_prefab

    def _clear_palette_selection(self) -> None:
        self._palette.blockSignals(True)
        try:
            self._palette.clearSelection()
            self._palette.setCurrentRow(-1)
        finally:
            self._palette.blockSignals(False)

    def _restore_tile_choice(self) -> None:
        choice = self._tile_choice
        if self._selected_bob or self._selected_empty or self._armed_prefab() is not None:
            self._tile_choice = None
            self._erase = False
            self._clear_palette_selection()
            return
        if choice == "erase" and self._palette.count():
            self._erase = True
            self._clear_palette_selection()
            return
        if isinstance(choice, int) and 1 <= choice <= self._palette.count():
            self._erase = False
            self._selected_cell = choice
            self._palette.blockSignals(True)
            try:
                self._palette.setCurrentRow(choice - 1)
            finally:
                self._palette.blockSignals(False)
            return
        self._tile_choice = None
        self._erase = False
        self._clear_palette_selection()

    def _select_tile(self, cell: int) -> None:
        self._selected_bob = None
        self._selected_empty = None
        self._erase = False
        self._selected_cell = cell
        self._tile_choice = cell
        if self._screen_edit is not None and self._screen_edit.armed_prefab is not None:
            self._screen_edit.arm_prefab(None)
        self._sync_overlays()
        self._refresh_selection_label()

    def _select_erase(self) -> None:
        self._selected_bob = None
        self._selected_empty = None
        self._erase = True
        self._tile_choice = "erase"
        self._clear_palette_selection()
        if self._screen_edit is not None and self._screen_edit.armed_prefab is not None:
            self._screen_edit.arm_prefab(None)
        self._sync_overlays()
        self._refresh_selection_label()

    def _on_palette_row(self, row: int) -> None:
        if row < 0:
            return
        self._select_tile(row + 1)

    def _on_prefab_armed(self, prefab) -> None:
        if prefab is not None:
            self._selected_bob = None
            self._selected_empty = None
            self._tile_choice = None
            self._erase = False
            self._clear_palette_selection()
            self._sync_overlays()
        self._refresh_selection_label()

    def _refresh_selection_label(self) -> None:
        armed = self._armed_prefab()
        if armed is not None:
            text = f"Selected: place {armed.display_name}"
        elif self._selected_empty:
            text = f"Selected: Empty {self._selected_empty}"
        elif self._selected_bob:
            bob = self._bob_by_name(self._selected_bob)
            kind = "animation" if bob is not None and bob.kind == "anim" else "BOB"
            text = f"Selected: {kind} {self._selected_bob}"
        elif self._tile_choice == "erase":
            text = "Selected: erase"
        elif isinstance(self._tile_choice, int):
            text = f"Selected: tile {self._tile_choice}"
        else:
            text = "Selected: nothing"
        self._selection.setText(text)

    def _paint_at(self, x: int, y: int) -> None:
        if not self._has_tileset() or self._tile_choice is None:
            return
        self._ensure_map()
        tile = self._current_tile()
        self.paint_cell(x // tile, y // tile)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._screen_edit is not None:
            self._screen_edit.set_active_editor(self)
        self._sync_anim_timer()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._anim_timer.stop()
        if self._screen_edit is not None:
            self._screen_edit.clear_editor(self)
        super().hideEvent(event)

    def advance_anim_preview(self, ticks: int = 1) -> None:
        """Advance placed clips by `ticks` PAL frames."""
        for _ in range(max(0, int(ticks))):
            self._step_anim_preview()

    def bob_instances(self) -> list[PlacedBob]:
        return list(self._bobs)

    def empty_instances(self) -> list[PlacedEmpty]:
        return list(self._empties)

    def place_prefab(self, prefab: BobPrefab, x: int, y: int):
        if prefab.kind == "empty":
            return self.place_empty(x, y)
        names = [bob.name for bob in self._bobs]
        placed = PlacedBob(
            name=self._scr.unique_bob_name(prefab.label, names),
            prefab=prefab.label,
            source_path=self._scr_rel_from_project(prefab.source_path),
            frame=None if prefab.kind == "anim" else prefab.frame,
            x=x,
            y=y,
            kind=prefab.kind if prefab.kind in {"bob", "atlas", "anim"} else "bob",
        )
        self._hydrate_bob(placed)
        placed.x, placed.y = self._clamp_bob(placed, x, y)
        self._bobs.append(placed)
        self._selected_bob = placed.name
        self._selected_empty = None
        self._tile_choice = None
        self._erase = False
        self._clear_palette_selection()
        self._rebuild_preview()
        self._set_dirty(True)
        return placed

    def place_empty(self, x: int, y: int) -> Optional[PlacedEmpty]:
        if len(self._empties) >= self._scr.EMPTY_MGR_MAX:
            self._error.setText(
                f"EMPTY records are capped at {self._scr.EMPTY_MGR_MAX} per screen."
            )
            return None
        names = [item.name for item in self._empties]
        placed = PlacedEmpty(
            name=self._scr.unique_bob_name("empty", names),
            x=x,
            y=y,
            width=EMPTY_DEFAULT_SIZE,
            height=EMPTY_DEFAULT_SIZE,
            active=True,
        )
        placed.x, placed.y, placed.width, placed.height = self._clamp_empty(
            placed.x, placed.y, placed.width, placed.height
        )
        self._empties.append(placed)
        self._selected_empty = placed.name
        self._selected_bob = None
        self._tile_choice = None
        self._erase = False
        self._clear_palette_selection()
        self._rebuild_preview()
        self._set_dirty(True)
        return placed

    def delete_selected_bob(self) -> None:
        self.delete_selected_object()

    def delete_selected_object(self) -> None:
        if self._selected_empty:
            self._empties = [item for item in self._empties if item.name != self._selected_empty]
            self._selected_empty = None
            self._rebuild_preview()
            self._set_dirty(True)
            self._refresh_selection_label()
            return
        if not self._selected_bob:
            return
        self._bobs = [bob for bob in self._bobs if bob.name != self._selected_bob]
        live = {id(bob) for bob in self._bobs}
        self._anim_clips = {
            key: state for key, state in self._anim_clips.items() if key in live
        }
        self._selected_bob = None
        self._rebuild_preview()
        self._set_dirty(True)
        self._refresh_selection_label()

    def show_placed_object_actions(
        self, name: str, global_pos: Optional[QPoint] = None
    ) -> None:
        """Right-click hook for a placed BOB, animation, or Empty.

        Opens the properties dialog. A later floating menu can use
        ``global_pos`` and offer more actions beside Properties.
        """
        del global_pos
        if self._empty_by_name(name) is not None:
            self.open_empty_properties(name)
            return
        self.open_bob_properties(name)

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
        bob.spot_kind = values["spot_kind"]
        bob.spot_x = values["spot_x"]
        bob.spot_y = values["spot_y"]
        self._selected_bob = bob.name
        self._hydrate_bob(bob, restart_anim=False)
        bob.x, bob.y = self._clamp_bob(bob, values["x"], values["y"])
        self._rebuild_preview()
        self._set_dirty(True)

    def open_empty_properties(self, name: Optional[str] = None) -> None:
        target = name or self._selected_empty
        empty = self._empty_by_name(target) if target else None
        if empty is None:
            return
        taken = [item.name for item in self._empties]
        dialog = EmptyPropertiesDialog(
            empty,
            self,
            taken_names=taken,
            max_x=max(0, self._canvas._width - 1),
            max_y=max(0, self._canvas._height - 1),
            max_w=self._canvas._width,
            max_h=self._canvas._height,
        )
        if dialog.exec() != EmptyPropertiesDialog.DialogCode.Accepted:
            return
        if dialog.deleted:
            self._selected_empty = empty.name
            self.delete_selected_object()
            return
        values = dialog.values()
        empty.name = values["name"]
        empty.active = values["active"]
        empty.x, empty.y, empty.width, empty.height = self._clamp_empty(
            values["x"], values["y"], values["width"], values["height"]
        )
        self._selected_empty = empty.name
        self._rebuild_preview()
        self._set_dirty(True)

    def _on_prefab_dropped(self, prefab, x: int, y: int) -> None:
        resolved = self._resolve_dropped_prefab(prefab)
        if resolved is None:
            self._error.setText(
                "Dropped prefab is not Empty, a linked bob, atlas frame, or animation."
            )
            return
        self.place_prefab(resolved, x, y)

    def _select_placed(self, bob: PlacedBob) -> None:
        self._selected_bob = bob.name
        self._selected_empty = None
        self._tile_choice = None
        self._erase = False
        self._clear_palette_selection()
        self._sync_overlays()
        self._refresh_selection_label()

    def _select_empty(self, empty: PlacedEmpty) -> None:
        self._selected_empty = empty.name
        self._selected_bob = None
        self._tile_choice = None
        self._erase = False
        self._clear_palette_selection()
        self._sync_overlays()
        self._refresh_selection_label()

    def _on_canvas_pressed(self, x: int, y: int) -> None:
        self._press_pos = QPoint(x, y)
        armed = self._screen_edit.armed_prefab if self._screen_edit is not None else None
        if armed is not None:
            self.place_prefab(armed, x, y)
            if self._screen_edit is not None:
                self._screen_edit.arm_prefab(None)
            return
        selected_empty = self._empty_by_name(self._selected_empty)
        if selected_empty is not None:
            handle = self._hit_empty_handle(selected_empty, x, y)
            if handle is not None:
                self._resize_empty = selected_empty.name
                self._resize_handle = handle
                self._resize_origin = (
                    selected_empty.x,
                    selected_empty.y,
                    selected_empty.width,
                    selected_empty.height,
                )
                self._drag_empty = None
                self._drag_bob = None
                self._maze_painting = False
                return
        empty_hit = self._hit_empty(x, y)
        if empty_hit is not None:
            self._select_empty(empty_hit)
            self._drag_empty = empty_hit.name
            self._drag_bob = None
            self._resize_empty = None
            self._drag_offset = QPoint(x - empty_hit.x, y - empty_hit.y)
            self._maze_painting = False
            return
        hit = self._hit_bob(x, y)
        if hit is not None:
            self._select_placed(hit)
            self._drag_bob = hit.name
            self._drag_empty = None
            vx, vy = self._bob_visual(hit)
            self._drag_offset = QPoint(x - vx, y - vy)
            self._maze_painting = False
            return
        self._drag_bob = None
        self._drag_empty = None
        self._resize_empty = None
        if self._tile_choice is not None:
            self._selected_bob = None
            self._selected_empty = None
            self._maze_painting = True
            self._paint_at(x, y)
            self._sync_overlays()
            self._refresh_selection_label()
            return
        self._selected_bob = None
        self._selected_empty = None
        self._maze_painting = False
        self._sync_overlays()
        self._refresh_selection_label()

    def _on_canvas_moved(self, x: int, y: int) -> None:
        if self._resize_empty and self._resize_handle and self._resize_origin:
            empty = self._empty_by_name(self._resize_empty)
            if empty is None:
                return
            self._apply_empty_resize(empty, x, y)
            return
        if self._drag_empty:
            empty = self._empty_by_name(self._drag_empty)
            if empty is None:
                return
            nx, ny, nw, nh = self._clamp_empty(
                x - self._drag_offset.x(),
                y - self._drag_offset.y(),
                empty.width,
                empty.height,
            )
            if nx != empty.x or ny != empty.y:
                empty.x, empty.y = nx, ny
                self._rebuild_preview()
                self._set_dirty(True)
            return
        if self._drag_bob:
            bob = self._bob_by_name(self._drag_bob)
            if bob is None:
                return
            sx, sy = self._bob_spot(bob)
            nx, ny = self._clamp_bob(
                bob,
                x - self._drag_offset.x() + sx,
                y - self._drag_offset.y() + sy,
            )
            if nx != bob.x or ny != bob.y:
                bob.x, bob.y = nx, ny
                self._rebuild_preview()
                self._set_dirty(True)
            return
        if self._maze_painting:
            self._paint_at(x, y)

    def _on_canvas_released(self, x: int, y: int) -> None:
        self._drag_bob = None
        self._drag_empty = None
        self._resize_empty = None
        self._resize_handle = None
        self._resize_origin = None
        self._maze_painting = False
        self._press_pos = None

    def _on_canvas_context(self, x: int, y: int, global_pos: QPoint) -> None:
        empty_hit = self._hit_empty(x, y)
        if empty_hit is not None:
            self._select_empty(empty_hit)
            self.show_placed_object_actions(empty_hit.name, global_pos)
            return
        hit = self._hit_bob(x, y)
        if hit is None:
            return
        self._select_placed(hit)
        self.show_placed_object_actions(hit.name, global_pos)

    def _bob_by_name(self, name: Optional[str]) -> Optional[PlacedBob]:
        if not name:
            return None
        for bob in self._bobs:
            if bob.name == name:
                return bob
        return None

    def _empty_by_name(self, name: Optional[str]) -> Optional[PlacedEmpty]:
        if not name:
            return None
        for empty in self._empties:
            if empty.name == name:
                return empty
        return None

    def _hit_empty(self, x: int, y: int) -> Optional[PlacedEmpty]:
        for empty in reversed(self._empties):
            if empty.x <= x < empty.x + empty.width and empty.y <= y < empty.y + empty.height:
                return empty
        return None

    def _hit_empty_handle(self, empty: PlacedEmpty, x: int, y: int) -> Optional[str]:
        points = {
            "nw": (empty.x, empty.y),
            "n": (empty.x + empty.width // 2, empty.y),
            "ne": (empty.x + empty.width - 1, empty.y),
            "e": (empty.x + empty.width - 1, empty.y + empty.height // 2),
            "se": (empty.x + empty.width - 1, empty.y + empty.height - 1),
            "s": (empty.x + empty.width // 2, empty.y + empty.height - 1),
            "sw": (empty.x, empty.y + empty.height - 1),
            "w": (empty.x, empty.y + empty.height // 2),
        }
        for name, (hx, hy) in points.items():
            if abs(x - hx) <= EMPTY_HANDLE and abs(y - hy) <= EMPTY_HANDLE:
                return name
        return None

    def _clamp_empty(self, x: int, y: int, width: int, height: int) -> tuple[int, int, int, int]:
        width = max(1, min(int(width), self._canvas._width))
        height = max(1, min(int(height), self._canvas._height))
        x = max(0, min(int(x), self._canvas._width - width))
        y = max(0, min(int(y), self._canvas._height - height))
        return x, y, width, height

    def _apply_empty_resize(self, empty: PlacedEmpty, x: int, y: int) -> None:
        if self._resize_origin is None or self._resize_handle is None:
            return
        ox, oy, ow, oh = self._resize_origin
        right = ox + ow
        bottom = oy + oh
        handle = self._resize_handle
        nx, ny, nw, nh = ox, oy, ow, oh
        if "w" in handle:
            nx = min(x, right - 1)
            nw = right - nx
        if "e" in handle:
            nw = max(1, x - ox + 1)
        if "n" in handle:
            ny = min(y, bottom - 1)
            nh = bottom - ny
        if "s" in handle:
            nh = max(1, y - oy + 1)
        nx, ny, nw, nh = self._clamp_empty(nx, ny, nw, nh)
        if (nx, ny, nw, nh) != (empty.x, empty.y, empty.width, empty.height):
            empty.x, empty.y, empty.width, empty.height = nx, ny, nw, nh
            self._rebuild_preview()
            self._set_dirty(True)

    def _bob_spot(self, bob: PlacedBob) -> tuple[int, int]:
        return self._scr.resolve_spot(
            bob.spot_kind, bob.spot_x, bob.spot_y, bob.width, bob.height
        )

    def _bob_visual(self, bob: PlacedBob) -> tuple[int, int]:
        sx, sy = self._bob_spot(bob)
        return bob.x - sx, bob.y - sy

    def _hit_bob(self, x: int, y: int) -> Optional[PlacedBob]:
        ordered = sorted(
            enumerate(self._bobs),
            key=lambda item: (item[1].priority, item[0]),
            reverse=True,
        )
        for _, bob in ordered:
            vx, vy = self._bob_visual(bob)
            if vx <= x < vx + bob.width and vy <= y < vy + bob.height:
                return bob
        return None

    def _clamp_bob(self, bob: PlacedBob, x: int, y: int) -> tuple[int, int]:
        sx, sy = self._bob_spot(bob)
        vx = int(x) - sx
        vy = int(y) - sy
        max_x = max(0, self._canvas._width - max(1, bob.width))
        max_y = max(0, self._canvas._height - max(1, bob.height))
        vx = max(0, min(vx, max_x))
        vy = max(0, min(vy, max_y))
        return vx + sx, vy + sy

    def _paint_bobs(self, image: QImage) -> None:
        ordered = sorted(
            enumerate(self._bobs),
            key=lambda item: (item[1].priority, item[0]),
        )
        painter = QPainter(image)
        for _, bob in ordered:
            if not bob.visible or bob.image is None:
                continue
            vx, vy = self._bob_visual(bob)
            drawn = bob.image
            if self._shared_palette_name():
                drawn = self._remap_preview_image(drawn)
            painter.drawImage(QPoint(vx, vy), drawn)
        painter.end()

    def _sync_overlays(self) -> None:
        overlays = []
        for bob in self._bobs:
            vx, vy = self._bob_visual(bob)
            rect = QRect(vx, vy, bob.width, bob.height)
            overlays.append(
                (rect, bob.name == self._selected_bob, not bob.visible, False, False)
            )
        for empty in self._empties:
            rect = QRect(empty.x, empty.y, empty.width, empty.height)
            selected = empty.name == self._selected_empty
            overlays.append((rect, selected, not empty.active, True, selected))
        self._canvas.set_overlays(overlays)

    def _hydrate_bob(self, bob: PlacedBob, *, restart_anim: bool = True) -> None:
        if bob.kind == "anim":
            self._hydrate_anim(bob, restart=restart_anim)
            return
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
            if bob.kind == "anim":
                return self._load_anim_preview(bob)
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

    def _hydrate_anim(self, bob: PlacedBob, *, restart: bool) -> None:
        path = self._resolve_rel(bob.source_path)
        try:
            mtime_ns = path.stat().st_mtime_ns
        except OSError:
            mtime_ns = -1
        previous = self._anim_clips.get(id(bob))
        if (
            previous is not None
            and previous.mtime_ns == mtime_ns
            and previous.raw
            and not restart
        ):
            if previous.opaque != bob.opaque:
                previous.frames = [
                    image if bob.opaque else self._mask_transparent(image)
                    for image in previous.raw
                ]
                previous.opaque = bob.opaque
            self._apply_anim_frame(bob, previous)
            return
        if previous is not None and previous.mtime_ns != mtime_ns:
            restart = True
        try:
            doc = self._anim.load_anim(path, require_frames=False)
        except self._anim.AnimError as exc:
            self._error.setText(str(exc))
            bob.image = None
            self._anim_clips.pop(id(bob), None)
            return
        by_label = {
            item.label: item
            for item in list_bob_prefabs(self._project_root(), include_anims=False)
        }
        raw: list[QImage] = []
        for frame in doc.frames:
            prefab = by_label.get(frame.prefab)
            image = self._load_prefab_image(prefab) if prefab is not None else None
            raw.append(image if image is not None else QImage())
        frames = [
            image if bob.opaque or image.isNull() else self._mask_transparent(image)
            for image in raw
        ]
        delay = max(1, int(doc.delay))
        keep = previous is not None and not restart and previous.raw
        index = 0
        remaining = delay
        finished = False
        if keep and previous is not None:
            index = min(previous.index, max(0, len(frames) - 1))
            remaining = previous.remaining if previous.remaining > 0 else delay
            finished = previous.finished and not (doc.anim_type == "loop")
        state = _AnimPlayback(
            raw=raw,
            frames=frames,
            index=index,
            remaining=remaining,
            delay=delay,
            loop=doc.anim_type == "loop",
            mtime_ns=mtime_ns,
            opaque=bob.opaque,
            finished=finished,
        )
        self._anim_clips[id(bob)] = state
        self._apply_anim_frame(bob, state)

    def _apply_anim_frame(self, bob: PlacedBob, state: _AnimPlayback) -> None:
        if not state.frames:
            bob.image = None
            return
        index = min(max(0, state.index), len(state.frames) - 1)
        state.index = index
        image = state.frames[index]
        if image is None or image.isNull():
            bob.image = None
            return
        bob.image = image
        bob.width = max(1, image.width())
        bob.height = max(1, image.height())

    def _refresh_anim_clips(self) -> set[int]:
        reloaded: set[int] = set()
        for bob in self._bobs:
            if bob.kind != "anim":
                continue
            path = self._resolve_rel(bob.source_path)
            try:
                mtime_ns = path.stat().st_mtime_ns
            except OSError:
                mtime_ns = -1
            state = self._anim_clips.get(id(bob))
            if state is None or state.mtime_ns != mtime_ns:
                self._hydrate_anim(bob, restart=True)
                reloaded.add(id(bob))
        return reloaded

    def _step_anim_preview(self) -> None:
        if not self._show_anim.isChecked():
            return
        reloaded = self._refresh_anim_clips()
        changed = bool(reloaded)
        for bob in self._bobs:
            if bob.kind != "anim":
                continue
            if id(bob) in reloaded:
                continue
            state = self._anim_clips.get(id(bob))
            if state is None or not state.frames or state.finished:
                continue
            state.remaining -= 1
            if state.remaining > 0:
                continue
            nxt = state.index + 1
            if nxt >= len(state.frames):
                if state.loop:
                    nxt = 0
                else:
                    state.finished = True
                    continue
            state.index = nxt
            state.remaining = state.delay
            self._apply_anim_frame(bob, state)
            changed = True
        if changed:
            self._repaint_bobs()

    def _repaint_bobs(self) -> None:
        if self._backdrop is None:
            self._rebuild_preview()
            return
        image = self._backdrop.copy()
        self._paint_bobs(image)
        self._canvas.set_image(image)
        self._sync_overlays()

    def _sync_anim_timer(self) -> None:
        active = (
            self.isVisible()
            and self._show_anim.isChecked()
            and any(
                bob.kind == "anim"
                and (state := self._anim_clips.get(id(bob))) is not None
                and bool(state.frames)
                for bob in self._bobs
            )
        )
        if active:
            if not self._anim_timer.isActive():
                self._anim_timer.start()
        elif self._anim_timer.isActive():
            self._anim_timer.stop()

    def _load_anim_preview(self, bob: PlacedBob) -> Optional[QImage]:
        state = self._anim_clips.get(id(bob))
        if state is None or not state.frames:
            self._hydrate_anim(bob, restart=True)
            state = self._anim_clips.get(id(bob))
        if state is None or not state.frames:
            return None
        image = state.frames[0]
        if image is None or image.isNull():
            return None
        return image

    def _load_prefab_image(self, prefab: BobPrefab) -> Optional[QImage]:
        try:
            if prefab.kind == "bob":
                root = self._project_root()
                path = (root / prefab.source_path) if root is not None else Path(prefab.source_path)
                return self._load_qimage(path)
            if prefab.sheet_path:
                sheet = self._load_qimage(Path(prefab.sheet_path))
                cropped = sheet.copy(
                    prefab.sheet_x, prefab.sheet_y, prefab.sheet_w, prefab.sheet_h
                )
                if prefab.rotated:
                    from PySide6.QtGui import QTransform

                    cropped = cropped.transformed(QTransform().rotate(-90))
                return cropped
        except Exception as exc:  # noqa: BLE001
            self._error.setText(str(exc))
        return None

    def _prefab_for_bob(self, bob: PlacedBob) -> Optional[BobPrefab]:
        root = self._project_root()
        for prefab in list_bob_prefabs(root):
            same_kind = (bob.kind == "anim") == (prefab.kind == "anim")
            if prefab.label == bob.prefab and same_kind:
                return prefab
        return None

    def _resolve_dropped_prefab(self, prefab: BobPrefab) -> Optional[BobPrefab]:
        if prefab.kind == "empty":
            return empty_prefab()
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

    def _saved_spot(self, bob: PlacedBob) -> tuple[str, int, int]:
        kind = bob.spot_kind or "tl"
        if kind != "custom":
            return kind, 0, 0
        sx, sy = self._bob_spot(bob)
        return "custom", sx, sy

    def _anim_to_instance(self, bob: PlacedBob):
        kind, spot_x, spot_y = self._saved_spot(bob)
        return self._scr.AnimInstance(
            name=bob.name,
            prefab=bob.prefab,
            source_path=bob.source_path,
            x=bob.x,
            y=bob.y,
            visible=bob.visible,
            priority=bob.priority,
            opaque=bob.opaque,
            spot_kind=kind,
            spot_x=spot_x,
            spot_y=spot_y,
        )

    def _empty_to_instance(self, empty: PlacedEmpty):
        return self._scr.EmptyInstance(
            name=empty.name,
            x=empty.x,
            y=empty.y,
            width=empty.width,
            height=empty.height,
            active=empty.active,
        )

    def _bob_to_instance(self, bob: PlacedBob):
        kind, spot_x, spot_y = self._saved_spot(bob)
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
            spot_kind=kind,
            spot_x=spot_x,
            spot_y=spot_y,
        )

    def _refresh_bob_warning(self) -> None:
        if not self._bobs:
            self._bob_warning.setText("")
            return
        notes = []
        if self._bg_kind.currentData() == "image":
            notes.append("BOB colors follow the picture palette.")
        if self._has_tileset():
            if self._shared_palette_name():
                notes.append("BOB and tile colors follow the shared game palette.")
            else:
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
