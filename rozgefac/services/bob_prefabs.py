"""Enumerate placeable BOB prefabs from ``rozgefac_assets.has``."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from rozgefac.services.asset_registry import load_registry, parse_options_string
from rozgefac.services.atlas_xml import list_atlas_sprites, resolve_atlas_companion_png

BOB_MIME = "application/x-rozgefac-bob-prefab"


@dataclass(frozen=True)
class BobPrefab:
    """One reusable BOB definition: a `#import bob` or one atlas frame."""

    kind: str  # "bob" | "atlas"
    label: str
    source_path: str
    frame: Optional[str] = None
    atlas_label: Optional[str] = None
    planes: int = 5
    palette_label: str = ""
    sheet_path: Optional[str] = None
    sheet_x: int = 0
    sheet_y: int = 0
    sheet_w: int = 0
    sheet_h: int = 0
    rotated: bool = False

    @property
    def display_name(self) -> str:
        if self.frame:
            return f"{self.atlas_label}/{self.frame}"
        return self.label


def atlas_frame_label(name: str, prefix: str) -> str:
    """Match `tools/texturepacker_atlas_importer._safe_label`."""
    candidate = name.replace("\\", "/")
    candidate = re.sub(r"\.[^./]+$", "", candidate)

    def _normalize(value: str, fallback: str) -> str:
        value = re.sub(r"[^A-Za-z0-9_]+", "_", value)
        value = re.sub(r"_+", "_", value).strip("_")
        if not value:
            value = fallback
        if value[0].isdigit():
            value = "_" + value
        return value

    return f"{_normalize(prefix, 'atlas')}_{_normalize(candidate, 'sprite')}"


def _sprite_allowed(name: str, sprites_opt) -> bool:
    if not sprites_opt:
        return True
    if isinstance(sprites_opt, str):
        allowed = {part.strip() for part in re.split(r"[,+]", sprites_opt) if part.strip()}
    else:
        allowed = {str(part).strip() for part in sprites_opt if str(part).strip()}
    if not allowed:
        return True
    return name in allowed or Path(name).stem in allowed


def list_bob_prefabs(project_root: Path | str | None) -> list[BobPrefab]:
    """Return linked bob and atlas-frame prefabs for a project."""
    if project_root is None:
        return []
    root = Path(project_root)
    if not root.is_dir():
        return []
    registry = load_registry(root)
    prefabs: list[BobPrefab] = []
    for entry in registry.entries:
        options = parse_options_string(entry.options)
        planes = int(options.get("planes", 5) or 5)
        if entry.kind == "bob":
            prefabs.append(
                BobPrefab(
                    kind="bob",
                    label=entry.label,
                    source_path=entry.path.replace("\\", "/"),
                    planes=planes,
                    palette_label=f"{entry.label}_palette",
                )
            )
            continue
        if entry.kind != "atlas":
            continue
        xml_path = (root / entry.path).resolve()
        sheet = resolve_atlas_companion_png(
            xml_path, atlas_png=options.get("atlas_png")
        )
        shared = options.get("shared_palette", True)
        if isinstance(shared, str):
            shared = shared.lower() not in {"0", "false", "no", "off"}
        sprites_opt = options.get("sprites")
        for sprite in list_atlas_sprites(xml_path):
            name = str(sprite["n"])
            if not _sprite_allowed(name, sprites_opt):
                continue
            label = atlas_frame_label(name, entry.label)
            palette = f"{entry.label}_palette" if shared else f"{label}_palette"
            prefabs.append(
                BobPrefab(
                    kind="atlas",
                    label=label,
                    source_path=entry.path.replace("\\", "/"),
                    frame=name,
                    atlas_label=entry.label,
                    planes=planes,
                    palette_label=palette,
                    sheet_path=str(sheet) if sheet is not None else None,
                    sheet_x=int(sprite["x"]),
                    sheet_y=int(sprite["y"]),
                    sheet_w=int(sprite["w"]),
                    sheet_h=int(sprite["h"]),
                    rotated=bool(sprite["rotated"]),
                )
            )
    return prefabs


def prefab_from_mime(payload: str) -> Optional[BobPrefab]:
    """Decode a dragged prefab payload `kind|label|path|frame`."""
    parts = payload.split("|")
    if len(parts) < 3:
        return None
    kind, label, source = parts[0], parts[1], parts[2]
    frame = parts[3] if len(parts) > 3 and parts[3] else None
    if kind not in {"bob", "atlas"} or not label or not source:
        return None
    return BobPrefab(
        kind=kind,
        label=label,
        source_path=source,
        frame=frame,
        palette_label=f"{label}_palette",
    )


def prefab_to_mime(prefab: BobPrefab) -> str:
    frame = prefab.frame or ""
    return f"{prefab.kind}|{prefab.label}|{prefab.source_path}|{frame}"
