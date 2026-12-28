"""Enumerate placeable BOB prefabs from ``rozgefac_assets.has`` and `.anim` clips."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from rozgefac.services.asset_registry import load_registry, parse_options_string
from rozgefac.services.atlas_xml import list_atlas_sprites, resolve_atlas_companion_png

BOB_MIME = "application/x-rozgefac-bob-prefab"
EMPTY_PREFAB_KIND = "empty"
EMPTY_PREFAB_LABEL = "empty"


@dataclass(frozen=True)
class BobPrefab:
    """One reusable BOB definition: a `#import bob`, atlas frame, `.anim` clip, or Empty."""

    kind: str  # "bob" | "atlas" | "anim" | "empty"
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
        if self.kind == "empty":
            return "Empty"
        if self.kind == "anim":
            return f"anim:{self.label}"
        if self.frame:
            return f"{self.atlas_label}/{self.frame}"
        return self.label


def empty_prefab() -> BobPrefab:
    """Built-in Screen editor rectangle. Always available; not an imported asset."""
    return BobPrefab(
        kind=EMPTY_PREFAB_KIND,
        label=EMPTY_PREFAB_LABEL,
        source_path="",
    )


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


def _load_anim_export():
    try:
        from tools import anim_export

        return anim_export
    except ImportError:
        import sys

        root = Path(__file__).resolve().parents[2]
        root_s = str(root)
        if root_s not in sys.path:
            sys.path.insert(0, root_s)
        from tools import anim_export

        return anim_export


def list_anim_prefabs(project_root: Path | str | None) -> list[BobPrefab]:
    """Return saved `.anim` clips as placeable prefabs."""
    if project_root is None:
        return []
    root = Path(project_root)
    if not root.is_dir():
        return []
    anim_export = _load_anim_export()
    prefabs: list[BobPrefab] = []
    try:
        docs = anim_export.collect_project_anims(root, require_frames=False)
    except anim_export.AnimError:
        return []
    bob_frames = {
        item.label: item
        for item in list_bob_prefabs(root, include_anims=False)
    }
    for doc in docs:
        first = doc.frames[0] if doc.frames else None
        source = ""
        if doc.source_path is not None:
            try:
                source = doc.source_path.resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                source = doc.source_path.as_posix()
        frame_prefab = bob_frames.get(first.prefab) if first is not None else None
        prefabs.append(
            BobPrefab(
                kind="anim",
                label=doc.name,
                source_path=source,
                frame=first.prefab if first is not None else None,
                atlas_label=None,
                planes=frame_prefab.planes if frame_prefab is not None else 5,
                palette_label=(
                    frame_prefab.palette_label if frame_prefab is not None else ""
                ),
                sheet_path=frame_prefab.sheet_path if frame_prefab is not None else None,
                sheet_x=frame_prefab.sheet_x if frame_prefab is not None else 0,
                sheet_y=frame_prefab.sheet_y if frame_prefab is not None else 0,
                sheet_w=frame_prefab.sheet_w if frame_prefab is not None else 0,
                sheet_h=frame_prefab.sheet_h if frame_prefab is not None else 0,
                rotated=frame_prefab.rotated if frame_prefab is not None else False,
            )
        )
    return prefabs


def list_bob_prefabs(
    project_root: Path | str | None, *, include_anims: bool = True
) -> list[BobPrefab]:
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
        named_palette = options.get("palette")
        named_palette = str(named_palette).strip() if named_palette else ""
        if entry.kind == "bob":
            prefabs.append(
                BobPrefab(
                    kind="bob",
                    label=entry.label,
                    source_path=entry.path.replace("\\", "/"),
                    planes=planes,
                    palette_label=named_palette or f"{entry.label}_palette",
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
            if named_palette:
                palette = named_palette
            else:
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
    if include_anims:
        prefabs.extend(list_anim_prefabs(root))
    return prefabs


def prefab_from_mime(payload: str) -> Optional[BobPrefab]:
    """Decode a dragged prefab payload `kind|label|path|frame`."""
    parts = payload.split("|")
    if len(parts) < 3:
        return None
    kind, label, source = parts[0], parts[1], parts[2]
    frame = parts[3] if len(parts) > 3 and parts[3] else None
    if kind == EMPTY_PREFAB_KIND:
        return empty_prefab()
    if kind not in {"bob", "atlas", "anim"} or not label or not source:
        return None
    return BobPrefab(
        kind=kind,
        label=label,
        source_path=source,
        frame=frame if kind != "anim" else frame,
        palette_label=f"{label}_palette",
    )


def prefab_to_mime(prefab: BobPrefab) -> str:
    frame = prefab.frame or ""
    return f"{prefab.kind}|{prefab.label}|{prefab.source_path}|{frame}"
