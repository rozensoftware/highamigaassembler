"""Visual editor for `.anim` BOB animation documents."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QIcon, QImage, QPixmap, QTransform
from PySide6.QtWidgets import (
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
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI
from rozgefac.core.theme import token_str
from rozgefac.services.bob_prefabs import BOB_MIME, BobPrefab, list_bob_prefabs, prefab_from_mime

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PAL_TICK_MS = 20


def anim_name_from_filename(text: str) -> Optional[str]:
    name = Path(text).name
    if name.lower().endswith(".anim"):
        name = name[:-5]
    if _NAME_RE.match(name):
        return name
    return None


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


@dataclass
class ClipFrame:
    prefab: str
    source_path: str
    frame: Optional[str] = None
    image: Optional[QImage] = None


class AnimFrameList(QListWidget):
    def __init__(self, editor: "AnimEditor", parent=None) -> None:
        super().__init__(parent)
        self._editor = editor
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(48, 48))
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setAcceptDrops(True)
        self.setDragEnabled(False)
        self.setSelectionMode(QListWidget.SelectionMode.SingleSelection)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasFormat(BOB_MIME):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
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
        if prefab is None or prefab.kind in {"anim", "empty"}:
            event.ignore()
            return
        self._editor.add_prefab_frame(prefab)
        event.acceptProposedAction()


class AnimEditor(QWidget):
    def __init__(self, host: HostAPI, path: str) -> None:
        super().__init__()
        self._host = host
        self.path = Path(path)
        self._anim = _import_anim_export(host)
        self._dirty = False
        self._loading = False
        self._assets = host.services.get("assets") if host.services.has("assets") else None
        self._frames: list[ClipFrame] = []
        self._anim_edit = (
            host.services.get("anim_edit") if host.services.has("anim_edit") else None
        )
        self._screen_edit = (
            host.services.get("screen_edit") if host.services.has("screen_edit") else None
        )
        self._play_index = 0
        self._play_remaining = 0
        self._playing = False
        self._timer = QTimer(self)
        self._timer.setInterval(PAL_TICK_MS)
        self._timer.timeout.connect(self._on_tick)

        root = QHBoxLayout(self)
        side = QVBoxLayout()
        root.addLayout(side, 0)

        self._error = QLabel("")
        self._error.setWordWrap(True)
        side.addWidget(self._error)
        self.apply_theme_tokens(host.theme.tokens)

        form_box = QGroupBox("Animation")
        form = QFormLayout(form_box)
        self._name = QLineEdit()
        self._delay = QSpinBox()
        self._delay.setRange(1, 65535)
        self._delay.setValue(4)
        self._type = QComboBox()
        self._type.addItem("Loop", "loop")
        self._type.addItem("One shot", "once")
        form.addRow("Name", self._name)
        form.addRow("Delay", self._delay)
        form.addRow("Type", self._type)
        side.addWidget(form_box)

        hint = QLabel(
            "Drag a linked BOB or atlas frame onto the strip, or click a prefab "
            "in the BOBs dock and then Add frame."
        )
        hint.setWordWrap(True)
        side.addWidget(hint)

        buttons = QHBoxLayout()
        add_btn = QPushButton("Add frame")
        add_btn.clicked.connect(self._add_armed_frame)
        remove_btn = QPushButton("Remove")
        remove_btn.clicked.connect(self.remove_selected_frame)
        up_btn = QPushButton("Up")
        up_btn.clicked.connect(lambda: self.move_selected_frame(-1))
        down_btn = QPushButton("Down")
        down_btn.clicked.connect(lambda: self.move_selected_frame(1))
        buttons.addWidget(add_btn)
        buttons.addWidget(remove_btn)
        buttons.addWidget(up_btn)
        buttons.addWidget(down_btn)
        side.addLayout(buttons)

        play_row = QHBoxLayout()
        self._play_btn = QPushButton("Play")
        self._play_btn.clicked.connect(self.play_preview)
        self._stop_btn = QPushButton("Stop")
        self._stop_btn.clicked.connect(self.stop_preview)
        play_row.addWidget(self._play_btn)
        play_row.addWidget(self._stop_btn)
        side.addLayout(play_row)
        side.addStretch(1)

        right = QVBoxLayout()
        self._preview = QLabel("No frames")
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setMinimumSize(160, 160)
        self._preview.setStyleSheet("background: #101018; border: 1px solid #304060;")
        right.addWidget(self._preview, 0)
        self._list = AnimFrameList(self)
        right.addWidget(self._list, 1)
        root.addLayout(right, 1)

        self._name.editingFinished.connect(self._on_changed)
        self._delay.valueChanged.connect(self._on_changed)
        self._type.currentIndexChanged.connect(self._on_changed)
        self._list.currentRowChanged.connect(self._on_frame_selected)

        self._load_from_disk()
        if self._anim_edit is not None:
            self._anim_edit.set_active_editor(self)

    def apply_theme_tokens(self, tokens: dict | None = None) -> None:
        tokens = tokens or {}
        error = token_str(tokens, "fg_error", token_str(tokens, "danger", "#e07070"))
        self._error.setStyleSheet(f"color: {error};")

    def is_dirty(self) -> bool:
        return self._dirty

    def source_path(self) -> Path:
        return self.path

    def save(self) -> bool:
        try:
            doc = self._build_doc()
            root = self._project_root()
            if root is not None:
                labels = {
                    item.label
                    for item in list_bob_prefabs(root, include_anims=False)
                }
                if doc.name in labels:
                    raise ValueError(
                        f"Animation name {doc.name!r} collides with a bob or atlas prefab"
                    )
            text = self._anim.dump_anim(doc)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(text, encoding="utf-8")
            self._set_dirty(False)
            self._error.setText("")
            selection = (
                self._host.services.get("selection")
                if self._host.services.has("selection")
                else None
            )
            if selection is not None:
                selection.notify_project_changed()
            return True
        except (self._anim.AnimError, ValueError, OSError) as exc:
            QMessageBox.critical(self, "Save", str(exc))
            return False

    def save_as(self) -> bool:
        start = str(self._host.project.root or self.path.parent or Path.cwd())
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Animation As",
            str(Path(start) / self.path.name),
            "Animation (*.anim);;All (*.*)",
        )
        if not path:
            return False
        self.path = Path(path)
        return self.save()

    def frames(self) -> list[ClipFrame]:
        return list(self._frames)

    def add_prefab_frame(self, prefab: BobPrefab) -> Optional[ClipFrame]:
        resolved = self._resolve_prefab(prefab)
        if resolved is None or resolved.kind in {"anim", "empty"}:
            self._error.setText("Frames must be a linked BOB or atlas frame.")
            return None
        clip = ClipFrame(
            prefab=resolved.label,
            source_path=self._anim_rel_from_project(resolved.source_path),
            frame=resolved.frame,
        )
        clip.image = self._image_for_prefab(resolved)
        self._frames.append(clip)
        self._refresh_list()
        self._list.setCurrentRow(len(self._frames) - 1)
        self._set_dirty(True)
        self._error.setText("")
        return clip

    def remove_selected_frame(self) -> None:
        row = self._list.currentRow()
        if row < 0 or row >= len(self._frames):
            return
        del self._frames[row]
        self._refresh_list()
        if self._frames:
            self._list.setCurrentRow(min(row, len(self._frames) - 1))
        self._set_dirty(True)

    def move_selected_frame(self, delta: int) -> None:
        row = self._list.currentRow()
        dest = row + delta
        if row < 0 or dest < 0 or dest >= len(self._frames):
            return
        self._frames[row], self._frames[dest] = self._frames[dest], self._frames[row]
        self._refresh_list()
        self._list.setCurrentRow(dest)
        self._set_dirty(True)

    def play_preview(self) -> None:
        if not self._frames:
            return
        self._playing = True
        self._play_index = 0
        self._play_remaining = int(self._delay.value())
        self._show_frame(0)
        self._timer.start()

    def stop_preview(self) -> None:
        self._playing = False
        self._timer.stop()
        row = self._list.currentRow()
        if row >= 0:
            self._show_frame(row)
        elif self._frames:
            self._show_frame(0)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._anim_edit is not None:
            self._anim_edit.set_active_editor(self)

    def hideEvent(self, event) -> None:  # noqa: N802
        self.stop_preview()
        if self._anim_edit is not None:
            self._anim_edit.clear_editor(self)
        super().hideEvent(event)

    def _add_armed_frame(self) -> None:
        prefab = None
        if self._screen_edit is not None:
            prefab = self._screen_edit.armed_prefab
        if prefab is None:
            self._error.setText("Click a BOB or atlas frame in the BOBs dock first.")
            return
        self.add_prefab_frame(prefab)
        if self._screen_edit is not None:
            self._screen_edit.arm_prefab(None)

    def _load_from_disk(self) -> None:
        self._loading = True
        try:
            if self.path.is_file():
                doc = self._anim.load_anim(self.path, require_frames=False)
            else:
                ident = anim_name_from_filename(self.path.name) or "walk"
                doc = self._anim.parse_anim_text(self._anim.default_anim_text(ident), self.path)
            self._apply_doc(doc)
            self._error.setText("")
        except self._anim.AnimError as exc:
            self._error.setText(str(exc))
        finally:
            self._loading = False
            self._set_dirty(False)

    def _apply_doc(self, doc) -> None:
        self._name.setText(doc.name)
        self._delay.setValue(int(doc.delay))
        self._type.setCurrentIndex(0 if doc.anim_type == "loop" else 1)
        self._frames = []
        for frame in doc.frames:
            clip = ClipFrame(
                prefab=frame.prefab,
                source_path=frame.source_path,
                frame=frame.frame,
            )
            prefab = self._prefab_for_clip(clip)
            if prefab is not None:
                clip.image = self._image_for_prefab(prefab)
            self._frames.append(clip)
        self._refresh_list()
        if self._frames:
            self._list.setCurrentRow(0)

    def _build_doc(self):
        name = self._name.text().strip()
        lines = [
            f"ANIM {name}",
            f"DELAY {int(self._delay.value())}",
            f"TYPE {self._type.currentData()}",
        ]
        for clip in self._frames:
            frame = self._anim.AnimFrame(
                prefab=clip.prefab,
                source_path=clip.source_path,
                frame=clip.frame,
            )
            lines.append(self._anim.format_frame_line(frame))
        return self._anim.parse_anim_text("\n".join(lines) + "\n", self.path)

    def _refresh_list(self) -> None:
        current = self._list.currentRow()
        self._list.clear()
        for index, clip in enumerate(self._frames):
            label = clip.prefab if not clip.frame else f"{clip.prefab}"
            item = QListWidgetItem(f"{index + 1}: {label}")
            if clip.image is not None and not clip.image.isNull():
                pix = QPixmap.fromImage(clip.image).scaled(
                    48,
                    48,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.FastTransformation,
                )
                item.setIcon(QIcon(pix))
            self._list.addItem(item)
        if 0 <= current < self._list.count():
            self._list.setCurrentRow(current)
        elif self._frames:
            self._show_frame(0)
        else:
            self._preview.setText("No frames")
            self._preview.setPixmap(QPixmap())

    def _on_frame_selected(self, row: int) -> None:
        if self._playing:
            return
        if 0 <= row < len(self._frames):
            self._show_frame(row)

    def _show_frame(self, index: int) -> None:
        if index < 0 or index >= len(self._frames):
            return
        image = self._frames[index].image
        if image is None or image.isNull():
            self._preview.setText(self._frames[index].prefab)
            self._preview.setPixmap(QPixmap())
            return
        pix = QPixmap.fromImage(image).scaled(
            144,
            144,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self._preview.setPixmap(pix)
        self._preview.setText("")

    def _on_tick(self) -> None:
        if not self._playing or not self._frames:
            self.stop_preview()
            return
        self._play_remaining -= 1
        if self._play_remaining > 0:
            return
        nxt = self._play_index + 1
        if nxt >= len(self._frames):
            if self._type.currentData() == "loop":
                nxt = 0
            else:
                self._play_index = len(self._frames) - 1
                self._show_frame(self._play_index)
                self.stop_preview()
                return
        self._play_index = nxt
        self._play_remaining = int(self._delay.value())
        self._show_frame(self._play_index)
        self._list.setCurrentRow(self._play_index)

    def _on_changed(self) -> None:
        if self._loading:
            return
        self._set_dirty(True)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        from PySide6.QtWidgets import QTabWidget

        tabs = self.window().findChild(QTabWidget) if self.window() else None
        if isinstance(tabs, QTabWidget):
            idx = tabs.indexOf(self)
            if idx >= 0:
                tabs.setTabText(idx, self.path.name + (" *" if dirty else ""))

    def _project_root(self) -> Optional[Path]:
        if self._host.project.root is not None:
            return Path(self._host.project.root)
        if self.path.parent.name == "assets":
            return self.path.parent.parent
        return self.path.parent

    def _resolve_rel(self, rel: str) -> Path:
        path = Path(rel)
        if path.is_absolute():
            return path
        return (self.path.parent / path).resolve()

    def _rel_to_anim(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.path.parent.resolve()).as_posix()
        except ValueError:
            return path.as_posix()

    def _anim_rel_from_project(self, project_rel: str) -> str:
        root = self._project_root()
        if root is None:
            return project_rel
        return self._rel_to_anim((root / project_rel).resolve())

    def _resolve_prefab(self, prefab: BobPrefab) -> Optional[BobPrefab]:
        for item in list_bob_prefabs(self._project_root()):
            if item.kind == "anim":
                continue
            if item.label == prefab.label and item.source_path == prefab.source_path:
                return item
            if item.label == prefab.label:
                return item
        if prefab.kind == "empty":
            return None
        return prefab if prefab.kind in {"bob", "atlas"} else None

    def _prefab_for_clip(self, clip: ClipFrame) -> Optional[BobPrefab]:
        for prefab in list_bob_prefabs(self._project_root()):
            if prefab.kind == "anim":
                continue
            if prefab.label == clip.prefab:
                return prefab
        return None

    def _image_for_prefab(self, prefab: BobPrefab) -> Optional[QImage]:
        if self._assets is None:
            return None
        root = self._project_root()
        try:
            if prefab.kind == "bob":
                path = (root / prefab.source_path) if root is not None else Path(prefab.source_path)
                preview = self._assets.load_image(path)
                return self._assets.to_qimage(preview)
            if prefab.sheet_path:
                preview = self._assets.load_image(Path(prefab.sheet_path))
                sheet = self._assets.to_qimage(preview)
                cropped = sheet.copy(
                    prefab.sheet_x, prefab.sheet_y, prefab.sheet_w, prefab.sheet_h
                )
                if prefab.rotated:
                    cropped = cropped.transformed(QTransform().rotate(-90))
                return cropped
        except Exception:  # noqa: BLE001
            return None
        return None


def create_anim_editor(host: HostAPI, path: str) -> QWidget:
    return AnimEditor(host, path)
