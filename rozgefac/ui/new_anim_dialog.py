"""Create a new `.anim` BOB animation asset."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from PySide6.QtWidgets import QFormLayout, QLineEdit, QWidget

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def load_anim_export(has_root: Path | None = None):
    try:
        from tools import anim_export

        return anim_export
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
                from tools import anim_export

                return anim_export
            except ImportError:
                continue
        raise


def anim_asset_path(project_root: Path, name: str) -> Path:
    return Path(project_root) / "assets" / f"{name}.anim"


def existing_anim_path(project_root: Path, name: str) -> Path | None:
    root = Path(project_root)
    for candidate in (root / "assets" / f"{name}.anim", root / f"{name}.anim"):
        if candidate.is_file():
            return candidate
    return None


class AnimConfigForm(QWidget):
    def __init__(self, project_root: Path, parent=None) -> None:
        super().__init__(parent)
        self._root = Path(project_root)
        layout = QFormLayout(self)
        self._name = QLineEdit("walk")
        layout.addRow("Name", self._name)

    def set_name(self, name: str) -> None:
        ident = name.strip()
        if ident.lower().endswith(".anim"):
            ident = ident[:-5]
        if ident:
            self._name.setText(ident)

    def name(self) -> str:
        return self._name.text().strip()

    def create(self, *, overwrite_assets: bool = False, has_root: Path | None = None) -> Path:
        ident = self.name()
        if ident.lower().endswith(".anim"):
            ident = ident[:-5]
        if not _NAME_RE.match(ident):
            raise ValueError("Animation name must be a HAS identifier")
        dest = anim_asset_path(self._root, ident)
        if dest.is_file() and not overwrite_assets:
            raise FileExistsError(str(dest))
        existing = existing_anim_path(self._root, ident)
        if existing is not None and existing != dest and not overwrite_assets:
            raise FileExistsError(str(existing))
        anim_export = load_anim_export(has_root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(anim_export.default_anim_text(ident), encoding="utf-8")
        return dest
