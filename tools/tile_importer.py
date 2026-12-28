#!/usr/bin/env python3
"""
Tile Importer for Amiga Tilemap Graphics

Converts PNG tile strips or tile grids to interleaved 5-plane format for use with
tile-based rendering. The tileset is stored in row-interleaved format (for each
pixel row: plane0, plane1, plane2, plane3, plane4).
"""
from pathlib import Path
import importlib.util
import os
from typing import Optional
import re
try:
    from PIL import Image
except Exception:
    Image = None

# Import quantization helpers from bob_importer / amiga_palette
import sys
import importlib.util
spec = importlib.util.spec_from_file_location("bob_importer", Path(__file__).parent / "bob_importer.py")
bob_importer = importlib.util.module_from_spec(spec)
sys.modules["bob_importer"] = bob_importer
spec.loader.exec_module(bob_importer)
quantize_image = bob_importer.quantize_image

_spec_pal = importlib.util.spec_from_file_location(
    "amiga_palette", Path(__file__).parent / "amiga_palette.py"
)
amiga_palette = importlib.util.module_from_spec(_spec_pal)
sys.modules["amiga_palette"] = amiga_palette
_spec_pal.loader.exec_module(amiga_palette)
convert_image = amiga_palette.convert_image


def _ensure_dir(p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)


def _rgb4_word_to_tuple(rgb4_word: int):
    """Convert 12-bit Amiga RGB4 word ($RGB) to a (r,g,b) tuple in 0..15."""
    r = (rgb4_word >> 8) & 0xF
    g = (rgb4_word >> 4) & 0xF
    b = rgb4_word & 0xF
    return (r, g, b)


def _parse_first_palette_from_asm(asm_path: str, palette_label: Optional[str] = None):
    """
    Parse first *_palette block from an assembler include.

    Expected format:
      label_palette:
          DC.W $RGB ; color N
          ...
    """
    p = Path(asm_path)
    if not p.exists():
        raise FileNotFoundError(asm_path)

    text = p.read_text(encoding='utf-8')

    if palette_label:
        wanted = palette_label[:-1] if palette_label.endswith(':') else palette_label
        pattern = rf'^({re.escape(wanted)}):\s*$'
        palette_label_match = re.search(pattern, text, flags=re.MULTILINE)
        if not palette_label_match:
            raise ValueError(f"Palette label '{wanted}' not found in {asm_path}")
    else:
        palette_label_match = re.search(r'^([A-Za-z_][A-Za-z0-9_]*_palette):\s*$', text, flags=re.MULTILINE)
    if not palette_label_match:
        raise ValueError(f"No *_palette label found in {asm_path}")

    start = palette_label_match.end()
    following = text[start:]

    values = []
    for line in following.splitlines():
        m = re.match(r'\s*DC\.W\s+\$([0-9A-Fa-f]{1,3})\b', line)
        if m:
            values.append(int(m.group(1), 16) & 0xFFF)
            continue
        if values:
            break
        if line.strip() == '':
            continue
        # Skip comment-only lines before first DC.W.
        if line.lstrip().startswith(';'):
            continue
        # Any other content before palette values means malformed block.
        raise ValueError(f"Palette label found in {asm_path}, but no DC.W palette values followed")

    if not values:
        raise ValueError(f"No palette DC.W values found in {asm_path}")

    return values


