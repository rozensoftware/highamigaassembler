#!/usr/bin/env python3
"""Parse a HAS `.sscr` scrolling-screen document and export loopless HAS."""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import scr_export as scr  # noqa: E402


CHIP_RAM = 2 * 1024 * 1024
CHIP_HEADROOM = 256 * 1024
MAP_ROW_RE = re.compile(r"^[0-9]+(?:\s+[0-9]+)*$")
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(.*)$")


class SscrError(scr.ScrError):
    """Invalid `.sscr` document."""


@dataclass
class SscrDoc:
    """Validated scrolling-screen description."""

    name: str
    mode: str
    screens_w: int
    screens_h: int
    scroll: int
    color: int
    tileset_path: str
    tileset_resolved: Optional[Path]
    tile_size: int
    map_cells: tuple[tuple[int, ...], ...]
    tileset_tile_count: Optional[int] = None
    source_path: Optional[Path] = None
    double_buffer: bool = True
    first: bool = False
    bob_instances: tuple[scr.BobInstance, ...] = ()
    anim_instances: tuple[scr.AnimInstance, ...] = ()
    empty_instances: tuple[scr.EmptyInstance, ...] = ()
    format_version: int = 1
    background_kind: str = "color"

    @property
    def gfx_mode(self) -> int:
        return int(scr.MODES[self.mode]["gfx_mode"])

    @property
    def color_count(self) -> int:
        return int(scr.MODES[self.mode]["colors"])

    @property
    def planes(self) -> int:
        return 5 if self.mode == scr.MODE_LORES else 4

    @property
    def screen_width(self) -> int:
        return int(scr.MODES[self.mode]["width"])

    @property
    def screen_height(self) -> int:
        return int(scr.MODES[self.mode]["height"])

    @property
    def map_width(self) -> int:
        return self.screens_w * self.screen_width

    @property
    def map_height(self) -> int:
        return self.screens_h * self.screen_height

    @property
    def map_cols(self) -> int:
        return self.map_width // self.tile_size

    @property
    def map_rows(self) -> int:
        return self.map_height // self.tile_size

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
    def animate_proc(self) -> str:
        return f"scr_{self.name}_animate"

    @property
    def screen_id_const(self) -> str:
        return f"SCR_ID_{self.name}"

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
        return True

    @property
    def has_bobs(self) -> bool:
        return bool(self.bob_instances)

    @property
    def has_anims(self) -> bool:
        return True

    @property
    def has_empties(self) -> bool:
        return bool(self.empty_instances)

    @property
    def has_objects(self) -> bool:
        return bool(self.bob_instances) or bool(self.anim_instances)

    def bob_handle(self, instance: scr.BobInstance) -> str:
        return f"scr_{self.name}_bob_{instance.name}"

    def anim_handle(self, instance: scr.AnimInstance) -> str:
        return f"scr_{self.name}_anim_{instance.name}"


def chip_bytes(doc: SscrDoc) -> int:
    """Chip RAM used by the baked map, wide display buffers, and stock screens."""
    planes = doc.planes
    # Lores hides one 16 px word; hires hides two words and steps by 2 pixels.
    pad = 16 if doc.mode == scr.MODE_LORES else 32
    world = (doc.map_width + pad) * doc.map_height * planes // 8
    display = 2 * (doc.screen_width + pad + pad) * doc.screen_height * planes // 8
    stock = 2 * doc.screen_width * doc.screen_height * planes // 8
    return world + display + stock


def clamp_camera(
    cam_x: int, cam_y: int, map_w: int, map_h: int, view_w: int, view_h: int = 256
) -> tuple[int, int]:
    """Clamp a camera so the view stays inside the map."""
    max_x = map_w - view_w
    max_y = map_h - view_h
    if max_x < 0:
        max_x = 0
    if max_y < 0:
        max_y = 0
    if cam_x < 0:
        cam_x = 0
    if cam_y < 0:
        cam_y = 0
    if cam_x > max_x:
        cam_x = max_x
    if cam_y > max_y:
        cam_y = max_y
    return cam_x, cam_y


