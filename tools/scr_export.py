#!/usr/bin/env python3
"""Parse a HAS `.scr` screen document and export loopless HAS.

A `.scr` file describes one screen: display mode plus either a solid
color-register backdrop or a full-screen PNG/IFF picture. Format 2 adds a lores
tileset and a maze map. Format 3 adds DOUBLEBUFFER, placed BOB instances,
placed ANIM instances, and placed EMPTY rectangles.
The exporter writes loopless show HAS that calls `runtime/screen_runtime.has`.
Companion `<name>.has` holds init/action/destroy. `--dispatch` writes the
screen manager map. The game program owns TakeSystem, the frame loop, and
ReleaseSystem.

    python tools/scr_export.py examples/screens/color_lores.scr
    python tools/scr_export.py title.scr -o build/screens/title.has
    python tools/scr_export.py title.scr --validate
    python tools/scr_export.py title.scr --codebehind-only
    python tools/scr_export.py --dispatch --project-root .
    python tools/scr_export.py --catalog --project-root .
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence


FORMAT_1 = 1
FORMAT_2 = 2
FORMAT_3 = 3
FORMAT_VERSIONS = (FORMAT_1, FORMAT_2, FORMAT_3)

MODE_LORES = "320x256x32"
MODE_HIRES = "640x256x16"
MODES = {
    MODE_LORES: {"gfx_mode": 0, "image_mode": "320x256x32", "colors": 32, "width": 320, "height": 256},
    MODE_HIRES: {"gfx_mode": 1, "image_mode": "640x256x16", "colors": 16, "width": 640, "height": 256},
}

TILE_SIZES = (16, 32)
TILESET_PLANES = 5
TILESET_COLORS = 32

DITHERS = ("none", "fs", "ordered")
DEFAULT_DITHER = "fs"
IMAGE_SUFFIXES = {".png", ".iff", ".ilbm", ".lbm"}
ATLAS_SUFFIXES = {".xml"}
TILESET_SUFFIXES = IMAGE_SUFFIXES | ATLAS_SUFFIXES
ANIM_SUFFIXES = {".anim"}
YES_NO = {"yes": True, "no": False}
SPOT_NAMED = ("tl", "tr", "bl", "br", "center")
SPOT_CUSTOM = "custom"
SPOT_KINDS = SPOT_NAMED + (SPOT_CUSTOM,)
SPOT_KIND_CODE = {
    "tl": 0,
    "tr": 1,
    "bl": 2,
    "br": 3,
    "center": 4,
    "custom": 5,
}
DEFAULT_SPOT = "tl"

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(.*)$")
_IMAGE_RE = re.compile(r'^IMAGE\s+"([^"]+)"\s*$', re.IGNORECASE)
_COLOR_RE = re.compile(r"^COLOR\s+(\S+)\s*$", re.IGNORECASE)
_TILESET_RE = re.compile(r'^"([^"]+)"\s*$')
_MAP_ROW_RE = re.compile(r"^[0-9]+(?:\s+[0-9]+)*$")
_BOB_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*)\s+"
    r"PREFAB\s+([A-Za-z_][A-Za-z0-9_]*)\s+"
    r'FROM\s+"([^"]+)"'
    r'(?:\s+FRAME\s+(?:"([^"]+)"|(\S+)))?'
    r"\s+X\s+(-?\d+)\s+Y\s+(-?\d+)"
    r"(?:\s+SPOT\s+(?:(tl|tr|bl|br|center)|(-?\d+)\s+(-?\d+)))?"
    r"(?:\s+VISIBLE\s+(yes|no))?"
    r"(?:\s+PRIORITY\s+(-?\d+))?"
    r"(?:\s+OPAQUE\s+(yes|no))?"
    r"\s*$",
    re.IGNORECASE,
)
_EMPTY_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*)\s+"
    r"X\s+(-?\d+)\s+Y\s+(-?\d+)\s+"
    r"W\s+(-?\d+)\s+H\s+(-?\d+)"
    r"(?:\s+ACTIVE\s+(yes|no))?"
    r"\s*$",
    re.IGNORECASE,
)
_IMPORT_RE = re.compile(
    r'^\s*#import\s+(\w+)\s+"([^"]+)"\s+as\s+([A-Za-z_][A-Za-z0-9_]*)'
    r"(.*?);\s*(?://.*)?$"
)

REQUIRED_KEYS = ("SCREEN", "FORMAT", "MODE", "BACKGROUND")
FORMAT1_KEYS = REQUIRED_KEYS + ("DITHER", "FIRST")
FORMAT2_KEYS = FORMAT1_KEYS + ("TILESET", "TILE", "MAP")
FORMAT3_KEYS = FORMAT2_KEYS + ("DOUBLEBUFFER", "BOB", "ANIM", "EMPTY")
EMPTY_MGR_MAX = 32
TILE_KEYS = ("TILESET", "TILE", "MAP")


class ScrError(ValueError):
    """Invalid `.scr` document."""


@dataclass(frozen=True)
class BobInstance:
    """One placed BOB copy on a format-3 screen."""

    name: str
    prefab: str
    source_path: str
    source_resolved: Optional[Path] = None
    frame: Optional[str] = None
    x: int = 0
    y: int = 0
    visible: bool = True
    priority: int = 0
    opaque: bool = False
    spot_kind: str = DEFAULT_SPOT
    spot_x: int = 0
    spot_y: int = 0

    @property
    def is_atlas(self) -> bool:
        return self.frame is not None


@dataclass(frozen=True)
class AnimInstance:
    """One placed animation copy on a format-3 screen."""

    name: str
    prefab: str
    source_path: str
    source_resolved: Optional[Path] = None
    x: int = 0
    y: int = 0
    visible: bool = True
    priority: int = 0
    opaque: bool = False
    spot_kind: str = DEFAULT_SPOT
    spot_x: int = 0
    spot_y: int = 0
    clip: Optional[object] = None


@dataclass(frozen=True)
class EmptyInstance:
    """One placed empty rectangle on a format-3 screen."""

    name: str
    x: int = 0
    y: int = 0
    width: int = 32
    height: int = 32
    active: bool = True


@dataclass(frozen=True)
class ScreenDoc:
    """Validated format-1, format-2, or format-3 screen description."""

    name: str
    mode: str
    background_kind: str  # "color" | "image"
    format_version: int = FORMAT_1
    color: Optional[int] = None
    image_path: Optional[str] = None  # as written in the .scr
    image_resolved: Optional[Path] = None
    dither: str = DEFAULT_DITHER
    tileset_path: Optional[str] = None
    tileset_resolved: Optional[Path] = None
    tile_size: Optional[int] = None
    map_cells: Optional[tuple[tuple[int, ...], ...]] = None
    tileset_tile_count: Optional[int] = None
    source_path: Optional[Path] = None
    double_buffer: bool = True
    first: bool = False
    bob_instances: tuple[BobInstance, ...] = ()
    anim_instances: tuple[AnimInstance, ...] = ()
    empty_instances: tuple[EmptyInstance, ...] = ()

    @property
    def gfx_mode(self) -> int:
        return int(MODES[self.mode]["gfx_mode"])

    @property
    def color_count(self) -> int:
        return int(MODES[self.mode]["colors"])

    @property
    def image_mode(self) -> str:
        return str(MODES[self.mode]["image_mode"])

    @property
    def screen_width(self) -> int:
        return int(MODES[self.mode]["width"])

    @property
    def screen_height(self) -> int:
        return int(MODES[self.mode]["height"])

    @property
    def show_proc(self) -> str:
        return f"scr_{self.name}_show"

    @property
    def release_proc(self) -> str:
        return f"scr_{self.name}_release"

    @property
    def init_proc(self) -> str:
        return f"scr_{self.name}_init"

    @property
    def action_proc(self) -> str:
        return f"scr_{self.name}_action"

    @property
    def destroy_proc(self) -> str:
        return f"scr_{self.name}_destroy"

    @property
    def screen_id_const(self) -> str:
        return f"SCR_ID_{self.name}"

    @property
    def picture_label(self) -> str:
        return f"scr_{self.name}_pic"

    @property
    def tileset_label(self) -> str:
        return f"scr_{self.name}_tiles"

    @property
    def palette_label(self) -> str:
        return f"scr_{self.name}_pal"

    @property
    def map_label(self) -> str:
        return f"scr_{self.name}_map"

    @property
    def has_tiles(self) -> bool:
        return self.tileset_path is not None and self.map_cells is not None

    @property
    def has_bobs(self) -> bool:
        return bool(self.bob_instances)

    @property
    def has_anims(self) -> bool:
        return bool(self.anim_instances)

    @property
    def has_empties(self) -> bool:
        return bool(self.empty_instances)

    @property
    def has_objects(self) -> bool:
        return self.has_bobs or self.has_anims

    @property
    def map_width(self) -> int:
        if not self.tile_size:
            return 0
        return self.screen_width // self.tile_size

    @property
    def map_height(self) -> int:
        if not self.tile_size:
            return 0
        return self.screen_height // self.tile_size

    def bob_handle(self, instance: BobInstance | str) -> str:
        name = instance.name if isinstance(instance, BobInstance) else instance
        return f"scr_{self.name}_bob_{name}"

    def anim_handle(self, instance: AnimInstance | str) -> str:
        name = instance.name if isinstance(instance, AnimInstance) else instance
        return f"scr_{self.name}_anim_{name}"

    @property
    def animate_proc(self) -> str:
        return f"scr_{self.name}_animate"


def parse_color_index(text: str, line_no: int, mode: str) -> int:
    """Parse a color-register index for the screen mode."""
    raw = text.strip()
    if mode not in MODES:
        raise ScrError(f"line {line_no}: MODE must be {MODE_LORES} or {MODE_HIRES}")
    max_index = int(MODES[mode]["colors"]) - 1
    if raw.startswith("$") or raw.lower().startswith("0x"):
        raise ScrError(
            f"line {line_no}: COLOR must be a register index 0..{max_index}, "
            f"not an RGB value (got {text!r})"
        )
    try:
        value = int(raw, 10)
    except ValueError as exc:
        raise ScrError(
            f"line {line_no}: COLOR must be a register index 0..{max_index} (got {text!r})"
        ) from exc
    if value < 0 or value > max_index:
        raise ScrError(
            f"line {line_no}: COLOR must be a register index 0..{max_index} "
            f"for MODE {mode} (got {text!r})"
        )
    return value


def _strip_comment(line: str) -> str:
    in_string = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == '"':
            in_string = not in_string
        elif not in_string and ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
            return line[:i]
        i += 1
    return line


def map_size_for_tile(tile: int) -> tuple[int, int]:
    """Return (columns, rows) for a 320x256 lores map."""
    return (320 // tile, 256 // tile)


def empty_map(tile: int) -> tuple[tuple[int, ...], ...]:
    """Return an all-empty maze for the given tile size."""
    cols, rows = map_size_for_tile(tile)
    return tuple(tuple(0 for _ in range(cols)) for _ in range(rows))


def _image_size(path: Path) -> tuple[int, int]:
    suffix = path.suffix.lower()
    try:
        if suffix in {".iff", ".ilbm", ".lbm"}:
            from tools.iff_importer import parse_iff_ilbm

            ilbm = parse_iff_ilbm(str(path))
            return int(ilbm.width), int(ilbm.height)
        from PIL import Image

        with Image.open(path) as img:
            return int(img.size[0]), int(img.size[1])
    except Exception as exc:  # noqa: BLE001 — surface decode failures as ScrError
        raise ScrError(f"failed to read tileset image {path}: {exc}") from exc


def _resolve_asset(
    rel: str,
    *,
    base_dir: Path,
    source: Optional[Path],
    line_no: int,
    kind: str,
) -> Path:
    suffix = Path(rel).suffix.lower()
    if suffix not in IMAGE_SUFFIXES:
        raise ScrError(
            f"line {line_no}: {kind} must be PNG or IFF "
            f"({', '.join(sorted(IMAGE_SUFFIXES))}); got {rel!r}"
        )
    resolved = (base_dir / rel).resolve()
    if source is not None and not resolved.is_file():
        raise ScrError(f"line {line_no}: {kind.lower()} not found: {resolved}")
    return resolved


def _resolve_screen_rel(rel: str, base_dir: Path) -> Path:
    """Resolve a screen asset beside the document, then from the project root.

    A document under ``assets/`` may store a path relative to that folder
    (``player.png``) or a project-relative path (``assets/player.png``).
    """
    raw = Path(rel)
    if raw.is_absolute():
        return raw.resolve()
    beside = (base_dir / raw).resolve()
    if beside.is_file():
        return beside
    if base_dir.name == "assets":
        rooted = (base_dir.parent / raw).resolve()
        if rooted.is_file():
            return rooted
    return beside


def _resolve_tileset(
    rel: str,
    *,
    base_dir: Path,
    source: Optional[Path],
    line_no: int,
) -> Path:
    suffix = Path(rel).suffix.lower()
    if suffix not in TILESET_SUFFIXES:
        raise ScrError(
            f"line {line_no}: TILESET must be PNG, IFF, or TexturePacker XML "
            f"({', '.join(sorted(TILESET_SUFFIXES))}); got {rel!r}"
        )
    resolved = _resolve_screen_rel(rel, base_dir)
    if source is not None and not resolved.is_file():
        raise ScrError(f"line {line_no}: tileset not found: {resolved}")
    return resolved


def _load_tool_module(module_name: str, filename: str):
    try:
        import importlib

        return importlib.import_module(f"tools.{module_name}")
    except ImportError:
        import importlib.util

        tools_dir = Path(__file__).resolve().parent
        spec = importlib.util.spec_from_file_location(
            module_name, tools_dir / filename
        )
        if spec is None or spec.loader is None:
            raise ScrError(f"cannot load {filename}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


def _xml_companion_png(xml_path: Path, atlas_png: Optional[str] = None) -> Path:
    if atlas_png:
        raw = str(atlas_png).strip()
        override = Path(raw)
        if override.is_file():
            return override.resolve()
        beside = xml_path.parent / raw
        if beside.is_file():
            return beside.resolve()
        raise ScrError(f"tileset atlas_png not found: {raw}")
    try:
        root = ET.parse(xml_path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ScrError(f"failed to read tileset XML {xml_path}: {exc}") from exc
    image_path = (root.get("imagePath") or "").strip()
    if not image_path:
        raise ScrError(f"tileset XML {xml_path.name} has no imagePath")
    png = (xml_path.parent / image_path).resolve()
    if not png.is_file():
        raise ScrError(
            f"tileset XML {xml_path.name} companion PNG not found: {png}"
        )
    return png


def load_screen_tile_images(
    tileset: Path,
    tile: int,
    *,
    atlas_png: Optional[str] = None,
) -> list:
    """Return RGBA tile frames in paint order (PNG grid or XML sprite order)."""
    tileset = Path(tileset)
    importer = _load_tool_module("tile_importer", "tile_importer.py")
    if tileset.suffix.lower() == ".xml":
        png = _xml_companion_png(tileset, atlas_png)
        try:
            return importer.load_xml_tileset_images(str(tileset), str(png), tile, tile)
        except ValueError as exc:
            raise ScrError(str(exc)) from exc
    tile_w, tile_h = _image_size(tileset)
    if tile_w % tile or tile_h % tile:
        raise ScrError(
            f"TILESET size {tile_w}x{tile_h} is not a multiple of TILE {tile}"
        )
    try:
        return importer.split_grid_image(str(tileset), tile, tile)
    except ValueError as exc:
        raise ScrError(str(exc)) from exc


def _tileset_tile_count(tileset: Path, tile: int, *, line_no: int) -> int:
    if tileset.suffix.lower() == ".xml":
        try:
            count = len(load_screen_tile_images(tileset, tile))
        except ScrError as exc:
            raise ScrError(f"line {line_no}: {exc}") from exc
    else:
        tile_w, tile_h = _image_size(tileset)
        if tile_w % tile or tile_h % tile:
            raise ScrError(
                f"line {line_no}: TILESET size {tile_w}x{tile_h} is not a "
                f"multiple of TILE {tile}"
            )
        count = (tile_w // tile) * (tile_h // tile)
    if count < 1:
        raise ScrError(f"line {line_no}: TILESET contains no tiles")
    return count


def _palette_words_from_rgb(shared_palette: list[int], planes: int) -> list[int]:
    words: list[int] = []
    max_colors = 2 ** planes
    for i in range(max_colors):
        r = int(round(shared_palette[i * 3] / 17.0))
        g = int(round(shared_palette[i * 3 + 1] / 17.0))
        b = int(round(shared_palette[i * 3 + 2] / 17.0))
        words.append((r << 8) | (g << 4) | b)
    return words


def _option_value(options: str, name: str) -> Optional[str]:
    for token in options.split():
        if token.startswith(name + "="):
            value = token.split("=", 1)[1].strip().strip('"')
            return value or None
    return None


def _registry_entry_for_path(
    root: Path, resolved: Path
) -> Optional[tuple[str, str, str, str]]:
    resolved = resolved.resolve()
    for kind, rel, label, options in _parse_registry_imports(root):
        candidate = (root / rel).resolve()
        if candidate == resolved or Path(rel).name == resolved.name:
            return kind, rel, label, options
    return None


def registry_shared_tileset(
    doc: ScreenDoc,
) -> Optional[tuple[str, str]]:
    """Return (palette_label, tileset_label) when the tileset joins a named palette."""
    if doc.tileset_resolved is None:
        return None
    root = _project_root_for_doc(doc)
    if root is None:
        return None
    entry = _registry_entry_for_path(root, doc.tileset_resolved)
    if entry is None:
        return None
    kind, _rel, label, options = entry
    if kind != "tileset":
        return None
    palette = _option_value(options, "palette")
    if not palette:
        return None
    return palette, label


def _collect_palette_member_images(root: Path, palette_name: str) -> tuple[list, int, bool]:
    images: list = []
    planes = 5
    use_dither = False
    atlas = _load_tool_module(
        "texturepacker_atlas_importer", "texturepacker_atlas_importer.py"
    )
    tile = _load_tool_module("tile_importer", "tile_importer.py")
    from PIL import Image

    for kind, rel, _label, options in _parse_registry_imports(root):
        if _option_value(options, "palette") != palette_name:
            continue
        source = (root / rel).resolve()
        if not source.is_file():
            continue
        member_planes = 5
        for token in options.split():
            if token.startswith("planes="):
                try:
                    member_planes = int(token.split("=", 1)[1])
                except ValueError:
                    member_planes = 5
        planes = member_planes
        if "dither=fs" in options.split():
            use_dither = True
        atlas_png = _option_value(options, "atlas_png")
        if kind == "bob":
            with Image.open(source) as img:
                images.append(img.convert("RGBA"))
        elif kind == "atlas":
            sprites = _option_value(options, "sprites")
            only = None
            if sprites:
                only = [part.strip() for part in re.split(r"[,+]", sprites) if part.strip()]
            restore = "restore_original_size" in options.split()
            images.extend(
                atlas.collect_atlas_images(
                    str(source),
                    atlas_png_override=atlas_png,
                    restore_original_size=restore,
                    only_sprites=only,
                )
            )
        elif kind == "tileset":
            tile_w = 16
            tile_h = 16
            for token in options.split():
                if token.startswith("tile_w=") or token.startswith("tile_width="):
                    tile_w = int(token.split("=", 1)[1])
                elif token.startswith("tile_h=") or token.startswith("tile_height="):
                    tile_h = int(token.split("=", 1)[1])
            if source.suffix.lower() == ".xml":
                png = _xml_companion_png(source, atlas_png)
                images.extend(
                    tile.load_xml_tileset_images(str(source), str(png), tile_w, tile_h)
                )
            else:
                images.extend(tile.split_grid_image(str(source), tile_w, tile_h))
    return images, planes, use_dither


def shared_palette_words(root: Path, palette_name: str) -> list[int]:
    """Quantize every registry member of ``palette_name`` into RGB4 words."""
    images, planes, use_dither = _collect_palette_member_images(root, palette_name)
    if not images:
        raise ScrError(f"palette={palette_name} has no pixels")
    atlas = _load_tool_module(
        "texturepacker_atlas_importer", "texturepacker_atlas_importer.py"
    )
    shared, _has_t = atlas.build_shared_palette(images, planes, use_dither)
    return _palette_words_from_rgb(shared, planes)


def tileset_palette_words(tileset: Path, tile: int) -> list[int]:
    """Private 32-color palette for one screen tileset."""
    images = load_screen_tile_images(tileset, tile)
    atlas = _load_tool_module(
        "texturepacker_atlas_importer", "texturepacker_atlas_importer.py"
    )
    shared, _has_t = atlas.build_shared_palette(images, TILESET_PLANES, False)
    return _palette_words_from_rgb(shared, TILESET_PLANES)


def _resolve_bob_source(
    rel: str,
    *,
    base_dir: Path,
    source: Optional[Path],
    line_no: int,
    atlas: bool,
) -> Path:
    suffix = Path(rel).suffix.lower()
    allowed = ATLAS_SUFFIXES if atlas else IMAGE_SUFFIXES
    kind = "atlas XML" if atlas else "PNG or IFF"
    if suffix not in allowed:
        raise ScrError(
            f"line {line_no}: BOB FROM must be {kind} "
            f"({', '.join(sorted(allowed))}); got {rel!r}"
        )
    resolved = _resolve_screen_rel(rel, base_dir)
    if source is not None and not resolved.is_file():
        raise ScrError(f"line {line_no}: BOB source not found: {resolved}")
    return resolved


def _parse_yes_no(text: str, line_no: int, key: str) -> bool:
    value = text.strip().lower()
    if value not in YES_NO:
        raise ScrError(f"line {line_no}: {key} must be yes or no (got {text!r})")
    return YES_NO[value]


def parse_spot_match(match: re.Match[str], line_no: int) -> tuple[str, int, int]:
    """Return ``(kind, custom_x, custom_y)`` from a BOB/ANIM regex match."""
    named = match.group(8)
    raw_x = match.group(9)
    raw_y = match.group(10)
    if named is None and raw_x is None:
        return DEFAULT_SPOT, 0, 0
    if named is not None:
        return named.lower(), 0, 0
    spot_x = int(raw_x, 10)
    spot_y = int(raw_y, 10)
    if spot_x < 0 or spot_y < 0:
        raise ScrError(f"line {line_no}: SPOT pixels must be >= 0")
    return SPOT_CUSTOM, spot_x, spot_y


def format_spot(kind: str, spot_x: int, spot_y: int) -> str:
    """Serialize one Spot token for a `.scr` BOB or ANIM line."""
    name = (kind or DEFAULT_SPOT).strip().lower()
    if name == SPOT_CUSTOM:
        return f"SPOT {int(spot_x)} {int(spot_y)}"
    if name not in SPOT_NAMED:
        name = DEFAULT_SPOT
    return f"SPOT {name}"


def resolve_spot(
    kind: str,
    spot_x: int,
    spot_y: int,
    width: int,
    height: int,
) -> tuple[int, int]:
    """Resolve a Spot to pixels inside a frame of ``width`` by ``height``."""
    w = max(1, int(width))
    h = max(1, int(height))
    name = (kind or DEFAULT_SPOT).strip().lower()
    if name == "tr":
        return w - 1, 0
    if name == "bl":
        return 0, h - 1
    if name == "br":
        return w - 1, h - 1
    if name == "center":
        return w // 2, h // 2
    if name == SPOT_CUSTOM:
        return max(0, min(int(spot_x), w - 1)), max(0, min(int(spot_y), h - 1))
    return 0, 0


def spot_kind_code(kind: str) -> int:
    """Runtime Spot kind used by ``BobSetSpot``."""
    return int(SPOT_KIND_CODE.get((kind or DEFAULT_SPOT).strip().lower(), 0))


def parse_bob_line(
    value: str,
    line_no: int,
    *,
    base_dir: Path,
    source: Optional[Path],
    width: int,
    height: int,
) -> BobInstance:
    """Parse one FORMAT 3 BOB record."""
    match = _BOB_RE.match(value.strip())
    if not match:
        raise ScrError(
            f"line {line_no}: BOB must be "
            'NAME PREFAB label FROM "path" [FRAME name] X n Y n '
            "[SPOT tl|tr|bl|br|center|x y] "
            "[VISIBLE yes|no] [PRIORITY n] [OPAQUE yes|no]"
        )
    name = match.group(1)
    prefab = match.group(2)
    source_path = match.group(3)
    frame = match.group(4) or match.group(5)
    x = int(match.group(6), 10)
    y = int(match.group(7), 10)
    spot_kind, spot_x, spot_y = parse_spot_match(match, line_no)
    visible = True if match.group(11) is None else _parse_yes_no(match.group(11), line_no, "VISIBLE")
    priority = 0 if match.group(12) is None else int(match.group(12), 10)
    opaque = False if match.group(13) is None else _parse_yes_no(match.group(13), line_no, "OPAQUE")
    atlas = Path(source_path).suffix.lower() in ATLAS_SUFFIXES
    if atlas and not frame:
        raise ScrError(f"line {line_no}: atlas BOB needs FRAME <name>")
    if frame and not atlas:
        raise ScrError(f"line {line_no}: FRAME is valid only with an atlas XML FROM path")
    if x < 0 or y < 0 or x >= width or y >= height:
        raise ScrError(
            f"line {line_no}: BOB {name} origin {x},{y} is outside the {width}x{height} screen"
        )
    resolved = _resolve_bob_source(
        source_path,
        base_dir=base_dir,
        source=source,
        line_no=line_no,
        atlas=atlas,
    )
    return BobInstance(
        name=name,
        prefab=prefab,
        source_path=source_path,
        source_resolved=resolved,
        frame=frame,
        x=x,
        y=y,
        visible=visible,
        priority=priority,
        opaque=opaque,
        spot_kind=spot_kind,
        spot_x=spot_x,
        spot_y=spot_y,
    )


def format_bob_line(instance: BobInstance) -> str:
    """Serialize one BOB instance to a `.scr` line."""
    parts = [
        f"BOB {instance.name}",
        f"PREFAB {instance.prefab}",
        f'FROM "{instance.source_path}"',
    ]
    if instance.frame:
        frame = instance.frame
        if re.search(r"\s", frame) or '"' in frame:
            parts.append(f'FRAME "{frame}"')
        else:
            parts.append(f"FRAME {frame}")
    parts.extend(
        [
            f"X {instance.x}",
            f"Y {instance.y}",
            format_spot(instance.spot_kind, instance.spot_x, instance.spot_y),
            f"VISIBLE {'yes' if instance.visible else 'no'}",
            f"PRIORITY {instance.priority}",
            f"OPAQUE {'yes' if instance.opaque else 'no'}",
        ]
    )
    return " ".join(parts)


def _load_anim_export():
    try:
        from tools.anim_export import AnimError, load_anim
    except ImportError:
        tools_dir = Path(__file__).resolve().parent
        if str(tools_dir) not in sys.path:
            sys.path.insert(0, str(tools_dir))
        from anim_export import AnimError, load_anim  # type: ignore
    return AnimError, load_anim


def parse_anim_line(
    value: str,
    line_no: int,
    *,
    base_dir: Path,
    source: Optional[Path],
    width: int,
    height: int,
) -> AnimInstance:
    """Parse one FORMAT 3 ANIM record."""
    match = _BOB_RE.match(value.strip())
    if not match:
        raise ScrError(
            f"line {line_no}: ANIM must be "
            'NAME PREFAB label FROM "path.anim" X n Y n '
            "[SPOT tl|tr|bl|br|center|x y] "
            "[VISIBLE yes|no] [PRIORITY n] [OPAQUE yes|no]"
        )
    name = match.group(1)
    prefab = match.group(2)
    source_path = match.group(3)
    frame = match.group(4) or match.group(5)
    x = int(match.group(6), 10)
    y = int(match.group(7), 10)
    spot_kind, spot_x, spot_y = parse_spot_match(match, line_no)
    visible = True if match.group(11) is None else _parse_yes_no(match.group(11), line_no, "VISIBLE")
    priority = 0 if match.group(12) is None else int(match.group(12), 10)
    opaque = False if match.group(13) is None else _parse_yes_no(match.group(13), line_no, "OPAQUE")
    if frame:
        raise ScrError(f"line {line_no}: ANIM records do not take FRAME")
    if Path(source_path).suffix.lower() not in ANIM_SUFFIXES:
        raise ScrError(f"line {line_no}: ANIM FROM must be a .anim path (got {source_path!r})")
    resolved = _resolve_screen_rel(source_path, base_dir)
    clip = None
    if source is not None and not resolved.is_file():
        raise ScrError(f"line {line_no}: ANIM source not found: {resolved}")
    if resolved.is_file():
        AnimError, load_anim = _load_anim_export()
        try:
            clip = load_anim(resolved, require_frames=True)
        except AnimError as extra:
            raise ScrError(f"line {line_no}: {extra}") from extra
        if clip.name != prefab:
            raise ScrError(
                f"line {line_no}: ANIM PREFAB {prefab!r} does not match clip name {clip.name!r}"
            )
    if x < 0 or y < 0 or x >= width or y >= height:
        raise ScrError(
            f"line {line_no}: ANIM {name} origin {x},{y} is outside the {width}x{height} screen"
        )
    return AnimInstance(
        name=name,
        prefab=prefab,
        source_path=source_path,
        source_resolved=resolved,
        x=x,
        y=y,
        visible=visible,
        priority=priority,
        opaque=opaque,
        spot_kind=spot_kind,
        spot_x=spot_x,
        spot_y=spot_y,
        clip=clip,
    )


def format_anim_line(instance: AnimInstance) -> str:
    """Serialize one ANIM instance to a `.scr` line."""
    return " ".join(
        [
            f"ANIM {instance.name}",
            f"PREFAB {instance.prefab}",
            f'FROM "{instance.source_path}"',
            f"X {instance.x}",
            f"Y {instance.y}",
            format_spot(instance.spot_kind, instance.spot_x, instance.spot_y),
            f"VISIBLE {'yes' if instance.visible else 'no'}",
            f"PRIORITY {instance.priority}",
            f"OPAQUE {'yes' if instance.opaque else 'no'}",
        ]
    )


def parse_empty_line(
    value: str,
    line_no: int,
    *,
    width: int,
    height: int,
) -> EmptyInstance:
    """Parse one FORMAT 3 EMPTY record."""
    match = _EMPTY_RE.match(value.strip())
    if not match:
        raise ScrError(
            f"line {line_no}: EMPTY must be "
            "NAME X n Y n W n H n [ACTIVE yes|no]"
        )
    name = match.group(1)
    x = int(match.group(2), 10)
    y = int(match.group(3), 10)
    rect_w = int(match.group(4), 10)
    rect_h = int(match.group(5), 10)
    active = True if match.group(6) is None else _parse_yes_no(match.group(6), line_no, "ACTIVE")
    if rect_w < 1 or rect_h < 1:
        raise ScrError(
            f"line {line_no}: EMPTY {name} size {rect_w}x{rect_h} must be at least 1x1"
        )
    if x < 0 or y < 0 or x + rect_w > width or y + rect_h > height:
        raise ScrError(
            f"line {line_no}: EMPTY {name} box {x},{y} {rect_w}x{rect_h} "
            f"is outside the {width}x{height} screen"
        )
    return EmptyInstance(
        name=name,
        x=x,
        y=y,
        width=rect_w,
        height=rect_h,
        active=active,
    )


def format_empty_line(instance: EmptyInstance) -> str:
    """Serialize one EMPTY instance to a `.scr` line."""
    return " ".join(
        [
            f"EMPTY {instance.name}",
            f"X {instance.x}",
            f"Y {instance.y}",
            f"W {instance.width}",
            f"H {instance.height}",
            f"ACTIVE {'yes' if instance.active else 'no'}",
        ]
    )


def unique_bob_name(prefab: str, existing: Sequence[str]) -> str:
    """Return a unique HAS identifier based on a prefab label."""
    stem = prefab if _NAME_RE.match(prefab) else "bob"
    if stem not in existing:
        return stem
    index = 2
    while f"{stem}_{index}" in existing:
        index += 1
    return f"{stem}_{index}"


def parse_scr_text(text: str, source_path: Optional[Path] = None) -> ScreenDoc:
    """Parse and validate format-1, format-2, or format-3 `.scr` text."""
    fields: dict[str, tuple[str, int]] = {}
    map_rows: list[tuple[int, ...]] = []
    bob_values: list[tuple[str, int]] = []
    anim_values: list[tuple[str, int]] = []
    empty_values: list[tuple[str, int]] = []
    map_started = False
    map_line = 0

    for line_no, raw in enumerate(text.splitlines(), start=1):
        stripped = _strip_comment(raw).strip()
        if not stripped:
            continue
        if map_started:
            if not _MAP_ROW_RE.match(stripped):
                raise ScrError(
                    f"line {line_no}: MAP rows must be space-separated integers"
                )
            map_rows.append(tuple(int(part, 10) for part in stripped.split()))
            continue
        match = _LINE_RE.match(stripped)
        if not match:
            raise ScrError(f"line {line_no}: expected KEY value, got {stripped!r}")
        key = match.group(1).upper()
        value = match.group(2).strip()
        if key == "MAP":
            if key in fields:
                raise ScrError(f"line {line_no}: duplicate key MAP")
            if value:
                raise ScrError(f"line {line_no}: MAP starts a block; put cells on the following lines")
            fields[key] = ("", line_no)
            map_started = True
            map_line = line_no
            continue
        if key == "BOB":
            if not value:
                raise ScrError(f"line {line_no}: BOB needs a value")
            bob_values.append((value, line_no))
            continue
        if key == "ANIM":
            if not value:
                raise ScrError(f"line {line_no}: ANIM needs a value")
            anim_values.append((value, line_no))
            continue
        if key == "EMPTY":
            if not value:
                raise ScrError(f"line {line_no}: EMPTY needs a value")
            empty_values.append((value, line_no))
            continue
        if key not in FORMAT3_KEYS:
            raise ScrError(f"line {line_no}: unknown key {match.group(1)!r}")
        if key in fields:
            raise ScrError(f"line {line_no}: duplicate key {key}")
        if not value:
            raise ScrError(f"line {line_no}: {key} needs a value")
        fields[key] = (value, line_no)

    missing = [key for key in REQUIRED_KEYS if key not in fields]
    if missing:
        raise ScrError("missing required key(s): " + ", ".join(missing))

    name, name_line = fields["SCREEN"]
    if not _NAME_RE.match(name):
        raise ScrError(
            f"line {name_line}: SCREEN name must be a HAS identifier (got {name!r})"
        )

    format_text, format_line = fields["FORMAT"]
    try:
        format_version = int(format_text, 10)
    except ValueError as exc:
        raise ScrError(
            f"line {format_line}: FORMAT must be {FORMAT_1}, {FORMAT_2}, or {FORMAT_3}"
        ) from exc
    if format_version not in FORMAT_VERSIONS:
        raise ScrError(
            f"line {format_line}: unsupported FORMAT {format_version} "
            f"(only {FORMAT_1}, {FORMAT_2}, and {FORMAT_3} are defined)"
        )

    present_tile_keys = [key for key in TILE_KEYS if key in fields]
    if format_version == FORMAT_1:
        extra = present_tile_keys + (["DOUBLEBUFFER"] if "DOUBLEBUFFER" in fields else [])
        if bob_values:
            extra.append("BOB")
        if anim_values:
            extra.append("ANIM")
        if empty_values:
            extra.append("EMPTY")
        if extra:
            raise ScrError(
                "FORMAT 1 does not allow "
                + ", ".join(extra)
                + "; use FORMAT 2 for a tileset maze or FORMAT 3 for BOBs"
            )
    elif format_version == FORMAT_2:
        extra = (["DOUBLEBUFFER"] if "DOUBLEBUFFER" in fields else [])
        if bob_values:
            extra.append("BOB")
        if anim_values:
            extra.append("ANIM")
        if empty_values:
            extra.append("EMPTY")
        if extra:
            raise ScrError(
                "FORMAT 2 does not allow "
                + ", ".join(extra)
                + "; use FORMAT 3 for BOBs or DOUBLEBUFFER"
            )
        missing_tiles = [key for key in TILE_KEYS if key not in fields]
        if missing_tiles:
            raise ScrError(
                "FORMAT 2 missing required key(s): " + ", ".join(missing_tiles)
            )
    else:
        if present_tile_keys and len(present_tile_keys) != len(TILE_KEYS):
            missing_tiles = [key for key in TILE_KEYS if key not in fields]
            raise ScrError(
                "FORMAT 3 tiles need TILESET, TILE, and MAP together; missing "
                + ", ".join(missing_tiles)
            )

    mode, mode_line = fields["MODE"]
    if mode not in MODES:
        raise ScrError(
            f"line {mode_line}: MODE must be {MODE_LORES} or {MODE_HIRES} (got {mode!r})"
        )

    background, bg_line = fields["BACKGROUND"]
    color_match = _COLOR_RE.match(background)
    image_match = _IMAGE_RE.match(background)
    dither = DEFAULT_DITHER
    if "DITHER" in fields:
        dither_text, dither_line = fields["DITHER"]
        dither = dither_text.lower()
        if dither not in DITHERS:
            raise ScrError(
                f"line {dither_line}: DITHER must be none, fs, or ordered (got {dither_text!r})"
            )

    source = Path(source_path).resolve() if source_path is not None else None
    base_dir = source.parent if source is not None else Path.cwd()
    width = int(MODES[mode]["width"])
    height = int(MODES[mode]["height"])

    double_buffer = True
    if format_version == FORMAT_3 and "DOUBLEBUFFER" in fields:
        db_text, db_line = fields["DOUBLEBUFFER"]
        double_buffer = _parse_yes_no(db_text, db_line, "DOUBLEBUFFER")

    first = False
    if "FIRST" in fields:
        first_text, first_line = fields["FIRST"]
        first = _parse_yes_no(first_text, first_line, "FIRST")

    tileset_path = None
    tileset_resolved = None
    tile_size = None
    map_cells = None
    tileset_tile_count = None
    wants_tiles = format_version == FORMAT_2 or (
        format_version == FORMAT_3 and bool(present_tile_keys)
    )

    if wants_tiles:
        tile_format = "FORMAT 2" if format_version == FORMAT_2 else "FORMAT 3"
        if mode != MODE_LORES:
            raise ScrError(
                f"line {mode_line}: {tile_format} tiles require MODE {MODE_LORES}"
            )
        if image_match:
            raise ScrError(
                f"line {bg_line}: {tile_format} tiles require BACKGROUND COLOR"
            )
        tileset_text, tileset_line = fields["TILESET"]
        tileset_match = _TILESET_RE.match(tileset_text)
        if not tileset_match:
            raise ScrError(
                f'line {tileset_line}: TILESET must be a quoted path, e.g. TILESET "assets/tiles.png"'
            )
        tileset_path = tileset_match.group(1)
        tileset_resolved = _resolve_tileset(
            tileset_path,
            base_dir=base_dir,
            source=source,
            line_no=tileset_line,
        )
        tile_text, tile_line = fields["TILE"]
        try:
            tile_size = int(tile_text, 10)
        except ValueError as exc:
            raise ScrError(f"line {tile_line}: TILE must be 16 or 32") from exc
        if tile_size not in TILE_SIZES:
            raise ScrError(
                f"line {tile_line}: TILE must be 16 or 32 (got {tile_text!r})"
            )
        if not map_rows:
            raise ScrError(f"line {map_line}: MAP needs at least one row of cells")
        cols, rows = map_size_for_tile(tile_size)
        if len(map_rows) != rows:
            raise ScrError(
                f"line {map_line}: MAP must have {rows} rows for TILE {tile_size} "
                f"(got {len(map_rows)})"
            )
        for row_index, row in enumerate(map_rows):
            if len(row) != cols:
                raise ScrError(
                    f"MAP row {row_index + 1} must have {cols} cells for TILE {tile_size} "
                    f"(got {len(row)})"
                )
        if source is not None and tileset_resolved.is_file():
            tileset_tile_count = _tileset_tile_count(
                tileset_resolved, tile_size, line_no=tileset_line
            )
            for row in map_rows:
                for cell in row:
                    if cell > tileset_tile_count:
                        raise ScrError(
                            f"MAP cell {cell} is outside the tileset "
                            f"(valid empty=0, tiles=1..{tileset_tile_count})"
                        )
        map_cells = tuple(map_rows)

    bob_instances: list[BobInstance] = []
    seen_bobs: set[str] = set()
    if bob_values and format_version != FORMAT_3:
        raise ScrError("BOB records require FORMAT 3")
    for value, line_no in bob_values:
        instance = parse_bob_line(
            value,
            line_no,
            base_dir=base_dir,
            source=source,
            width=width,
            height=height,
        )
        if instance.name in seen_bobs:
            raise ScrError(f"line {line_no}: duplicate BOB name {instance.name!r}")
        seen_bobs.add(instance.name)
        bob_instances.append(instance)

    anim_instances: list[AnimInstance] = []
    if anim_values and format_version != FORMAT_3:
        raise ScrError("ANIM records require FORMAT 3")
    for value, line_no in anim_values:
        instance = parse_anim_line(
            value,
            line_no,
            base_dir=base_dir,
            source=source,
            width=width,
            height=height,
        )
        if instance.name in seen_bobs:
            raise ScrError(f"line {line_no}: duplicate object name {instance.name!r}")
        seen_bobs.add(instance.name)
        anim_instances.append(instance)

    empty_instances: list[EmptyInstance] = []
    seen_empties: set[str] = set()
    if empty_values and format_version != FORMAT_3:
        raise ScrError("EMPTY records require FORMAT 3")
    if len(empty_values) > EMPTY_MGR_MAX:
        raise ScrError(
            f"EMPTY records are capped at {EMPTY_MGR_MAX} per screen "
            f"(got {len(empty_values)})"
        )
    for value, line_no in empty_values:
        instance = parse_empty_line(
            value,
            line_no,
            width=width,
            height=height,
        )
        if instance.name in seen_empties:
            raise ScrError(f"line {line_no}: duplicate EMPTY name {instance.name!r}")
        seen_empties.add(instance.name)
        empty_instances.append(instance)

    common = dict(
        name=name,
        mode=mode,
        format_version=format_version,
        dither=DEFAULT_DITHER,
        tileset_path=tileset_path,
        tileset_resolved=tileset_resolved,
        tile_size=tile_size,
        map_cells=map_cells,
        tileset_tile_count=tileset_tile_count,
        source_path=source,
        double_buffer=double_buffer,
        first=first,
        bob_instances=tuple(bob_instances),
        anim_instances=tuple(anim_instances),
        empty_instances=tuple(empty_instances),
    )

    if color_match:
        if "DITHER" in fields:
            raise ScrError(
                f"line {fields['DITHER'][1]}: DITHER applies only to BACKGROUND IMAGE"
            )
        return ScreenDoc(
            background_kind="color",
            color=parse_color_index(color_match.group(1), bg_line, mode),
            **common,
        )

    if image_match:
        rel = image_match.group(1)
        resolved = _resolve_asset(
            rel,
            base_dir=base_dir,
            source=source,
            line_no=bg_line,
            kind="BACKGROUND IMAGE",
        )
        return ScreenDoc(
            background_kind="image",
            image_path=rel,
            image_resolved=resolved,
            dither=dither,
            source_path=source,
            format_version=format_version,
            name=name,
            mode=mode,
            double_buffer=double_buffer,
            first=first,
            bob_instances=tuple(bob_instances),
            anim_instances=tuple(anim_instances),
            empty_instances=tuple(empty_instances),
        )

    raise ScrError(
        f"line {bg_line}: BACKGROUND must be COLOR <register-index> or IMAGE \"<path>\""
    )


def load_scr(path: Path) -> ScreenDoc:
    """Read and validate a `.scr` file."""
    scr_path = Path(path)
    if scr_path.suffix.lower() != ".scr":
        raise ScrError(f"expected a .scr file, got {scr_path.name}")
    try:
        text = scr_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ScrError(f"failed to read {scr_path}: {exc}") from exc
    if text.startswith("\ufeff"):
        raise ScrError(f"{scr_path}: UTF-8 BOM is not allowed")
    return parse_scr_text(text, scr_path)


def dump_scr(doc: ScreenDoc) -> str:
    """Serialize a validated screen document back to `.scr` text."""
    lines = [
        f"SCREEN {doc.name}",
        f"FORMAT {doc.format_version}",
        f"MODE {doc.mode}",
        f"FIRST {'yes' if doc.first else 'no'}",
    ]
    if doc.background_kind == "color":
        color = 0 if doc.color is None else doc.color
        lines.append(f"BACKGROUND COLOR {color}")
    else:
        path = doc.image_path or ""
        lines.append(f'BACKGROUND IMAGE "{path}"')
        if doc.dither != DEFAULT_DITHER:
            lines.append(f"DITHER {doc.dither}")
    if doc.format_version == FORMAT_3:
        lines.append(f"DOUBLEBUFFER {'yes' if doc.double_buffer else 'no'}")
        for instance in doc.bob_instances:
            lines.append(format_bob_line(instance))
        for instance in doc.anim_instances:
            lines.append(format_anim_line(instance))
        for instance in doc.empty_instances:
            lines.append(format_empty_line(instance))
    if doc.has_tiles:
        lines.append(f'TILESET "{doc.tileset_path}"')
        lines.append(f"TILE {doc.tile_size}")
        lines.append("MAP")
        assert doc.map_cells is not None
        for row in doc.map_cells:
            lines.append(" ".join(str(cell) for cell in row))
    lines.append("")
    return "\n".join(lines)


def default_output_path(scr_path: Path, doc: ScreenDoc) -> Path:
    """`build/screens/<name>.has` beside the `.scr` file."""
    return Path(scr_path).resolve().parent / "build" / "screens" / f"{doc.name}.has"


def codebehind_path(scr_path: Path) -> Path:
    """User-owned companion HAS next to the `.scr` (`mine_room.scr` → `mine_room.has`)."""
    return Path(scr_path).with_suffix(".has")


def ids_include_for_companion(scr_path: Path) -> str:
    """`#include` path from the companion HAS to generated `screen_ids.has`."""
    scr_path = Path(scr_path)
    if scr_path.parent.name == "assets":
        return "../build/screens/screen_ids.has"
    return "build/screens/screen_ids.has"


def codebehind_has(name: str, include_ids: str) -> str:
    """Return the user-owned init/action/destroy HAS for one screen."""
    if not _NAME_RE.match(name):
        raise ScrError(f"SCREEN name must be a HAS identifier (got {name!r})")
    show = f"scr_{name}_show"
    init = f"scr_{name}_init"
    action = f"scr_{name}_action"
    destroy = f"scr_{name}_destroy"
    lines = [
        f"// Code behind {name}.scr. Safe to edit.",
        "// init paints the .scr screen; add your own setup after that.",
        "// action runs once per frame while this screen is current.",
        "// destroy releases anything init created.",
        "",
        "#pragma lockreg(a5);",
        "",
        f'#include "{include_ids}";',
        "",
        f"extern func {show}() -> int;",
        "",
        f"public {init};",
        f"public {action};",
        f"public {destroy};",
        "",
        f"code scr_{name}_code:",
        "",
        f"    proc {init}() -> int",
        "    {",
        f"        return {show}();",
        "    }",
        "",
        f"    proc {action}() -> int",
        "    {",
        "        // TODO: keyboard, mouse, and other events for this screen.",
        f"        // Return 0 to stay. Return SCR_ID_{name} to switch screens.",
        "        return 0;",
        "    }",
        "",
        f"    proc {destroy}() -> int",
        "    {",
        "        return 0;",
        "    }",
        "",
    ]
    return "\n".join(lines)


def ensure_codebehind(scr_path: Path) -> Path:
    """Write the companion HAS only when it does not already exist."""
    scr_path = Path(scr_path)
    dest = codebehind_path(scr_path)
    if dest.is_file():
        return dest
    doc = load_scr(scr_path)
    dest.write_text(
        codebehind_has(doc.name, ids_include_for_companion(scr_path)),
        encoding="utf-8",
    )
    return dest


def collect_project_screens(project_root: Path) -> list:
    """Load unique `.scr` and `.sscr` documents, sorted by screen name."""
    try:
        from tools.sscr_export import load_sscr
    except ImportError:
        from sscr_export import load_sscr

    root = Path(project_root).resolve()
    paths = (
        sorted(root.glob("*.scr"))
        + sorted((root / "assets").glob("*.scr"))
        + sorted(root.glob("*.sscr"))
        + sorted((root / "assets").glob("*.sscr"))
    )
    docs: list = []
    seen: dict[str, Path] = {}
    stems: dict[str, Path] = {}
    for path in paths:
        doc = load_sscr(path) if path.suffix.lower() == ".sscr" else load_scr(path)
        if path.stem in stems:
            raise ScrError(
                f"duplicate screen file stem {path.stem!r}: {stems[path.stem]} and {path}"
            )
        if doc.name in seen:
            raise ScrError(
                f"duplicate screen name {doc.name!r}: {seen[doc.name]} and {path}"
            )
        stems[path.stem] = path
        seen[doc.name] = path
        docs.append(doc)
    docs.sort(key=lambda item: item.name)
    return docs


def export_screen_ids(docs: Sequence[ScreenDoc]) -> str:
    """Return generated HAS constants for screen ids. Ids start at 1."""
    lines = [
        "// Generated screen ids. Do not edit; regenerate with has-scr-export --dispatch.",
        "// HAS consts are file-local, so companions and the dispatcher include this file.",
        "",
    ]
    for index, doc in enumerate(docs, start=1):
        lines.append(f"const {doc.screen_id_const} = {index};")
    if docs:
        lines.append("")
    return "\n".join(lines)


def _start_screen(docs: Sequence):
    """Return the screen marked FIRST yes, or the first sorted name."""
    marked = [doc for doc in docs if getattr(doc, "first", False)]
    if len(marked) > 1:
        names = ", ".join(doc.name for doc in marked)
        raise ScrError(f"only one screen can be FIRST yes: {names}")
    if marked:
        return marked[0]
    return docs[0]


def export_dispatch(docs: Sequence[ScreenDoc]) -> str:
    """Return generated dispatcher HAS that maps ids onto init/action/destroy."""
    lines = [
        "// Generated screen dispatcher. Do not edit; regenerate with has-scr-export --dispatch.",
        "",
        "#pragma lockreg(a5);",
        "",
        '#include "screen_ids.has";',
        "",
    ]
    for doc in docs:
        lines.append(f"extern func {doc.init_proc}() -> int;")
        lines.append(f"extern func {doc.action_proc}() -> int;")
        lines.append(f"extern func {doc.destroy_proc}() -> int;")
        lines.append(f"extern func {doc.release_proc}() -> int;")
        if doc.has_anims:
            lines.append(f"extern func {doc.animate_proc}() -> int;")
    if docs:
        lines.append("")
    lines.extend(
        [
            "public ScreenDispatchFirst;",
            "public ScreenDispatchInit;",
            "public ScreenDispatchAction;",
            "public ScreenDispatchDestroy;",
            "",
            "code screen_dispatch:",
            "",
            "    proc ScreenDispatchFirst() -> int",
            "    {",
        ]
    )
    if docs:
        lines.append(f"        return {_start_screen(docs).screen_id_const};")
    else:
        lines.append("        return 0;")
    lines.extend(
        [
            "    }",
            "",
            "    proc ScreenDispatchInit(id: int) -> int",
            "    {",
        ]
    )
    if not docs:
        lines.extend(
            [
                "        if (id != 0) {",
                "            return -1;",
                "        }",
                "        return 0;",
            ]
        )
    else:
        for doc in docs:
            lines.extend(
                [
                    f"        if (id == {doc.screen_id_const}) {{",
                    f"            return {doc.init_proc}();",
                    "        }",
                ]
            )
        lines.append("        return -1;")
    lines.extend(
        [
            "    }",
            "",
            "    proc ScreenDispatchAction(id: int) -> int",
            "    {",
        ]
    )
    if not docs:
        lines.extend(
            [
                "        if (id != 0) {",
                "            return -1;",
                "        }",
                "        return 0;",
            ]
        )
    else:
        if any(doc.has_anims for doc in docs):
            lines.append("        var result: int;")
            lines.append("")
        for doc in docs:
            if doc.has_anims:
                lines.extend(
                    [
                        f"        if (id == {doc.screen_id_const}) {{",
                        f"            result = {doc.action_proc}();",
                        "            if (result != 0) {",
                        "                return result;",
                        "            }",
                        f"            return {doc.animate_proc}();",
                        "        }",
                    ]
                )
            else:
                lines.extend(
                    [
                        f"        if (id == {doc.screen_id_const}) {{",
                        f"            return {doc.action_proc}();",
                        "        }",
                    ]
                )
        lines.append("        return -1;")
    lines.extend(
        [
            "    }",
            "",
            "    proc ScreenDispatchDestroy(id: int) -> int",
            "    {",
        ]
    )
    if not docs:
        lines.extend(
            [
                "        if (id != 0) {",
                "            return -1;",
                "        }",
                "        return 0;",
            ]
        )
    else:
        lines.append("        var result: int;")
        lines.append("")
        for doc in docs:
            lines.extend(
                [
                    f"        if (id == {doc.screen_id_const}) {{",
                    f"            result = {doc.destroy_proc}();",
                    "            if (result < 0) {",
                    "                return result;",
                    "            }",
                    f"            return {doc.release_proc}();",
                    "        }",
                ]
            )
        lines.append("        return -1;")
    lines.extend(["    }", ""])
    return "\n".join(lines)


def write_dispatch(project_root: Path, output_path: Path) -> Path:
    """Write `screen_dispatch.has` and sibling `screen_ids.has`."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    docs = collect_project_screens(project_root)
    ids_path = output_path.parent / "screen_ids.has"
    ids_path.write_text(export_screen_ids(docs), encoding="utf-8")
    output_path.write_text(export_dispatch(docs), encoding="utf-8")
    return output_path


