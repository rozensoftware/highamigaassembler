"""Picture canvas fit and mode conversion for #import image."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("PIL.Image")

from PIL import Image

from tools.image_importer import fit_picture_to_canvas, preview_picture_rgb


def test_small_picture_keeps_size_and_centers_on_mode_canvas():
    src = Image.new("RGBA", (128, 32), (200, 40, 40, 255))
    canvas = fit_picture_to_canvas(src, 320, 256)
    assert canvas.size == (320, 256)
    assert canvas.getpixel((0, 0)) == (0, 0, 0, 255)
    assert canvas.getpixel((96, 112)) == (200, 40, 40, 255)
    assert canvas.getpixel((223, 143)) == (200, 40, 40, 255)
    assert canvas.getpixel((95, 112)) == (0, 0, 0, 255)
    assert canvas.getpixel((224, 112)) == (0, 0, 0, 255)


def test_large_picture_scales_down_to_fit_canvas():
    src = Image.new("RGBA", (640, 512), (10, 20, 30, 255))
    canvas = fit_picture_to_canvas(src, 320, 256)
    assert canvas.size == (320, 256)
    assert canvas.getpixel((160, 128))[:3] == (10, 20, 30)
    assert canvas.getpixel((0, 0))[:3] == (10, 20, 30)


def test_transparent_pixels_use_black_backdrop():
    src = Image.new("RGBA", (4, 4), (255, 255, 255, 0))
    src.putpixel((1, 1), (20, 180, 40, 255))
    canvas = fit_picture_to_canvas(src, 8, 8)
    assert canvas.getpixel((0, 0)) == (0, 0, 0, 255)
    assert canvas.getpixel((3, 3)) == (20, 180, 40, 255)


def test_preview_matches_lores_canvas_and_keeps_small_art(tmp_path: Path):
    png = tmp_path / "robot.png"
    src = Image.new("RGBA", (16, 8), (0, 0, 0, 0))
    for x in range(4, 12):
        for y in range(2, 6):
            src.putpixel((x, y), (220, 220, 255, 255))
    src.save(png)

    preview = preview_picture_rgb(str(png), mode="lores", dither="none")
    assert preview.size == (320, 256)
    assert preview.getpixel((0, 0)) == (0, 0, 0)
    # 16x8 art is centered: x starts at (320-16)//2 = 152, y at (256-8)//2 = 124.
    assert preview.getpixel((152 + 6, 124 + 3)) != (0, 0, 0)
    assert preview.getpixel((10, 10)) == (0, 0, 0)