def center_on(
    x: int, y: int, map_w: int, map_h: int, view_w: int, view_h: int = 256
) -> tuple[int, int]:
    """Return the clamped camera that centers the view on a map pixel."""
    return clamp_camera(x - (view_w // 2), y - (view_h // 2), map_w, map_h, view_w, view_h)


def check_chip_budget(doc: SscrDoc) -> None:
    used = chip_bytes(doc)
    if used + CHIP_HEADROOM > CHIP_RAM:
        raise SscrError(
            f"scrolling map needs {used} chip bytes plus headroom; "
            f"Amiga 600 2 MB Chip RAM cannot hold this map"
        )


def empty_sscr_map(doc_mode: str, screens_w: int, screens_h: int, tile: int) -> tuple[tuple[int, ...], ...]:
    width = int(scr.MODES[doc_mode]["width"]) * screens_w
    height = int(scr.MODES[doc_mode]["height"]) * screens_h
    cols = width // tile
    rows = height // tile
    return tuple(tuple(0 for _ in range(cols)) for _ in range(rows))


def parse_sscr_text(text: str, source_path: Optional[Path] = None) -> SscrDoc:
    source = Path(source_path) if source_path is not None else None
    base_dir = source.parent if source is not None else Path(".")
    name = ""
    mode = ""
    screens_w = 0
    screens_h = 0
    scroll = 0
    color: Optional[int] = None
    tileset_path = ""
    tile_size = 0
    double_buffer = True
    first = False
    bobs: list[scr.BobInstance] = []
    anims: list[scr.AnimInstance] = []
    empties: list[scr.EmptyInstance] = []
    map_rows: list[tuple[int, ...]] = []
    in_map = False
    seen: set[str] = set()

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = scr._strip_comment(raw).strip()
        if not line:
            continue
        if in_map:
            if not MAP_ROW_RE.match(line):
                raise SscrError(f"line {line_no}: MAP rows must be integers")
            map_rows.append(tuple(int(part, 10) for part in line.split()))
            continue
        match = LINE_RE.match(line)
        if not match:
            raise SscrError(f"line {line_no}: cannot parse {line!r}")
        key = match.group(1).upper()
        value = match.group(2).strip()
        if key == "MAP":
            if value:
                raise SscrError(f"line {line_no}: MAP starts the tile grid")
            in_map = True
            continue
        if key in seen and key not in {"BOB", "ANIM", "EMPTY"}:
            raise SscrError(f"line {line_no}: duplicate {key}")
        seen.add(key)
        if key == "SSCR":
            if not NAME_RE.match(value):
                raise SscrError(f"line {line_no}: SSCR name must be a HAS identifier")
            name = value
        elif key == "FORMAT":
            if value != "1":
                raise SscrError(f"line {line_no}: FORMAT must be 1")
        elif key == "MODE":
            if value not in scr.MODES:
                raise SscrError(f"line {line_no}: MODE must be 320x256x32 or 640x256x16")
            mode = value
        elif key == "SCREENS":
            parts = value.split()
            if len(parts) != 2:
                raise SscrError(f"line {line_no}: SCREENS needs width and height")
            screens_w = int(parts[0], 10)
            screens_h = int(parts[1], 10)
            if screens_w < 1 or screens_w > 4 or screens_h < 1 or screens_h > 4:
                raise SscrError(f"line {line_no}: SCREENS values must be 1..4")
        elif key == "SCROLL":
            scroll = int(value, 10)
            if scroll < 1 or scroll > 8:
                raise SscrError(f"line {line_no}: SCROLL must be 1..8")
        elif key == "BACKGROUND":
            if not mode:
                raise SscrError(f"line {line_no}: MODE must come before BACKGROUND")
            color_match = scr._COLOR_RE.match(value)
            if not color_match:
                raise SscrError(f"line {line_no}: BACKGROUND must be COLOR <index>")
            color = scr.parse_color_index(color_match.group(1), line_no, mode)
        elif key == "TILESET":
            tileset_match = scr._TILESET_RE.match(value)
            if not tileset_match:
                raise SscrError(f'line {line_no}: TILESET must be "path"')
            tileset_path = tileset_match.group(1)
        elif key == "TILE":
            tile_size = int(value, 10)
            if tile_size not in scr.TILE_SIZES:
                raise SscrError(f"line {line_no}: TILE must be 16 or 32")
        elif key == "DOUBLEBUFFER":
            double_buffer = scr._parse_yes_no(value, line_no, "DOUBLEBUFFER")
        elif key == "FIRST":
            first = scr._parse_yes_no(value, line_no, "FIRST")
        elif key == "BOB":
            if not mode or not screens_w:
                raise SscrError(f"line {line_no}: BOB needs MODE and SCREENS first")
            width = int(scr.MODES[mode]["width"]) * screens_w
            height = int(scr.MODES[mode]["height"]) * screens_h
            bobs.append(
                scr.parse_bob_line(
                    value, line_no, base_dir=base_dir, source=source, width=width, height=height
                )
            )
        elif key == "ANIM":
            if not mode or not screens_w:
                raise SscrError(f"line {line_no}: ANIM needs MODE and SCREENS first")
            width = int(scr.MODES[mode]["width"]) * screens_w
            height = int(scr.MODES[mode]["height"]) * screens_h
            anims.append(
                scr.parse_anim_line(
                    value, line_no, base_dir=base_dir, source=source, width=width, height=height
                )
            )
        elif key == "EMPTY":
            if not mode or not screens_w:
                raise SscrError(f"line {line_no}: EMPTY needs MODE and SCREENS first")
            width = int(scr.MODES[mode]["width"]) * screens_w
            height = int(scr.MODES[mode]["height"]) * screens_h
            empties.append(
                scr.parse_empty_line(
                    value, line_no, base_dir=base_dir, source=source, width=width, height=height
                )
            )
        else:
            raise SscrError(f"line {line_no}: unknown key {key}")

    if not name or not mode or color is None or not tileset_path or not tile_size:
        raise SscrError("SSCR, MODE, SCREENS, SCROLL, BACKGROUND, TILESET, and TILE are required")
    if not screens_w or not scroll:
        raise SscrError("SCREENS and SCROLL are required")
    if not map_rows:
        raise SscrError("MAP is required")

    cols = (int(scr.MODES[mode]["width"]) * screens_w) // tile_size
    rows = (int(scr.MODES[mode]["height"]) * screens_h) // tile_size
    if len(map_rows) != rows or any(len(row) != cols for row in map_rows):
        raise SscrError(f"MAP must be {cols}x{rows} cells")

    tileset_resolved = scr._resolve_tileset(
        tileset_path, base_dir=base_dir, source=source, line_no=0
    )
    tile_count = None
    if source is not None:
        tile_count = scr._tileset_tile_count(tileset_resolved, tile_size, line_no=0)
        for row in map_rows:
            for cell in row:
                if cell < 0 or (tile_count is not None and cell > tile_count):
                    raise SscrError(f"MAP cell {cell} is outside the tileset")

    names = [item.name for item in bobs] + [item.name for item in anims]
    if len(names) != len(set(names)):
        raise SscrError("BOB and ANIM names must be unique")
    empty_names = [item.name for item in empties]
    if len(empty_names) != len(set(empty_names)):
        raise SscrError("EMPTY names must be unique")
    if len(empties) > 32:
        raise SscrError("a scrolling screen may place at most 32 EMPTY records")

    doc = SscrDoc(
        name=name,
        mode=mode,
        screens_w=screens_w,
        screens_h=screens_h,
        scroll=scroll,
        color=color,
        tileset_path=tileset_path,
        tileset_resolved=tileset_resolved,
        tile_size=tile_size,
        map_cells=tuple(map_rows),
        tileset_tile_count=tile_count,
        source_path=source,
        double_buffer=double_buffer,
        first=first,
        bob_instances=tuple(bobs),
        anim_instances=tuple(anims),
        empty_instances=tuple(empties),
    )
    check_chip_budget(doc)
    return doc


def load_sscr(path: Path) -> SscrDoc:
    path = Path(path)
    return parse_sscr_text(path.read_text(encoding="utf-8"), path)


def dump_sscr(doc: SscrDoc) -> str:
    lines = [
        f"SSCR {doc.name}",
        "FORMAT 1",
        f"MODE {doc.mode}",
        f"FIRST {'yes' if doc.first else 'no'}",
        f"SCREENS {doc.screens_w} {doc.screens_h}",
        f"SCROLL {doc.scroll}",
        f"BACKGROUND COLOR {doc.color}",
        f'TILESET "{doc.tileset_path}"',
        f"TILE {doc.tile_size}",
        f"DOUBLEBUFFER {'yes' if doc.double_buffer else 'no'}",
    ]
    for instance in doc.bob_instances:
        lines.append(scr.format_bob_line(instance))
    for instance in doc.anim_instances:
        lines.append(scr.format_anim_line(instance))
    for instance in doc.empty_instances:
        lines.append(scr.format_empty_line(instance))
    lines.append("MAP")
    for row in doc.map_cells:
        lines.append(" ".join(str(cell) for cell in row))
    lines.append("")
    return "\n".join(lines)


def default_sscr_text(name: str, mode: str = scr.MODE_LORES) -> str:
    tile = 16
    rows = empty_sscr_map(mode, 1, 1, tile)
    lines = [
        f"SSCR {name}",
        "FORMAT 1",
        f"MODE {mode}",
        "FIRST no",
        "SCREENS 1 1",
        "SCROLL 1",
        "BACKGROUND COLOR 0",
        'TILESET "assets/tiles.png"',
        f"TILE {tile}",
        "DOUBLEBUFFER yes",
        "MAP",
    ]
    for row in rows:
        lines.append(" ".join(str(cell) for cell in row))
    lines.append("")
    return "\n".join(lines)


def _rel_to_output(path: Path, output_path: Path) -> str:
    return Path(os.path.relpath(path, start=output_path.parent)).as_posix()


def export_sscr_has(doc: SscrDoc, output_path: Path) -> str:
    output_path = Path(output_path)
    lines = [
        f"// Generated from {doc.source_path.name if doc.source_path else doc.name + '.sscr'}",
        "// Scrolling-screen export. Do not edit; regenerate with has-sscr-export.",
        "",
        "#pragma lockreg(a5);",
        "",
    ]
    shared = scr.registry_shared_tileset(doc)  # type: ignore[arg-type]
    palette_label = doc.palette_label
    tileset_label = doc.tileset_label
    if doc.tileset_resolved is None:
        raise SscrError("scrolling screen is missing a tileset")
    if shared is not None:
        palette_label, tileset_label = shared
        lines.append(f"extern var {palette_label}: int;")
        lines.append(f"extern var {tileset_label}: int;")
        lines.append("")
    else:
        tileset_rel = _rel_to_output(doc.tileset_resolved, output_path)
        planes = doc.planes
        colors = doc.color_count
        if doc.tileset_resolved.suffix.lower() == ".xml":
            lines.append(
                f'#import tileset "{tileset_rel}" as {doc.tileset_label} '
                f"tile_w={doc.tile_size} tile_h={doc.tile_size} planes={planes};"
            )
            palette_label = f"{doc.tileset_label}_palette"
        else:
            lines.append(
                f'#import palette "{tileset_rel}" as {doc.palette_label} '
                f"colors={colors} dither=none;"
            )
            lines.append(
                f'#import tileset "{tileset_rel}" as {doc.tileset_label} '
                f"tile_w={doc.tile_size} tile_h={doc.tile_size} planes={planes} "
                f"match_palette={doc.palette_label};"
            )
        lines.append("")

    flat = [cell for row in doc.map_cells for cell in row]
    values = ", ".join(str(cell) for cell in flat)
    lines.extend(
        [
            f"data scr_{doc.name}_data:",
            f"    {doc.map_label}.w[{len(flat)}] = {{{values}}}",
            "",
        ]
    )

    if doc.has_objects:
        seen: set[str] = set()
        for instance in doc.bob_instances:
            if instance.prefab not in seen:
                lines.append(f"extern var {instance.prefab}: int;")
                seen.add(instance.prefab)
            palette = scr.prefab_palette_label(doc, instance)  # type: ignore[arg-type]
            if palette not in seen:
                lines.append(f"extern var {palette}: int;")
                seen.add(palette)
        for instance in doc.anim_instances:
            clip = instance.clip
            if clip is None:
                raise SscrError(f"ANIM {instance.name} is missing a loaded clip")
            for frame in clip.frames:
                if frame.prefab not in seen:
                    lines.append(f"extern var {frame.prefab}: int;")
                    seen.add(frame.prefab)
        lines.append("")
        lines.append(f"bss scr_{doc.name}_bobs:")
        for instance in doc.bob_instances:
            lines.append(f"    {doc.bob_handle(instance)}.l: 1")
        for instance in doc.anim_instances:
            lines.append(f"    {doc.anim_handle(instance)}.l: 1")
        lines.append("")

    lines.extend(
        [
            "extern func SscrShow(mode: int, color: int, palette: ptr, colors: int, tileset: ptr, map: word*, tile: int, cols: int, rows: int, planes: int, screens_w: int, screens_h: int, speed: int, doublebuf: int) -> int;",
            "extern func SscrPresent() -> int;",
            "extern func SscrRelease() -> int;",
            "extern func BobMgrReset() -> int;",
        ]
    )
    if doc.has_objects:
        lines.append("extern func BobCatalogRegister() -> int;")
    if doc.has_objects:
        lines.extend(
            [
                "extern func CreateBob(descriptor_ptr: int, save_background: int) -> int;",
                "extern func BobRegister(name: ptr, handle: int, x: int, y: int, visible: int, priority: int, opaque: int) -> int;",
                "extern func BobFind(name: ptr) -> int;",
                "extern func BobSetSpot(id: int, kind: int, custom_x: int, custom_y: int) -> int;",
            ]
        )
    if doc.anim_instances:
        lines.extend(
            [
                "extern func CreateBobAnimation(descriptor: int, delay: int, save_background: int) -> int;",
                "extern func AddBobAnimationFrame(animation: int, descriptor: int, delay: int) -> int;",
                "extern func PlayBobAnimation(animation: int, mode: int) -> int;",
                "extern func BobRegisterAnim(name: ptr, animation: int, x: int, y: int, visible: int, priority: int, opaque: int) -> int;",
            ]
        )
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
            f"public {doc.animate_proc};",
            "",
            f"code scr_{doc.name}_screen:",
            "",
            f"    proc {doc.show_proc}() -> int",
            "    {",
            "        var result: int;",
        ]
    )
    if doc.has_objects:
        lines.append("        var obj_id: int;")
    double_flag = 1 if doc.double_buffer else 0
    lines.extend(
        [
            f"        result = SscrShow({doc.gfx_mode}, {doc.color}, &{palette_label}, {doc.color_count}, &{tileset_label}, &{doc.map_label}, {doc.tile_size}, {doc.map_cols}, {doc.map_rows}, {doc.planes}, {doc.screens_w}, {doc.screens_h}, {doc.scroll}, {double_flag});",
            "        if (result < 0) {",
            "            return -1;",
            "        }",
        ]
    )
    if doc.has_objects:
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
                f"        if (BobSetSpot(obj_id, {scr.spot_kind_code(instance.spot_kind)}, {instance.spot_x}, {instance.spot_y}) < 0) {{",
                "            return -1;",
                "        }",
            ]
        )
    for instance in doc.anim_instances:
        clip = instance.clip
        if clip is None or not clip.frames:
            raise SscrError(f"ANIM {instance.name} is missing frames")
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
            lines.append(
                f"        if (AddBobAnimationFrame({handle}, &{frame.prefab}, {clip.delay}) < 0) {{"
            )
            lines.append("            return -1;")
            lines.append("        }")
        lines.extend(
            [
                f"        call PlayBobAnimation({handle}, {clip.play_mode});",
                f'        if (BobRegisterAnim("{instance.name}", {handle}, {instance.x}, {instance.y}, {visible}, {instance.priority}, {opaque}) < 0) {{',
                "            return -1;",
                "        }",
                f'        obj_id = BobFind("{instance.name}");',
                f"        if (BobSetSpot(obj_id, {scr.spot_kind_code(instance.spot_kind)}, {instance.spot_x}, {instance.spot_y}) < 0) {{",
                "            return -1;",
                "        }",
            ]
        )
    if doc.has_empties:
        lines.append("        call EmptyMgrReset();")
        for instance in doc.empty_instances:
            active = 1 if instance.active else 0
            lines.append(
                f'        if (EmptyRegister("{instance.name}", {instance.x}, {instance.y}, '
                f"{instance.width}, {instance.height}, {active}) < 0) {{"
            )
            lines.append("            return -1;")
            lines.append("        }")
    lines.append("        if (SscrPresent() < 0) {")
    lines.append("            return -1;")
    lines.append("        }")
    if doc.double_buffer:
        # Present swaps onto the hidden buffer, so present twice to fill both.
        lines.append("        return SscrPresent();")
    else:
        lines.append("        return 0;")
    lines.append("    }")
    lines.append(_release_and_animate(doc))
    return "\n".join(lines)


