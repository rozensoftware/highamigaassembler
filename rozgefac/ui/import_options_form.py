"""Kind-specific #import option controls shared by Add Asset and Properties."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from rozgefac.services.asset_registry import parse_options_string, serialize_options
from rozgefac.services.atlas_xml import list_atlas_sprite_names


class ImportOptionsForm(QWidget):
    """Rebuilds controls when kind changes; serializes to HAS option tokens."""

    kind_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = "bob"
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._form_host = QWidget()
        self._form = QFormLayout(self._form_host)
        self._root.addWidget(self._form_host)
        self._empty = QLabel("No options for this import kind.")
        self._empty.setWordWrap(True)
        self._root.addWidget(self._empty)
        self._empty.hide()
        self._controls: dict[str, Any] = {}
        # Atlas sprite picker state (names from XML; None selection = import all).
        self._atlas_xml: Path | None = None
        self._pending_sprite_filter: list[str] | None = None
        self.set_kind("bob")

    @property
    def kind(self) -> str:
        return self._kind

    def set_kind(self, kind: str, *, apply_defaults: bool = True) -> None:
        self._kind = kind
        self._clear_form()
        builder = {
            "bob": self._build_bob,
            "sprite": self._build_sprite,
            "image": self._build_image,
            "sound": self._build_sound,
            "music": self._build_none,
            "palette": self._build_palette,
            "tileset": self._build_tileset,
            "tilemap": self._build_tilemap,
            "atlas": self._build_atlas,
        }.get(kind, self._build_none)
        builder()
        if apply_defaults:
            self.set_from_options_string(self._default_string_for(kind))
        self.kind_changed.emit(kind)

    def set_from_options_string(self, options: str) -> None:
        parsed = parse_options_string(options or "")
        self._apply_parsed(parsed)

    def to_options_string(self) -> str:
        return serialize_options(self._kind, self._collect())

    def atlas_filter_needs_selection(self) -> bool:
        """True when atlas frame filter is on but nothing is checked."""
        if self._kind != "atlas":
            return False
        spec = self._controls.get("sprites")
        if not spec or spec[0] != "atlas_sprites":
            return False
        filter_en, lst = spec[1], spec[2]
        if not filter_en.isChecked():
            return False
        for i in range(lst.count()):
            item = lst.item(i)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                return False
        return lst.count() > 0

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        self._form_host.setEnabled(enabled)

    def clear(self) -> None:
        """Remove all kind-specific controls (no known settings)."""
        self._clear_form()
        self._kind = ""
        self._form_host.hide()
        self._empty.hide()

    def _clear_form(self) -> None:
        while self._form.rowCount():
            self._form.removeRow(0)
        self._controls.clear()
        self._empty.hide()
        self._form_host.show()

    def _build_none(self) -> None:
        self._form_host.hide()
        self._empty.setText("No options for this import kind.")
        self._empty.show()

    def _add_spin(
        self,
        key: str,
        label: str,
        *,
        minimum: int,
        maximum: int,
        value: int,
        optional: bool = False,
    ) -> None:
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setValue(value)
        if optional:
            en = QCheckBox("set")
            en.setChecked(False)
            spin.setEnabled(False)
            en.toggled.connect(spin.setEnabled)
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(en)
            lay.addWidget(spin, 1)
            self._form.addRow(label, row)
            self._controls[key] = ("opt_spin", en, spin)
        else:
            self._form.addRow(label, spin)
            self._controls[key] = ("spin", spin)

    def _add_combo(self, key: str, label: str, items: list[str], current: str) -> None:
        combo = QComboBox()
        for item in items:
            combo.addItem(item, item)
        idx = combo.findData(current)
        combo.setCurrentIndex(max(0, idx))
        self._form.addRow(label, combo)
        self._controls[key] = ("combo", combo)

    def _add_check(self, key: str, label: str, checked: bool = False) -> None:
        cb = QCheckBox(label)
        cb.setChecked(checked)
        self._form.addRow("", cb)
        self._controls[key] = ("check", cb)

    def _add_line(self, key: str, label: str, text: str = "", optional: bool = True) -> None:
        edit = QLineEdit(text)
        if optional:
            en = QCheckBox("set")
            en.setChecked(bool(text))
            edit.setEnabled(bool(text))
            en.toggled.connect(edit.setEnabled)
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(en)
            lay.addWidget(edit, 1)
            self._form.addRow(label, row)
            self._controls[key] = ("opt_line", en, edit)
        else:
            self._form.addRow(label, edit)
            self._controls[key] = ("line", edit)

    def _build_bob(self) -> None:
        self._add_spin("planes", "planes", minimum=1, maximum=5, value=5)
        self._add_combo("dither", "dither", ["none", "fs"], "none")
        self._add_check("add_word", "add_word (extra blitter word for X shift)")

    def _build_sprite(self) -> None:
        note = QLabel("Hardware sprites: 2 planes / 4 colours (fixed).")
        note.setWordWrap(True)
        self._form.addRow(note)
        self._add_combo("dither", "dither", ["none", "fs"], "none")
        self._add_spin("vstart", "vstart", minimum=0, maximum=511, value=0x10, optional=True)
        self._add_spin("vstop", "vstop", minimum=0, maximum=511, value=0x20, optional=True)

    def _build_image(self) -> None:
        self._add_combo("mode", "mode", ["lores", "hires", "ham6"], "lores")
        self._add_combo("dither", "dither", ["none", "fs", "ordered"], "fs")

    def _build_sound(self) -> None:
        self._add_spin("period", "period", minimum=1, maximum=65535, value=443, optional=True)
        self._add_spin("vol", "vol", minimum=0, maximum=64, value=32, optional=True)
        self._add_spin("pri", "pri", minimum=0, maximum=127, value=64, optional=True)
        self._add_spin("channel", "channel", minimum=-1, maximum=3, value=-1, optional=True)

    def _build_palette(self) -> None:
        self._add_combo("size_mode", "size via", ["colors", "planes"], "colors")
        self._add_spin("colors", "colors", minimum=2, maximum=32, value=32)
        self._add_spin("planes", "planes", minimum=1, maximum=5, value=5)
        self._add_combo("dither", "dither", ["none", "fs", "ordered"], "none")
        self._add_combo("index0", "index0", ["backdrop", "transparent", "none"], "backdrop")
        self._add_check("requantize", "requantize")

    def _build_tileset(self) -> None:
        self._add_combo("tile_w", "tile_w", ["8", "16", "32"], "16")
        self._add_combo("tile_h", "tile_h", ["8", "16", "32"], "16")
        self._add_spin("planes", "planes", minimum=1, maximum=5, value=5)
        self._add_combo("dither", "dither", ["none", "fs"], "none")
        self._add_line("match_palette", "match_palette", optional=True)
        self._add_check("strict_palette", "strict_palette")

    def _build_tilemap(self) -> None:
        self._add_line("layer", "layer", optional=True)
        self._add_line("layers", "layers (e.g. all or A,B)", optional=True)
        self._add_check("allow_flip", "allow_flip")
        self._add_combo("index_size", "index_size", ["w", "b"], "w")
        self._add_spin("firstgid", "firstgid", minimum=0, maximum=65535, value=1, optional=True)
        self._add_line("tileset", "tileset label", optional=True)

    def _build_atlas(self) -> None:
        self._add_spin("planes", "planes", minimum=1, maximum=5, value=5)
        self._add_combo("dither", "dither", ["none", "fs"], "none")
        self._add_check("add_word", "add_word")
        self._add_check("shared_palette", "shared_palette")
        self._add_check("dedupe", "dedupe")
        self._add_check("restore_original_size", "restore_original_size")
        self._add_line("atlas_png", "atlas_png", optional=True)
        self._add_atlas_sprite_picker()

    def _add_atlas_sprite_picker(self) -> None:
        """Checklist of TexturePacker frame names (optional sprites= filter)."""
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)

        filter_en = QCheckBox("Import only selected frames")
        filter_en.setToolTip(
            "Off = import every sprite in the XML. On = only checked names "
            "(written as sprites=… on the #import)."
        )
        lay.addWidget(filter_en)

        status = QLabel("Select an atlas .xml to list frames.")
        status.setWordWrap(True)
        lay.addWidget(status)

        lst = QListWidget()
        lst.setMinimumHeight(140)
        lst.setEnabled(False)
        lay.addWidget(lst)

        btn_row = QHBoxLayout()
        btn_all = QPushButton("All")
        btn_none = QPushButton("None")
        btn_all.setEnabled(False)
        btn_none.setEnabled(False)
        btn_row.addWidget(btn_all)
        btn_row.addWidget(btn_none)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)

        def _sync_enabled(on: bool) -> None:
            lst.setEnabled(on and lst.count() > 0)
            btn_all.setEnabled(on and lst.count() > 0)
            btn_none.setEnabled(on and lst.count() > 0)

        filter_en.toggled.connect(_sync_enabled)

        def _set_all(checked: bool) -> None:
            for i in range(lst.count()):
                item = lst.item(i)
                if item is not None:
                    item.setCheckState(
                        Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
                    )

        btn_all.clicked.connect(lambda: _set_all(True))
        btn_none.clicked.connect(lambda: _set_all(False))

        self._form.addRow("Frames", wrap)
        self._controls["sprites"] = ("atlas_sprites", filter_en, lst, status, btn_all, btn_none)
        # Re-apply XML list if we already know the path (kind rebuild).
        if self._atlas_xml is not None:
            self._populate_atlas_sprites(self._atlas_xml)

    def set_atlas_xml(self, path: Path | str | None) -> None:
        """Load sprite names from a TexturePacker XML (atlas kind only)."""
        if path is None or str(path).strip() == "":
            self._atlas_xml = None
            self._populate_atlas_sprites(None)
            return
        p = Path(path).expanduser()
        self._atlas_xml = p if p.suffix.lower() == ".xml" else None
        self._populate_atlas_sprites(self._atlas_xml)

    def _populate_atlas_sprites(self, path: Path | None) -> None:
        spec = self._controls.get("sprites")
        if not spec or spec[0] != "atlas_sprites":
            return
        _kind, filter_en, lst, status, btn_all, btn_none = spec
        lst.clear()
        if path is None or not path.is_file():
            status.setText("Select an atlas .xml to list frames.")
            filter_en.setEnabled(False)
            filter_en.setChecked(False)
            lst.setEnabled(False)
            btn_all.setEnabled(False)
            btn_none.setEnabled(False)
            return

        names = list_atlas_sprite_names(path)
        filter_en.setEnabled(True)
        if not names:
            status.setText(f"No sprites found in {path.name}.")
            lst.setEnabled(False)
            btn_all.setEnabled(False)
            btn_none.setEnabled(False)
            return

        status.setText(f"{len(names)} frame(s) in {path.name}")
        pending = self._pending_sprite_filter
        want: set[str] | None = None
        if pending is not None:
            want = set(pending)
            filter_en.setChecked(True)
        for name in names:
            item = QListWidgetItem(name)
            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            if want is None:
                item.setCheckState(Qt.CheckState.Checked)
            else:
                # Match full XML name or stem (importer accepts either).
                stem = Path(name).stem
                checked = name in want or stem in want
                item.setCheckState(
                    Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
                )
            lst.addItem(item)

        on = filter_en.isChecked()
        lst.setEnabled(on)
        btn_all.setEnabled(on)
        btn_none.setEnabled(on)
        # Clear pending after apply so later XML reloads don't re-force selection.
        self._pending_sprite_filter = None

    def _collect(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, spec in self._controls.items():
            kind = spec[0]
            if kind == "spin":
                out[key] = spec[1].value()
            elif kind == "opt_spin":
                if spec[1].isChecked():
                    out[key] = spec[2].value()
            elif kind == "combo":
                out[key] = spec[1].currentData()
            elif kind == "check":
                out[key] = spec[1].isChecked()
            elif kind == "line":
                out[key] = spec[1].text().strip()
            elif kind == "opt_line":
                if spec[1].isChecked() and spec[2].text().strip():
                    out[key] = spec[2].text().strip()
            elif kind == "atlas_sprites":
                filter_en, lst = spec[1], spec[2]
                if filter_en.isChecked():
                    selected = []
                    for i in range(lst.count()):
                        item = lst.item(i)
                        if item is not None and item.checkState() == Qt.CheckState.Checked:
                            selected.append(item.text())
                    if selected:
                        out["sprites"] = ",".join(selected)
        # palette size_mode → only colors or planes
        if self._kind == "palette":
            mode = out.pop("size_mode", "colors")
            if mode == "planes":
                out.pop("colors", None)
            else:
                out.pop("planes", None)
        # tileset tile sizes are strings from combo
        if self._kind == "tileset":
            if "tile_w" in out:
                out["tile_w"] = int(out["tile_w"])
            if "tile_h" in out:
                out["tile_h"] = int(out["tile_h"])
        return out

    def _apply_parsed(self, parsed: dict[str, Any]) -> None:
        if self._kind == "palette":
            if "planes" in parsed and "colors" not in parsed:
                combo = self._controls.get("size_mode")
                if combo and combo[0] == "combo":
                    combo[1].setCurrentIndex(combo[1].findData("planes"))
            else:
                combo = self._controls.get("size_mode")
                if combo and combo[0] == "combo":
                    combo[1].setCurrentIndex(combo[1].findData("colors"))

        if "sprites" in parsed and self._kind == "atlas":
            raw = parsed.get("sprites")
            if isinstance(raw, str) and raw.strip():
                self._pending_sprite_filter = [
                    s.strip() for s in raw.split(",") if s.strip()
                ]
            elif isinstance(raw, (list, tuple)):
                self._pending_sprite_filter = [str(s).strip() for s in raw if str(s).strip()]

        for key, value in parsed.items():
            if key not in self._controls:
                continue
            spec = self._controls[key]
            kind = spec[0]
            if kind == "spin":
                spec[1].setValue(int(value))
            elif kind == "opt_spin":
                spec[1].setChecked(True)
                spec[2].setEnabled(True)
                spec[2].setValue(int(value))
            elif kind == "combo":
                # tile_w/h stored as int in parsed
                data = str(value)
                idx = spec[1].findData(data)
                if idx < 0:
                    idx = spec[1].findData(value)
                if idx >= 0:
                    spec[1].setCurrentIndex(idx)
            elif kind == "check":
                if isinstance(value, bool):
                    spec[1].setChecked(value)
                else:
                    spec[1].setChecked(str(value).lower() in {"1", "true", "yes", "on"})
            elif kind == "line":
                spec[1].setText(str(value))
            elif kind == "opt_line":
                spec[1].setChecked(True)
                spec[2].setEnabled(True)
                spec[2].setText(str(value))
            elif kind == "atlas_sprites":
                # Handled via _pending_sprite_filter + populate.
                pass

        # Re-apply checklist if XML already loaded.
        if self._kind == "atlas" and self._pending_sprite_filter is not None:
            self._populate_atlas_sprites(self._atlas_xml)

    @staticmethod
    def _default_string_for(kind: str) -> str:
        if kind == "bob":
            return "planes=5"
        if kind == "image":
            return "mode=lores dither=fs"
        if kind == "atlas":
            return "planes=5 shared_palette"
        if kind == "tileset":
            return "tile_w=16 tile_h=16 planes=5"
        if kind == "palette":
            return "colors=32"
        return ""
