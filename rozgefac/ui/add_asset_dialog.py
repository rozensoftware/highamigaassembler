"""Add project asset → ensure under assets/ + #import in rozgefac_assets.has."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rozgefac.services.asset_registry import (
    IMPORT_KINDS,
    add_entry,
    copy_into_assets,
    ensure_atlas_companion_png,
    guess_kind,
    load_registry,
    parse_options_string,
    project_relative,
    sanitize_label,
    unique_label,
)
from rozgefac.ui.import_options_form import ImportOptionsForm
from rozgefac.ui.new_anim_dialog import AnimConfigForm
from rozgefac.ui.new_screen_dialog import ScreenConfigForm
from rozgefac.ui.new_sscr_dialog import SscrConfigForm


def _is_under_assets(project_root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to((Path(project_root) / "assets").resolve())
        return True
    except ValueError:
        return False


class AddAssetDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        *,
        project_root: Path,
        initial_source: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Asset")
        self.resize(580, 640)
        self._root = Path(project_root)
        self._added_rel: str | None = None
        self._updating_kind = False

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._source = QLineEdit(str(initial_source) if initial_source else "")
        browse = QPushButton("…")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self._source, 1)
        row.addWidget(browse)
        self._source_wrap = QWidget()
        self._source_wrap.setLayout(row)
        form.addRow("Source file", self._source_wrap)

        self._kind = QComboBox()
        for k in IMPORT_KINDS:
            self._kind.addItem(k, k)
        self._kind.addItem("Screen", "screen")
        self._kind.addItem("Scrolling screen", "sscr")
        self._kind.addItem("Animation", "animation")
        form.addRow("Kind", self._kind)

        self._label = QLineEdit()
        form.addRow("Label", self._label)

        self._overwrite = QCheckBox("Overwrite if assets/ file exists")
        form.addRow("", self._overwrite)

        layout.addLayout(form)
        self._import_form = form

        opts_box = QGroupBox("Import options")
        opts_layout = QVBoxLayout(opts_box)
        self._opts = ImportOptionsForm()
        opts_layout.addWidget(self._opts)
        layout.addWidget(opts_box)
        self._opts_box = opts_box

        self._screen_box = QGroupBox("Screen")
        screen_layout = QVBoxLayout(self._screen_box)
        self._screen_form = ScreenConfigForm(self._root)
        screen_layout.addWidget(self._screen_form)
        layout.addWidget(self._screen_box)
        self._screen_box.hide()

        self._sscr_box = QGroupBox("Scrolling screen")
        sscr_layout = QVBoxLayout(self._sscr_box)
        self._sscr_form = SscrConfigForm(self._root)
        sscr_layout.addWidget(self._sscr_form)
        layout.addWidget(self._sscr_box)
        self._sscr_box.hide()

        self._anim_box = QGroupBox("Animation")
        anim_layout = QVBoxLayout(self._anim_box)
        self._anim_form = AnimConfigForm(self._root)
        anim_layout.addWidget(self._anim_form)
        layout.addWidget(self._anim_box)
        self._anim_box.hide()

        self._hint = QLabel("")
        self._hint.setWordWrap(True)
        layout.addWidget(self._hint)
        self._refresh_hint()

        self._kind.currentIndexChanged.connect(self._on_kind_changed)
        self._source.textChanged.connect(self._on_source_changed)
        if initial_source:
            self._on_source_changed(str(initial_source))
        else:
            self._opts.set_kind(str(self._kind.currentData()), apply_defaults=True)
        self._sync_kind_ui()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _is_screen_kind(self) -> bool:
        return str(self._kind.currentData()) == "screen"

    def _is_sscr_kind(self) -> bool:
        return str(self._kind.currentData()) == "sscr"

    def _is_anim_kind(self) -> bool:
        return str(self._kind.currentData()) == "animation"

    def _is_document_kind(self) -> bool:
        return self._is_screen_kind() or self._is_sscr_kind() or self._is_anim_kind()

    def _sync_kind_ui(self) -> None:
        document = self._is_document_kind()
        screen = self._is_screen_kind()
        sscr = self._is_sscr_kind()
        anim = self._is_anim_kind()
        self._source_wrap.setVisible(not document)
        self._label.setVisible(not document)
        self._overwrite.setVisible(not document)
        self._opts_box.setVisible(not document)
        self._screen_box.setVisible(screen)
        self._sscr_box.setVisible(sscr)
        self._anim_box.setVisible(anim)
        source_label = self._import_form.labelForField(self._source_wrap)
        label_label = self._import_form.labelForField(self._label)
        if source_label is not None:
            source_label.setVisible(not document)
        if label_label is not None:
            label_label.setVisible(not document)
        self._refresh_hint()

    def _refresh_hint(self) -> None:
        if self._is_anim_kind():
            source = Path(self._source.text().strip()).expanduser()
            if source.suffix.lower() == ".anim" and source.is_file():
                self._hint.setText(
                    "This .anim is already an animation. Add opens it in the Animation editor."
                )
            else:
                self._hint.setText(
                    "Creates assets/<name>.anim. Add frames from linked BOBs and atlas "
                    "frames in the Animation editor.\n"
                    "Animations are project documents, not #import in rozgefac_assets.has."
                )
            self._overwrite.setEnabled(False)
            return
        if self._is_sscr_kind():
            source = Path(self._source.text().strip()).expanduser()
            if source.suffix.lower() == ".sscr" and source.is_file():
                self._hint.setText(
                    "This .sscr is already a scrolling screen. Add opens it in the Scrolling screen editor."
                )
            else:
                self._hint.setText(
                    "Creates assets/<name>.sscr with a tile map of 1 to 4 screens. "
                    "Set the map size, scroll speed, and tileset here.\n"
                    "Scrolling screens are exported by the Makefile, not #import in "
                    "rozgefac_assets.has."
                )
            self._overwrite.setEnabled(False)
            return
        if self._is_screen_kind():
            source = Path(self._source.text().strip()).expanduser()
            if source.suffix.lower() == ".scr" and source.is_file():
                self._hint.setText(
                    "This .scr is already a screen. Add opens it in the Screen editor."
                )
            else:
                self._hint.setText(
                    "Creates assets/<name>.scr. Set the mode and background here; "
                    "a tileset starts an empty format 2 maze you can paint next.\n"
                    "Screens are exported by the Makefile, not #import in "
                    "rozgefac_assets.has."
                )
            self._overwrite.setEnabled(False)
            return
        source = Path(self._source.text().strip()).expanduser()
        if source.is_file() and _is_under_assets(self._root, source):
            self._hint.setText(
                "File is already under assets/ — Add will register a #import in "
                "rozgefac_assets.has (no copy; atlas or tileset PNG beside it is left as-is).\n"
                "A TexturePacker .xml guesses Kind atlas; choose Kind tileset for a tile sheet.\n"
                'Ensure main .has has: #include "rozgefac_assets.has";'
            )
            self._overwrite.setEnabled(False)
        else:
            self._hint.setText(
                "File is copied into assets/ (if needed) and a #import is written to "
                "rozgefac_assets.has.\n"
                "Atlas or tileset .xml also copies the companion sheet PNG (imagePath) "
                "into assets/ (skipped if it is already there).\n"
                "A TexturePacker .xml guesses Kind atlas; choose Kind tileset for a tile sheet.\n"
                'Ensure main .has has: #include "rozgefac_assets.has";'
            )
            self._overwrite.setEnabled(True)

    def _browse(self) -> None:
        start = self._source.text() or str(self._root)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Asset file",
            start,
            "Assets (*.png *.iff *.ilbm *.mod *.raw *.8svx *.tmx *.xml *.jpg *.gif *.bmp);;All (*.*)",
        )
        if path:
            self._source.setText(path)

    def _sync_atlas_xml(self, path: Path | None = None) -> None:
        """Feed TexturePacker XML into the atlas frame checklist when kind=atlas."""
        if str(self._kind.currentData()) != "atlas":
            self._opts.set_atlas_xml(None)
            return
        if path is None:
            path = Path(self._source.text().strip()).expanduser()
        self._opts.set_atlas_xml(path if path.is_file() else None)

    def _on_kind_changed(self, _index: int = 0) -> None:
        if self._updating_kind:
            return
        kind = str(self._kind.currentData())
        self._sync_kind_ui()
        if kind in {"screen", "sscr", "animation"}:
            return
        self._opts.set_kind(kind, apply_defaults=True)
        self._sync_atlas_xml()

    def _on_source_changed(self, text: str) -> None:
        path = Path(text.strip())
        self._refresh_hint()
        if not path.name:
            return
        kind = guess_kind(path) if path.suffix else "bob"
        self._updating_kind = True
        idx = self._kind.findData(kind)
        if idx >= 0:
            self._kind.setCurrentIndex(idx)
        self._updating_kind = False
        self._sync_kind_ui()
        if kind == "screen":
            if path.stem:
                self._screen_form.set_name(path.stem)
            return
        if kind == "sscr":
            if path.stem:
                self._sscr_form.set_name(path.stem)
            return
        if kind == "animation":
            if path.stem:
                self._anim_form.set_name(path.stem)
            return
        reg = load_registry(self._root)
        existing = None
        if path.is_file() and _is_under_assets(self._root, path):
            rel = project_relative(self._root, path)
            entries = reg.find_by_path(rel)
            if entries:
                existing = entries[0]
        if existing is not None:
            self._label.setText(existing.label)
            idx = self._kind.findData(existing.kind)
            if idx >= 0:
                self._updating_kind = True
                self._kind.setCurrentIndex(idx)
                self._updating_kind = False
            self._opts.set_kind(existing.kind, apply_defaults=False)
            self._sync_atlas_xml(path)
            self._opts.set_from_options_string(existing.options)
        else:
            self._label.setText(unique_label(reg, sanitize_label(path.stem)))
            self._opts.set_kind(kind, apply_defaults=True)
            self._sync_atlas_xml(path)

    def _opens_selected_document(self, source: Path, suffix: str, name: str) -> bool:
        """Open the selected document only when the form still names that file.

        Add Asset prefills the Project selection. The source field is hidden for
        Screen and Animation, so a leftover `.scr` or `.anim` path must not
        replace a new name the user typed.
        """
        ident = name.strip()
        if ident.lower().endswith(suffix):
            ident = ident[: -len(suffix)]
        return (
            source.suffix.lower() == suffix
            and source.is_file()
            and ident == source.stem
        )

    def _accept_sscr(self) -> None:
        source = Path(self._source.text().strip()).expanduser()
        if self._opens_selected_document(source, ".sscr", self._sscr_form.name()):
            self._added_rel = project_relative(self._root, source)
            self.accept()
            return
        has_root = None
        try:
            from rozgefac.services.toolchain import load_app_toolchain

            has_root = load_app_toolchain().resolved_has_root()
        except Exception:  # noqa: BLE001
            has_root = None
        try:
            dest = self._sscr_form.create(
                overwrite_assets=self._overwrite.isChecked(),
                has_root=Path(has_root) if has_root else None,
            )
        except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
            QMessageBox.warning(self, "Add Asset", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Add Asset", str(exc))
            return
        self._added_rel = project_relative(self._root, dest)
        self.accept()

    def _accept_screen(self) -> None:
        source = Path(self._source.text().strip()).expanduser()
        if self._opens_selected_document(source, ".scr", self._screen_form.name()):
            self._added_rel = project_relative(self._root, source)
            self.accept()
            return
        has_root = None
        try:
            from rozgefac.services.toolchain import load_app_toolchain

            has_root = load_app_toolchain().resolved_has_root()
        except Exception:  # noqa: BLE001
            has_root = None
        try:
            dest = self._screen_form.create(
                overwrite_assets=self._overwrite.isChecked(),
                has_root=Path(has_root) if has_root else None,
            )
        except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
            QMessageBox.warning(self, "Add Asset", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Add Asset", str(exc))
            return
        self._added_rel = project_relative(self._root, dest)
        self.accept()

    def _accept_anim(self) -> None:
        source = Path(self._source.text().strip()).expanduser()
        if self._opens_selected_document(source, ".anim", self._anim_form.name()):
            self._added_rel = project_relative(self._root, source)
            self.accept()
            return
        has_root = None
        try:
            from rozgefac.services.toolchain import load_app_toolchain

            has_root = load_app_toolchain().resolved_has_root()
        except Exception:  # noqa: BLE001
            has_root = None
        try:
            dest = self._anim_form.create(
                overwrite_assets=self._overwrite.isChecked(),
                has_root=Path(has_root) if has_root else None,
            )
        except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
            QMessageBox.warning(self, "Add Asset", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Add Asset", str(exc))
            return
        self._added_rel = project_relative(self._root, dest)
        self.accept()

    def _accept(self) -> None:
        if self._is_screen_kind():
            self._accept_screen()
            return
        if self._is_sscr_kind():
            self._accept_sscr()
            return
        if self._is_anim_kind():
            self._accept_anim()
            return
        source = Path(self._source.text().strip()).expanduser()
        if not source.is_file():
            QMessageBox.warning(self, "Add Asset", f"File not found:\n{source}")
            return
        kind = str(self._kind.currentData())
        label = sanitize_label(self._label.text().strip() or source.stem)
        options = self._opts.to_options_string()
        option_error = self._opts.options_error()
        if option_error:
            QMessageBox.warning(self, "Add Asset", option_error)
            return
        reg = load_registry(self._root)

        atlas_png_missing = False
        try:
            if _is_under_assets(self._root, source):
                xml_dest = source.resolve()
                rel = project_relative(self._root, source)
            else:
                xml_dest = copy_into_assets(
                    self._root,
                    source,
                    overwrite=self._overwrite.isChecked(),
                )
                rel = project_relative(self._root, xml_dest)

            if kind in {"atlas", "tileset"} and xml_dest.suffix.lower() == ".xml":
                opts = parse_options_string(options or "")
                atlas_png = opts.get("atlas_png")
                atlas_png_opt = atlas_png if isinstance(atlas_png, str) else None
                png_dest = ensure_atlas_companion_png(
                    self._root,
                    source,
                    xml_dest,
                    atlas_png=atlas_png_opt,
                    overwrite=self._overwrite.isChecked(),
                )
                atlas_png_missing = png_dest is None

            other = reg.find_by_label(label)
            if other is not None and other.path.replace("\\", "/") != rel.replace("\\", "/"):
                label = unique_label(reg, label)

            add_entry(reg, kind=kind, rel_path=rel, label=label, options=options)
            self._added_rel = rel
        except FileExistsError as exc:
            QMessageBox.warning(
                self,
                "Add Asset",
                f"Already exists (enable overwrite):\n{exc}",
            )
            return
        except OSError as exc:
            QMessageBox.critical(self, "Add Asset", str(exc))
            return

        if kind in {"atlas", "tileset"} and atlas_png_missing:
            kind_name = "Atlas" if kind == "atlas" else "Tileset"
            QMessageBox.warning(
                self,
                "Add Asset",
                f"{kind_name} XML was added, but the companion PNG was not found beside it "
                "(TextureAtlas imagePath / atlas_png). Copy the sheet into assets/ "
                "next to the XML or set atlas_png.",
            )

        if kind in {"music", "sound"}:
            QMessageBox.information(
                self,
                "Add Asset",
                "Music/sound imports need audio + ptplayer in the link list "
                "(Project libs / rozgefac.mk).",
            )
        self.accept()

    def added_relative_path(self) -> str | None:
        return self._added_rel


def run_add_asset(host, *, initial: Path | None = None) -> bool:
    """Show dialog; return True if an asset was added/linked."""
    project = host.project
    if not project.is_open or project.root is None:
        QMessageBox.information(host.main_window, "Add Asset", "Open a project first.")
        return False
    dlg = AddAssetDialog(
        host.main_window,
        project_root=project.root,
        initial_source=initial,
    )
    if dlg.exec():
        from rozgefac.services.asset_registry import reload_open_assets_has

        reload_open_assets_has(host)
        rel = dlg.added_relative_path()
        if rel and host.project.root is not None:
            suffix = Path(rel).suffix.lower()
            if suffix in {".scr", ".sscr", ".anim"}:
                host.open_document(str((host.project.root / rel).resolve()))
        return True
    return False