def _release_and_animate(doc: SscrDoc) -> str:
    lines = [
        "",
        f"    proc {doc.release_proc}() -> int",
        "    {",
        "        call BobMgrReset();",
    ]
    if doc.has_empties:
        lines.append("        call EmptyMgrReset();")
    lines.extend(
        [
            "        return SscrRelease();",
            "    }",
            "",
            f"    proc {doc.animate_proc}() -> int",
            "    {",
            "        return SscrPresent();",
            "    }",
            "",
        ]
    )
    return "\n".join(lines)


def write_sscr_has(doc: SscrDoc, output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(export_sscr_has(doc, output_path), encoding="utf-8")
    return output_path


def codebehind_has(name: str, include_ids: str) -> str:
    return (
        scr.codebehind_has(name, include_ids)
        .replace("paints the .scr screen", "shows the .sscr map")
        .replace(".scr", ".sscr")
    )


def ensure_codebehind(sscr_path: Path) -> Path:
    sscr_path = Path(sscr_path)
    dest = sscr_path.with_suffix(".has")
    if dest.is_file():
        return dest
    doc = load_sscr(sscr_path)
    dest.write_text(
        codebehind_has(doc.name, scr.ids_include_for_companion(sscr_path)),
        encoding="utf-8",
    )
    return dest


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="has-sscr-export")
    parser.add_argument("screen", nargs="?", help="input .sscr file")
    parser.add_argument("-o", "--output")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--codebehind-only", action="store_true")
    parser.add_argument("--ensure-codebehind", action="store_true")
    args = parser.parse_args(argv)
    if not args.screen:
        parser.error("an .sscr path is required")
    path = Path(args.screen)
    try:
        if args.codebehind_only:
            print(ensure_codebehind(path))
            return 0
        doc = load_sscr(path)
        if args.validate:
            return 0
        if args.ensure_codebehind:
            ensure_codebehind(path)
        output = Path(args.output) if args.output else path.parent / "build" / "screens" / f"{path.stem}.has"
        write_sscr_has(doc, output)
        print(output)
        return 0
    except scr.ScrError as exc:
        print(f"{path}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