def _rel_to_output(path: Path, output_path: Path) -> str:
    rel = os.path.relpath(path, start=output_path.parent)
    return Path(rel).as_posix()


def _import_path_for_output(doc: ScreenDoc, output_path: Path) -> str:
    if doc.image_resolved is None:
        raise ScrError("image screen is missing a resolved path")
    return _rel_to_output(doc.image_resolved, output_path)


def _flat_map(cells: Sequence[Sequence[int]]) -> list[int]:
    flat: list[int] = []
    for row in cells:
        flat.extend(int(cell) for cell in row)
    return flat


def _project_root_for_doc(doc: ScreenDoc) -> Optional[Path]:
    if doc.source_path is None:
        return None
    parent = doc.source_path.parent
    if parent.name == "assets":
        return parent.parent
    return parent


def _parse_registry_imports(root: Path) -> list[tuple[str, str, str, str]]:
    path = root / "rozgefac_assets.has"
    if not path.is_file():
        return []
    entries: list[tuple[str, str, str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        match = _IMPORT_RE.match(raw)
        if not match:
            continue
        entries.append((match.group(1), match.group(2), match.group(3), match.group(4).strip()))
    return entries


def _option_value(options: str, name: str) -> Optional[str]:
    for token in options.split():
        if token.startswith(name + "="):
            return token.split("=", 1)[1].strip().strip('"')
    return None


def _normalize_label_part(value: str, fallback: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    if not value:
        value = fallback
    if value[0].isdigit():
        value = "_" + value
    return value


def atlas_frame_label(name: str, prefix: str) -> str:
    """Match `tools/texturepacker_atlas_importer._safe_label`."""
    candidate = name.replace("\\", "/")
    candidate = re.sub(r"\.[^./]+$", "", candidate)
    return f"{_normalize_label_part(prefix, 'atlas')}_{_normalize_label_part(candidate, 'sprite')}"


def _sprite_allowed(name: str, sprites_opt: Optional[str]) -> bool:
    if not sprites_opt:
        return True
    allowed = {part.strip() for part in re.split(r"[,+]", sprites_opt) if part.strip()}
    if not allowed:
        return True
    return name in allowed or Path(name).stem in allowed


def list_atlas_sprite_names(xml_path: Path) -> list[str]:
    """Return TexturePacker sprite names, skipping empty, zero-size, and duplicates."""
    if not xml_path.is_file():
        return []
    try:
        root = ET.parse(xml_path).getroot()
    except (ET.ParseError, OSError):
        return []
    names: list[str] = []
    seen: set[str] = set()
    for elem in root.findall("sprite"):
        name = (elem.get("n") or "").strip()
        if not name or name in seen:
            continue
        try:
            width = int(elem.get("w") or 0)
            height = int(elem.get("h") or 0)
        except ValueError:
            continue
        if width <= 0 or height <= 0:
            continue
        seen.add(name)
        names.append(name)
    return names


def list_catalog_prefabs(project_root: Path) -> list[str]:
    """Return unique prefab labels from linked bob and atlas imports."""
    labels: list[str] = []
    seen: set[str] = set()
    root = Path(project_root)
    for kind, rel, label, options in _parse_registry_imports(root):
        if kind == "bob":
            if label not in seen:
                labels.append(label)
                seen.add(label)
            continue
        if kind != "atlas":
            continue
        xml_path = (root / rel).resolve()
        sprites_opt = _option_value(options, "sprites")
        for sprite_name in list_atlas_sprite_names(xml_path):
            if not _sprite_allowed(sprite_name, sprites_opt):
                continue
            frame_label = atlas_frame_label(sprite_name, label)
            if frame_label not in seen:
                labels.append(frame_label)
                seen.add(frame_label)
    return labels


def export_bob_catalog(project_root: Path) -> str:
    """Return generated HAS that registers linked BOB prefabs by name."""
    prefabs = list_catalog_prefabs(project_root)
    lines = [
        "// Generated BOB prefab catalog. Do not edit; regenerate with has-scr-export --catalog.",
        "// Binds #import bob labels and atlas frame labels to their descriptors.",
        "",
        "#pragma lockreg(a5);",
        "",
        "extern func BobRegisterPrefab(name: ptr, descriptor: int) -> int;",
        "",
    ]
    for label in prefabs:
        lines.append(f"extern var {label}: int;")
    if prefabs:
        lines.append("")
    lines.extend(
        [
            "public BobCatalogRegister;",
            "",
            "code bob_catalog:",
            "    proc BobCatalogRegister() -> int {",
        ]
    )
    if not prefabs:
        lines.append("        return 0;")
    else:
        for label in prefabs:
            lines.append(f'        if (BobRegisterPrefab("{label}", &{label}) < 0) {{')
            lines.append("            return -1;")
            lines.append("        }")
        lines.append("        return 0;")
    lines.extend(["    }", ""])
    return "\n".join(lines)


def write_bob_catalog(project_root: Path, output_path: Path) -> Path:
    """Write `bob_catalog.has` for a project."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(export_bob_catalog(project_root), encoding="utf-8")
    return output_path


def _option_flag(options: str, name: str, default: bool) -> bool:
    for token in options.split():
        if token == name:
            return True
        if token.startswith(name + "="):
            value = token.split("=", 1)[1].strip().strip('"').lower()
            if value in {"1", "true", "yes", "on"}:
                return True
            if value in {"0", "false", "no", "off"}:
                return False
    return default


def prefab_palette_label(doc: ScreenDoc, instance: BobInstance) -> str:
    """Return the HAS palette label for one placed prefab."""
    root = _project_root_for_doc(doc)
    if root is not None:
        source = instance.source_resolved
        want_kind = "atlas" if instance.is_atlas else "bob"
        for kind, rel, label, options in _parse_registry_imports(root):
            if kind != want_kind:
                continue
            candidate = (root / rel).resolve()
            matched = (source is not None and candidate == source) or (
                Path(rel).name == Path(instance.source_path).name
            )
            if not matched:
                continue
            named = _option_value(options, "palette")
            if named:
                return named
            if kind == "bob":
                return f"{label}_palette"
            if _option_flag(options, "shared_palette", True):
                return f"{label}_palette"
            return f"{instance.prefab}_palette"
    if not instance.is_atlas:
        return f"{instance.prefab}_palette"
    # Default atlas imports share one palette named after the atlas label.
    # Without a registry, fall back to the frame palette symbol.
    return f"{instance.prefab}_palette"


def _sorted_bobs(doc: ScreenDoc) -> list[BobInstance]:
    indexed = list(enumerate(doc.bob_instances))
    indexed.sort(key=lambda item: (item[1].priority, item[0]))
    return [item[1] for item in indexed]


def _anim_first_bob(instance: AnimInstance) -> Optional[BobInstance]:
    clip = instance.clip
    if clip is None or not getattr(clip, "frames", ()):
        return None
    frame = clip.frames[0]
    return BobInstance(
        name=instance.name,
        prefab=frame.prefab,
        source_path=frame.source_path,
        source_resolved=frame.source_resolved,
        frame=frame.frame,
    )


def _object_palette_label(doc: ScreenDoc) -> Optional[str]:
    if doc.bob_instances:
        return prefab_palette_label(doc, doc.bob_instances[0])
    if doc.anim_instances:
        first = _anim_first_bob(doc.anim_instances[0])
        if first is not None:
            return prefab_palette_label(doc, first)
    return None


def _sorted_objects(doc: ScreenDoc) -> list[tuple[str, object]]:
    items: list[tuple[int, int, str, object]] = []
    index = 0
    for instance in doc.bob_instances:
        items.append((instance.priority, index, "bob", instance))
        index += 1
    for instance in doc.anim_instances:
        items.append((instance.priority, index, "anim", instance))
        index += 1
    items.sort(key=lambda item: (item[0], item[1]))
    return [(kind, obj) for _, _, kind, obj in items]


def _spot_assign_lines(handle_expr: str, instance: object) -> list[str]:
    kind = spot_kind_code(getattr(instance, "spot_kind", DEFAULT_SPOT))
    custom_x = int(getattr(instance, "spot_x", 0))
    custom_y = int(getattr(instance, "spot_y", 0))
    return [
        f"        spot_x = BobSpotX({handle_expr}, {kind}, {custom_x}, {custom_y});",
        f"        spot_y = BobSpotY({handle_expr}, {kind}, {custom_x}, {custom_y});",
    ]


def _emit_bob_paste(doc: ScreenDoc, lines: list[str]) -> None:
    for kind, instance in _sorted_objects(doc):
        if not instance.visible:
            continue
        mode = 0 if instance.opaque else 1
        if kind == "bob":
            handle = doc.bob_handle(instance)
            lines.extend(_spot_assign_lines(handle, instance))
            lines.append(
                f"        call PasteBobSpot({handle}, {instance.x}, {instance.y}, {mode}, spot_x, spot_y);"
            )
            continue
        lines.extend(
            [
                f'        obj_id = BobFind("{instance.name}");',
                "        obj_frame = BobHandle(obj_id);",
            ]
        )
        lines.extend(_spot_assign_lines("obj_frame", instance))
        lines.append(
            f"        call PasteBobSpot(obj_frame, {instance.x}, {instance.y}, {mode}, spot_x, spot_y);"
        )


def _empty_register_lines(doc: ScreenDoc) -> list[str]:
    """Register placed EMPTY rectangles after the backdrop is painted."""
    lines = [
        "        call EmptyMgrReset();",
    ]
    for instance in doc.empty_instances:
        active = 1 if instance.active else 0
        lines.append(
            f'        if (EmptyRegister("{instance.name}", {instance.x}, {instance.y}, '
            f"{instance.width}, {instance.height}, {active}) < 0) {{"
        )
        lines.append("            return -1;")
        lines.append("        }")
    return lines


def export_has(doc: ScreenDoc, output_path: Path) -> str:
    """Return generated HAS for one screen. The result contains no frame loop."""
    output_path = Path(output_path)
    lines = [
        f"// Generated from {doc.source_path.name if doc.source_path else doc.name + '.scr'}",
        "// Screen document export. Do not edit; regenerate with has-scr-export.",
        "// The game main module owns TakeSystem, the frame loop, and ReleaseSystem.",
        "",
        "#pragma lockreg(a5);",
        "",
    ]
    if doc.background_kind == "image":
        import_path = _import_path_for_output(doc, output_path)
        lines.append(
            f'#import image "{import_path}" as {doc.picture_label} '
            f"mode={doc.image_mode} dither={doc.dither};"
        )
        lines.append("")
    tile_palette_label = doc.palette_label
    tile_data_label = doc.tileset_label
    if doc.has_tiles:
        if doc.tileset_resolved is None or doc.tile_size is None or doc.map_cells is None:
            raise ScrError("tiled screen is missing tileset or map data")
        shared = registry_shared_tileset(doc)
        if shared is not None:
            tile_palette_label, tile_data_label = shared
            lines.append(f"extern var {tile_palette_label}: int;")
            lines.append(f"extern var {tile_data_label}: int;")
            lines.append("")
        else:
            tileset_rel = _rel_to_output(doc.tileset_resolved, output_path)
            if doc.tileset_resolved.suffix.lower() == ".xml":
                lines.append(
                    f'#import tileset "{tileset_rel}" as {doc.tileset_label} '
                    f"tile_w={doc.tile_size} tile_h={doc.tile_size} "
                    f"planes={TILESET_PLANES};"
                )
                tile_palette_label = f"{doc.tileset_label}_palette"
            else:
                lines.append(
                    f'#import palette "{tileset_rel}" as {doc.palette_label} '
                    f"colors={TILESET_COLORS} dither=none;"
                )
                lines.append(
                    f'#import tileset "{tileset_rel}" as {doc.tileset_label} '
                    f"tile_w={doc.tile_size} tile_h={doc.tile_size} planes={TILESET_PLANES} "
                    f"match_palette={doc.palette_label};"
                )
            lines.append("")
        flat = _flat_map(doc.map_cells)
        values = ", ".join(str(cell) for cell in flat)
        lines.extend(
            [
                f"data scr_{doc.name}_data:",
                f"    {doc.map_label}.w[{len(flat)}] = {{{values}}}",
                "",
            ]
        )

    if doc.has_objects:
        seen_extern: set[str] = set()
        if doc.has_tiles and registry_shared_tileset(doc) is not None:
            seen_extern.add(tile_palette_label)
            seen_extern.add(tile_data_label)
        for instance in doc.bob_instances:
            if instance.prefab not in seen_extern:
                lines.append(f"extern var {instance.prefab}: int;")
                seen_extern.add(instance.prefab)
            palette = prefab_palette_label(doc, instance)
            if palette not in seen_extern:
                lines.append(f"extern var {palette}: int;")
                seen_extern.add(palette)
        for instance in doc.anim_instances:
            clip = instance.clip
            if clip is None:
                raise ScrError(f"ANIM {instance.name} is missing a loaded clip")
            for frame in clip.frames:
                if frame.prefab not in seen_extern:
                    lines.append(f"extern var {frame.prefab}: int;")
                    seen_extern.add(frame.prefab)
                fake = BobInstance(
                    name=instance.name,
                    prefab=frame.prefab,
                    source_path=frame.source_path,
                    source_resolved=frame.source_resolved,
                    frame=frame.frame,
                )
                palette = prefab_palette_label(doc, fake)
                if palette not in seen_extern:
                    lines.append(f"extern var {palette}: int;")
                    seen_extern.add(palette)
        lines.append("")
        lines.append(f"bss scr_{doc.name}_bobs:")
        for instance in doc.bob_instances:
            handle = doc.bob_handle(instance)
            lines.append(f"    {handle}.l: 1")
        for instance in doc.anim_instances:
            handle = doc.anim_handle(instance)
            lines.append(f"    {handle}.l: 1")
        lines.append("")
        for instance in doc.bob_instances:
            lines.append(f"public {doc.bob_handle(instance)};")
        for instance in doc.anim_instances:
            lines.append(f"public {doc.anim_handle(instance)};")
        lines.append("")

    both = doc.double_buffer or doc.format_version != FORMAT_3
    color_proc = "ScrShowColor" if both else "ScrShowColorOnce"
    picture_proc = "ScrShowPicture" if both else "ScrShowPictureOnce"
    tiles_proc = "ScrShowTiles" if both else "ScrShowTilesOnce"

    lines.append("extern func ScrSetMode(mode: int) -> int;")
    if doc.background_kind == "color":
        lines.append(f"extern func {color_proc}(index: int) -> int;")
    else:
        lines.append(
            f"extern func {picture_proc}(pic: ptr, palette: ptr, color_count: int) -> int;"
        )
    if doc.has_tiles:
        lines.append(
            f"extern func {tiles_proc}(palette: ptr, color_count: int, tileset: ptr, "
            "map: ptr, tile: int, map_w: int, map_h: int, planes: int) -> int;"
        )
    if doc.has_objects:
        lines.extend(
            [
                "extern func LoadPalette(palette: ptr, count: int) -> int;",
                "extern func CreateBob(descriptor_ptr: int, save_background: int) -> int;",
                "extern func PasteBobSpot(handle: int, x: int, y: int, mode: int, spot_x: int, spot_y: int) -> void;",
                "extern func BobSpotX(handle: int, kind: int, custom_x: int, custom_y: int) -> int;",
                "extern func BobSpotY(handle: int, kind: int, custom_x: int, custom_y: int) -> int;",
                "extern func BobCatalogRegister() -> int;",
                "extern func BobRegister(name: ptr, handle: int, x: int, y: int, visible: int, priority: int, opaque: int) -> int;",
                "extern func BobFind(name: ptr) -> int;",
                "extern func BobSetSpot(id: int, kind: int, custom_x: int, custom_y: int) -> int;",
                "extern func BobMgrReset() -> int;",
            ]
        )
        if doc.has_anims:
            lines.extend(
                [
                    "extern func CreateBobAnimation(descriptor: int, delay: int, save_background: int) -> int;",
                    "extern func AddBobAnimationFrame(animation: int, descriptor: int, delay: int) -> int;",
                    "extern func PlayBobAnimation(animation: int, mode: int) -> int;",
                    "extern func BobRegisterAnim(name: ptr, animation: int, x: int, y: int, visible: int, priority: int, opaque: int) -> int;",
                    "extern func BobHandle(id: int) -> int;",
                    "extern func BobDrawVisible() -> int;",
                    "extern func BobAdvanceAnims() -> int;",
                    "extern func BobPasteVisible() -> int;",
                    "extern func BobEraseVisible(backdrop: ptr) -> int;",
                    "extern func BobRememberVisible() -> int;",
                    "extern func ScrCaptureBackdrop() -> int;",
                    "extern func ScrBackdrop() -> int;",
                ]
            )
        if doc.double_buffer or doc.has_anims:
            lines.append("extern func SwapScreen() -> int;")
    if doc.has_empties:
        lines.extend(
            [
                "extern func EmptyMgrReset() -> int;",
                "extern func EmptyRegister(name: ptr, x: int, y: int, w: int, h: int, active: int) -> int;",
            ]
        )
    lines.extend(
        [
            "",
            f"public {doc.show_proc};",
            f"public {doc.release_proc};",
        ]
    )
    if doc.has_anims:
        lines.append(f"public {doc.animate_proc};")
    lines.extend(
        [
            "",
            f"code scr_{doc.name}:",
            f"    proc {doc.show_proc}() -> int {{",
            f"        if (ScrSetMode({doc.gfx_mode}) < 0) {{",
            "            return -1;",
            "        }",
        ]
    )
    if (
        doc.has_objects
        and doc.background_kind == "color"
        and not doc.has_tiles
    ):
        palette = _object_palette_label(doc)
        if palette:
            lines.append(f"        call LoadPalette(&{palette}, {doc.color_count});")

    needs_tail = (
        doc.has_objects
        or doc.has_empties
        or (doc.format_version == FORMAT_3 and not doc.double_buffer)
    )
    if doc.has_tiles:
        color = 0 if doc.color is None else doc.color
        lines.extend(
            [
                f"        if ({color_proc}({color}) < 0) {{",
                "            return -1;",
                "        }",
            ]
        )
        tile_call = (
            f"{tiles_proc}(&{tile_palette_label}, {TILESET_COLORS}, "
            f"&{tile_data_label}, &{doc.map_label}, {doc.tile_size}, "
            f"{doc.map_width}, {doc.map_height}, {TILESET_PLANES})"
        )
        if needs_tail:
            lines.extend(
                [
                    f"        if ({tile_call} < 0) {{",
                    "            return -1;",
                    "        }",
                ]
            )
        else:
            lines.append(f"        return {tile_call};")
    elif doc.background_kind == "color":
        if needs_tail:
            lines.extend(
                [
                    f"        if ({color_proc}({doc.color}) < 0) {{",
                    "            return -1;",
                    "        }",
                ]
            )
        else:
            lines.append(f"        return {color_proc}({doc.color});")
    else:
        picture_call = (
            f"{picture_proc}(&{doc.picture_label}, "
            f"&{doc.picture_label}_palette, {doc.color_count})"
        )
        if needs_tail:
            lines.extend(
                [
                    f"        if ({picture_call} < 0) {{",
                    "            return -1;",
                    "        }",
                ]
            )
        else:
            lines.append(f"        return {picture_call};")

    if doc.has_objects:
        lines.append("        var obj_id: int;")
        lines.append("        var spot_x: int;")
        lines.append("        var spot_y: int;")
        if doc.has_anims:
            lines.append("        var obj_frame: int;")
        if doc.has_bobs:
            lines.extend(
                [
                    "        if (BobCatalogRegister() < 0) {",
                    "            return -1;",
                    "        }",
                ]
            )
        for instance in doc.bob_instances:
            handle = doc.bob_handle(instance)
            visible = 1 if instance.visible else 0
            opaque = 1 if instance.opaque else 0
            lines.extend(
                [
                    f"        {handle} = CreateBob(&{instance.prefab}, 0);",
                    f"        if ({handle} == -1) {{",
                    "            return -1;",
                    "        }",
                    f'        if (BobRegister("{instance.name}", {handle}, {instance.x}, {instance.y}, {visible}, {instance.priority}, {opaque}) < 0) {{',
                    "            return -1;",
                    "        }",
                    f'        obj_id = BobFind("{instance.name}");',
                    f"        if (BobSetSpot(obj_id, {spot_kind_code(instance.spot_kind)}, {instance.spot_x}, {instance.spot_y}) < 0) {{",
                    "            return -1;",
                    "        }",
                ]
            )
        for instance in doc.anim_instances:
            clip = instance.clip
            if clip is None or not clip.frames:
                raise ScrError(f"ANIM {instance.name} is missing frames")
            handle = doc.anim_handle(instance)
            first = clip.frames[0]
            visible = 1 if instance.visible else 0
            opaque = 1 if instance.opaque else 0
            lines.extend(
                [
                    f"        {handle} = CreateBobAnimation(&{first.prefab}, {clip.delay}, 0);",
                    f"        if ({handle} == -1) {{",
                    "            return -1;",
                    "        }",
                ]
            )
            for frame in clip.frames[1:]:
                lines.extend(
                    [
                        f"        if (AddBobAnimationFrame({handle}, &{frame.prefab}, {clip.delay}) < 0) {{",
                        "            return -1;",
                        "        }",
                    ]
                )
            lines.extend(
                [
                    f"        call PlayBobAnimation({handle}, {clip.play_mode});",
                    f'        if (BobRegisterAnim("{instance.name}", {handle}, {instance.x}, {instance.y}, {visible}, {instance.priority}, {opaque}) < 0) {{',
                    "            return -1;",
                    "        }",
                    f'        obj_id = BobFind("{instance.name}");',
                    f"        if (BobSetSpot(obj_id, {spot_kind_code(instance.spot_kind)}, {instance.spot_x}, {instance.spot_y}) < 0) {{",
                    "            return -1;",
                    "        }",
                ]
            )
        if doc.has_anims:
            lines.extend(
                [
                    "        if (ScrCaptureBackdrop() < 0) {",
                    "            return -1;",
                    "        }",
                ]
            )
        _emit_bob_paste(doc, lines)
        if doc.has_anims:
            lines.append("        call BobRememberVisible();")
        if doc.double_buffer:
            lines.append("        call SwapScreen();")
            _emit_bob_paste(doc, lines)
            if doc.has_anims:
                lines.append("        call BobRememberVisible();")
            lines.append("        call SwapScreen();")
        if doc.has_empties:
            lines.extend(_empty_register_lines(doc))
        lines.append("        return 0;")
    elif needs_tail:
        if doc.has_empties:
            lines.extend(_empty_register_lines(doc))
        lines.append("        return 0;")

    lines.extend(
        [
            "    }",
            "",
        ]
    )
    if doc.has_anims:
        lines.extend(
            [
                f"    proc {doc.animate_proc}() -> int {{",
            ]
        )
        if doc.double_buffer:
            lines.append("        call SwapScreen();")
        lines.extend(
            [
                "        call BobAdvanceAnims();",
                "        if (BobEraseVisible(ScrBackdrop()) < 0) {",
                "            return -1;",
                "        }",
                "        call BobPasteVisible();",
                "        return 0;",
                "    }",
                "",
            ]
        )
    lines.extend(
        [
            f"    proc {doc.release_proc}() -> int {{",
        ]
    )
    if doc.has_objects:
        lines.append("        call BobMgrReset();")
        for instance in doc.bob_instances:
            handle = doc.bob_handle(instance)
            lines.append(f"        {handle} = 0;")
        for instance in doc.anim_instances:
            handle = doc.anim_handle(instance)
            lines.append(f"        {handle} = 0;")
    if doc.has_empties:
        lines.append("        call EmptyMgrReset();")
    lines.extend(["        return 0;", "    }", ""])
    return "\n".join(lines)


def write_has(doc: ScreenDoc, output_path: Path) -> Path:
    """Write generated HAS, creating parent directories as needed."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(export_has(doc, output_path), encoding="utf-8")
    return output_path


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="has-scr-export",
        description="Validate a .scr screen document and export loopless HAS.",
    )
    parser.add_argument("screen", nargs="?", help="input .scr file")
    parser.add_argument(
        "-o",
        "--output",
        help="output .has path (default: <scr-dir>/build/screens/<name>.has)",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="validate the .scr file and do not write HAS",
    )
    parser.add_argument(
        "--codebehind-only",
        action="store_true",
        help="write the companion <name>.has if missing; do not export show HAS",
    )
    parser.add_argument(
        "--ensure-codebehind",
        action="store_true",
        help="write the companion <name>.has if missing, then export show HAS",
    )
    parser.add_argument(
        "--dispatch",
        action="store_true",
        help="write screen_dispatch.has and screen_ids.has for a project",
    )
    parser.add_argument(
        "--catalog",
        action="store_true",
        help="write bob_catalog.has from linked bob and atlas prefabs",
    )
    parser.add_argument(
        "--project-root",
        default=".",
        help="project root for --dispatch or --catalog (default: current directory)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    if args.catalog:
        root = Path(args.project_root)
        output = (
            Path(args.output)
            if args.output
            else root / "build" / "screens" / "bob_catalog.has"
        )
        try:
            write_bob_catalog(root, output)
        except ScrError as extra:
            print(f"{root}: {extra}", file=sys.stderr)
            return 1
        print(output)
        return 0

    if args.dispatch:
        root = Path(args.project_root)
        output = (
            Path(args.output)
            if args.output
            else root / "build" / "screens" / "screen_dispatch.has"
        )
        try:
            write_dispatch(root, output)
        except ScrError as exc:
            print(f"{root}: {exc}", file=sys.stderr)
            return 1
        print(output)
        return 0

    if not args.screen:
        print("has-scr-export: missing .scr file", file=sys.stderr)
        return 1

    scr_path = Path(args.screen)
    try:
        doc = load_scr(scr_path)
        if args.codebehind_only:
            companion = ensure_codebehind(scr_path)
            print(companion)
            return 0
        if args.validate:
            kind = "tiles" if doc.has_tiles else doc.background_kind
            extra = f", bobs={len(doc.bob_instances)}" if doc.has_bobs else ""
            if doc.has_anims:
                extra += f", anims={len(doc.anim_instances)}"
            if doc.has_empties:
                extra += f", empties={len(doc.empty_instances)}"
            print(f"{scr_path}: OK ({doc.name}, {doc.mode}, {kind}{extra})")
            return 0
        if args.ensure_codebehind:
            ensure_codebehind(scr_path)
        output = Path(args.output) if args.output else default_output_path(scr_path, doc)
        write_has(doc, output)
    except ScrError as exc:
        print(f"{scr_path}: {exc}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