def _build_palette_index_remap(
    src_rgb4_words,
    dst_rgb4_words,
    strict_exact_match: bool = False,
    used_src_indices=None,
    reserve_transparent_index0: bool = True,
):
    """
    Build index remap table from source palette indices to destination palette indices.

    Strategy:
    - Source index 0 always maps to destination index 0 (cookie-key / transparent).
    - Prefer exact RGB4 word matches for other source indices.
    - When reserve_transparent_index0 (default, used by match_palette=), never map a
      non-zero source index onto dest index 0: exact matches skip slot 0, and
      nearest-colour search runs over dest indices 1..n-1 only (same policy as
      texturepacker_atlas_importer.quantize_sprite_with_palette). This stops
      near-black opaque pixels becoming transparent under cookie-cut blits.
    - For missing colors, either:
        - strict mode: raise ValueError (used source indices only), or
        - non-strict mode: fall back to nearest RGB4 color (Manhattan distance in 4-bit RGB).
    """
    if not dst_rgb4_words:
        raise ValueError("Destination palette is empty")

    dst_by_word = {}
    for i, w in enumerate(dst_rgb4_words):
        dst_by_word.setdefault(w, []).append(i)

    remap = []
    missing_exact = []
    used_set = set(used_src_indices) if used_src_indices is not None else None
    for src_idx, src_word in enumerate(src_rgb4_words):
        # Cookie-key / transparent source index stays transparent.
        if src_idx == 0:
            remap.append(0)
            continue

        exact_candidates = dst_by_word.get(src_word)
        if exact_candidates:
            if reserve_transparent_index0:
                usable = [i for i in exact_candidates if i != 0]
            else:
                usable = exact_candidates
            if usable:
                remap.append(usable[0])
                continue
            # Colour exists only as dest[0]; do not punch opaque pixels to transparent.
            # Fall through to strict / nearest among non-reserved slots.

        if strict_exact_match and (used_set is None or src_idx in used_set):
            missing_exact.append((src_idx, src_word))
            remap.append(0)
            continue

        sr, sg, sb = _rgb4_word_to_tuple(src_word)
        start = 1 if reserve_transparent_index0 and len(dst_rgb4_words) > 1 else 0
        best_idx = start
        best_dist = 1_000_000
        for dst_idx in range(start, len(dst_rgb4_words)):
            dst_word = dst_rgb4_words[dst_idx]
            dr, dg, db = _rgb4_word_to_tuple(dst_word)
            dist = abs(sr - dr) + abs(sg - dg) + abs(sb - db)
            if dist < best_dist:
                best_dist = dist
                best_idx = dst_idx
        remap.append(best_idx)

    if missing_exact:
        missing_desc = ', '.join([f"idx {idx}=$${word:03X}".replace('$$', '$') for idx, word in missing_exact])
        raise ValueError(
            "Strict palette match failed: source colors used by tiles are missing in target palette: "
            f"{missing_desc}"
        )

    return remap


def _remap_indices_by_row(indices_by_row, remap):
    """Apply palette index remap to quantized image rows."""
    max_idx = len(remap) - 1
    remapped = []
    for row in indices_by_row:
        new_row = []
        for idx in row:
            if idx < 0:
                new_row.append(0)
            elif idx > max_idx:
                new_row.append(remap[max_idx])
            else:
                new_row.append(remap[idx])
        remapped.append(new_row)
    return remapped


