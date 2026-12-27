#!/usr/bin/env python3
"""
BOB Importer for Amiga Blitter Objects (Software Sprites)

Converts individual PNG images to Amiga BOB format (any width, up to 5 bitplanes/32 colors).
For BOB strips with multiple frames, see bob_strip_importer.py.
"""
from pathlib import Path
import os
from typing import Optional
try:
    from PIL import Image
except Exception:
    Image = None


def _ensure_dir(p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)


def flatten_image_pixels(img):
    """Flat pixel list, across Pillow versions (getdata is removed in Pillow 14)."""
    if hasattr(img, 'get_flattened_data'):
        return list(img.get_flattened_data())
    return list(img.getdata())


def _pack_planar_row_chunk(indices, chunk_x, width, planes):
    """Pack a single 16-pixel chunk (for one row) into planar words for each plane.

    indices: flat list/sequence of palette indices (row-major) for the row
    chunk_x: starting x coordinate of the 16-pixel chunk
    width: original image width
    planes: number of bitplanes
    Returns list of words (one per plane) for this chunk in plane order.
    """
    words = []
    for p in range(planes):
        w = 0
        for bit in range(16):
            x = chunk_x + bit
            if x < width:
                idx = indices[x]
            else:
                idx = 0
            bitval = (idx >> p) & 1
            w = (w << 1) | (bitval & 1)
        words.append(w & 0xFFFF)
    return words


