"""Visual editor for `.sscr` scrolling-screen documents."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen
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
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI
from rozgefac.core.theme import token_str
from rozgefac.plugins.builtin_scr_editor.editor import (
    PAL_TICK_MS,
    PlacedBob,
    PlacedEmpty,
    ScreenCanvas,
    TileSheetView,
    _AnimPlayback,
    _default_palette,
    _palette_swatch,
    _rgb4_to_qcolor,
)
from rozgefac.services.bob_prefabs import BobPrefab, list_bob_prefabs
from rozgefac.services.project_screen_mode import (
    MODE_HIRES,
    MODE_LORES,
    MODE_MISMATCH_MESSAGE,
    resolve_project_screen_mode,
)
from rozgefac.ui.bob_properties_dialog import BobPropertiesDialog
from rozgefac.ui.empty_properties_dialog import EmptyPropertiesDialog

_NAME_RE_OK = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


def _import_sscr_export(host: HostAPI):
    try:
        from tools import sscr_export

        return sscr_export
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
                from tools import sscr_export

                return sscr_export
            except ImportError:
                continue
        raise


def _import_anim_export(host: HostAPI):
    try:
        from tools import anim_export

        return anim_export
    except ImportError:
        roots = [Path(__file__).resolve().parents[3]]
        try:
            cfg = host.project.toolchain()
            has_root = cfg.resolved_has_root()
            if has_root:
                roots.insert(0, Path(has_root))
        except Exception:  # noqa: BLE001
            pass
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


class SscrCanvas(ScreenCanvas):
    """Full-map canvas with a one-screen camera rectangle."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._camera = QRect(0, 0, 320, 256)

    def set_camera(self, rect: QRect) -> None:
        self._camera = QRect(rect)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        mapped = QRect(
            self._camera.x() * self._scale,
            self._camera.y() * self._scale,
            self._camera.width() * self._scale,
            self._camera.height() * self._scale,
        )
        painter.setPen(QPen(QColor(255, 220, 80), 2))
        painter.drawRect(mapped.adjusted(1, 1, -2, -2))
        painter.end()


