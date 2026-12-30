"""Properties dock: preview, import options, Play / Stop / Apply."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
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
from rozgefac.services.asset_registry import (
    IMPORT_KINDS,
    ensure_atlas_companion_png,
    load_registry,
    parse_options_string,
    project_relative,
    reload_open_assets_has,
    sanitize_label,
    unique_label,
    update_entry,
)
from rozgefac.ui.import_options_form import ImportOptionsForm


class PropertiesPanel(QWidget):
    def __init__(self, host: HostAPI, parent=None) -> None:
        super().__init__(parent)
        self._host = host
        self._assets = host.services.get("assets")
        self._audio = host.services.get("audio")
        self._selection = host.services.get("selection")

        root = QVBoxLayout(self)

        self._path_label = QLabel("")
        self._path_label.setWordWrap(True)
        self._path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        root.addWidget(self._path_label)

        self._preview_label = QLabel("Select a file in Project")
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_label.setMinimumHeight(140)
        self._meta = QLabel("")
        self._meta.setWordWrap(True)
        root.addWidget(self._preview_label)
        root.addWidget(self._meta)

        btns = QHBoxLayout()
        self._play_btn = QPushButton("Play")
        self._play_btn.clicked.connect(self._play)
        self._stop_btn = QPushButton("Stop")
        self._stop_btn.clicked.connect(self._audio.stop)
        self._apply_btn = QPushButton("Apply")
        self._apply_btn.clicked.connect(self._apply_properties)
        btns.addWidget(self._play_btn)
        btns.addWidget(self._stop_btn)
        btns.addWidget(self._apply_btn)
        btns.addStretch(1)
        root.addLayout(btns)

        self._props_group = QGroupBox("Import properties")
        props_layout = QVBoxLayout(self._props_group)
        form = QFormLayout()
        self._prop_kind = QComboBox()
        for k in IMPORT_KINDS:
            self._prop_kind.addItem(k, k)
        self._prop_label = QLineEdit()
        form.addRow("Kind", self._prop_kind)
        form.addRow("Label", self._prop_label)
        props_layout.addLayout(form)
        self._prop_hint = QLabel("")
        self._prop_hint.setWordWrap(True)
        props_layout.addWidget(self._prop_hint)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._prop_opts = ImportOptionsForm()
        scroll.setWidget(self._prop_opts)
        props_layout.addWidget(scroll, 1)
        root.addWidget(self._props_group, 1)

        self._selected: Path | None = None
        self._current_entry_path: str | None = None
        self._applying_atlas_frames = False
        self._atlas_apply_timer = QTimer(self)
        self._atlas_apply_timer.setSingleShot(True)
        self._atlas_apply_timer.timeout.connect(self._flush_atlas_selection)
        self._clear_controls(keep_path=False)
        self._prop_kind.currentIndexChanged.connect(self._on_prop_kind_changed)
        self._prop_opts.atlas_selection_changed.connect(self._on_atlas_selection_changed)
        self._prop_opts.options_changed.connect(self._on_atlas_options_changed)

        if self._selection is not None:
            self._selection.path_selected.connect(self._on_path_selected)
            self._selection.project_changed.connect(self._reload_if_selected)

    def _set_path(self, path: Path | None) -> None:
        if path is None:
            self._path_label.setText("")
        else:
            self._path_label.setText(str(path))

    def _clear_controls(self, *, keep_path: bool) -> None:
        """Wipe Kind / Label / options / buttons; optionally keep path label."""
        if not keep_path:
            self._set_path(None)
        self._preview_label.setText("Select a file in Project" if not keep_path else "")
        self._preview_label.setPixmap(QPixmap())
        self._meta.setText("")
        self._prop_kind.blockSignals(True)
        self._prop_kind.setCurrentIndex(-1)
        self._prop_kind.blockSignals(False)
        self._prop_label.clear()
        self._prop_opts.clear()
        self._prop_hint.clear()
        self._prop_hint.hide()
        self._prop_kind.setEnabled(False)
        self._prop_label.setEnabled(False)
        self._prop_opts.setEnabled(False)
        self._play_btn.setEnabled(False)
        self._stop_btn.setEnabled(False)
        self._apply_btn.setEnabled(False)
        self._props_group.hide()
        self._play_btn.hide()
        self._stop_btn.hide()
        self._apply_btn.hide()
        self._current_entry_path = None

    def _show_controls_for_entry(self) -> None:
        self._props_group.show()
        self._play_btn.show()
        self._stop_btn.show()
        self._apply_btn.show()
        self._prop_kind.setEnabled(True)
        self._prop_label.setEnabled(True)
        self._prop_opts.setEnabled(True)
        self._apply_btn.setEnabled(True)
        self._prop_hint.hide()

    def _on_path_selected(self, path: object) -> None:
        self._commit_pending_atlas_edits()
        if path is None:
            self._selected = None
            self._clear_controls(keep_path=False)
            return
        path = Path(path)
        self._selected = path
        self._set_path(path)
        self._load_properties_for(path)

    def _reload_if_selected(self) -> None:
        if self._selected is not None and self._selected.is_file():
            self._set_path(self._selected)
            self._load_properties_for(self._selected)

    def _show_preview(self, path: Path, *, linked: bool) -> None:
        kind = self._assets.classify(path)
        link_note = ""
        if linked:
            link_note = "\nLinked in rozgefac_assets.has ★"
        elif self._host.project.root:
            rel = project_relative(self._host.project.root, path)
            if rel.startswith("assets/"):
                link_note = "\nNot linked (orphan under assets/)"

        if kind == "image":
            try:
                preview = self._assets.load_image(path)
                qimg = self._assets.to_qimage(preview)
                pix = QPixmap.fromImage(qimg)
                scaled = pix.scaled(
                    self._preview_label.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._preview_label.setPixmap(scaled)
                self._preview_label.setText("")
                pal = f", palette {len(preview.palette)} cols" if preview.palette else ""
                self._meta.setText(
                    f"{preview.format_label} — {preview.width}×{preview.height}{pal}{link_note}"
                )
            except Exception as exc:  # noqa: BLE001
                self._preview_label.setText(f"Preview failed:\n{exc}")
                self._preview_label.setPixmap(QPixmap())
                self._meta.setText(link_note.strip())
        elif kind == "audio":
            self._preview_label.setText(f"Audio: {path.name}")
            self._preview_label.setPixmap(QPixmap())
            tip = "\nUse Play / Stop to audition" if linked else ""
            self._meta.setText(f"{tip}{link_note}".strip())
        else:
            self._preview_label.setText(path.name)
            self._preview_label.setPixmap(QPixmap())
            self._meta.setText(link_note.strip())

    def _load_properties_for(self, path: Path) -> None:
        project = self._host.project
        # Always keep path; clear settings until we know there is an entry.
        previous = self._applying_atlas_frames
        self._applying_atlas_frames = True
        try:
            self._load_properties_for_unlocked(path)
        finally:
            self._applying_atlas_frames = previous

    def _load_properties_for_unlocked(self, path: Path) -> None:
        project = self._host.project
        # Always keep path; clear settings until we know there is an entry.
        self._clear_controls(keep_path=True)
        self._set_path(path)

        if project.root is None:
            self._preview_label.setText(path.name)
            return

        rel = project_relative(project.root, path)
        reg = load_registry(project.root)
        entries = reg.find_by_path(rel)
        if not entries:
            # Unknown / unlinked: path only (plus light preview, no settings controls).
            self._show_preview(path, linked=False)
            return

        entry = entries[0]
        self._current_entry_path = rel
        self._show_controls_for_entry()
        self._show_preview(path, linked=True)

        idx = self._prop_kind.findData(entry.kind)
        self._prop_kind.blockSignals(True)
        if idx >= 0:
            self._prop_kind.setCurrentIndex(idx)
        self._prop_kind.blockSignals(False)
        self._prop_label.setText(entry.label)
        self._prop_opts.set_kind(entry.kind, apply_defaults=False)
        if entry.kind == "atlas":
            self._prop_opts.set_atlas_xml(path)
        else:
            self._prop_opts.set_atlas_xml(None)
        self._prop_opts.set_from_options_string(entry.options)

        # Audition buttons for audio-capable kinds / files
        can_play = entry.kind in {"sound", "music"} or self._assets.classify(path) == "audio"
        self._play_btn.setEnabled(can_play)
        self._stop_btn.setEnabled(True)

    def _on_prop_kind_changed(self, _index: int = 0) -> None:
        if not self._prop_kind.isEnabled():
            return
        kind = self._prop_kind.currentData()
        if kind is None:
            return
        self._prop_opts.set_kind(str(kind), apply_defaults=True)
        if str(kind) == "atlas" and self._selected is not None:
            self._prop_opts.set_atlas_xml(self._selected)
        else:
            self._prop_opts.set_atlas_xml(None)

    def _play(self) -> None:
        if self._selected is None:
            return
        if self._assets.classify(self._selected) != "audio":
            if self._selected.suffix.lower() not in {
                ".wav",
                ".mp3",
                ".mod",
                ".8svx",
                ".raw",
                ".iff",
            }:
                self._host.main_window.set_status("Nothing to play for this file type")
                return
        self._audio.play(self._selected)

    def _apply_properties(self) -> None:
        project = self._host.project
        if project.root is None or not self._current_entry_path:
            QMessageBox.information(
                self,
                "Properties",
                "Select a ★-linked asset in Project first.",
            )
            return
        reg = load_registry(project.root)
        kind = str(self._prop_kind.currentData())
        label = sanitize_label(self._prop_label.text().strip())
        if not label:
            QMessageBox.warning(self, "Properties", "Label is required.")
            return
        other = reg.find_by_label(label)
        if other is not None and other.path.replace("\\", "/") != self._current_entry_path:
            label = unique_label(reg, label)
            self._prop_label.setText(label)
        option_error = self._prop_opts.options_error()
        if option_error:
            QMessageBox.warning(self, "Properties", option_error)
            return
        options = self._prop_opts.to_options_string()
        if (
            kind in {"atlas", "tileset"}
            and self._selected is not None
            and self._selected.suffix.lower() == ".xml"
        ):
            opts = parse_options_string(options or "")
            atlas_png = opts.get("atlas_png")
            ensure_atlas_companion_png(
                project.root,
                self._selected,
                self._selected,
                atlas_png=atlas_png if isinstance(atlas_png, str) else None,
            )
        updated = update_entry(
            reg,
            rel_path=self._current_entry_path,
            kind=kind,
            label=label,
            options=options,
        )
        if updated is None:
            QMessageBox.warning(self, "Properties", "Entry not found in registry.")
            return
        reload_open_assets_has(self._host)
        if self._selection is not None:
            self._selection.notify_project_changed()
        self._host.main_window.set_status(f"Updated import {label}")
        if self._selected is not None:
            self._load_properties_for(self._selected)
        if kind in {"music", "sound"}:
            self._meta.setText(
                (self._meta.text() + "\nTip: link audio+ptplayer libs in rozgefac.mk").strip()
            )

    def _on_atlas_selection_changed(self) -> None:
        """Queue the atlas checklist write until the click event has finished.

        Applying immediately rebuilds this form and destroys the QListWidget
        while Qt is still inside ``itemChanged`` / ``mouseReleaseEvent``.
        """
        self._queue_atlas_write()

    def _on_atlas_options_changed(self) -> None:
        """Queue an atlas option write, including add_word, until the click ends."""
        self._queue_atlas_write()

    def _queue_atlas_write(self) -> None:
        if self._applying_atlas_frames:
            return
        if str(self._prop_kind.currentData() or "") != "atlas":
            return
        if not self._current_entry_path:
            return
        self._atlas_apply_timer.start(0)

    def _commit_pending_atlas_edits(self) -> None:
        """Write a queued atlas edit before Properties reloads another selection."""
        if not self._atlas_apply_timer.isActive():
            return
        self._atlas_apply_timer.stop()
        self._flush_atlas_selection()

    def _flush_atlas_selection(self) -> None:
        """Write atlas frame checks into #import and refresh the BOBs list."""
        if self._applying_atlas_frames:
            return
        if str(self._prop_kind.currentData() or "") != "atlas":
            return
        if not self._current_entry_path:
            return
        if self._prop_opts.atlas_filter_needs_selection():
            return
        self._applying_atlas_frames = True
        try:
            self._apply_properties()
        finally:
            self._applying_atlas_frames = False