def export_bob_asm(png_path: str, out_label: str, planes: int = 5, use_dither: bool = False, add_word: bool = False) -> str:
    """
    Export PNG to a planar BOB assembly fragment.

    Format produced:
    SECTION bobs,DATA_C
    CNOP 0,4
    <out_label>:
        DC.W <width>    ; real source width in pixels
        DC.W <height>
        DC.W <word> ; planar words: for each row, for each 16-px chunk emit words for planes 0..planes-1

    Returns assembly as a string.
    """
    if Image is None:
        raise RuntimeError('Pillow is required for bob importing (pip install pillow)')

    # Use the new quantization helper to produce indices and palette
    quant = quantize_image(png_path, planes=planes, use_dither=use_dither)
    w, h = quant['width'], quant['height']
    indices_by_row = quant['indices_by_row']
    final_palette = quant['final_palette']
    has_transparent = quant['has_transparent']
    max_colors = quant.get('max_colors', 2 ** planes)

    # Conversion rules (modified):
    # - Round width up to next multiple of 16 (chunk-aligned).
    # - Keep original height (no power-of-two expansion).
    def _round_up_16(x: int) -> int:
        return ((x + 15) // 16) * 16

    conv_w = max(16, _round_up_16(w))
    if add_word:
        conv_w += 16
    conv_h = h
    padded_w = conv_w
    chunks = padded_w // 16

    lines = []
    data_label = f"{out_label}_data"
    mask_label = f"{out_label}_mask"
    bg_label = f"{out_label}_background"
    palette_label = f"{out_label}_palette"
    lines.append(f"; BOB data generated from {Path(png_path).name}")
    lines.append(f"; Row-interleaved format: {planes} bitplanes, original width={w}px, converted width={conv_w}px ({chunks} chunks)")
    lines.append(f"; Layout: For each image row (0..{conv_h-1}): plane0 row, plane1 row, ... plane{planes-1} row")
    lines.append(f"\tSECTION bobs,DATA_C")
    lines.append(f"\tCNOP\t0,4")
    lines.append(f"\tXDEF\t{out_label}, {data_label}, {mask_label}, {palette_label}")

    # -- Palette block (Amiga 12-bit RGB format) --
    lines.append(f"{palette_label}:")
    # Convert palette to Amiga format: r>>4, g>>4, b>>4 packed as 0xRGB
    for i in range(0, min(max_colors, len(final_palette)//3)):
        # Convert 0..255 -> 0..15 using rounding (matches amigeconv behavior)
        r = int(round(final_palette[i*3] / 17.0))
        g = int(round(final_palette[i*3+1] / 17.0))
        b = int(round(final_palette[i*3+2] / 17.0))
        amiga_color = (r << 8) | (g << 4) | b
        lines.append(f"\tDC.W\t${amiga_color:03X}\t; color {i}")
    lines.append("")

    # -- Data block (row-interleaved across planes) --
    stored_width = w + (16 if add_word else 0)

    lines.append(f"{data_label}:")
    # Store frame width (include extra 16px when add_word is requested); planar data is padded to conv_w
    lines.append(f"\tDC.W\t{stored_width}")
    lines.append(f"\tDC.W\t{conv_h}")
    
    # Emit rows for the converted height (conv_h). For rows beyond original
    # image height we emit zero rows. No pad or trailing words are emitted.
    for y in range(conv_h):
        if y < h:
            row = indices_by_row[y]
        else:
            row = [0] * w
        padded_row = row + [0] * (padded_w - len(row))
        for plane_idx in range(planes):
            for chunk_x in range(0, padded_w, 16):
                word = 0
                for bit in range(16):
                    x = chunk_x + bit
                    idx = padded_row[x]
                    plane_bit = (idx >> plane_idx) & 1
                    word = (word << 1) | plane_bit
                lines.append(f"\tDC.W\t%{word:016b}\t; y={y} pl={plane_idx} chunk={chunk_x//16}")

    # Terminator not strictly necessary

    # -- Mask block (row-interleaved, same layout as data) --
    lines.append(f"\n{mask_label}:")
    lines.append(f"\tDC.W\t{stored_width}")
    lines.append(f"\tDC.W\t{conv_h}")
    
    # For each image row (mask)
    for y in range(conv_h):
        if y < h:
            row = indices_by_row[y]
        else:
            row = [0] * w
        padded_row = row + [0] * (padded_w - len(row))
        for plane_idx in range(planes):
            for chunk_x in range(0, padded_w, 16):
                m = 0
                for bit in range(16):
                    x = chunk_x + bit
                    idx = padded_row[x]
                    m = (m << 1) | (1 if idx != 0 else 0)
                lines.append(f"\tDC.W\t%{m:016b}\t; y={y} pl={plane_idx} chunk={chunk_x//16}")

    # -- Descriptor: pointers to data, mask, and palette --
    lines.append(f"\n{out_label}:")
    lines.append(f"\tDC.L\t{data_label}, {mask_label}, {palette_label}")
    lines.append(f"\tDC.W\t{conv_w}, {conv_h}, {max_colors}")

    return '\n'.join(lines)


def quantize_image(png_path_or_image, planes: int = 5, use_dither: bool = False):
    """Quantize an image (path or PIL Image) and return indices_by_row and palette info.

    Mode-P sources that already fit in ``2**planes`` colours keep their native
    indices. Wider indexed sheets (common 256-colour PNGs) are re-quantized via
    median-cut — never clamped with ``min(idx, 31)``, which destroys colour.
    When re-quantizing a mode-P sheet without a tRNS chunk, palette index 0 is
    treated as the cookie-key (transparent) so BOB/tile cookie-cut stays valid.
    """
    if Image is None:
        raise RuntimeError('Pillow is required for bob importing (pip install pillow)')

    if isinstance(png_path_or_image, str) or isinstance(png_path_or_image, Path):
        img = Image.open(str(png_path_or_image))
    else:
        img = png_path_or_image

    w, h = img.size
    source_mode = getattr(img, 'mode', None)

    # Maximum colors supported by bitplanes
    max_colors = 2 ** planes
    ALPHA_THRESHOLD = 128

    # Optional synthetic RGBA when mode-P must be re-quantized with a cookie key.
    forced_rgba = None
    forced_has_transparent = None

    # If the image is palette-indexed (mode 'P'), prefer using its palette
    # directly when every used index already fits the plane budget.
    if getattr(img, 'mode', '').upper() == 'P':
        pal_raw = img.getpalette() or []
        palette_size = len(pal_raw) // 3

        # Detect transparency in paletted PNGs (Pillow sets 'transparency' info)
        has_transparent = False
        transparent_index = None
        if 'transparency' in getattr(img, 'info', {}):
            t = img.info['transparency']
            # `transparency` may be an int index or a bytes table; handle int
            if isinstance(t, int):
                has_transparent = True
                transparent_index = t

        qdata = flatten_image_pixels(img)
        used_indices = set(qdata)
        max_used = max(used_indices) if used_indices else 0
        opaque_budget = max_colors - (1 if has_transparent else 0)
        if opaque_budget < 1:
            opaque_budget = 1

        # Preserve native indices only when they already fit the bitplane budget.
        # Clamping high indices to (max_colors-1) used to shred 256-colour sheets.
        can_preserve = (
            max_used < (max_colors if not has_transparent else opaque_budget)
            and len(used_indices) <= (max_colors if not has_transparent else opaque_budget + 1)
        )
        # With an explicit tRNS index, preserved path remaps that index to 0 and
        # shifts others; require the non-transparent indices to fit opaque_budget.
        if has_transparent and transparent_index is not None:
            opaque_used = [i for i in used_indices if i != transparent_index]
            can_preserve = len(opaque_used) <= opaque_budget

        if can_preserve:
            usable_colors = min(palette_size, opaque_budget, 32)
            if usable_colors < 1:
                usable_colors = 1

            palette_bytes = (pal_raw + [0] * (usable_colors * 3))[:usable_colors * 3]

            # Build final_palette: reserve index 0 for transparency if needed
            if has_transparent:
                final_palette = [0, 0, 0] + palette_bytes + [0] * (256 * 3 - (3 + len(palette_bytes)))
            else:
                final_palette = palette_bytes + [0] * (256 * 3 - len(palette_bytes))

            indices_by_row = []
            for y in range(h):
                row_indices = []
                for x in range(w):
                    idx = qdata[y * w + x]
                    if has_transparent and idx == transparent_index:
                        row_indices.append(0)
                    else:
                        if has_transparent:
                            # Remap: keep relative order but force cookie at 0.
                            # Indices above the usable opaque range collapse to last slot.
                            if transparent_index is not None and idx > transparent_index:
                                base_idx = idx - 1
                            else:
                                base_idx = idx
                            row_indices.append(min(base_idx + 1, usable_colors))
                        else:
                            row_indices.append(min(idx, usable_colors - 1))
                indices_by_row.append(row_indices)

            return {
                'width': w,
                'height': h,
                'indices_by_row': indices_by_row,
                'final_palette': final_palette,
                'has_transparent': has_transparent,
                'max_colors': max_colors,
                'source_mode': source_mode,
            }

        # Re-quantize: build RGBA, marking cookie pixels with alpha=0.
        # Without tRNS, Amiga sheets conventionally use palette index 0 as cookie.
        cookie = transparent_index if has_transparent else 0
        forced_rgba = []
        for idx in qdata:
            if idx == cookie:
                forced_rgba.append((0, 0, 0, 0))
            else:
                base = idx * 3
                if base + 2 < len(pal_raw):
                    forced_rgba.append((pal_raw[base], pal_raw[base + 1], pal_raw[base + 2], 255))
                else:
                    forced_rgba.append((0, 0, 0, 255))
        forced_has_transparent = True

    # Fallback: non-paletted image flow — quantize RGB to palette_colors
    if forced_rgba is not None:
        rgba = forced_rgba
        has_transparent = bool(forced_has_transparent)
        rgb_img = Image.new('RGB', (w, h))
        rgb_img.putdata([(r, g, b) for (r, g, b, a) in rgba])
    else:
        rgba = flatten_image_pixels(img.convert('RGBA'))
        has_transparent = any(a < ALPHA_THRESHOLD for (_, _, _, a) in rgba)
        rgb_img = img.convert('RGB')

    palette_colors = max_colors - 1 if has_transparent else max_colors
    if palette_colors < 1:
        palette_colors = 1

    dither_mode = Image.FLOYDSTEINBERG if use_dither else Image.NONE
    # Quantize only opaque pixels' colours: build a temp image with cookie
    # pixels replaced by the first opaque colour so they do not steal slots.
    if has_transparent:
        opaque_rgb = [(r, g, b) for (r, g, b, a) in rgba if a >= ALPHA_THRESHOLD]
        fill = opaque_rgb[0] if opaque_rgb else (0, 0, 0)
        quant_pixels = [
            (r, g, b) if a >= ALPHA_THRESHOLD else fill
            for (r, g, b, a) in rgba
        ]
        quant_img = Image.new('RGB', (w, h))
        quant_img.putdata(quant_pixels)
        pal_indexed = quant_img.quantize(
            colors=palette_colors, method=Image.MEDIANCUT, dither=dither_mode
        )
    else:
        pal_indexed = rgb_img.quantize(
            colors=palette_colors, method=Image.MEDIANCUT, dither=dither_mode
        )

    pal_raw = pal_indexed.getpalette() or []
    palette_bytes = (pal_raw + [0] * (palette_colors * 3))[:palette_colors * 3]

    if has_transparent:
        final_palette = [0, 0, 0] + palette_bytes + [0] * (256 * 3 - (3 + len(palette_bytes)))
    else:
        final_palette = palette_bytes + [0] * (256 * 3 - len(palette_bytes))

    qdata = flatten_image_pixels(pal_indexed)
    indices_by_row = []
    for y in range(h):
        row_indices = []
        for x in range(w):
            r, g, b, a = rgba[y * w + x]
            if a < ALPHA_THRESHOLD and has_transparent:
                row_indices.append(0)
            else:
                base_idx = qdata[y * w + x]
                if has_transparent:
                    row_indices.append(min(base_idx + 1, max_colors - 1))
                else:
                    row_indices.append(min(base_idx, max_colors - 1))
        indices_by_row.append(row_indices)

    return {
        'width': w,
        'height': h,
        'indices_by_row': indices_by_row,
        'final_palette': final_palette,
        'has_transparent': has_transparent,
        'max_colors': max_colors,
        'source_mode': source_mode,
    }


def _palette_alias_labels(all_labels, occupied_labels=None):
    """Return labels whose `{label}_palette` alias can be emitted safely.

    A frame named ``tile_palette`` owns that assembly symbol, so a sibling
    frame named ``tile`` must not also export ``tile_palette EQU ...``.
    """
    occupied = set(occupied_labels or ())
    safe = []
    for label in all_labels:
        alias = f"{label}_palette"
        if alias in occupied:
            continue
        safe.append(label)
    return safe


def export_bob_asm_from_quantized(
    src_name: str,
    out_label: str,
    indices_by_row,
    final_palette,
    has_transparent: bool,
    planes: int = 5,
    add_word: bool = False,
    alias_labels=None,
    shared_palette_label: Optional[str] = None,
    occupied_labels=None,
) -> str:
    """Export assembly using pre-quantized indices and a shared palette.

    `indices_by_row` is a list of rows, each row a list of palette indices (0..).
    When `shared_palette_label` is supplied, descriptors point to that external
    palette and do not emit duplicate palette words.
    """
    h = len(indices_by_row)
    w = len(indices_by_row[0]) if h > 0 else 0

    def _round_up_16(x: int) -> int:
        return ((x + 15) // 16) * 16

    conv_w = max(16, _round_up_16(w))
    if add_word:
        conv_w += 16
    conv_h = h
    padded_w = conv_w
    chunks = padded_w // 16

    lines = []
    alias_labels = alias_labels or []
    all_labels = [out_label, *alias_labels]
    palette_alias_labels = _palette_alias_labels(all_labels, occupied_labels)
    data_label = f"{out_label}_data"
    mask_label = f"{out_label}_mask"
    palette_label = f"{out_label}_palette"
    lines.append(f"; BOB data generated from {src_name}")
    lines.append(f"; Row-interleaved format: {planes} bitplanes, original width={w}px, converted width={conv_w}px ({chunks} chunks)")
    lines.append(f"; Layout: For each image row (0..{conv_h-1}): plane0 row, plane1 row, ... plane{planes-1} row")
    lines.append(f"\tSECTION bobs,DATA_C")
    lines.append(f"\tCNOP\t0,4")
    exported_labels = []
    for label in all_labels:
        exported_labels.extend([label, f"{label}_data", f"{label}_mask"])
        if label in palette_alias_labels:
            exported_labels.append(f"{label}_palette")
        elif not shared_palette_label:
            exported_labels.append(f"{label}_colors")
    lines.append(f"\tXDEF\t{', '.join(exported_labels)}")

    max_colors = 2 ** planes
    if shared_palette_label:
        palette_label = shared_palette_label
        lines.append(f"; External shared palette: {shared_palette_label}")
        lines.extend(
            f"{label}_palette EQU {shared_palette_label}"
            for label in palette_alias_labels
        )
        lines.append("")
    else:
        local_palette_names = []
        for label in all_labels:
            if label in palette_alias_labels:
                local_palette_names.append(f"{label}_palette")
            else:
                local_palette_names.append(f"{label}_colors")
        palette_label = local_palette_names[0]
        lines.extend(f"{name}:" for name in local_palette_names)
        for i in range(0, min(max_colors, len(final_palette) // 3)):
            # Use rounding to better match amigeconv's conversion
            r = int(round(final_palette[i * 3] / 17.0))
            g = int(round(final_palette[i * 3 + 1] / 17.0))
            b = int(round(final_palette[i * 3 + 2] / 17.0))
            amiga_color = (r << 8) | (g << 4) | b
            lines.append(f"\tDC.W\t${amiga_color:03X}\t; color {i}")
        lines.append("")

    stored_width = w + (16 if add_word else 0)

    lines.extend(f"{label}_data:" for label in all_labels)
    # Store frame width (include extra 16px when add_word is requested); planar rows remain padded to conv_w
    lines.append(f"\tDC.W\t{stored_width}")
    lines.append(f"\tDC.W\t{conv_h}")

    for y in range(conv_h):
        row = indices_by_row[y] if y < h else [0] * w
        padded_row = row + [0] * (padded_w - len(row))
        for plane_idx in range(planes):
            for chunk_x in range(0, padded_w, 16):
                word = 0
                for bit in range(16):
                    x = chunk_x + bit
                    idx = padded_row[x]
                    plane_bit = (idx >> plane_idx) & 1
                    word = (word << 1) | plane_bit
                lines.append(f"\tDC.W\t%{word:016b}\t; y={y} pl={plane_idx} chunk={chunk_x//16}")

    lines.append("")
    lines.extend(f"{label}_mask:" for label in all_labels)
    lines.append(f"\tDC.W\t{stored_width}")
    lines.append(f"\tDC.W\t{conv_h}")

    for y in range(conv_h):
        row = indices_by_row[y] if y < h else [0] * w
        padded_row = row + [0] * (padded_w - len(row))
        for plane_idx in range(planes):
            for chunk_x in range(0, padded_w, 16):
                m = 0
                for bit in range(16):
                    x = chunk_x + bit
                    idx = padded_row[x]
                    m = (m << 1) | (1 if idx != 0 else 0)
                lines.append(f"\tDC.W\t%{m:016b}\t; y={y} pl={plane_idx} chunk={chunk_x//16}")

    lines.append("")
    lines.extend(f"{label}:" for label in all_labels)
    lines.append(f"\tDC.L\t{data_label}, {mask_label}, {palette_label}")
    lines.append(f"\tDC.W\t{conv_w}, {conv_h}, {max_colors}")

    return '\n'.join(lines)


def export_bob_binary(png_path: str, out_path: str, planes: int = 5,
                      use_dither: bool = False, add_word: bool = False) -> dict:
    """Export PNG to ABOB binary format (.bob file, big-endian).

    ABOB layout (all multi-byte fields big-endian):
        Offset 0:  u32 magic   'ABOB' ($41424F42)
               4:  u16 version  1
               6:  u16 width   (CreateBob conv_w: round-up-16 + optional add_word)
               8:  u16 height
              10:  u16 planes
              12:  u16 max_colors (2**planes)
              14:  u16 flags   (bit0 = add_word)
              16:  palette     (max_colors * u16 RGB4)
              then: data block  — u16 stored_w, u16 h, planar words (same as #import bob)
              then: mask block  — same layout as data (plane-interleaved)

    Returns metadata dict (width, height, planes, max_colors, file_size).
    """
    import struct

    if Image is None:
        raise RuntimeError('Pillow is required for bob importing (pip install pillow)')

    quant = quantize_image(png_path, planes=planes, use_dither=use_dither)
    w, h = quant['width'], quant['height']
    indices_by_row = quant['indices_by_row']
    final_palette = quant['final_palette']
    max_colors = quant.get('max_colors', 2 ** planes)

    def _round_up_16(x: int) -> int:
        return ((x + 15) // 16) * 16

    conv_w = max(16, _round_up_16(w))
    if add_word:
        conv_w += 16
    padded_w = conv_w
    chunks = padded_w // 16
    stored_width = w + (16 if add_word else 0)

    flags = 1 if add_word else 0

    buf = bytearray()

    # Header
    buf += struct.pack('>4sHHHHHH', b'ABOB', 1, conv_w, h, planes, max_colors, flags)

    # Palette (max_colors × u16 RGB4)
    for i in range(max_colors):
        if i * 3 + 2 < len(final_palette):
            r = int(round(final_palette[i * 3] / 17.0))
            g = int(round(final_palette[i * 3 + 1] / 17.0))
            b = int(round(final_palette[i * 3 + 2] / 17.0))
        else:
            r = g = b = 0
        amiga_color = (r << 8) | (g << 4) | b
        buf += struct.pack('>H', amiga_color)

    # Data block: u16 stored_w, u16 h, then planar words row-interleaved
    buf += struct.pack('>HH', stored_width, h)
    for y in range(h):
        row = indices_by_row[y] if y < h else [0] * w
        padded_row = row + [0] * (padded_w - len(row))
        for plane_idx in range(planes):
            for chunk_x in range(0, padded_w, 16):
                word = 0
                for bit in range(16):
                    x = chunk_x + bit
                    idx = padded_row[x]
                    plane_bit = (idx >> plane_idx) & 1
                    word = (word << 1) | plane_bit
                buf += struct.pack('>H', word)

    # Mask block: u16 stored_w, u16 h, then mask words row-interleaved
    buf += struct.pack('>HH', stored_width, h)
    for y in range(h):
        row = indices_by_row[y] if y < h else [0] * w
        padded_row = row + [0] * (padded_w - len(row))
        for plane_idx in range(planes):
            for chunk_x in range(0, padded_w, 16):
                m = 0
                for bit in range(16):
                    x = chunk_x + bit
                    idx = padded_row[x]
                    m = (m << 1) | (1 if idx != 0 else 0)
                buf += struct.pack('>H', m)

    _ensure_dir(Path(out_path))
    with open(out_path, 'wb') as f:
        f.write(buf)

    meta = {
        'width': conv_w,
        'height': h,
        'planes': planes,
        'max_colors': max_colors,
        'add_word': add_word,
        'file_size': len(buf),
    }
    print(f"[bob_binary] wrote: {out_path} | {meta['width']}x{meta['height']} "
          f"planes={meta['planes']} colors={meta['max_colors']} "
          f"add_word={meta['add_word']} size={meta['file_size']} bytes")
    return meta


def import_png_to_include(png_path: str, label_prefix: str = 'bob', planes: int = 5, force: bool = False, use_dither: bool = False, out_dir: Optional[str] = None, add_word: bool = False):
    p = Path(png_path)
    if not p.exists():
        raise FileNotFoundError(png_path)
    if Image is None:
        raise RuntimeError('Pillow is required for bob importing (pip install pillow)')

    safe_name = p.stem.replace(' ', '_')
    label = f"{label_prefix}_{safe_name}"
    # Destination directory for generated include files. If caller provides
    # `out_dir`, use it (typically the directory of the main .has file). Otherwise
    # fall back to the repository `include/` directory (legacy behavior).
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
    # Also consider script mtime so that changes to this converter regenerate output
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
    # Always produce quantization metadata so callers and CLI can report
    # consistent metadata even when regeneration is skipped. Running the
    # quantizer is relatively cheap compared to full rebuilds and ensures
    # the metadata printed below isn't empty (was previously None when
    # regenerate==False because `quant` was undefined).
    quant = quantize_image(str(p), planes=planes, use_dither=use_dither)

    def _round_up_16(x: int) -> int:
        return ((x + 15) // 16) * 16

    # Converted width is padded to 16-pixel chunks (plus optional add_word)
    conv_w = max(16, _round_up_16(quant['width']))
    if add_word:
        conv_w += 16

    stored_width = quant['width'] + (16 if add_word else 0)

    if regenerate or force:
        asm = export_bob_asm_from_quantized(p.name, label, quant['indices_by_row'], quant['final_palette'], quant['has_transparent'], planes=planes, add_word=add_word)
        with open(out_file, 'w', encoding='utf-8') as f:
            f.write('; Auto-generated bob include\n')
            f.write(asm)
            f.write('\n')

    rel = f"include/{out_file.name}"
    # Build metadata about the generated include
    try:
        meta = {
            'width': stored_width,
            'original_width': quant['width'],
            'height': quant['height'],
            'color_type': 'paletted' if quant.get('source_mode') == 'P' else 'quantized',
            'palette_imported': True if quant.get('source_mode') == 'P' else False,
            'palette_size': (len(quant['final_palette']) // 3) if 'final_palette' in quant else None,
            'has_transparent': quant.get('has_transparent', False),
            'add_word': bool(add_word),
            'planes': planes,
            'converted_width': conv_w,
        }
    except Exception:
        meta = {}

    # Print metadata to stdout so CLI and extension output show progress
    try:
        hide_meta = os.environ.get('HAS_HIDE_IMPORT_METADATA') or os.environ.get('RAL_HIDE_IMPORT_METADATA')
        if hide_meta != '1':
            print(f"[bob_import] wrote: {out_file} | size={meta.get('width')}x{meta.get('height')} type={meta.get('color_type')} palette_imported={meta.get('palette_imported')} palette_size={meta.get('palette_size')} transparent={meta.get('has_transparent')} add_word={meta.get('add_word')} planes={meta.get('planes')}")
    except Exception:
        pass

    return rel, label, meta


if __name__ == '__main__':
    import sys
    import argparse
    parser = argparse.ArgumentParser(description='Import PNG into BOB include (asm or binary)')
    parser.add_argument('png', help='PNG image to convert')
    parser.add_argument('planes', nargs='?', type=int, default=5, help='Number of bitplanes')
    parser.add_argument('--label-prefix', type=str, default='bob', help='Label prefix for generated symbols')
    parser.add_argument('--dither', action='store_true', help='Enable Floyd–Steinberg dithering during quantization')
    parser.add_argument('--outdir', type=str, default=None, help='Directory to write generated include files')
    parser.add_argument('--add-word', action='store_true', help='Add an extra 16-px word to converted width')
    parser.add_argument('--binary', action='store_true', help='Export ABOB binary (.bob) instead of assembly')
    parser.add_argument('-o', '--output', type=str, default=None, help='Output file path (used with --binary)')
    args = parser.parse_args()

    if args.binary:
        out_path = args.output
        if not out_path:
            out_path = str(Path(args.png).with_suffix('.bob'))
        meta = export_bob_binary(args.png, out_path, planes=args.planes,
                                 use_dither=args.dither, add_word=args.add_word)
        print(meta)
    else:
        outdir = args.outdir if hasattr(args, 'outdir') else None
        prefix = args.label_prefix if hasattr(args, 'label_prefix') else 'bob'
        print(import_png_to_include(args.png, prefix, planes=args.planes, use_dither=args.dither, out_dir=outdir, add_word=args.add_word))
