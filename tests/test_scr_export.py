"""Tests for .scr format 1/2 parsing and HAS export."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from hasc import codegen, parser, validator
from hasc.target import TargetSpec
from tools.scr_export import (
    ScrError,
    codebehind_path,
    dump_scr,
    empty_map,
    ensure_codebehind,
    export_bob_catalog,
    export_has,
    load_scr,
    parse_scr_text,
    write_bob_catalog,
    write_dispatch,
    write_has,
)

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "examples" / "screens"
RUNTIME = ROOT / "runtime" / "screen_runtime.has"
BOB_MANAGER = ROOT / "runtime" / "bob_manager.has"
EMPTY_MANAGER = ROOT / "runtime" / "empty_manager.has"
VASM = shutil.which("vasmm68k_mot")
VLINK = shutil.which("vlink")


def _write_scr(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


def _write_tileset(path: Path, tile: int = 16, tiles: int = 4) -> Path:
    Image.new("RGB", (tile * tiles, tile), (32, 64, 96)).save(path)
    return path


def _maze_body(tile: int = 16, rows: list[str] | None = None) -> str:
    cols = 320 // tile
    height = 256 // tile
    if rows is None:
        rows = [" ".join("0" for _ in range(cols)) for _ in range(height)]
        rows[1] = " ".join(["1"] + ["0"] * (cols - 1))
    return (
        "SCREEN maze\n"
        "FORMAT 2\n"
        "MODE 320x256x32\n"
        "BACKGROUND COLOR 0\n"
        'TILESET "tiles.png"\n'
        f"TILE {tile}\n"
        "MAP\n"
        + "\n".join(rows)
        + "\n"
    )


def test_parse_color_lores_example():
    doc = load_scr(SCREENS / "color_lores.scr")
    assert doc.name == "color_lores"
    assert doc.mode == "320x256x32"
    assert doc.background_kind == "color"
    assert doc.color == 4
    assert doc.gfx_mode == 0
    assert doc.format_version == 1
    assert not doc.has_tiles


def test_parse_picture_hires_example():
    doc = load_scr(SCREENS / "picture_hires.scr")
    assert doc.name == "picture_hires"
    assert doc.mode == "640x256x16"
    assert doc.background_kind == "image"
    assert doc.dither == "none"
    assert doc.image_resolved == (SCREENS / "assets" / "title.png").resolve()
    assert doc.color_count == 16


def test_parse_maze_lores_example():
    doc = load_scr(SCREENS / "maze_lores.scr")
    assert doc.name == "maze_lores"
    assert doc.format_version == 2
    assert doc.has_tiles
    assert doc.tile_size == 16
    assert doc.map_width == 20
    assert doc.map_height == 16
    assert doc.map_cells is not None
    assert doc.map_cells[0][0] == 1
    assert doc.tileset_tile_count == 4


def test_rejects_unsupported_mode():
    with pytest.raises(ScrError, match="MODE must be"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256xham6\nBACKGROUND COLOR 0\n"
        )


def test_rejects_rgb_color_value():
    with pytest.raises(ScrError, match="register index"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR $024\n"
        )


def test_rejects_lores_color_index_out_of_range():
    with pytest.raises(ScrError, match="register index 0..31"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 32\n"
        )


def test_rejects_hires_color_index_out_of_range():
    with pytest.raises(ScrError, match="register index 0..15"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 640x256x16\nBACKGROUND COLOR 16\n"
        )


def test_rejects_missing_background():
    with pytest.raises(ScrError, match="missing required key"):
        parse_scr_text("SCREEN bad\nFORMAT 1\nMODE 320x256x32\n")


def test_rejects_unknown_key():
    with pytest.raises(ScrError, match="unknown key"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\nTILES 16\n"
        )


def test_rejects_dither_on_color_background():
    with pytest.raises(ScrError, match="DITHER applies only"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\nDITHER none\n"
        )


def test_format1_rejects_tileset_keys():
    with pytest.raises(ScrError, match="FORMAT 1 does not allow"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
            'TILESET "tiles.png"\nTILE 16\nMAP\n0\n'
        )


def test_format2_rejects_hires_tiles(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    with pytest.raises(ScrError, match="FORMAT 2 tiles require MODE"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 2\nMODE 640x256x16\nBACKGROUND COLOR 0\n"
            'TILESET "tiles.png"\nTILE 16\nMAP\n0\n',
            tmp_path / "bad.scr",
        )


def test_format2_rejects_picture_background(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    Image.new("RGB", (320, 256), (16, 32, 48)).save(tmp_path / "bg.png")
    with pytest.raises(ScrError, match="FORMAT 2 tiles require BACKGROUND COLOR"):
        parse_scr_text(
            _maze_body().replace('BACKGROUND COLOR 0', 'BACKGROUND IMAGE "bg.png"'),
            tmp_path / "bad.scr",
        )


def test_format2_rejects_tile_8(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    with pytest.raises(ScrError, match="TILE must be 16 or 32"):
        parse_scr_text(_maze_body(tile=16).replace("TILE 16", "TILE 8"), tmp_path / "bad.scr")


def test_format2_rejects_wrong_map_size(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    _write_scr(tmp_path / "bad.scr", _maze_body(rows=["0 0 0"]))
    with pytest.raises(ScrError, match="MAP must have"):
        load_scr(tmp_path / "bad.scr")


def test_format2_roundtrip(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    path = _write_scr(tmp_path / "maze.scr", _maze_body())
    doc = load_scr(path)
    again = parse_scr_text(dump_scr(doc), path)
    assert again.map_cells == doc.map_cells
    assert again.tile_size == 16


def test_color_export_has_show_proc_and_no_loop(tmp_path):
    doc = load_scr(SCREENS / "color_lores.scr")
    text = export_has(doc, tmp_path / "color_lores.has")
    assert "public scr_color_lores_show;" in text
    assert "ScrShowColor(4);" in text
    assert "#import image" not in text
    assert "jsr TakeSystem" not in text
    assert "call TakeSystem" not in text
    assert "while" not in text
    assert "WaitVBlank" not in text


def test_image_export_emits_matching_import(tmp_path):
    doc = load_scr(SCREENS / "picture_hires.scr")
    out = tmp_path / "picture_hires.has"
    text = export_has(doc, out)
    assert '#import image "' in text
    assert "as scr_picture_hires_pic mode=640x256x16 dither=none;" in text
    assert "public scr_picture_hires_show;" in text
    assert "ScrShowPicture(&scr_picture_hires_pic, &scr_picture_hires_pic_palette, 16);" in text
    assert "while" not in text
    assert "jsr TakeSystem" not in text
    assert "call TakeSystem" not in text


def test_maze_export_emits_tileset_and_map(tmp_path):
    doc = load_scr(SCREENS / "maze_lores.scr")
    text = export_has(doc, tmp_path / "maze_lores.has")
    assert '#import palette "' in text
    assert '#import tileset "' in text
    assert "as scr_maze_lores_tiles tile_w=16 tile_h=16 planes=5" in text
    assert "scr_maze_lores_map.w[320]" in text
    assert "public scr_maze_lores_show;" in text
    assert "ScrShowTiles(" in text
    assert "while" not in text
    assert "jsr TakeSystem" not in text
    assert "call TakeSystem" not in text
    assert "WaitVBlank" not in text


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
def test_preview_sources_compile_on_both_cpus(tmp_path, cpu):
    color_has = tmp_path / "color_lores.has"
    picture_has = tmp_path / "picture_hires.has"
    maze_has = tmp_path / "maze_lores.has"
    write_has(load_scr(SCREENS / "color_lores.scr"), color_has)
    write_has(load_scr(SCREENS / "picture_hires.scr"), picture_has)
    write_has(load_scr(SCREENS / "maze_lores.scr"), maze_has)

    for src in (
        RUNTIME,
        SCREENS / "preview.has",
        SCREENS / "preview_picture.has",
        SCREENS / "preview_maze.has",
        color_has,
        picture_has,
        maze_has,
    ):
        _compile_has(src, tmp_path, cpu)


@pytest.mark.skipif(not VASM or not VLINK, reason="vasm/vlink not available")
def test_preview_makefiles_link():
    subprocess.run(["make", "-C", str(SCREENS), "clean"], check=True)
    subprocess.run(["make", "-C", str(SCREENS)], check=True)
    subprocess.run(["make", "-C", str(SCREENS), "picture"], check=True)
    subprocess.run(["make", "-C", str(SCREENS), "maze"], check=True)
    subprocess.run(["make", "-C", str(SCREENS), "scroll"], check=True)
    assert (SCREENS / "build" / "preview_color.exe").is_file()
    assert (SCREENS / "build" / "preview_picture.exe").is_file()
    assert (SCREENS / "build" / "preview_maze.exe").is_file()
    assert (SCREENS / "build" / "preview_scroll.exe").is_file()


def _write_bob_png(path: Path) -> Path:
    Image.new("RGBA", (16, 16), (220, 40, 40, 255)).save(path)
    return path


def _bob_body() -> str:
    return (
        "SCREEN mine_room\n"
        "FORMAT 3\n"
        "MODE 320x256x32\n"
        "BACKGROUND COLOR 0\n"
        "DOUBLEBUFFER yes\n"
        'BOB player PREFAB player FROM "player.png" X 40 Y 80 '
        "VISIBLE yes PRIORITY 10 OPAQUE no\n"
        'BOB player_2 PREFAB player FROM "player.png" X 90 Y 80 '
        "VISIBLE no PRIORITY 1 OPAQUE yes\n"
    )


def test_format1_rejects_bob_and_doublebuffer():
    with pytest.raises(ScrError, match="FORMAT 1 does not allow"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
            "DOUBLEBUFFER no\n"
        )


def test_format2_rejects_bob(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    _write_bob_png(tmp_path / "player.png")
    body = _maze_body().replace(
        "BACKGROUND COLOR 0\n",
        'BACKGROUND COLOR 0\nBOB player PREFAB player FROM "player.png" X 8 Y 8\n',
    )
    with pytest.raises(ScrError, match="FORMAT 2 does not allow"):
        parse_scr_text(body, tmp_path / "bad.scr")


def test_format3_parse_and_roundtrip(tmp_path):
    _write_bob_png(tmp_path / "player.png")
    path = _write_scr(tmp_path / "mine_room.scr", _bob_body())
    doc = load_scr(path)
    assert doc.format_version == 3
    assert doc.double_buffer is True
    assert doc.has_bobs
    assert doc.bob_instances[0].name == "player"
    assert doc.bob_instances[0].priority == 10
    assert doc.bob_instances[1].visible is False
    assert doc.bob_instances[1].opaque is True
    again = parse_scr_text(dump_scr(doc), path)
    assert again.bob_instances[0].x == 40
    assert again.bob_instances[1].name == "player_2"


def test_format3_spot_parse_roundtrip_and_export(tmp_path):
    _write_bob_png(tmp_path / "player.png")
    body = (
        "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        "DOUBLEBUFFER no\n"
        'BOB hero PREFAB player FROM "player.png" X 40 Y 80\n'
        'BOB mid PREFAB player FROM "player.png" X 50 Y 90 SPOT center\n'
        'BOB pin PREFAB player FROM "player.png" X 60 Y 100 SPOT 4 12\n'
    )
    path = _write_scr(tmp_path / "room.scr", body)
    doc = load_scr(path)
    assert doc.bob_instances[0].spot_kind == "tl"
    assert doc.bob_instances[1].spot_kind == "center"
    assert doc.bob_instances[2].spot_kind == "custom"
    assert doc.bob_instances[2].spot_x == 4
    assert doc.bob_instances[2].spot_y == 12
    dumped = dump_scr(doc)
    assert "SPOT tl" in dumped
    assert "SPOT center" in dumped
    assert "SPOT 4 12" in dumped
    again = parse_scr_text(dumped, path)
    assert again.bob_instances[1].spot_kind == "center"
    assert again.bob_instances[2].spot_x == 4
    text = export_has(doc, tmp_path / "room.has")
    assert "BobSetSpot(obj_id, 4, 0, 0)" in text
    assert "BobSetSpot(obj_id, 5, 4, 12)" in text
    assert "BobSpotX(scr_room_bob_mid, 4, 0, 0)" in text
    assert "call PasteBobSpot(scr_room_bob_mid, 50, 90, 1, spot_x, spot_y);" in text
    assert "call PasteBobSpot(scr_room_bob_pin, 60, 100, 1, spot_x, spot_y);" in text


def test_format3_rejects_negative_spot(tmp_path):
    _write_bob_png(tmp_path / "player.png")
    body = (
        "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        'BOB hero PREFAB player FROM "player.png" X 8 Y 8 SPOT -1 0\n'
    )
    with pytest.raises(ScrError, match="SPOT"):
        parse_scr_text(body, tmp_path / "room.scr")


def test_format3_defaults_and_single_buffer(tmp_path):
    _write_bob_png(tmp_path / "player.png")
    path = _write_scr(
        tmp_path / "room.scr",
        "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        "DOUBLEBUFFER no\n"
        'BOB hero PREFAB hero FROM "player.png" X 8 Y 8\n',
    )
    doc = load_scr(path)
    assert doc.double_buffer is False
    assert doc.bob_instances[0].visible is True
    assert doc.bob_instances[0].priority == 0
    assert doc.bob_instances[0].opaque is False
    assert doc.bob_instances[0].spot_kind == "tl"


def test_format3_bob_export_creates_and_pastes(tmp_path):
    _write_bob_png(tmp_path / "player.png")
    path = _write_scr(tmp_path / "mine_room.scr", _bob_body())
    text = export_has(load_scr(path), tmp_path / "mine_room.has")
    assert "extern var player: int;" in text
    assert "CreateBob(&player, 0)" in text
    assert "PasteBobSpot(scr_mine_room_bob_player_2, 90, 80, 0, spot_x, spot_y);" not in text
    assert "call PasteBobSpot(scr_mine_room_bob_player, 40, 80, 1, spot_x, spot_y);" in text
    assert "call SwapScreen();" in text
    assert "public scr_mine_room_release;" in text
    assert 'BobRegister("player", scr_mine_room_bob_player, 40, 80, 1, 10, 0)' in text
    assert "BobSetSpot(obj_id, 0, 0, 0)" in text
    assert "BobCatalogRegister()" in text
    assert "call BobMgrReset();" in text
    assert "call DestroyBob(scr_mine_room_bob_player);" not in text
    assert "public scr_mine_room_bob_player;" in text
    assert "HeapInit" not in text
    assert "while" not in text


def test_format3_priority_pastes_highest_last(tmp_path):
    _write_bob_png(tmp_path / "player.png")
    body = (
        "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        "DOUBLEBUFFER no\n"
        'BOB low PREFAB player FROM "player.png" X 10 Y 10 PRIORITY 1\n'
        'BOB high PREFAB player FROM "player.png" X 12 Y 12 PRIORITY 9\n'
    )
    path = _write_scr(tmp_path / "room.scr", body)
    text = export_has(load_scr(path), tmp_path / "room.has")
    low = text.index("call PasteBobSpot(scr_room_bob_low, 10, 10, 1, spot_x, spot_y);")
    high = text.index("call PasteBobSpot(scr_room_bob_high, 12, 12, 1, spot_x, spot_y);")
    assert low < high
    assert "ScrShowColorOnce(0)" in text
    assert "call SwapScreen();" not in text


def test_dispatch_destroy_calls_release(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "title.scr").write_text(
        "SCREEN title\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")
    dispatch = (tmp_path / "build" / "screens" / "screen_dispatch.has").read_text(
        encoding="utf-8"
    )
    assert "result = scr_title_destroy();" in dispatch
    assert "return scr_title_release();" in dispatch


def test_format3_atlas_export_uses_shared_palette(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "walk.xml").write_text("<TextureAtlas imagePath='walk.png'/>\n", encoding="utf-8")
    Image.new("RGBA", (16, 8), (1, 2, 3, 255)).save(assets / "walk.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/walk.xml" as walk;\n',
        encoding="utf-8",
    )
    path = _write_scr(
        assets / "room.scr",
        "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        'BOB walk0 PREFAB walk_frame_0 FROM "walk.xml" FRAME frame_0.png X 10 Y 10\n',
    )
    text = export_has(load_scr(path), tmp_path / "build" / "screens" / "room.has")
    assert "extern var walk_frame_0: int;" in text
    assert "extern var walk_palette: int;" in text
    assert "call LoadPalette(&walk_palette, 32);" in text
    assert "CreateBob(&walk_frame_0, 0)" in text


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_format3_bob_export_compiles_on_both_cpus(tmp_path, cpu):
    _write_bob_png(tmp_path / "player.png")
    path = _write_scr(tmp_path / "mine_room.scr", _bob_body())
    write_has(load_scr(path), tmp_path / "mine_room.has")
    write_has(load_scr(SCREENS / "color_lores.scr"), tmp_path / "color_lores.has")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "player.png" as player planes=5;\n',
        encoding="utf-8",
    )
    write_bob_catalog(tmp_path, tmp_path / "bob_catalog.has")
    for src in (
        RUNTIME,
        BOB_MANAGER,
        tmp_path / "bob_catalog.has",
        tmp_path / "mine_room.has",
        tmp_path / "color_lores.has",
    ):
        _compile_has(src, tmp_path, cpu)


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_format3_atlas_export_compiles_on_both_cpus(tmp_path, cpu):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "walk.xml").write_text("<TextureAtlas imagePath='walk.png'/>\n", encoding="utf-8")
    Image.new("RGBA", (16, 8), (1, 2, 3, 255)).save(assets / "walk.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/walk.xml" as walk;\n',
        encoding="utf-8",
    )
    path = _write_scr(
        assets / "room.scr",
        "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        'BOB walk0 PREFAB walk_frame_0 FROM "walk.xml" FRAME frame_0.png X 10 Y 10\n',
    )
    write_has(load_scr(path), tmp_path / "room.has")
    _compile_has(tmp_path / "room.has", tmp_path, cpu)
    _compile_has(RUNTIME, tmp_path, cpu)


def test_empty_map_helper():
    grid = empty_map(32)
    assert len(grid) == 8
    assert len(grid[0]) == 10
    assert grid[0][0] == 0


def test_codebehind_written_once_and_survives_export(tmp_path):
    scr = tmp_path / "assets" / "mine_room.scr"
    scr.parent.mkdir()
    scr.write_text(
        "SCREEN mine_room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    companion = ensure_codebehind(scr)
    assert companion == codebehind_path(scr)
    text = companion.read_text(encoding="utf-8")
    assert "proc scr_mine_room_init()" in text
    assert "proc scr_mine_room_action()" in text
    assert "proc scr_mine_room_destroy()" in text
    assert "return scr_mine_room_show();" in text
    assert '#include "../build/screens/screen_ids.has";' in text

    companion.write_text(text + "// user edit\n", encoding="utf-8")
    write_has(load_scr(scr), tmp_path / "build" / "screens" / "mine_room.has")
    ensure_codebehind(scr)
    again = companion.read_text(encoding="utf-8")
    assert "// user edit" in again
    generated = (tmp_path / "build" / "screens" / "mine_room.has").read_text(encoding="utf-8")
    assert "public scr_mine_room_show;" in generated
    assert "while" not in generated
    assert "scr_mine_room_init" not in generated


def test_dispatch_ids_and_empty_project(tmp_path):
    write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")
    empty = (tmp_path / "build" / "screens" / "screen_dispatch.has").read_text(encoding="utf-8")
    assert "return 0;" in empty
    assert "ScreenDispatchFirst" in empty

    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "title.scr").write_text(
        "SCREEN title\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    (assets / "mine_room.scr").write_text(
        "SCREEN mine_room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")
    ids = (tmp_path / "build" / "screens" / "screen_ids.has").read_text(encoding="utf-8")
    dispatch = (tmp_path / "build" / "screens" / "screen_dispatch.has").read_text(
        encoding="utf-8"
    )
    assert "const SCR_ID_mine_room = 1;" in ids
    assert "const SCR_ID_title = 2;" in ids
    assert "return SCR_ID_mine_room;" in dispatch
    assert "return scr_title_action();" in dispatch

    (assets / "new_screen.scr").write_text(
        "SCREEN lv1\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 3\n",
        encoding="utf-8",
    )
    write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")
    ids = (tmp_path / "build" / "screens" / "screen_ids.has").read_text(encoding="utf-8")
    dispatch = (tmp_path / "build" / "screens" / "screen_dispatch.has").read_text(
        encoding="utf-8"
    )
    assert "const SCR_ID_lv1 = 1;" in ids
    assert "return scr_lv1_init();" in dispatch


def test_first_screen_flag_selects_dispatch_start(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "title.scr").write_text(
        "SCREEN title\nFORMAT 1\nMODE 320x256x32\nFIRST yes\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    (assets / "mine_room.scr").write_text(
        "SCREEN mine_room\nFORMAT 1\nMODE 320x256x32\nFIRST no\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    assert load_scr(assets / "title.scr").first is True
    write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")
    dispatch = (tmp_path / "build" / "screens" / "screen_dispatch.has").read_text(
        encoding="utf-8"
    )
    assert "return SCR_ID_title;" in dispatch
    assert "return SCR_ID_mine_room;" not in dispatch.split("proc ScreenDispatchFirst")[1].split("proc ")[0]

    (assets / "mine_room.scr").write_text(
        "SCREEN mine_room\nFORMAT 1\nMODE 320x256x32\nFIRST yes\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    with pytest.raises(ScrError, match="only one screen can be FIRST yes"):
        write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")


def _write_tiny_screen_project(root: Path) -> None:
    (root / "assets").mkdir()
    (root / "build" / "screens").mkdir(parents=True)
    (root / "rozgefac_assets.has").write_text("// empty\n", encoding="utf-8")
    (root / "assets" / "color_lores.scr").write_text(
        "SCREEN color_lores\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    ensure_codebehind(root / "assets" / "color_lores.scr")
    write_has(
        load_scr(root / "assets" / "color_lores.scr"),
        root / "build" / "screens" / "color_lores.has",
    )
    write_dispatch(root, root / "build" / "screens" / "screen_dispatch.has")
    templates = ROOT / "rozgefac" / "templates"
    (root / "screen_main.has").write_text(
        (templates / "screen_main.has.template").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    main = (templates / "main.has.template").read_text(encoding="utf-8")
    (root / "main.has").write_text(main.replace("{{PROJECT_NAME}}", "demo"), encoding="utf-8")


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_codebehind_project_compiles_on_both_cpus(tmp_path, cpu):
    _write_tiny_screen_project(tmp_path)
    for src in (
        RUNTIME,
        tmp_path / "build" / "screens" / "color_lores.has",
        tmp_path / "assets" / "color_lores.has",
        tmp_path / "build" / "screens" / "screen_dispatch.has",
        tmp_path / "screen_main.has",
        tmp_path / "main.has",
    ):
        _compile_has(src, tmp_path, cpu)


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_empty_screen_project_compiles_on_both_cpus(tmp_path, cpu):
    (tmp_path / "build" / "screens").mkdir(parents=True)
    (tmp_path / "rozgefac_assets.has").write_text("// empty\n", encoding="utf-8")
    write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")
    templates = ROOT / "rozgefac" / "templates"
    (tmp_path / "screen_main.has").write_text(
        (templates / "screen_main.has.template").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    main = (templates / "main.has.template").read_text(encoding="utf-8")
    (tmp_path / "main.has").write_text(main.replace("{{PROJECT_NAME}}", "demo"), encoding="utf-8")
    for src in (
        tmp_path / "build" / "screens" / "screen_dispatch.has",
        tmp_path / "screen_main.has",
        tmp_path / "main.has",
    ):
        _compile_has(src, tmp_path, cpu)


def test_bob_catalog_registers_bob_and_atlas_frames(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "player.png").write_bytes(b"")
    (assets / "walk.xml").write_text(
        "<TextureAtlas imagePath='walk.png'>"
        "<sprite n='frame_0.png' x='0' y='0' w='16' h='8'/>"
        "<sprite n='skip.png' x='0' y='0' w='16' h='8'/>"
        "</TextureAtlas>\n",
        encoding="utf-8",
    )
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "assets/player.png" as player planes=5;\n'
        '#import atlas "assets/walk.xml" as walk sprites=frame_0;\n',
        encoding="utf-8",
    )
    text = export_bob_catalog(tmp_path)
    assert 'BobRegisterPrefab("player", &player)' in text
    assert 'BobRegisterPrefab("walk_frame_0", &walk_frame_0)' in text
    assert "walk_skip" not in text
    empty = export_bob_catalog(tmp_path / "missing")
    assert "return 0;" in empty
    assert "BobRegisterPrefab" not in empty.split("proc BobCatalogRegister", 1)[1]


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_bob_manager_and_name_api_compile_on_both_cpus(tmp_path, cpu):
    probe = tmp_path / "bob_mgr_probe.has"
    probe.write_text(
        "\n".join(
            [
                "#pragma lockreg(a5);",
                "extern func BobMgrReset() -> int;",
                "extern func BobRegisterPrefab(name: ptr, descriptor: int) -> int;",
                "extern func BobFind(name: ptr) -> int;",
                "extern func BobMove(id: int, x: int, y: int) -> int;",
                "extern func BobInstantiate(prefab_name: ptr, x: int, y: int) -> int;",
                "extern func BobInstantiateAs(prefab_name: ptr, instance_name: ptr, x: int, y: int) -> int;",
                "extern func BobDestroy(id: int) -> int;",
                "extern func BobDrawVisible() -> int;",
                "extern func BobSetSpot(id: int, kind: int, custom_x: int, custom_y: int) -> int;",
                "extern func PasteBobSpot(handle: int, x: int, y: int, mode: int, spot_x: int, spot_y: int) -> void;",
                "extern func BobHandle(id: int) -> int;",
                "extern var player: int;",
                "code probe:",
                "    proc main() -> int {",
                "        var id: int;",
                "        var handle: int;",
                "        call BobRegisterPrefab(\"player\", &player);",
                "        id = BobFind(\"player\");",
                "        call BobMove(id, 12, 20);",
                "        id = BobInstantiate(\"player\", 8, 8);",
                "        id = BobInstantiateAs(\"player\", \"hero\", 16, 16);",
                "        call BobSetSpot(id, 4, 0, 0);",
                "        handle = BobHandle(id);",
                "        call PasteBobSpot(handle, 16, 16, 1, 8, 8);",
                "        call BobDrawVisible();",
                "        call BobDestroy(id);",
                "        call BobMgrReset();",
                "        return 0;",
                "    }",
                "",
            ]
        ),
        encoding="utf-8",
    )
    _compile_has(BOB_MANAGER, tmp_path, cpu)
    _compile_has(probe, tmp_path, cpu)
    (tmp_path / "rozgefac_assets.has").write_text("// empty\n", encoding="utf-8")
    write_bob_catalog(tmp_path, tmp_path / "bob_catalog.has")
    _compile_has(tmp_path / "bob_catalog.has", tmp_path, cpu)


def _write_walk_clip(root: Path) -> Path:
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    _write_bob_png(assets / "hero.png")
    Image.new("RGBA", (16, 16), (40, 40, 220, 255)).save(assets / "hero2.png")
    clip = assets / "walk.anim"
    clip.write_text(
        "ANIM walk\n"
        "DELAY 4\n"
        "TYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png"\n'
        'FRAME PREFAB hero2 FROM "hero2.png"\n',
        encoding="utf-8",
    )
    return clip


def _anim_body() -> str:
    return (
        "SCREEN room\n"
        "FORMAT 3\n"
        "MODE 320x256x32\n"
        "BACKGROUND COLOR 0\n"
        "DOUBLEBUFFER yes\n"
        'ANIM walker PREFAB walk FROM "walk.anim" X 40 Y 80 '
        "VISIBLE yes PRIORITY 10 OPAQUE no\n"
    )


def test_format1_rejects_anim():
    with pytest.raises(ScrError, match="FORMAT 1 does not allow"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
            'ANIM walker PREFAB walk FROM "walk.anim" X 8 Y 8\n'
        )


def test_format2_rejects_anim(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    body = _maze_body().replace(
        "BACKGROUND COLOR 0\n",
        'BACKGROUND COLOR 0\nANIM walker PREFAB walk FROM "walk.anim" X 8 Y 8\n',
    )
    with pytest.raises(ScrError, match="FORMAT 2 does not allow"):
        parse_scr_text(body, tmp_path / "bad.scr")


def test_format3_anim_parse_and_roundtrip(tmp_path):
    _write_walk_clip(tmp_path)
    path = _write_scr(tmp_path / "assets" / "room.scr", _anim_body())
    doc = load_scr(path)
    assert doc.format_version == 3
    assert doc.has_anims
    assert not doc.has_bobs
    assert doc.anim_instances[0].name == "walker"
    assert doc.anim_instances[0].prefab == "walk"
    assert doc.anim_instances[0].clip is not None
    assert doc.anim_instances[0].clip.delay == 4
    again = parse_scr_text(dump_scr(doc), path)
    assert again.anim_instances[0].x == 40
    assert again.anim_instances[0].spot_kind == "tl"
    assert "ANIM walker" in dump_scr(doc)
    assert "SPOT tl" in dump_scr(doc)


def test_format3_rejects_duplicate_bob_and_anim_names(tmp_path):
    _write_walk_clip(tmp_path)
    _write_bob_png(tmp_path / "assets" / "player.png")
    body = (
        _anim_body()
        + 'BOB walker PREFAB player FROM "player.png" X 8 Y 8\n'
    )
    with pytest.raises(ScrError, match="duplicate"):
        parse_scr_text(body, tmp_path / "assets" / "room.scr")


def test_format3_anim_prefab_must_match_clip(tmp_path):
    _write_walk_clip(tmp_path)
    body = _anim_body().replace("PREFAB walk", "PREFAB other")
    with pytest.raises(ScrError, match="does not match clip name"):
        parse_scr_text(body, tmp_path / "assets" / "room.scr")


def test_format3_anim_export_creates_plays_and_ticks(tmp_path):
    _write_walk_clip(tmp_path)
    path = _write_scr(tmp_path / "assets" / "room.scr", _anim_body())
    text = export_has(load_scr(path), tmp_path / "build" / "screens" / "room.has")
    assert "extern var hero: int;" in text
    assert "extern var hero2: int;" in text
    assert "CreateBobAnimation(&hero, 4, 0)" in text
    assert "AddBobAnimationFrame(scr_room_anim_walker, &hero2, 4)" in text
    assert "call PlayBobAnimation(scr_room_anim_walker, 1);" in text
    assert 'BobRegisterAnim("walker", scr_room_anim_walker, 40, 80, 1, 10, 0)' in text
    assert "public scr_room_animate;" in text
    assert "proc scr_room_animate()" in text
    assert "call SwapScreen();" in text
    assert "if (ScrCaptureBackdrop() < 0)" in text
    assert "call BobRememberVisible();" in text
    assert "if (BobEraseVisible(ScrBackdrop()) < 0)" in text
    assert "call BobAdvanceAnims();" in text
    assert "call BobPasteVisible();" in text
    animate = text.split("proc scr_room_animate()", 1)[1]
    assert "ScrShowColorOnce" not in animate
    assert "ScrShowTilesOnce" not in animate
    assert "call BobMgrReset();" in text
    assert "while" not in text


def test_dispatch_anim_ticks_only_on_stay(tmp_path):
    _write_walk_clip(tmp_path)
    _write_scr(tmp_path / "assets" / "room.scr", _anim_body())
    (tmp_path / "assets" / "title.scr").write_text(
        "SCREEN title\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")
    dispatch = (tmp_path / "build" / "screens" / "screen_dispatch.has").read_text(
        encoding="utf-8"
    )
    assert "extern func scr_room_animate() -> int;" in dispatch
    assert "result = scr_room_action();" in dispatch
    assert "return scr_room_animate();" in dispatch
    assert "return scr_title_action();" in dispatch
    assert "scr_title_animate" not in dispatch
    stay = dispatch.index("if (result != 0)")
    animate = dispatch.index("return scr_room_animate();")
    assert stay < animate


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_format3_anim_export_compiles_on_both_cpus(tmp_path, cpu):
    _write_walk_clip(tmp_path)
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "assets/hero.png" as hero planes=5;\n'
        '#import bob "assets/hero2.png" as hero2 planes=5;\n',
        encoding="utf-8",
    )
    path = _write_scr(tmp_path / "assets" / "room.scr", _anim_body())
    write_has(load_scr(path), tmp_path / "build" / "screens" / "room.has")
    write_dispatch(tmp_path, tmp_path / "build" / "screens" / "screen_dispatch.has")
    write_bob_catalog(tmp_path, tmp_path / "build" / "screens" / "bob_catalog.has")
    for src in (
        RUNTIME,
        BOB_MANAGER,
        tmp_path / "build" / "screens" / "bob_catalog.has",
        tmp_path / "build" / "screens" / "room.has",
        tmp_path / "build" / "screens" / "screen_dispatch.has",
    ):
        _compile_has(src, tmp_path, cpu)


def _write_xml_tileset(folder: Path, stem: str = "tiles", tile: int = 16, count: int = 2) -> Path:
    sheet = Image.new("RGBA", (tile * count, tile), (0, 0, 0, 0))
    for index in range(count):
        color = (0, 180, 40, 255) if index == 0 else (20, 40, 200, 255)
        tile_img = Image.new("RGBA", (tile, tile), color)
        sheet.paste(tile_img, (index * tile, 0))
    sheet.save(folder / f"{stem}.png")
    sprites = "\n".join(
        f'  <sprite n="tile_{index}.png" x="{index * tile}" y="0" w="{tile}" h="{tile}"/>'
        for index in range(count)
    )
    xml = folder / f"{stem}.xml"
    xml.write_text(
        '<?xml version="1.0"?>\n'
        f'<TextureAtlas imagePath="{stem}.png" width="{tile * count}" height="{tile}">\n'
        f"{sprites}\n"
        "</TextureAtlas>\n",
        encoding="utf-8",
    )
    return xml


def _xml_maze_body(tile: int = 16) -> str:
    cols = 320 // tile
    height = 256 // tile
    rows = [" ".join("0" for _ in range(cols)) for _ in range(height)]
    rows[0] = " ".join(["1"] + ["0"] * (cols - 1))
    return (
        "SCREEN maze\n"
        "FORMAT 2\n"
        "MODE 320x256x32\n"
        "BACKGROUND COLOR 0\n"
        'TILESET "tiles.xml"\n'
        f"TILE {tile}\n"
        "MAP\n"
        + "\n".join(rows)
        + "\n"
    )


def test_xml_tileset_parse_counts_frames_in_xml_order(tmp_path):
    _write_xml_tileset(tmp_path)
    path = _write_scr(tmp_path / "maze.scr", _xml_maze_body())
    doc = load_scr(path)
    assert doc.tileset_tile_count == 2
    assert doc.map_cells is not None
    assert doc.map_cells[0][0] == 1


def test_xml_tileset_rejects_mixed_frame_sizes(tmp_path):
    Image.new("RGBA", (32, 16), (10, 20, 30, 255)).save(tmp_path / "tiles.png")
    (tmp_path / "tiles.xml").write_text(
        '<?xml version="1.0"?>\n'
        '<TextureAtlas imagePath="tiles.png" width="32" height="16">\n'
        '  <sprite n="a.png" x="0" y="0" w="16" h="16"/>\n'
        '  <sprite n="b.png" x="16" y="0" w="8" h="16"/>\n'
        "</TextureAtlas>\n",
        encoding="utf-8",
    )
    with pytest.raises(ScrError, match="expected 16x16"):
        load_scr(_write_scr(tmp_path / "maze.scr", _xml_maze_body()))


def test_xml_tileset_export_imports_private_palette(tmp_path):
    _write_xml_tileset(tmp_path)
    path = _write_scr(tmp_path / "maze.scr", _xml_maze_body())
    text = export_has(load_scr(path), tmp_path / "maze.has")
    assert '#import tileset "' in text
    assert "tiles.xml" in text
    assert '#import palette "' not in text
    assert "ScrShowTiles(&scr_maze_tiles_palette, 32, &scr_maze_tiles," in text


def test_shared_palette_screen_export_uses_registry_symbols(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    Image.new("RGBA", (16, 16), (255, 0, 0, 255)).save(assets / "heroes.png")
    (assets / "heroes.xml").write_text(
        '<?xml version="1.0"?>\n'
        '<TextureAtlas imagePath="heroes.png" width="16" height="16">\n'
        '  <sprite n="hero.png" x="0" y="0" w="16" h="16"/>\n'
        "</TextureAtlas>\n",
        encoding="utf-8",
    )
    _write_xml_tileset(assets)
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/heroes.xml" as heroes planes=5 palette=game;\n'
        '#import tileset "assets/tiles.xml" as level tile_w=16 tile_h=16 planes=5 palette=game;\n',
        encoding="utf-8",
    )
    body = (
        "SCREEN room\n"
        "FORMAT 3\n"
        "MODE 320x256x32\n"
        "BACKGROUND COLOR 0\n"
        "DOUBLEBUFFER yes\n"
        'BOB player PREFAB heroes_hero FROM "heroes.xml" FRAME hero.png X 16 Y 16\n'
        'TILESET "tiles.xml"\n'
        "TILE 16\n"
        "MAP\n"
        + "\n".join(
            [" ".join(["1"] + ["0"] * 19)]
            + [" ".join("0" for _ in range(20)) for _ in range(15)]
        )
        + "\n"
    )
    path = _write_scr(assets / "room.scr", body)
    text = export_has(load_scr(path), tmp_path / "build" / "screens" / "room.has")
    assert "extern var game: int;" in text
    assert "extern var level: int;" in text
    assert "extern var heroes_hero: int;" in text
    assert '#import palette "' not in text
    assert '#import tileset "' not in text
    assert "ScrShowTiles(&game, 32, &level," in text
    words = __import__("tools.scr_export", fromlist=["shared_palette_words"]).shared_palette_words(
        tmp_path, "game"
    )
    assert 0xF00 in words
    assert any((word & 0x0F0) >= 0x0A0 for word in words)


def test_png_tileset_export_keeps_local_palette_import(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    path = _write_scr(tmp_path / "maze.scr", _maze_body())
    text = export_has(load_scr(path), tmp_path / "maze.has")
    assert '#import palette "' in text
    assert "match_palette=scr_maze_pal" in text


def _empty_body() -> str:
    return (
        "SCREEN room\n"
        "FORMAT 3\n"
        "MODE 320x256x32\n"
        "BACKGROUND COLOR 0\n"
        "DOUBLEBUFFER yes\n"
        "EMPTY door X 40 Y 80 W 32 H 16 ACTIVE yes\n"
        "EMPTY trap X 10 Y 10 W 8 H 8 ACTIVE no\n"
    )


def test_format1_rejects_empty():
    with pytest.raises(ScrError, match="FORMAT 1 does not allow"):
        parse_scr_text(
            "SCREEN bad\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
            "EMPTY door X 8 Y 8 W 16 H 16\n"
        )


def test_format2_rejects_empty(tmp_path):
    _write_tileset(tmp_path / "tiles.png")
    body = _maze_body().replace(
        "BACKGROUND COLOR 0\n",
        "BACKGROUND COLOR 0\nEMPTY door X 8 Y 8 W 16 H 16\n",
    )
    with pytest.raises(ScrError, match="FORMAT 2 does not allow"):
        parse_scr_text(body, tmp_path / "bad.scr")


def test_format3_empty_parse_roundtrip_and_export(tmp_path):
    path = _write_scr(tmp_path / "room.scr", _empty_body())
    doc = load_scr(path)
    assert doc.format_version == 3
    assert doc.has_empties
    assert not doc.has_bobs
    assert doc.empty_instances[0].name == "door"
    assert doc.empty_instances[0].width == 32
    assert doc.empty_instances[1].active is False
    again = parse_scr_text(dump_scr(doc), path)
    assert again.empty_instances[0].x == 40
    assert "EMPTY door X 40 Y 80 W 32 H 16 ACTIVE yes" in dump_scr(doc)
    omitted = parse_scr_text(
        "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        "EMPTY gate X 8 Y 8 W 16 H 16\n"
    )
    assert omitted.empty_instances[0].active is True
    text = export_has(doc, tmp_path / "room.has")
    assert "call EmptyMgrReset();" in text
    assert 'EmptyRegister("door", 40, 80, 32, 16, 1)' in text
    assert 'EmptyRegister("trap", 10, 10, 8, 8, 0)' in text
    assert "CreateBob" not in text
    assert "PasteBob" not in text


def test_empty_rejects_bad_size_and_offscreen():
    with pytest.raises(ScrError, match="at least 1x1"):
        parse_scr_text(
            "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
            "EMPTY door X 8 Y 8 W 0 H 16\n"
        )
    with pytest.raises(ScrError, match="outside the"):
        parse_scr_text(
            "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
            "EMPTY door X 300 Y 8 W 32 H 16\n"
        )


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_empty_manager_and_screen_compile_on_both_cpus(tmp_path, cpu):
    probe = tmp_path / "empty_mgr_probe.has"
    probe.write_text(
        "\n".join(
            [
                "#pragma lockreg(a5);",
                "extern func EmptyMgrReset() -> int;",
                "extern func EmptyRegister(name: ptr, x: int, y: int, w: int, h: int, active: int) -> int;",
                "extern func EmptyFind(name: ptr) -> int;",
                "extern func EmptyName(id: int) -> ptr;",
                "extern func EmptySetActive(id: int, active: int) -> int;",
                "extern func EmptyGetActive(id: int) -> int;",
                "extern func EmptyHit(x: int, y: int, w: int, h: int) -> int;",
                "code probe:",
                "    proc main() -> int {",
                "        var id: int;",
                "        var hit: int;",
                "        var name: ptr;",
                "        call EmptyMgrReset();",
                '        id = EmptyRegister("door", 40, 80, 32, 16, 1);',
                '        hit = EmptyHit(48, 84, 8, 8);',
                "        name = EmptyName(hit);",
                "        call EmptySetActive(id, 0);",
                "        if (EmptyGetActive(id) != 0) {",
                "            return -1;",
                "        }",
                '        if (EmptyFind("door") != id) {',
                "            return -1;",
                "        }",
                "        if (name == 0) {",
                "            return -1;",
                "        }",
                "        call EmptyMgrReset();",
                "        return 0;",
                "    }",
                "",
            ]
        ),
        encoding="utf-8",
    )
    path = _write_scr(tmp_path / "room.scr", _empty_body())
    write_has(load_scr(path), tmp_path / "room.has")
    _compile_has(EMPTY_MANAGER, tmp_path, cpu)
    _compile_has(probe, tmp_path, cpu)
    _compile_has(tmp_path / "room.has", tmp_path, cpu)
    _compile_has(RUNTIME, tmp_path, cpu)