class SscrEditor(QWidget):
    def __init__(self, host: HostAPI, path: str) -> None:
        super().__init__()
        self._host = host
        self.path = Path(path)
        self._sscr = _import_sscr_export(host)
        self._scr = self._sscr.scr
        self._anim = _import_anim_export(host)
        self._dirty = False
        self._loading = False
        self._assets = host.services.get("assets") if host.services.has("assets") else None
        self._tileset_image: Optional[QImage] = None
        self._tile_frames: list[QImage] = []
        self._preview_words: tuple[int, ...] = ()
        self._preview_frames: list[QImage] = []
        self._preview_sheet: Optional[QImage] = None
        self._map: list[list[int]] = []
        self._tile_choice: Optional[object] = None
        self._erase = False
        self._selected_cell = 1
        self._bobs: list[PlacedBob] = []
        self._empties: list[PlacedEmpty] = []
        self._selected_bob: Optional[str] = None
        self._selected_empty: Optional[str] = None
        self._drag_bob: Optional[str] = None
        self._drag_empty: Optional[str] = None
        self._drag_offset = QPoint(0, 0)
        self._anim_clips: dict[int, _AnimPlayback] = {}
        self._cam_x = 0
        self._cam_y = 0
        self._mode_mismatch = False
        self._screen_edit = (
            host.services.get("screen_edit") if host.services.has("screen_edit") else None
        )
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(PAL_TICK_MS)
        self._anim_timer.timeout.connect(self._step_anim_preview)

        root = QHBoxLayout(self)
        side = QVBoxLayout()
        root.addLayout(side, 0)
        self._error = QLabel("")
        self._error.setWordWrap(True)
        side.addWidget(self._error)
        self._selection = QLabel("Selected: nothing")
        self._selection.setWordWrap(True)
        side.addWidget(self._selection)
        self.apply_theme_tokens(host.theme.tokens)

        form_box = QGroupBox("Scrolling screen")
        form = QFormLayout(form_box)
        self._name = QLineEdit()
        self._mode = QComboBox()
        self._mode.addItem(MODE_LORES, MODE_LORES)
        self._mode.addItem(MODE_HIRES, MODE_HIRES)
        self._mode.setEnabled(False)
        self._screens_w = QSpinBox()
        self._screens_w.setRange(1, 4)
        self._screens_h = QSpinBox()
        self._screens_h.setRange(1, 4)
        self._scroll = QSpinBox()
        self._scroll.setRange(1, 8)
        self._color = QComboBox()
        self._double_buf = QCheckBox("Double buffered")
        self._double_buf.setChecked(True)
        self._first = QCheckBox("First screen")
        self._first.setToolTip(
            "Show this screen when the game starts. Only one screen can be first."
        )
        self._show_anim = QCheckBox("Show Animation")
        self._show_anim.setChecked(True)
        form.addRow("Name", self._name)
        form.addRow("Mode", self._mode)
        form.addRow("Screens wide", self._screens_w)
        form.addRow("Screens high", self._screens_h)
        form.addRow("Scroll speed", self._scroll)
        form.addRow("Color register", self._color)
        form.addRow(self._double_buf)
        form.addRow(self._first)
        form.addRow(self._show_anim)
        side.addWidget(form_box)

        tile_box = QGroupBox("Tileset")
        tile_form = QFormLayout(tile_box)
        self._tileset_path = QLineEdit()
        tileset_row = QHBoxLayout()
        tileset_row.addWidget(self._tileset_path, 1)
        browse = QPushButton("Load…")
        browse.clicked.connect(self._browse_tileset)
        tileset_row.addWidget(browse)
        self._tile_size = QComboBox()
        self._tile_size.addItem("16", 16)
        self._tile_size.addItem("32", 32)
        self._palette = TileSheetView()
        palette_scroll = QScrollArea()
        palette_scroll.setWidget(self._palette)
        palette_scroll.setWidgetResizable(False)
        palette_scroll.setMaximumHeight(180)
        erase_btn = QPushButton("Empty / erase")
        erase_btn.clicked.connect(self._choose_erase)
        tile_form.addRow("Tileset", tileset_row)
        tile_form.addRow("Tile", self._tile_size)
        tile_form.addRow(palette_scroll)
        tile_form.addRow(erase_btn)
        side.addWidget(tile_box)
        side.addStretch(1)

        self._canvas = SscrCanvas()
        canvas_scroll = QScrollArea()
        canvas_scroll.setWidget(self._canvas)
        canvas_scroll.setWidgetResizable(False)
        root.addWidget(canvas_scroll, 1)

        self._name.editingFinished.connect(self._on_changed)
        self._screens_w.valueChanged.connect(self._on_map_size_changed)
        self._screens_h.valueChanged.connect(self._on_map_size_changed)
        self._scroll.valueChanged.connect(self._on_changed)
        self._color.currentIndexChanged.connect(self._on_changed)
        self._double_buf.toggled.connect(self._on_changed)
        self._first.toggled.connect(self._on_first_toggled)
        self._show_anim.toggled.connect(self._on_show_animation_toggled)
        self._tileset_path.editingFinished.connect(self._on_tileset_edited)
        self._tile_size.currentIndexChanged.connect(self._on_tile_size_changed)
        self._palette.currentRowChanged.connect(self._on_palette_row)
        self._canvas.pointer_pressed.connect(self._on_canvas_pressed)
        self._canvas.pointer_moved.connect(self._on_canvas_moved)
        self._canvas.pointer_released.connect(self._on_canvas_released)
        self._canvas.context_requested.connect(self._on_canvas_context)
        self._canvas.prefab_dropped.connect(self._on_prefab_dropped)
        self._canvas.delete_requested.connect(self.delete_selected_object)
        self._canvas.clear_selection_requested.connect(self._clear_selection)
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
        self._error.setStyleSheet(f"color: {error};")
        self._selection.setStyleSheet(f"color: {status};")

    def is_dirty(self) -> bool:
        return self._dirty

    def source_path(self) -> Path:
        return self.path

    def selection_text(self) -> str:
        return self._selection.text()

    def paint_cell(self, col: int, row: int, cell: Optional[int] = None) -> None:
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

    def save(self) -> bool:
        if self._mode_mismatch:
            self._error.setText(MODE_MISMATCH_MESSAGE)
            return False
        try:
            text = self._sscr.dump_sscr(self._build_doc())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(text, encoding="utf-8")
            if self._first.isChecked():
                self._claim_first_screen()
            self._set_dirty(False)
            self._error.setText("")
            return True
        except (self._sscr.SscrError, self._scr.ScrError, ValueError, OSError) as exc:
            QMessageBox.critical(self, "Save", str(exc))
            return False

    def save_as(self) -> bool:
        start = str(self._host.project.root or self.path.parent or Path.cwd())
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Scrolling Screen As",
            str(Path(start) / self.path.name),
            "Scrolling screen (*.sscr);;All (*.*)",
        )
        if not path:
            return False
        self.path = Path(path)
        return self.save()

    def place_prefab(self, prefab: BobPrefab, x: int, y: int):
        if prefab.kind == "empty":
            return self.place_empty(x, y)
        names = [bob.name for bob in self._bobs]
        placed = PlacedBob(
            name=self._scr.unique_bob_name(prefab.label, names),
            prefab=prefab.label,
            source_path=self._saved_source_path(prefab.source_path),
            frame=None if prefab.kind == "anim" else prefab.frame,
            x=x,
            y=y,
            kind=prefab.kind if prefab.kind in {"bob", "atlas", "anim"} else "bob",
        )
        self._hydrate_bob(placed)
        self._clamp_bob(placed)
        self._bobs.append(placed)
        self._selected_bob = placed.name
        self._selected_empty = None
        self._tile_choice = None
        self._palette.clearSelection()
        self._rebuild_preview()
        self._set_dirty(True)
        self._refresh_selection_label()
        return placed

    def place_empty(self, x: int, y: int) -> Optional[PlacedEmpty]:
        if len(self._empties) >= 32:
            self._error.setText("EMPTY records are capped at 32 per scrolling screen.")
            return None
        names = [item.name for item in self._empties]
        placed = PlacedEmpty(name=self._scr.unique_bob_name("empty", names), x=x, y=y)
        self._clamp_empty(placed)
        self._empties.append(placed)
        self._selected_empty = placed.name
        self._selected_bob = None
        self._tile_choice = None
        self._rebuild_preview()
        self._set_dirty(True)
        self._refresh_selection_label()
        return placed

    def delete_selected_object(self) -> None:
        if self._selected_empty:
            self._empties = [item for item in self._empties if item.name != self._selected_empty]
            self._selected_empty = None
        elif self._selected_bob:
            self._bobs = [bob for bob in self._bobs if bob.name != self._selected_bob]
            self._selected_bob = None
        else:
            return
        self._rebuild_preview()
        self._set_dirty(True)
        self._refresh_selection_label()

    def advance_anim_preview(self, ticks: int = 1) -> None:
        for _ in range(max(0, int(ticks))):
            self._step_anim_preview()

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

    def _project_root(self) -> Optional[Path]:
        root = self._host.project.root
        return Path(root) if root is not None else None

    def _locked_mode(self) -> Optional[str]:
        root = self._project_root()
        if root is None:
            return None
        state = resolve_project_screen_mode(root)
        return state.mode if state.locked else None

    def _current_mode(self) -> str:
        return str(self._mode.currentData() or MODE_LORES)

    def _view_size(self) -> tuple[int, int]:
        if self._current_mode() == MODE_HIRES:
            return 640, 256
        return 320, 256

    def _map_size(self) -> tuple[int, int]:
        view_w, view_h = self._view_size()
        return view_w * int(self._screens_w.value()), view_h * int(self._screens_h.value())

    def _current_tile(self) -> int:
        return int(self._tile_size.currentData() or 16)

    def _resolve_rel(self, text: str) -> Path:
        raw = Path(text)
        if raw.is_file():
            return raw
        beside = (self.path.parent / raw).resolve()
        if beside.is_file():
            return beside
        root = self._project_root()
        if root is not None:
            under = (root / raw).resolve()
            if under.is_file():
                return under
        return beside

    def _rel_to_doc(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.path.parent.resolve()).as_posix()
        except ValueError:
            return path.as_posix()

    def _saved_source_path(self, source_path: str) -> str:
        resolved = self._resolve_rel(source_path)
        if resolved.is_file():
            return self._rel_to_doc(resolved)
        root = self._project_root()
        path = Path(source_path)
        if root is not None and not path.is_absolute():
            under = (root / path).resolve()
            if under.is_file():
                return self._rel_to_doc(under)
        return path.as_posix()

    def _load_qimage(self, path: Path) -> QImage:
        if self._assets is not None:
            preview = self._assets.load_image(path)
            return self._assets.to_qimage(preview)
        image = QImage(str(path))
        if image.isNull():
            raise RuntimeError(f"cannot load {path}")
        return image

    def _load_from_disk(self) -> None:
        self._loading = True
        try:
            if self.path.is_file():
                doc = self._sscr.load_sscr(self.path)
            else:
                mode = self._locked_mode() or MODE_LORES
                ident = self.path.stem if self.path.stem[:1].isalpha() or self.path.stem[:1] == "_" else "new_scroll"
                doc = self._sscr.parse_sscr_text(self._sscr.default_sscr_text(ident, mode), self.path)
            self._apply_doc(doc)
            locked = self._locked_mode()
            self._mode_mismatch = bool(locked and doc.mode != locked)
            if self._mode_mismatch:
                self._error.setText(MODE_MISMATCH_MESSAGE)
        except Exception as exc:  # noqa: BLE001
            self._error.setText(str(exc))
        finally:
            self._loading = False
            self._set_dirty(False)

    def _apply_doc(self, doc) -> None:
        self._name.setText(doc.name)
        self._mode.setCurrentIndex(0 if doc.mode == MODE_LORES else 1)
        self._screens_w.setValue(doc.screens_w)
        self._screens_h.setValue(doc.screens_h)
        self._scroll.setValue(doc.scroll)
        self._tileset_path.setText(doc.tileset_path)
        self._tile_size.setCurrentIndex(0 if doc.tile_size == 16 else 1)
        self._double_buf.setChecked(doc.double_buffer)
        self._first.setChecked(bool(getattr(doc, "first", False)))
        self._map = [list(row) for row in doc.map_cells]
        self._bobs = []
        for instance in doc.bob_instances:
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
                spot_kind=instance.spot_kind,
                spot_x=instance.spot_x,
                spot_y=instance.spot_y,
                kind="atlas" if instance.frame else "bob",
            )
            self._hydrate_bob(placed)
            self._bobs.append(placed)
        for instance in doc.anim_instances:
            placed = PlacedBob(
                name=instance.name,
                prefab=instance.prefab,
                source_path=instance.source_path,
                x=instance.x,
                y=instance.y,
                visible=instance.visible,
                priority=instance.priority,
                opaque=instance.opaque,
                spot_kind=instance.spot_kind,
                spot_x=instance.spot_x,
                spot_y=instance.spot_y,
                kind="anim",
            )
            self._hydrate_bob(placed)
            self._bobs.append(placed)
        self._empties = [
            PlacedEmpty(
                name=item.name,
                x=item.x,
                y=item.y,
                width=item.width,
                height=item.height,
                active=item.active,
            )
            for item in doc.empty_instances
        ]
        self._reload_tileset()
        self._rebuild_color_choices(doc.color)
        self._rebuild_preview()

    def _lores(self) -> bool:
        return self._current_mode() == MODE_LORES

    def _selected_color_index(self) -> int:
        data = self._color.currentData()
        if data is None:
            return 0
        return int(data)

    def _has_tileset(self) -> bool:
        return bool(self._tileset_path.text().strip())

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

    def _shared_palette_name(self) -> Optional[str]:
        root = self._project_root()
        if root is None or not self._has_tileset():
            return None
        path = self._resolve_rel(self._tileset_path.text().strip())
        if not path.is_file():
            return None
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

    def _active_palette_words(self) -> list[int]:
        """Palette words the generated scrolling-screen show loads."""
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
                    words = self._convert_palette_words(
                        path, colors=colors, index0="backdrop"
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

    def _ensure_preview_tiles(self) -> None:
        words = tuple(self._active_palette_words())
        if words == self._preview_words and (
            self._preview_frames or self._preview_sheet is not None or not self._has_tileset()
        ):
            return
        self._preview_words = words
        self._preview_frames = [
            self._remap_preview_image(frame, reserve_zero=True) for frame in self._tile_frames
        ]
        if self._tileset_image is not None and not self._tileset_image.isNull():
            self._preview_sheet = self._remap_preview_image(
                self._tileset_image, reserve_zero=True
            )
        else:
            self._preview_sheet = None

    def _rebuild_color_choices(self, index: int) -> None:
        palette = self._active_palette_words()
        count = 32 if self._lores() else 16
        if index < 0 or index >= count:
            index = 0
        self._color.blockSignals(True)
        try:
            self._color.clear()
            for i in range(count):
                word = palette[i] if i < len(palette) else 0
                self._color.addItem(_palette_swatch(word), f"COLOR {i}", i)
            self._color.setCurrentIndex(index)
        finally:
            self._color.blockSignals(False)

    def _reload_tileset(self) -> None:
        self._tileset_image = None
        self._tile_frames = []
        self._preview_words = ()
        self._preview_frames = []
        self._preview_sheet = None
        self._palette.clear()
        text = self._tileset_path.text().strip()
        if not text:
            return
        path = self._resolve_rel(text)
        tile = self._current_tile()
        try:
            if path.suffix.lower() == ".xml":
                frames = []
                for frame in self._scr.load_screen_tile_images(path, tile):
                    raw = frame.convert("RGBA").tobytes("raw", "RGBA")
                    image = QImage(raw, frame.size[0], frame.size[1], QImage.Format.Format_RGBA8888)
                    frames.append(image.copy())
                self._tile_frames = frames
                if frames:
                    sheet = QImage(
                        tile * len(frames),
                        tile,
                        QImage.Format.Format_ARGB32,
                    )
                    sheet.fill(QColor(0, 0, 0, 0))
                    painter = QPainter(sheet)
                    for index, frame in enumerate(frames):
                        painter.drawImage(QPoint(index * tile, 0), frame)
                    painter.end()
                    self._palette.set_grid(sheet, tile)
            else:
                image = self._load_qimage(path)
                self._tileset_image = image
                self._palette.set_grid(image, tile)
        except Exception as exc:  # noqa: BLE001
            self._error.setText(str(exc))

    def _background_color(self) -> QColor:
        palette = self._active_palette_words()
        index = self._selected_color_index()
        rgb = palette[index] if 0 <= index < len(palette) else 0
        return _rgb4_to_qcolor(rgb)

    def _rebuild_preview(self) -> None:
        width, height = self._map_size()
        self._canvas.set_mode_size(width, height)
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(self._background_color())
        tile = self._current_tile()
        self._ensure_preview_tiles()
        painter = QPainter(image)
        if self._preview_frames:
            for row_i, row in enumerate(self._map):
                for col_i, cell in enumerate(row):
                    if cell <= 0 or cell > len(self._preview_frames):
                        continue
                    painter.drawImage(QPoint(col_i * tile, row_i * tile), self._preview_frames[cell - 1])
        elif self._preview_sheet is not None and tile > 0:
            cols = max(1, self._preview_sheet.width() // tile)
            for row_i, row in enumerate(self._map):
                for col_i, cell in enumerate(row):
                    if cell <= 0:
                        continue
                    index = cell - 1
                    tx = (index % cols) * tile
                    ty = (index // cols) * tile
                    painter.drawImage(
                        QPoint(col_i * tile, row_i * tile),
                        self._preview_sheet.copy(QRect(tx, ty, tile, tile)),
                    )
        for bob in self._bobs:
            if not bob.visible or bob.image is None or bob.image.isNull():
                continue
            spot_x, spot_y = self._scr.resolve_spot(
                bob.spot_kind, bob.spot_x, bob.spot_y, bob.width, bob.height
            )
            drawn = self._remap_preview_image(bob.image)
            painter.drawImage(QPoint(bob.x - spot_x, bob.y - spot_y), drawn)
        painter.end()
        self._canvas.set_image(image)
        overlays = []
        for bob in self._bobs:
            spot_x, spot_y = self._scr.resolve_spot(
                bob.spot_kind, bob.spot_x, bob.spot_y, bob.width, bob.height
            )
            rect = QRect(bob.x - spot_x, bob.y - spot_y, bob.width, bob.height)
            overlays.append((rect, bob.name == self._selected_bob, False, True, False))
        for empty in self._empties:
            rect = QRect(empty.x, empty.y, empty.width, empty.height)
            overlays.append((rect, empty.name == self._selected_empty, True, True, False))
        self._canvas.set_overlays(overlays)
        self._clamp_camera()
        view_w, view_h = self._view_size()
        self._canvas.set_camera(QRect(self._cam_x, self._cam_y, view_w, view_h))
        self._sync_anim_timer()

    def _clamp_camera(self) -> None:
        view_w, view_h = self._view_size()
        map_w, map_h = self._map_size()
        max_x = max(0, map_w - view_w)
        max_y = max(0, map_h - view_h)
        self._cam_x = min(max(0, self._cam_x), max_x)
        self._cam_y = min(max(0, self._cam_y), max_y)

    def _build_doc(self):
        name = self._name.text().strip()
        if not name or name[0].isdigit() or any(ch not in _NAME_RE_OK for ch in name):
            raise ValueError("SSCR name must be a HAS identifier")
        bobs = []
        anims = []
        for bob in self._bobs:
            if bob.kind == "anim":
                anims.append(
                    self._scr.AnimInstance(
                        name=bob.name,
                        prefab=bob.prefab,
                        source_path=self._saved_source_path(bob.source_path),
                        source_resolved=self._resolve_rel(bob.source_path),
                        x=bob.x,
                        y=bob.y,
                        visible=bob.visible,
                        priority=bob.priority,
                        opaque=bob.opaque,
                        spot_kind=bob.spot_kind,
                        spot_x=bob.spot_x,
                        spot_y=bob.spot_y,
                    )
                )
            else:
                bobs.append(
                    self._scr.BobInstance(
                        name=bob.name,
                        prefab=bob.prefab,
                        source_path=self._saved_source_path(bob.source_path),
                        source_resolved=self._resolve_rel(bob.source_path),
                        frame=bob.frame,
                        x=bob.x,
                        y=bob.y,
                        visible=bob.visible,
                        priority=bob.priority,
                        opaque=bob.opaque,
                        spot_kind=bob.spot_kind,
                        spot_x=bob.spot_x,
                        spot_y=bob.spot_y,
                    )
                )
        empties = tuple(
            self._scr.EmptyInstance(
                name=item.name,
                x=item.x,
                y=item.y,
                width=item.width,
                height=item.height,
                active=item.active,
            )
            for item in self._empties
        )
        mode = self._current_mode()
        tile = self._current_tile()
        doc = self._sscr.SscrDoc(
            name=name,
            mode=mode,
            screens_w=int(self._screens_w.value()),
            screens_h=int(self._screens_h.value()),
            scroll=int(self._scroll.value()),
            color=int(self._color.currentData() or 0),
            tileset_path=self._tileset_path.text().strip(),
            tileset_resolved=self._resolve_rel(self._tileset_path.text().strip()),
            tile_size=tile,
            map_cells=tuple(tuple(row) for row in self._map),
            source_path=self.path,
            double_buffer=self._double_buf.isChecked(),
            first=self._first.isChecked(),
            bob_instances=tuple(bobs),
            anim_instances=tuple(anims),
            empty_instances=empties,
        )
        self._sscr.check_chip_budget(doc)
        return doc

    def _hydrate_bob(self, bob: PlacedBob) -> None:
        if bob.kind == "anim":
            self._hydrate_anim(bob)
            state = self._anim_clips.get(id(bob))
            if state is not None and state.frames:
                bob.image = state.frames[state.index]
                bob.width = bob.image.width()
                bob.height = bob.image.height()
            return
        try:
            if bob.frame:
                for prefab in list_bob_prefabs(self._project_root() or self.path.parent, include_anims=False):
                    if prefab.frame == bob.frame and prefab.sheet_path:
                        sheet = self._load_qimage(Path(prefab.sheet_path))
                        bob.image = sheet.copy(
                            prefab.sheet_x, prefab.sheet_y, prefab.sheet_w, prefab.sheet_h
                        )
                        break
            if bob.image is None:
                bob.image = self._load_qimage(self._resolve_rel(bob.source_path))
        except Exception as exc:  # noqa: BLE001
            self._error.setText(str(exc))
            bob.image = None
        if bob.image is not None and not bob.image.isNull():
            bob.width = bob.image.width()
            bob.height = bob.image.height()

    def _hydrate_anim(self, bob: PlacedBob) -> None:
        path = self._resolve_rel(bob.source_path)
        try:
            clip = self._anim.load_anim(path)
        except Exception as exc:  # noqa: BLE001
            self._error.setText(str(exc))
            return
        frames: list[QImage] = []
        root = self._project_root() or path.parent
        prefabs = {item.label: item for item in list_bob_prefabs(root, include_anims=False)}
        for frame in clip.frames:
            prefab = prefabs.get(frame.prefab)
            if prefab is None:
                continue
            try:
                if prefab.sheet_path:
                    sheet = self._load_qimage(Path(prefab.sheet_path))
                    image = sheet.copy(
                        prefab.sheet_x, prefab.sheet_y, prefab.sheet_w, prefab.sheet_h
                    )
                else:
                    image = self._load_qimage(root / prefab.source_path)
            except Exception:  # noqa: BLE001
                continue
            frames.append(image)
        self._anim_clips[id(bob)] = _AnimPlayback(
            raw=frames,
            frames=frames,
            delay=max(1, int(clip.delay)),
            remaining=max(1, int(clip.delay)),
            loop=clip.anim_type == "loop",
        )

    def _step_anim_preview(self) -> None:
        if not self._show_anim.isChecked():
            return
        changed = False
        for bob in self._bobs:
            if bob.kind != "anim":
                continue
            state = self._anim_clips.get(id(bob))
            if state is None or not state.frames or state.finished:
                continue
            state.remaining -= 1
            if state.remaining > 0:
                continue
            state.remaining = state.delay
            if state.index + 1 < len(state.frames):
                state.index += 1
            elif state.loop:
                state.index = 0
            else:
                state.finished = True
            bob.image = state.frames[state.index]
            bob.width = bob.image.width()
            bob.height = bob.image.height()
            changed = True
        if changed:
            self._rebuild_preview()

    def _sync_anim_timer(self) -> None:
        active = (
            self.isVisible()
            and self._show_anim.isChecked()
            and any(bob.kind == "anim" for bob in self._bobs)
        )
        if active and not self._anim_timer.isActive():
            self._anim_timer.start()
        elif not active and self._anim_timer.isActive():
            self._anim_timer.stop()

    def _on_show_animation_toggled(self, _checked: bool) -> None:
        self._sync_anim_timer()

    def _clamp_bob(self, bob: PlacedBob) -> None:
        map_w, map_h = self._map_size()
        bob.x = min(max(0, bob.x), max(0, map_w - 1))
        bob.y = min(max(0, bob.y), max(0, map_h - 1))

    def _clamp_empty(self, empty: PlacedEmpty) -> None:
        map_w, map_h = self._map_size()
        empty.width = max(1, min(empty.width, map_w))
        empty.height = max(1, min(empty.height, map_h))
        empty.x = min(max(0, empty.x), max(0, map_w - empty.width))
        empty.y = min(max(0, empty.y), max(0, map_h - empty.height))

    def _hit_bob(self, x: int, y: int) -> Optional[PlacedBob]:
        for bob in reversed(self._bobs):
            spot_x, spot_y = self._scr.resolve_spot(
                bob.spot_kind, bob.spot_x, bob.spot_y, bob.width, bob.height
            )
            rect = QRect(bob.x - spot_x, bob.y - spot_y, bob.width, bob.height)
            if rect.contains(x, y):
                return bob
        return None

    def _hit_empty(self, x: int, y: int) -> Optional[PlacedEmpty]:
        for empty in reversed(self._empties):
            if QRect(empty.x, empty.y, empty.width, empty.height).contains(x, y):
                return empty
        return None

    def _on_canvas_pressed(self, x: int, y: int) -> None:
        armed = self._screen_edit.armed_prefab if self._screen_edit is not None else None
        if armed is not None:
            self.place_prefab(armed, x, y)
            if self._screen_edit is not None:
                self._screen_edit.arm_prefab(None)
            return
        bob = self._hit_bob(x, y)
        if bob is not None:
            self._selected_bob = bob.name
            self._selected_empty = None
            self._tile_choice = None
            self._drag_bob = bob.name
            self._drag_offset = QPoint(x - bob.x, y - bob.y)
            self._rebuild_preview()
            self._refresh_selection_label()
            return
        empty = self._hit_empty(x, y)
        if empty is not None:
            self._selected_empty = empty.name
            self._selected_bob = None
            self._tile_choice = None
            self._drag_empty = empty.name
            self._drag_offset = QPoint(x - empty.x, y - empty.y)
            self._rebuild_preview()
            self._refresh_selection_label()
            return
        if self._tile_choice is not None:
            tile = self._current_tile()
            self.paint_cell(x // tile, y // tile)

    def _on_canvas_moved(self, x: int, y: int) -> None:
        if self._drag_bob:
            for bob in self._bobs:
                if bob.name == self._drag_bob:
                    bob.x = x - self._drag_offset.x()
                    bob.y = y - self._drag_offset.y()
                    self._clamp_bob(bob)
                    self._rebuild_preview()
                    self._set_dirty(True)
                    return
        if self._drag_empty:
            for empty in self._empties:
                if empty.name == self._drag_empty:
                    empty.x = x - self._drag_offset.x()
                    empty.y = y - self._drag_offset.y()
                    self._clamp_empty(empty)
                    self._rebuild_preview()
                    self._set_dirty(True)
                    return
        if self._tile_choice is not None and self._drag_bob is None:
            tile = self._current_tile()
            self.paint_cell(x // tile, y // tile)

    def _on_canvas_released(self, _x: int, _y: int) -> None:
        self._drag_bob = None
        self._drag_empty = None

    def _on_canvas_context(self, x: int, y: int, global_pos) -> None:
        bob = self._hit_bob(x, y)
        if bob is not None:
            self._selected_bob = bob.name
            self._selected_empty = None
            taken = [item.name for item in self._bobs if item.name != bob.name]
            dialog = BobPropertiesDialog(bob, self, taken_names=taken)
            map_w, map_h = self._map_size()
            dialog._x.setRange(0, max(0, map_w - 1))
            dialog._y.setRange(0, max(0, map_h - 1))
            dialog._x.setValue(bob.x)
            dialog._y.setValue(bob.y)
            dialog.move(global_pos)
            if dialog.exec() != BobPropertiesDialog.DialogCode.Accepted:
                return
            if dialog.deleted:
                self.delete_selected_object()
                return
            values = dialog.values()
            bob.name = values["name"]
            bob.visible = values["visible"]
            bob.priority = values["priority"]
            bob.opaque = values["opaque"]
            bob.spot_kind = values["spot_kind"]
            bob.spot_x = values["spot_x"]
            bob.spot_y = values["spot_y"]
            bob.x = values["x"]
            bob.y = values["y"]
            self._clamp_bob(bob)
            self._selected_bob = bob.name
            self._set_dirty(True)
            self._rebuild_preview()
            self._refresh_selection_label()
            return
        empty = self._hit_empty(x, y)
        if empty is None:
            return
        self._selected_empty = empty.name
        map_w, map_h = self._map_size()
        dialog = EmptyPropertiesDialog(
            empty,
            self,
            taken_names=[item.name for item in self._empties if item.name != empty.name],
            max_x=map_w - 1,
            max_y=map_h - 1,
            max_w=map_w,
            max_h=map_h,
        )
        dialog.move(global_pos)
        if dialog.exec() != EmptyPropertiesDialog.DialogCode.Accepted:
            return
        if getattr(dialog, "deleted", False):
            self.delete_selected_object()
            return
        values = dialog.values()
        empty.name = values["name"]
        empty.active = values["active"]
        empty.x = values["x"]
        empty.y = values["y"]
        empty.width = values["width"]
        empty.height = values["height"]
        self._clamp_empty(empty)
        self._set_dirty(True)
        self._rebuild_preview()
        self._refresh_selection_label()

    def _on_prefab_dropped(self, prefab, x: int, y: int) -> None:
        if isinstance(prefab, BobPrefab):
            self.place_prefab(prefab, x, y)

    def _on_prefab_armed(self, _prefab) -> None:
        if _prefab is not None:
            self._tile_choice = None
            self._selected_bob = None
            self._selected_empty = None
            self._palette.clearSelection()
        self._refresh_selection_label()

    def _on_palette_row(self, row: int) -> None:
        if self._loading or row < 0:
            return
        self._tile_choice = row + 1
        self._selected_cell = row + 1
        self._erase = False
        self._selected_bob = None
        self._selected_empty = None
        if self._screen_edit is not None:
            self._screen_edit.arm_prefab(None)
        self._refresh_selection_label()

    def _choose_erase(self) -> None:
        self._tile_choice = "erase"
        self._erase = True
        self._selected_bob = None
        self._selected_empty = None
        self._palette.clearSelection()
        self._refresh_selection_label()

    def _clear_selection(self) -> None:
        self._tile_choice = None
        self._erase = False
        self._selected_bob = None
        self._selected_empty = None
        self._palette.clearSelection()
        if self._screen_edit is not None:
            self._screen_edit.arm_prefab(None)
        self._refresh_selection_label()
        self._rebuild_preview()

    def _refresh_selection_label(self) -> None:
        if self._selected_bob:
            text = f"Selected: {self._selected_bob}"
        elif self._selected_empty:
            text = f"Selected: {self._selected_empty}"
        elif self._tile_choice == "erase":
            text = "Selected: erase"
        elif isinstance(self._tile_choice, int):
            text = f"Selected: tile {self._tile_choice}"
        elif self._screen_edit is not None and self._screen_edit.armed_prefab is not None:
            text = f"Selected: {self._screen_edit.armed_prefab.display_name}"
        else:
            text = "Selected: nothing"
        self._selection.setText(text)

    def _browse_tileset(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Tileset",
            str(self.path.parent),
            "Tilesets (*.png *.iff *.ilbm *.lbm *.xml);;All (*.*)",
        )
        if not path:
            return
        self._tileset_path.setText(path)
        self._on_tileset_edited()

    def _on_tileset_edited(self) -> None:
        self._reload_tileset()
        self._rebuild_color_choices(self._selected_color_index())
        self._rebuild_preview()
        self._on_changed()

    def _on_tile_size_changed(self) -> None:
        if self._loading:
            return
        self._resize_map()
        self._reload_tileset()
        self._rebuild_color_choices(self._selected_color_index())
        self._rebuild_preview()
        self._on_changed()

    def _on_map_size_changed(self) -> None:
        if self._loading:
            return
        self._resize_map()
        self._rebuild_preview()
        self._on_changed()

    def _resize_map(self) -> None:
        width, height = self._map_size()
        tile = self._current_tile()
        cols = width // tile
        rows = height // tile
        old = self._map
        self._map = []
        for row in range(rows):
            line = []
            for col in range(cols):
                if row < len(old) and col < len(old[row]):
                    line.append(old[row][col])
                else:
                    line.append(0)
            self._map.append(line)
        for bob in self._bobs:
            self._clamp_bob(bob)
        for empty in self._empties:
            self._clamp_empty(empty)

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
        if root is None and self.path.parent.name == "assets":
            root = self.path.parent.parent
        if root is not None:
            claim_first_screen(root, self.path)
        release_other_first_screens(self)

    def release_first_screen(self) -> None:
        from rozgefac.services.screen_first import release_first_checkbox

        release_first_checkbox(self)

    def _on_changed(self) -> None:
        if self._loading:
            return
        self._rebuild_preview()
        self._set_dirty(True)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty


def create_sscr_editor(host: HostAPI, path: str) -> QWidget:
    return SscrEditor(host, path)
