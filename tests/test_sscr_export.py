"""Tests for .sscr parsing, camera math, and HAS export."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from hasc import codegen, parser, validator
from hasc.target import TargetSpec
from tools.scr_export import ScrError, collect_project_screens, write_dispatch
from tools.sscr_export import (
    SscrError,
    center_on,
    check_chip_budget,
    chip_bytes,
    clamp_camera,
    ensure_codebehind,
    export_sscr_has,
    load_sscr,
    parse_sscr_text,
    write_sscr_has,
)

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "examples" / "screens"
RUNTIME = ROOT / "runtime" / "sscr_runtime.has"
BOB_MANAGER = ROOT / "runtime" / "bob_manager.has"
VASM = shutil.which("vasmm68k_mot")
VLINK = shutil.which("vlink")


def _write_tileset(path: Path, tile: int = 16, tiles: int = 4) -> Path:
    Image.new("RGB", (tile * tiles, tile), (32, 64, 96)).save(path)
    return path


def _sscr_body(
    *,
    name: str = "level1",
    mode: str = "320x256x32",
    screens: str = "2 2",
    scroll: int = 2,
    tile: int = 16,
    rows: list[str] | None = None,
) -> str:
    width = 320 if mode == "320x256x32" else 640
    screens_w, screens_h = (int(part) for part in screens.split())
    cols = (width * screens_w) // tile
    height_rows = (256 * screens_h) // tile
    if rows is None:
        rows = [" ".join("0" for _ in range(cols)) for _ in range(height_rows)]
        rows[1] = " ".join(["1"] + ["0"] * (cols - 1))
    return (
        f"SSCR {name}\n"
        "FORMAT 1\n"
        f"MODE {mode}\n"
        f"SCREENS {screens}\n"
        f"SCROLL {scroll}\n"
        "BACKGROUND COLOR 0\n"
        'TILESET "tiles.png"\n'
        f"TILE {tile}\n"
        "DOUBLEBUFFER yes\n"
        "MAP\n"
        + "\n".join(rows)
        + "\n"
    )


def _write_sscr(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


def test_parse_scroll_lores_example():
    doc = load_sscr(SCREENS / "scroll_lores.sscr")
    assert doc.name == "scroll_lores"
    assert doc.mode == "320x256x32"
    assert doc.screens_w == 2
    assert doc.screens_h == 2
    assert doc.scroll == 2
    assert doc.tile_size == 16
    assert doc.map_width == 640
    assert doc.map_height == 512
    assert doc.map_cols == 40
    assert doc.map_rows == 32
    assert doc.planes == 5
    assert doc.has_anims


def test_parse_hires_tiles(tmp_path: Path):
    _write_tileset(tmp_path / "tiles.png")
    path = _write_sscr(
        tmp_path / "wide.sscr",
        _sscr_body(name="wide", mode="640x256x16", screens="1 1"),
    )
    doc = load_sscr(path)
    assert doc.mode == "640x256x16"
    assert doc.planes == 4
    assert doc.color_count == 16
    assert doc.map_cols == 40
    assert doc.map_rows == 16
    text = export_sscr_has(doc, tmp_path / "wide.has")
    assert "planes=4" in text
    assert "planes=5" not in text


@pytest.mark.parametrize(
    "change, match",
    [
        ("SCREENS 2 2", "SCREENS 5 1"),
        ("SCROLL 2", "SCROLL 9"),
        ("TILE 16", "TILE 8"),
    ],
)
def test_rejects_bad_size_speed_or_tile(tmp_path: Path, change: str, match: str):
    _write_tileset(tmp_path / "tiles.png")
    body = _sscr_body().replace(change, match)
    with pytest.raises(SscrError):
        parse_sscr_text(body, tmp_path / "bad.sscr")


def test_rejects_wrong_map_shape(tmp_path: Path):
    _write_tileset(tmp_path / "tiles.png")
    path = _write_sscr(tmp_path / "bad.sscr", _sscr_body(rows=["0 0 0"]))
    with pytest.raises(SscrError, match="MAP must be"):
        load_sscr(path)


def test_assets_document_accepts_project_relative_paths(tmp_path: Path):
    assets = tmp_path / "assets"
    assets.mkdir()
    _write_tileset(assets / "tiles.png")
    Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(assets / "hero.png")
    body = _sscr_body(name="level1", screens="1 1").replace(
        'TILESET "tiles.png"', 'TILESET "assets/tiles.png"'
    )
    body = body.replace(
        "DOUBLEBUFFER yes\n",
        'DOUBLEBUFFER yes\n'
        'BOB hero PREFAB hero FROM "assets/hero.png" X 40 Y 80 '
        "SPOT tl VISIBLE yes PRIORITY 0 OPAQUE no\n",
    )
    path = _write_sscr(assets / "level1.sscr", body)
    doc = load_sscr(path)
    assert doc.tileset_resolved == (assets / "tiles.png").resolve()
    assert doc.bob_instances[0].source_resolved == (assets / "hero.png").resolve()
    beside = body.replace('TILESET "assets/tiles.png"', 'TILESET "tiles.png"').replace(
        'FROM "assets/hero.png"', 'FROM "hero.png"'
    )
    beside_doc = load_sscr(_write_sscr(assets / "beside.sscr", beside.replace("SSCR level1", "SSCR beside")))
    assert beside_doc.tileset_resolved == (assets / "tiles.png").resolve()
    assert beside_doc.bob_instances[0].source_resolved == (assets / "hero.png").resolve()


def test_sscr_first_flag_roundtrip(tmp_path: Path):
    _write_tileset(tmp_path / "tiles.png")
    body = _sscr_body().replace("MODE 320x256x32\n", "MODE 320x256x32\nFIRST yes\n")
    doc = load_sscr(_write_sscr(tmp_path / "level1.sscr", body))
    assert doc.first is True
    from tools.sscr_export import dump_sscr

    again = parse_sscr_text(dump_sscr(doc), tmp_path / "level1.sscr")
    assert again.first is True
    assert "FIRST yes" in dump_sscr(doc)


def test_camera_clamp_and_center_on():
    assert clamp_camera(-4, -2, 640, 512, 320) == (0, 0)
    assert clamp_camera(400, 300, 640, 512, 320) == (320, 256)
    assert clamp_camera(10, 10, 320, 256, 320) == (0, 0)
    assert center_on(0, 0, 640, 512, 320) == (0, 0)
    assert center_on(320, 256, 640, 512, 320) == (160, 128)
    assert center_on(639, 511, 640, 512, 320) == (320, 256)
    assert center_on(100, 100, 320, 256, 320) == (0, 0)


def test_chip_budget_accepts_largest_hires_map(tmp_path: Path):
    _write_tileset(tmp_path / "tiles.png")
    path = _write_sscr(
        tmp_path / "huge.sscr",
        _sscr_body(name="huge", mode="640x256x16", screens="4 4"),
    )
    doc = load_sscr(path)
    check_chip_budget(doc)
    assert chip_bytes(doc) + 256 * 1024 <= 2 * 1024 * 1024


def test_export_is_loopless_and_presents(tmp_path: Path):
    _write_tileset(tmp_path / "tiles.png")
    path = _write_sscr(tmp_path / "level1.sscr", _sscr_body())
    doc = load_sscr(path)
    text = export_sscr_has(doc, tmp_path / "level1.has")
    assert "public scr_level1_show;" in text
    assert "SscrShow(" in text
    assert "return SscrPresent();" in text
    assert "while" not in text
    assert "TakeSystem" not in text
    assert "WaitVBlank" not in text
    companion = ensure_codebehind(path)
    body = companion.read_text(encoding="utf-8")
    assert "scr_level1_init" in body
    assert "shows the .sscr map" in body


def test_unique_names_across_scr_and_sscr(tmp_path: Path):
    _write_tileset(tmp_path / "tiles.png")
    (tmp_path / "room.scr").write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    assets = tmp_path / "assets"
    assets.mkdir()
    _write_tileset(assets / "tiles.png")
    _write_sscr(assets / "level1.sscr", _sscr_body(name="room"))
    with pytest.raises(ScrError, match="duplicate screen name"):
        collect_project_screens(tmp_path)

    _write_sscr(tmp_path / "room.sscr", _sscr_body(name="level1"))
    with pytest.raises(ScrError, match="duplicate screen file stem"):
        collect_project_screens(tmp_path)


def test_dispatch_includes_sscr(tmp_path: Path):
    _write_tileset(tmp_path / "tiles.png")
    assets = tmp_path / "assets"
    assets.mkdir()
    _write_tileset(assets / "tiles.png")
    _write_sscr(assets / "level1.sscr", _sscr_body())
    out = tmp_path / "build" / "screens" / "screen_dispatch.has"
    write_dispatch(tmp_path, out)
    text = out.read_text(encoding="utf-8")
    assert "scr_level1_animate" in text
    assert "SCR_ID_level1" in (out.parent / "screen_ids.has").read_text(encoding="utf-8")


def _compile_has(src_path: Path, out_dir: Path, cpu: str) -> Path:
    text = src_path.read_text(encoding="utf-8")
    out_s = out_dir / f"{src_path.stem}_{cpu}.s"
    mod = parser.parse(
        text,
        base_dir=str(src_path.parent),
        asset_outdir=str(out_dir / "gen"),
        force_assets=True,
        source_path=str(src_path),
    )
    val = validator.Validator(mod)
    val.validate()
    val.apply_resolutions()
    cg = codegen.CodeGen(mod, TargetSpec.for_cpu(cpu))
    cg.output_path = str(out_s)
    out_s.write_text(cg.gen(), encoding="utf-8")
    return out_s


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_generated_sscr_compiles_on_both_cpus(tmp_path: Path, cpu: str):
    exported = tmp_path / "scroll_lores.has"
    write_sscr_has(load_sscr(SCREENS / "scroll_lores.sscr"), exported)
    hires_dir = tmp_path / "hires"
    hires_dir.mkdir()
    _write_tileset(hires_dir / "tiles.png")
    hires = hires_dir / "wide.has"
    write_sscr_has(
        load_sscr(
            _write_sscr(
                hires_dir / "wide.sscr",
                _sscr_body(name="wide", mode="640x256x16", screens="2 1"),
            )
        ),
        hires,
    )
    for src in (
        RUNTIME,
        BOB_MANAGER,
        SCREENS / "preview_scroll.has",
        exported,
        hires,
    ):
        _compile_has(src, tmp_path, cpu)


@pytest.mark.skipif(not VASM or not VLINK, reason="vasm/vlink not available")
def test_scroll_preview_links():
    subprocess.run(["make", "-C", str(SCREENS), "scroll"], check=True)
    assert (SCREENS / "build" / "preview_scroll.exe").is_file()


@pytest.mark.skipif(not VASM, reason="vasm not available")
@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_runtime_assembles_on_both_cpus(tmp_path: Path, cpu: str):
    out_s = _compile_has(RUNTIME, tmp_path, cpu)
    obj = tmp_path / f"sscr_runtime_{cpu}.o"
    subprocess.run(
        ["vasmm68k_mot", f"-m{cpu}", "-Fhunk", "-kick1hunks", "-o", str(obj), str(out_s)],
        check=True,
    )
    assert obj.is_file()
