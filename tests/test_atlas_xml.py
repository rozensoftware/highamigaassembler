"""TexturePacker XML listing for atlas frame picker."""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_list_atlas_sprite_names_mini_atlas():
    from rozgefac.services.atlas_xml import list_atlas_sprite_names

    xml = ROOT / "examples" / "tests" / "compiler" / "assets" / "mini_atlas.xml"
    names = list_atlas_sprite_names(xml)
    assert names == ["frame_0.png", "frame_1.png"]
    from rozgefac.services.atlas_xml import list_atlas_sprites

    sprites = list_atlas_sprites(xml)
    assert sprites[0]["w"] == 16
    assert sprites[1]["x"] == 16


def test_list_atlas_sprite_names_missing():
    from rozgefac.services.atlas_xml import list_atlas_sprite_names

    assert list_atlas_sprite_names("/no/such/atlas.xml") == []


def test_resolve_and_copy_atlas_companion(tmp_path: Path):
    from rozgefac.services.asset_registry import (
        copy_into_assets,
        ensure_atlas_companion_png,
    )
    from rozgefac.services.atlas_xml import (
        atlas_image_path_attr,
        resolve_atlas_companion_png,
    )

    src_dir = ROOT / "examples" / "tests" / "compiler" / "assets"
    xml_src = src_dir / "mini_atlas.xml"
    png_src = src_dir / "mini_atlas.png"
    assert xml_src.is_file() and png_src.is_file()
    assert atlas_image_path_attr(xml_src) == "mini_atlas.png"
    assert resolve_atlas_companion_png(xml_src) == png_src.resolve()

    project = tmp_path / "proj"
    project.mkdir()
    # Stage source outside assets/
    outside = tmp_path / "outside"
    outside.mkdir()
    shutil.copy2(xml_src, outside / "mini_atlas.xml")
    shutil.copy2(png_src, outside / "mini_atlas.png")

    xml_dest = copy_into_assets(project, outside / "mini_atlas.xml")
    png_dest = ensure_atlas_companion_png(
        project,
        outside / "mini_atlas.xml",
        xml_dest,
    )
    assert png_dest is not None
    assert png_dest.is_file()
    assert png_dest.parent == xml_dest.parent
    assert png_dest.name == "mini_atlas.png"

    # Already under assets/: no self-copy; returns existing path.
    mtime = png_dest.stat().st_mtime_ns
    again = ensure_atlas_companion_png(project, xml_dest, xml_dest)
    assert again == png_dest.resolve()
    assert png_dest.stat().st_mtime_ns == mtime
