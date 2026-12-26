"""Lightweight TexturePacker atlas XML helpers for the IDE (no Pillow)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path


def _parse_root(xml_path: Path) -> ET.Element | None:
    if not xml_path.is_file():
        return None
    try:
        return ET.parse(xml_path).getroot()
    except (ET.ParseError, OSError):
        return None


def atlas_image_path_attr(xml_path: Path | str) -> str | None:
    """Return the TextureAtlas ``imagePath`` attribute, or None."""
    root = _parse_root(Path(xml_path))
    if root is None:
        return None
    attr = (root.get("imagePath") or "").strip()
    return attr or None


def resolve_atlas_companion_png(
    xml_path: Path | str,
    *,
    atlas_png: str | None = None,
) -> Path | None:
    """Resolve the sheet PNG beside the XML (or via ``atlas_png`` override).

    Matches hasc atlas resolution: prefer ``atlas_png`` if set, else
    ``xml_dir / imagePath``.
    """
    xml = Path(xml_path)
    if atlas_png:
        raw = str(atlas_png).strip()
        if not raw:
            return None
        override = Path(raw).expanduser()
        if override.is_file():
            return override.resolve()
        beside = xml.parent / raw
        if beside.is_file():
            return beside.resolve()
        return None

    attr = atlas_image_path_attr(xml)
    if not attr:
        return None
    candidate = xml.parent / attr
    if candidate.is_file():
        return candidate.resolve()
    return None


def list_atlas_sprite_names(xml_path: Path | str) -> list[str]:
    """Return sprite ``n`` attribute values from a TexturePacker XML atlas.

    Order matches the XML. Zero-size sprites are skipped (same as the importer).
    """
    return [sprite["n"] for sprite in list_atlas_sprites(xml_path)]


def list_atlas_sprites(xml_path: Path | str) -> list[dict[str, int | str | bool]]:
    """Return TexturePacker sprite records used by the BOB prefab browser.

    Each item has ``n``, ``x``, ``y``, ``w``, ``h``, and ``rotated``.
    Zero-size and duplicate names are skipped.
    """
    root = _parse_root(Path(xml_path))
    if root is None:
        return []
    sprites: list[dict[str, int | str | bool]] = []
    seen: set[str] = set()
    for elem in root.findall("sprite"):
        name = (elem.get("n") or "").strip()
        if not name or name in seen:
            continue
        try:
            x = int(elem.get("x", 0))
            y = int(elem.get("y", 0))
            w = int(elem.get("w", 0))
            h = int(elem.get("h", 0))
        except ValueError:
            continue
        if w <= 0 or h <= 0:
            continue
        seen.add(name)
        rotated = (elem.get("r") or "").strip().lower() in {"y", "yes", "true", "1"}
        sprites.append(
            {"n": name, "x": x, "y": y, "w": w, "h": h, "rotated": rotated}
        )
    return sprites