def export_tileset_asm(
    png_path: str,
    out_label: str,
    tile_width: int = 8,
    tile_height: int = 8,
    planes: int = 5,
    use_dither: bool = False,
    match_bob_palette_from_asm: Optional[str] = None,
    match_bob_palette_label: Optional[str] = None,
    strict_palette_match: bool = False,
    omit_palette: bool = False,
) -> str:
    """
    Export PNG tile strip or grid to tile-by-tile row-interleaved format.
    
    Format:
    - Each tile is tile_width x tile_height pixels
    - Tiles are arranged in row-major order in the source image
    - Output format: for each tile, for each row (y=0..tile_height-1):
        - plane0_byte, plane1_byte, plane2_byte, plane3_byte, plane4_byte (interleaved)
    
    Parameters:
        png_path: Path to source PNG image
        out_label: Label for assembly output
        tile_width: Width of each tile in pixels (must be 8, 16, or 32)
        tile_height: Height of each tile in pixels (must be 8, 16, or 32)
        planes: Number of bitplanes (default 5 for 32 colors)
        use_dither: Enable dithering during quantization
    
    Returns:
        Assembly code as string
    """
    if Image is None:
        raise RuntimeError('Pillow is required for tile importing (pip install pillow)')
    
    if tile_width not in (8, 16, 32):
        raise ValueError(f"tile_width must be 8, 16, or 32, got {tile_width}")
    if tile_height not in (8, 16, 32):
        raise ValueError(f"tile_height must be 8, 16, or 32, got {tile_height}")

    if strict_palette_match and not match_bob_palette_from_asm:
        raise ValueError("--strict-palette-match requires --match-bob-palette")

    max_colors = 2 ** planes
    dither_name = 'fs' if use_dither else 'none'

    if match_bob_palette_from_asm:
        # Map straight onto the shared Amiga palette. Mode-P sheets without tRNS
        # treat index 0 as cookie (see amiga_palette.convert_image); RGBA with
        # alpha uses transparent; opaque RGB/RGBA ground sheets use backdrop.
        dst_rgb4_words = _parse_first_palette_from_asm(
            match_bob_palette_from_asm,
            palette_label=match_bob_palette_label,
        )
        src_img = Image.open(png_path)
        src_mode = (getattr(src_img, 'mode', '') or '').upper()
        rgba_probe = src_img.convert('RGBA')
        has_alpha = any(a < 128 for (_, _, _, a) in bob_importer.flatten_image_pixels(rgba_probe))
        if src_mode == 'P' or has_alpha:
            index0_mode = 'transparent'
        else:
            index0_mode = 'backdrop'

        conv = convert_image(
            src_img,
            colors=max_colors,
            dither=dither_name,
            index0=index0_mode,
            match_palette_words=dst_rgb4_words,
        )
        img_w, img_h = conv['width'], conv['height']
        indices_by_row = conv['indices_by_row']
        final_palette = conv['palette_rgb8']

        if strict_palette_match:
            # convert_image nearest-maps; strict mode still validates that every
            # colour produced by a plane-budget quantize exists exactly in dest.
            quant = quantize_image(png_path, planes=planes, use_dither=use_dither)
            fp = quant['final_palette']
            src_words_check = []
            for i in range(min(max_colors, len(fp) // 3)):
                r = int(round(fp[i * 3] / 17.0))
                g = int(round(fp[i * 3 + 1] / 17.0))
                b = int(round(fp[i * 3 + 2] / 17.0))
                src_words_check.append((r << 8) | (g << 4) | b)
            used_from_quant = {
                idx for row in quant['indices_by_row'] for idx in row if idx >= 0
            }
            _build_palette_index_remap(
                src_words_check,
                dst_rgb4_words,
                strict_exact_match=True,
                used_src_indices=used_from_quant,
            )
    else:
        # Quantize the entire image (private tileset palette)
        quant = quantize_image(png_path, planes=planes, use_dither=use_dither)
        img_w, img_h = quant['width'], quant['height']
        indices_by_row = quant['indices_by_row']
        final_palette = quant['final_palette']
        max_colors = quant.get('max_colors', 2 ** planes)
    
    if img_w % tile_width != 0:
        raise ValueError(f"Image width {img_w} must be multiple of tile_width {tile_width}")

    if img_h % tile_height != 0:
        raise ValueError(f"Image height {img_h} must be multiple of tile_height {tile_height}")
    
    num_tiles_x = img_w // tile_width
    num_tiles_y = img_h // tile_height
    num_tiles = num_tiles_x * num_tiles_y
    
    lines = []
    lines.append(f"; Auto-generated tileset include")
    lines.append(f"; Tileset data generated from {Path(png_path).name}")
    lines.append(f"; Tile-by-tile row-interleaved format: {planes} bitplanes, tile size={tile_width}x{tile_height}, {num_tiles_x}x{num_tiles_y} tiles")
    lines.append(f"; Layout: For each tile, for each row (y=0..{tile_height-1}): plane0, plane1, ..., plane{planes-1} bytes")
    lines.append(f"\tSECTION tileset,DATA_C")
    lines.append(f"\tCNOP\t0,4")
    lines.append(f"\tXDEF\t{out_label}")
    
    # Generate tileset data
    lines.append(f"{out_label}:")
    
    # Process each tile in row-major order
    for tile_row in range(num_tiles_y):
        tile_y_start = tile_row * tile_height
        for tile_col in range(num_tiles_x):
            tile_idx = tile_row * num_tiles_x + tile_col
            tile_x_start = tile_col * tile_width

            lines.append(f"\t; Tile {tile_idx} ({tile_col},{tile_row})")

            # Process each row of the tile
            for row in range(tile_height):
                # Get pixel indices for this row
                source_row = indices_by_row[tile_y_start + row]
                row_indices = source_row[tile_x_start:tile_x_start + tile_width]

                # Convert to planar format (interleaved by plane for this row)
                for plane_idx in range(planes):
                    # Pack bits for this plane (8 → DC.B, 16 → DC.W, 32 → DC.L)
                    bit_count = tile_width
                    packed = 0
                    for bit_pos in range(bit_count):
                        if bit_pos < len(row_indices):
                            idx = row_indices[bit_pos]
                            bit = (idx >> plane_idx) & 1
                            packed = (packed << 1) | bit
                        else:
                            packed = packed << 1
                    if tile_width == 8:
                        lines.append(
                            f"\tDC.B\t${packed:02X}\t; tile={tile_idx} y={row} plane={plane_idx}"
                        )
                    elif tile_width == 16:
                        lines.append(
                            f"\tDC.W\t${packed:04X}\t; tile={tile_idx} y={row} plane={plane_idx}"
                        )
                    else:  # tile_width == 32
                        lines.append(
                            f"\tDC.L\t${packed:08X}\t; tile={tile_idx} y={row} plane={plane_idx}"
                        )
    
    # Palette: omit when remapped onto an external BOB/atlas palette (LoadPalette
    # should use that shared block). Otherwise emit a private palette copy.
    if not omit_palette:
        palette_label = f"{out_label}_palette"
        lines.append(f"\n{palette_label}:")
        if match_bob_palette_from_asm:
            dst_words = _parse_first_palette_from_asm(
                match_bob_palette_from_asm,
                palette_label=match_bob_palette_label,
            )
            for i, word in enumerate(dst_words[:max_colors]):
                lines.append(f"\tDC.W\t${int(word) & 0xFFF:03X}\t; color {i} (matched)")
        else:
            for i in range(0, min(max_colors, len(final_palette) // 3)):
                r = int(round(final_palette[i * 3] / 17.0))
                g = int(round(final_palette[i * 3 + 1] / 17.0))
                b = int(round(final_palette[i * 3 + 2] / 17.0))
                amiga_color = (r << 8) | (g << 4) | b
                lines.append(f"\tDC.W\t${amiga_color:03X}\t; color {i}")
    elif match_bob_palette_from_asm:
        lines.append("")
        lines.append(
            f"; Palette omitted — indices remapped to "
            f"{match_bob_palette_label or Path(match_bob_palette_from_asm).stem}"
        )
    
    return '\n'.join(lines)


def _pack_tile_row(row_indices, tile_width: int, plane_idx: int) -> int:
    packed = 0
    for bit_pos in range(tile_width):
        if bit_pos < len(row_indices):
            idx = row_indices[bit_pos]
            bit = (idx >> plane_idx) & 1
            packed = (packed << 1) | bit
        else:
            packed = packed << 1
    return packed


def export_indexed_tiles_asm(
    tile_indices: list,
    out_label: str,
    tile_width: int,
    tile_height: int,
    planes: int,
    *,
    source_name: str,
    palette_words: Optional[list] = None,
    omit_palette: bool = False,
    palette_note: Optional[str] = None,
) -> str:
    """Emit chip tileset data from per-tile index rows (XML order or grid order)."""
    if tile_width not in (8, 16, 32):
        raise ValueError(f"tile_width must be 8, 16, or 32, got {tile_width}")
    if tile_height not in (8, 16, 32):
        raise ValueError(f"tile_height must be 8, 16, or 32, got {tile_height}")
    if not tile_indices:
        raise ValueError("tileset contains no tiles")

    lines = [
        "; Auto-generated tileset include",
        f"; Tileset data generated from {source_name}",
        (
            f"; Tile-by-tile row-interleaved format: {planes} bitplanes, "
            f"tile size={tile_width}x{tile_height}, {len(tile_indices)} tiles"
        ),
        (
            f"; Layout: For each tile, for each row (y=0..{tile_height - 1}): "
            f"plane0, plane1, ..., plane{planes - 1} bytes"
        ),
        "\tSECTION tileset,DATA_C",
        "\tCNOP\t0,4",
        f"\tXDEF\t{out_label}",
        f"{out_label}:",
    ]
    for tile_idx, indices_by_row in enumerate(tile_indices):
        lines.append(f"\t; Tile {tile_idx}")
        for row in range(tile_height):
            row_indices = indices_by_row[row] if row < len(indices_by_row) else []
            for plane_idx in range(planes):
                packed = _pack_tile_row(row_indices, tile_width, plane_idx)
                if tile_width == 8:
                    lines.append(
                        f"\tDC.B\t${packed:02X}\t; tile={tile_idx} y={row} plane={plane_idx}"
                    )
                elif tile_width == 16:
                    lines.append(
                        f"\tDC.W\t${packed:04X}\t; tile={tile_idx} y={row} plane={plane_idx}"
                    )
                else:
                    lines.append(
                        f"\tDC.L\t${packed:08X}\t; tile={tile_idx} y={row} plane={plane_idx}"
                    )

    max_colors = 2 ** planes
    if not omit_palette:
        palette_label = f"{out_label}_palette"
        lines.append(f"\n{palette_label}:")
        words = list(palette_words or [])
        for i in range(max_colors):
            word = int(words[i]) & 0xFFF if i < len(words) else 0
            lines.append(f"\tDC.W\t${word:03X}\t; color {i}")
    elif palette_note:
        lines.append("")
        lines.append(f"; Palette omitted — indices use {palette_note}")
    return "\n".join(lines)


def palette_rgb_to_words(shared_palette, planes: int) -> list:
    words = []
    max_colors = 2 ** planes
    for i in range(max_colors):
        r = int(round(shared_palette[i * 3] / 17.0))
        g = int(round(shared_palette[i * 3 + 1] / 17.0))
        b = int(round(shared_palette[i * 3 + 2] / 17.0))
        words.append((r << 8) | (g << 4) | b)
    return words


def load_xml_tileset_images(xml_path: str, png_path: str, tile_width: int, tile_height: int):
    """Extract TexturePacker frames as uniform tiles in XML order.

    Frames are restored to original size. Rotation and mixed sizes are rejected.
    Returns a list of RGBA images.
    """
    if Image is None:
        raise RuntimeError("Pillow is required for tile importing (pip install pillow)")

    spec = importlib.util.spec_from_file_location(
        "texturepacker_atlas_importer",
        Path(__file__).parent / "texturepacker_atlas_importer.py",
    )
    atlas = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(atlas)

    _image_path, sprites = atlas.parse_atlas_xml(str(xml_path))
    if not sprites:
        raise ValueError(f"tileset atlas {Path(xml_path).name} contains no sprites")

    sheet = Image.open(png_path)
    images = []
    for sprite in sprites:
        name = sprite.get("n") or "?"
        if sprite.get("rotated"):
            raise ValueError(
                f"tileset atlas frame {name!r} is rotated; export tiles without rotation"
            )
        img = atlas.extract_sprite(sheet, sprite, restore_original_size=True)
        if img.width != tile_width or img.height != tile_height:
            raise ValueError(
                f"tileset atlas frame {name!r} is {img.width}x{img.height}, "
                f"expected {tile_width}x{tile_height}"
            )
        images.append(img)
    return images


def index_images_with_palette(images, shared_palette, has_transparent: bool, planes: int):
    spec = importlib.util.spec_from_file_location(
        "texturepacker_atlas_importer",
        Path(__file__).parent / "texturepacker_atlas_importer.py",
    )
    atlas = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(atlas)
    return [
        atlas.quantize_sprite_with_palette(img, shared_palette, has_transparent, planes)
        for img in images
    ]


def split_grid_image(png_path: str, tile_width: int, tile_height: int):
    """Split a PNG grid into row-major tile images."""
    if Image is None:
        raise RuntimeError("Pillow is required for tile importing (pip install pillow)")
    img = Image.open(png_path).convert("RGBA")
    if img.width % tile_width or img.height % tile_height:
        raise ValueError(
            f"Image size {img.width}x{img.height} must be a multiple of "
            f"{tile_width}x{tile_height}"
        )
    tiles = []
    for ty in range(0, img.height, tile_height):
        for tx in range(0, img.width, tile_width):
            tiles.append(img.crop((tx, ty, tx + tile_width, ty + tile_height)))
    return tiles


def import_tileset_to_include(
    png_path: str,
    label_prefix: str = 'tileset',
    tile_width: int = 8,
    tile_height: int = 8,
    planes: int = 5,
    force: bool = False,
    use_dither: bool = False,
    out_dir: Optional[str] = None,
    match_bob_palette_from_asm: Optional[str] = None,
    match_bob_palette_label: Optional[str] = None,
    strict_palette_match: bool = False,
):
    """
    Import PNG tileset and generate assembly include file.
    
    Parameters:
        png_path: Path to source PNG
        label_prefix: Prefix for generated labels
        tile_width: Width of each tile (8, 16, or 32)
        tile_height: Height of each tile (8, 16, or 32)
        planes: Number of bitplanes
        force: Force regeneration even if up-to-date
        use_dither: Enable dithering
        out_dir: Output directory for generated file
    
    Returns:
        Tuple of (relative_path, label, metadata)
    """
    p = Path(png_path)
    if not p.exists():
        raise FileNotFoundError(png_path)
    if Image is None:
        raise RuntimeError('Pillow is required for tile importing (pip install pillow)')
    
    safe_name = p.stem.replace(' ', '_')
    label = f"{label_prefix}_{safe_name}"
    
    if out_dir:
        out_file = Path(out_dir) / f"{label}.s"
    else:
        out_file = Path(__file__).parent.parent / 'include' / f"{label}.s"
    _ensure_dir(out_file)
    
    try:
        src_mtime = p.stat().st_mtime
    except Exception:
        src_mtime = None
    
    regenerate = True
    try:
        script_mtime = Path(__file__).stat().st_mtime
    except Exception:
        script_mtime = None
    
    if out_file.exists() and src_mtime is not None:
        try:
            out_mtime = out_file.stat().st_mtime
            if out_mtime >= src_mtime and (script_mtime is None or out_mtime >= script_mtime):
                regenerate = False
        except Exception:
            regenerate = True
    
    # Get image info for metadata
    img = Image.open(str(p))
    img_w, img_h = img.size
    num_tiles_x = img_w // tile_width if img_w % tile_width == 0 else 0
    num_tiles_y = img_h // tile_height if img_h % tile_height == 0 else 0
    
    if regenerate or force:
        asm = export_tileset_asm(
            str(p),
            label,
            tile_width=tile_width,
            tile_height=tile_height,
            planes=planes,
            use_dither=use_dither,
            match_bob_palette_from_asm=match_bob_palette_from_asm,
            match_bob_palette_label=match_bob_palette_label,
            strict_palette_match=strict_palette_match,
        )
        with open(out_file, 'w', encoding='utf-8') as f:
            f.write('; Auto-generated tileset include\n')
            f.write(asm)
            f.write('\n')
    
    rel = f"include/{out_file.name}"
    
    meta = {
        'tile_width': tile_width,
        'tile_height': tile_height,
        'num_tiles': num_tiles_x * num_tiles_y,
        'num_tiles_x': num_tiles_x,
        'num_tiles_y': num_tiles_y,
        'image_width': img_w,
        'image_height': img_h,
        'planes': planes,
        'format': 'interleaved',
    }
    
    try:
        hide_meta = os.environ.get('HAS_HIDE_IMPORT_METADATA') or os.environ.get('RAL_HIDE_IMPORT_METADATA')
        if hide_meta != '1':
            print(f"[tile_import] wrote: {out_file} | tiles={meta.get('num_tiles')} size={meta.get('tile_width')}x{meta.get('tile_height')} planes={meta.get('planes')} format={meta.get('format')}")
    except Exception:
        pass
    
    return rel, label, meta


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Import PNG tileset into interleaved format')
    parser.add_argument('png', help='PNG tileset image to convert')
    parser.add_argument('--tile-width', type=int, default=8, help='Width of each tile (8, 16, or 32)')
    parser.add_argument('--tile-height', type=int, default=8, help='Height of each tile (8, 16, or 32)')
    parser.add_argument('--planes', type=int, default=5, help='Number of bitplanes')
    parser.add_argument('--label-prefix', type=str, default='tileset', help='Label prefix for generated symbols')
    parser.add_argument('--dither', action='store_true', help='Enable Floyd–Steinberg dithering')
    parser.add_argument('--outdir', type=str, default=None, help='Directory to write generated include files')
    parser.add_argument('--match-bob-palette', type=str, default=None, help='Path to BOB ASM include used as palette index target')
    parser.add_argument('--match-bob-palette-label', type=str, default=None, help='Specific palette label in BOB ASM (for example: jetpacspritesheet_flyl_001_palette)')
    parser.add_argument('--strict-palette-match', action='store_true', help='Fail if a used tile color has no exact match in target BOB palette')
    parser.add_argument('--force', action='store_true', help='Force regeneration')
    args = parser.parse_args()
    
    result = import_tileset_to_include(
        args.png,
        label_prefix=args.label_prefix,
        tile_width=args.tile_width,
        tile_height=args.tile_height,
        planes=args.planes,
        force=args.force,
        use_dither=args.dither,
        out_dir=args.outdir,
        match_bob_palette_from_asm=args.match_bob_palette,
        match_bob_palette_label=args.match_bob_palette_label,
        strict_palette_match=args.strict_palette_match,
    )
    print(f"Generated: {result[0]} with label {result[1]}")