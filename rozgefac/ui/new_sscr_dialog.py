"""Configure and create a new `.sscr` scrolling-screen asset."""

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
    QSpinBox,
    QWidget,
)

from rozgefac.services.screen_first import new_screen_is_first
from rozgefac.services.project_screen_mode import (
    MODE_HIRES,
    MODE_LORES,
    MODE_MISMATCH_MESSAGE,
    locked_screen_mode_for_root,
    resolve_project_screen_mode,
)
from rozgefac.ui.new_screen_dialog import (
    _rel_to_scr,
    ensure_project_asset,
    screen_name_from_ident,
)


def load_sscr_export(has_root: Path | None = None):
    try:
        from tools import sscr_export

        return sscr_export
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
                from tools import sscr_export

                return sscr_export
            except ImportError:
                continue
        raise


def sscr_asset_path(project_root: Path, name: str) -> Path:
    return Path(project_root) / "assets" / f"{name}.sscr"


def existing_scroll_path(project_root: Path, name: str) -> Path | None:
    root = Path(project_root)
    for candidate in (
        root / "assets" / f"{name}.sscr",
        root / f"{name}.sscr",
        root / "assets" / f"{name}.scr",
        root / f"{name}.scr",
    ):
        if candidate.is_file():
            return candidate
    return None


def write_configured_sscr(
    project_root: Path,
    *,
    name: str,
    mode: str,
    screens_w: int,
    screens_h: int,
    scroll: int,
    color: int,
    tileset_path: str,
    tile_size: int,
    overwrite_assets: bool = False,
    has_root: Path | None = None,
) -> Path:
    """Create `assets/<name>.sscr` and a missing companion HAS."""
    sscr_export = load_sscr_export(has_root)
    ident = name.strip()
    if ident.lower().endswith(".sscr"):
        ident = ident[:-5]
    if not ident or screen_name_from_ident(ident) is None:
        raise ValueError(
            "Scrolling screen name must be a HAS identifier (letters, digits, underscore)."
        )
    existing = existing_scroll_path(project_root, ident)
    if existing is not None:
        raise FileExistsError(str(existing))
    locked = locked_screen_mode_for_root(project_root)
    if locked and mode != locked:
        raise ValueError(MODE_MISMATCH_MESSAGE)
    if not tileset_path.strip():
        raise ValueError("A scrolling screen needs a tileset.")
    if screens_w < 1 or screens_w > 4 or screens_h < 1 or screens_h > 4:
        raise ValueError("SCREENS values must be 1..4")
    if scroll < 1 or scroll > 8:
        raise ValueError("SCROLL must be 1..8")
    if int(tile_size) not in (16, 32):
        raise ValueError("TILE must be 16 or 32")

    from rozgefac.services.asset_registry import ensure_assets_scaffold

    ensure_assets_scaffold(project_root)
    dest = sscr_asset_path(project_root, ident)
    tileset_file = ensure_project_asset(
        project_root, Path(tileset_path), overwrite=overwrite_assets, tileset=True
    )
    rel_tiles = _rel_to_scr(dest, tileset_file)
    colors = 32 if mode == MODE_LORES else 16
    if color < 0 or color >= colors:
        raise ValueError(f"BACKGROUND COLOR must be 0..{colors - 1}")
    cells = sscr_export.empty_sscr_map(mode, int(screens_w), int(screens_h), int(tile_size))
    lines = [
        f"SSCR {ident}",
        "FORMAT 1",
        f"MODE {mode}",
        f"FIRST {'yes' if new_screen_is_first(project_root) else 'no'}",
        f"SCREENS {int(screens_w)} {int(screens_h)}",
        f"SCROLL {int(scroll)}",
        f"BACKGROUND COLOR {int(color)}",
        f'TILESET "{rel_tiles}"',
        f"TILE {int(tile_size)}",
        "DOUBLEBUFFER yes",
        "MAP",
    ]
    for row in cells:
        lines.append(" ".join(str(cell) for cell in row))
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    companion = dest.with_suffix(".has")
    companion_existed = companion.is_file()
    try:
        sscr_export.load_sscr(dest)
        sscr_export.ensure_codebehind(dest)
    except Exception:
        dest.unlink(missing_ok=True)
        if not companion_existed:
            companion.unlink(missing_ok=True)
        raise
    return dest


class SscrConfigForm(QWidget):
    def __init__(self, project_root: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._root = Path(project_root)
        form = QFormLayout(self)
        self._name = QLineEdit("new_scroll")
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
        self._screens_w = QSpinBox()
        self._screens_w.setRange(1, 4)
        self._screens_w.setValue(2)
        self._screens_h = QSpinBox()
        self._screens_h.setRange(1, 4)
        self._screens_h.setValue(2)
        self._scroll = QSpinBox()
        self._scroll.setRange(1, 8)
        self._scroll.setValue(2)
        self._color = QComboBox()
        self._tileset_path = QLineEdit()
        tileset_row = QHBoxLayout()
        tileset_row.addWidget(self._tileset_path, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_tileset)
        tileset_row.addWidget(browse)
        self._tile_size = QComboBox()
        self._tile_size.addItem("16", 16)
        self._tile_size.addItem("32", 32)
        self._hint = QLabel(
            "Creates assets/<name>.sscr and, if missing, assets/<name>.has. "
            "The map is 1 to 4 screens wide and high. Scroll speed is 1 to 8 pixels per frame."
        )
        self._hint.setWordWrap(True)
        form.addRow("Name", self._name)
        form.addRow("Mode", self._mode)
        form.addRow("Screens wide", self._screens_w)
        form.addRow("Screens high", self._screens_h)
        form.addRow("Scroll speed", self._scroll)
        form.addRow("Color register", self._color)
        form.addRow("Tileset", tileset_row)
        form.addRow("Tile", self._tile_size)
        form.addRow(self._hint)
        self._mode.currentIndexChanged.connect(self._rebuild_colors)
        self._rebuild_colors()

    def name(self) -> str:
        return self._name.text().strip()

    def set_name(self, name: str) -> None:
        self._name.setText(name)

    def _rebuild_colors(self) -> None:
        count = 32 if str(self._mode.currentData()) == MODE_LORES else 16
        current = self._color.currentData()
        index = int(current) if current is not None else 0
        if index < 0 or index >= count:
            index = 0
        self._color.blockSignals(True)
        try:
            self._color.clear()
            for i in range(count):
                self._color.addItem(f"COLOR {i}", i)
            self._color.setCurrentIndex(index)
        finally:
            self._color.blockSignals(False)

    def _browse_tileset(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Tileset image",
            str(self._root / "assets"),
            "Tilesets (*.png *.iff *.ilbm *.lbm *.xml);;All (*.*)",
        )
        if path:
            self._tileset_path.setText(path)

    def create(self, *, overwrite_assets: bool = False, has_root: Path | None = None) -> Path:
        color = self._color.currentData()
        return write_configured_sscr(
            self._root,
            name=self.name(),
            mode=str(self._mode.currentData()),
            screens_w=int(self._screens_w.value()),
            screens_h=int(self._screens_h.value()),
            scroll=int(self._scroll.value()),
            color=int(color) if color is not None else 0,
            tileset_path=self._tileset_path.text().strip(),
            tile_size=int(self._tile_size.currentData()),
            overwrite_assets=overwrite_assets,
            has_root=has_root,
        )
