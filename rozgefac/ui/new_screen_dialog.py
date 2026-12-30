"""Configure and create a new `.scr` screen asset."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from rozgefac.services.asset_registry import (
    copy_into_assets,
    ensure_assets_scaffold,
    ensure_atlas_companion_png,
)
from rozgefac.services.project_screen_mode import (
    MODE_HIRES,
    MODE_LORES,
    MODE_MISMATCH_MESSAGE,
    locked_screen_mode_for_root,
    resolve_project_screen_mode,
)

IMAGE_SUFFIXES = {".png", ".iff", ".ilbm", ".lbm"}
TILESET_SUFFIXES = IMAGE_SUFFIXES | {".xml"}


def load_scr_export(has_root: Path | None = None):
    try:
        from tools import scr_export

        return scr_export
    except ImportError:
        roots: list[Path] = []
        if has_root is not None:
            roots.append(Path(has_root))
        roots.append(Path(__file__).resolve().parents[2])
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


def _is_under_assets(project_root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to((Path(project_root) / "assets").resolve())
        return True
    except ValueError:
        return False


def _rel_to_scr(scr_path: Path, asset_path: Path) -> str:
    try:
        return asset_path.resolve().relative_to(scr_path.parent.resolve()).as_posix()
    except ValueError:
        return asset_path.as_posix()


def screen_asset_path(project_root: Path, name: str) -> Path:
    return Path(project_root) / "assets" / f"{name}.scr"


def existing_screen_path(project_root: Path, name: str) -> Path | None:
    root = Path(project_root)
    for candidate in (
        root / "assets" / f"{name}.scr",
        root / f"{name}.scr",
        root / "assets" / f"{name}.sscr",
        root / f"{name}.sscr",
    ):
        if candidate.is_file():
            return candidate
    return None


def _resolve_user_path(project_root: Path, source: Path) -> Path:
    raw = Path(source).expanduser()
    if raw.is_file():
        return raw.resolve()
    under_project = (Path(project_root) / raw).resolve()
    if under_project.is_file():
        return under_project
    return raw.resolve()


def ensure_project_asset(
    project_root: Path,
    source: Path,
    *,
    overwrite: bool = False,
    tileset: bool = False,
) -> Path:
    source = _resolve_user_path(project_root, source)
    if not source.is_file():
        raise FileNotFoundError(str(source))
    allowed = TILESET_SUFFIXES if tileset else IMAGE_SUFFIXES
    if source.suffix.lower() not in allowed:
        expected = "PNG, IFF, or TexturePacker XML" if tileset else "PNG/IFF image"
        raise ValueError(f"expected a {expected}, got {source.name}")
    if _is_under_assets(project_root, source):
        dest = source
    else:
        dest = copy_into_assets(project_root, source, overwrite=overwrite)
    if tileset and dest.suffix.lower() == ".xml":
        png = ensure_atlas_companion_png(
            project_root,
            source,
            dest,
            overwrite=overwrite,
        )
        if png is None:
            raise FileNotFoundError(
                f"tileset XML {dest.name} is missing its companion PNG "
                "(TextureAtlas imagePath)"
            )
    return dest


def write_configured_screen(
    project_root: Path,
    *,
    name: str,
    mode: str,
    background_kind: str,
    color_text: str = "0",
    image_path: str = "",
    tileset_path: str = "",
    tile_size: int = 16,
    dither: str = "fs",
    overwrite_assets: bool = False,
    has_root: Path | None = None,
) -> Path:
    """Create `assets/<name>.scr` from the configured screen fields."""
    scr_export = load_scr_export(has_root)
    ident = name.strip()
    if ident.lower().endswith(".scr"):
        ident = ident[:-4]
    if not ident or screen_name_from_ident(ident) is None:
        raise ValueError(
            "Screen name must be a HAS identifier (letters, digits, underscore)."
        )
    existing = existing_screen_path(project_root, ident)
    if existing is not None:
        raise FileExistsError(str(existing))

    locked = locked_screen_mode_for_root(project_root)
    if locked and mode != locked:
        raise ValueError(MODE_MISMATCH_MESSAGE)

    ensure_assets_scaffold(project_root)
    dest = screen_asset_path(project_root, ident)
    from rozgefac.services.screen_first import new_screen_is_first

    first = new_screen_is_first(project_root)
    lines = [f"SCREEN {ident}", "FORMAT 1", f"MODE {mode}", f"FIRST {'yes' if first else 'no'}"]

    tileset = tileset_path.strip()
    if tileset and mode != MODE_LORES:
        raise ValueError("Hires screens keep mode and background only.")

    if tileset:
        tileset_file = ensure_project_asset(
            project_root, Path(tileset), overwrite=overwrite_assets, tileset=True
        )
        rel_tiles = _rel_to_scr(dest, tileset_file)
        color = scr_export.parse_color_index(color_text, 0, mode)
        cols, rows = scr_export.map_size_for_tile(int(tile_size))
        lines[1] = "FORMAT 2"
        lines.append(f"BACKGROUND COLOR {color}")
        lines.append(f'TILESET "{rel_tiles}"')
        lines.append(f"TILE {int(tile_size)}")
        lines.append("MAP")
        empty = " ".join("0" for _ in range(cols))
        lines.extend(empty for _ in range(rows))
    elif background_kind == "image":
        image_file = ensure_project_asset(
            project_root, Path(image_path), overwrite=overwrite_assets
        )
        rel_image = _rel_to_scr(dest, image_file)
        lines.append(f'BACKGROUND IMAGE "{rel_image}"')
        if dither and dither != "fs":
            lines.append(f"DITHER {dither}")
    else:
        color = scr_export.parse_color_index(color_text, 0, mode)
        lines.append(f"BACKGROUND COLOR {color}")

    text = "\n".join(lines) + "\n"
    dest.write_text(text, encoding="utf-8")
    companion = dest.with_suffix(".has")
    companion_existed = companion.is_file()
    try:
        scr_export.load_scr(dest)
        scr_export.ensure_codebehind(dest)
    except Exception:
        dest.unlink(missing_ok=True)
        if not companion_existed:
            companion.unlink(missing_ok=True)
        raise
    return dest


def screen_name_from_ident(text: str) -> str | None:
    ident = text.strip()
    if ident.lower().endswith(".scr"):
        ident = ident[:-4]
    if ident[:1].isalpha() or ident[:1] == "_":
        if all(ch.isalnum() or ch == "_" for ch in ident):
            return ident
    return None


class ScreenConfigForm(QWidget):
    def __init__(self, project_root: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._root = Path(project_root)

        form = QFormLayout(self)
        self._name = QLineEdit("new_screen")
        self._mode = QComboBox()
        self._mode.addItem(MODE_LORES, MODE_LORES)
        self._mode.addItem(MODE_HIRES, MODE_HIRES)
        locked = locked_screen_mode_for_root(self._root)
        if locked:
            self._mode.setCurrentIndex(0 if locked == MODE_LORES else 1)
            self._mode.setEnabled(False)
            self._mode.setToolTip(
                "Screen mode is locked for this project. "
                "Create a new project to use a different playfield."
            )
        elif resolve_project_screen_mode(self._root).mixed:
            self._mode.setToolTip(
                "This project mixes screen modes. Create a new project to drop the unused playfield."
            )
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
        self._dither = QComboBox()
        for item in ("fs", "none", "ordered"):
            self._dither.addItem(item, item)
        self._tileset_path = QLineEdit()
        tileset_row = QHBoxLayout()
        tileset_row.addWidget(self._tileset_path, 1)
        browse_tiles = QPushButton("Browse…")
        browse_tiles.clicked.connect(self._browse_tileset)
        tileset_row.addWidget(browse_tiles)
        self._tile_size = QComboBox()
        self._tile_size.addItem("16", 16)
        self._tile_size.addItem("32", 32)
        self._hint = QLabel(
            "Creates assets/<name>.scr and, if missing, assets/<name>.has "
            "with init, action, and destroy. A tileset writes a format 2 maze; "
            "paint it later in the Screen editor."
        )
        self._hint.setWordWrap(True)

        form.addRow("Name", self._name)
        form.addRow("Mode", self._mode)
        form.addRow("Background", self._bg_kind)
        form.addRow("Color register", self._color)
        form.addRow("Image", image_row)
        form.addRow("Dither", self._dither)
        form.addRow("Tileset", tileset_row)
        form.addRow("Tile", self._tile_size)
        form.addRow(self._hint)

        self._mode.currentIndexChanged.connect(self._sync)
        self._bg_kind.currentIndexChanged.connect(self._sync)
        self._tileset_path.textChanged.connect(self._sync)
        self._sync()

    def name(self) -> str:
        return self._name.text().strip()

    def set_name(self, name: str) -> None:
        self._name.setText(name)

    def _lores(self) -> bool:
        return str(self._mode.currentData()) == MODE_LORES

    def _has_tileset(self) -> bool:
        return self._lores() and bool(self._tileset_path.text().strip())

    def _sync(self) -> None:
        lores = self._lores()
        tiles = self._has_tileset()
        self._tileset_path.setEnabled(lores)
        self._tile_size.setEnabled(lores)
        if not lores and self._tileset_path.text().strip():
            self._tileset_path.clear()
        image = str(self._bg_kind.currentData()) == "image" and not tiles
        self._color.setEnabled(not image)
        self._image_path.setEnabled(image)
        self._dither.setEnabled(image)
        if tiles:
            self._bg_kind.setCurrentIndex(0)
        self._rebuild_color_choices()

    def _rebuild_color_choices(self) -> None:
        count = 32 if self._lores() else 16
        current = self._color.currentData()
        index = int(current) if current is not None else 0
        if index < 0 or index >= count:
            index = 0
        if self._color.count() == count and self._color.currentData() == index:
            return
        self._color.blockSignals(True)
        try:
            self._color.clear()
            for i in range(count):
                self._color.addItem(f"COLOR {i}", i)
            self._color.setCurrentIndex(index)
        finally:
            self._color.blockSignals(False)

    def _browse_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Background image",
            str(self._root / "assets"),
            "Images (*.png *.iff *.ilbm *.lbm);;All (*.*)",
        )
        if path:
            self._bg_kind.setCurrentIndex(1)
            self._image_path.setText(path)
            self._sync()

    def _browse_tileset(self) -> None:
        if not self._lores():
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Tileset image",
            str(self._root / "assets"),
            "Tilesets (*.png *.iff *.ilbm *.lbm *.xml);;All (*.*)",
        )
        if path:
            self._tileset_path.setText(path)
            self._bg_kind.setCurrentIndex(0)
            self._sync()

    def create(self, *, overwrite_assets: bool = False, has_root: Path | None = None) -> Path:
        return write_configured_screen(
            self._root,
            name=self.name(),
            mode=str(self._mode.currentData()),
            background_kind=str(self._bg_kind.currentData()),
            color_text=str(self._color.currentData() if self._color.currentData() is not None else 0),
            image_path=self._image_path.text().strip(),
            tileset_path=self._tileset_path.text().strip() if self._lores() else "",
            tile_size=int(self._tile_size.currentData()),
            dither=str(self._dither.currentData()),
            overwrite_assets=overwrite_assets,
            has_root=has_root,
        )
