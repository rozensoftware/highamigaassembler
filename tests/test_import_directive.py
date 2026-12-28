"""Tests for #import bob|palette|sprite|…|image preprocessor directives."""
from pathlib import Path

import pytest

pytest.importorskip("PIL.Image")

from tests.tools_helpers import make_png  # noqa: E402
from hasc import parser, validator, codegen  # noqa: E402
from hasc.target import TargetSpec, CpuTarget  # noqa: E402
from hasc import asset_import as aim  # noqa: E402


def _compile(src: str, tmp_path: Path, base_dir: Path, force: bool = False):
    out_s = tmp_path / "out.s"
    gen_dir = tmp_path / "gen"
    mod = parser.parse(
        src,
        base_dir=str(base_dir),
        asset_outdir=str(gen_dir),
        force_assets=force,
    )
    val = validator.Validator(mod)
    warnings = val.validate()
    val.apply_resolutions()
    cg = codegen.CodeGen(mod, TargetSpec.for_cpu(CpuTarget.M68000.value))
    cg.output_path = str(out_s)
    asm = cg.gen()
    out_s.write_text(asm, encoding="utf-8")
    return mod, asm, gen_dir, warnings


class TestImportBob:
    def test_bob_generates_chip_section_and_label(self, tmp_path: Path):
        png = make_png(tmp_path / "player.png", 16, 4)
        src = (
            f'#import bob "{png.name}" as player_bob planes=2;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        assert len(mod.asset_imports) == 1
        assert mod.asset_imports[0].label == "player_bob"
        gen = gen_dir / "player_bob.s"
        assert gen.exists()
        text = gen.read_text(encoding="utf-8")
        assert "SECTION bobs,DATA_C" in text.replace("\t", " ")
        assert "player_bob:" in text
        assert "INCLUDE" in asm
        assert "player_bob.s" in asm

    def test_address_of_import_label(self, tmp_path: Path):
        png = make_png(tmp_path / "bob.png", 16, 2)
        src = (
            f'#import bob "{png.name}" as my_bob planes=2;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &my_bob;\n"
            "        return p;\n"
            "    }\n"
        )
        _, asm, _, _ = _compile(src, tmp_path, tmp_path)
        assert "lea my_bob" in asm
        assert "my_bob.s" in asm


class TestImportPalette:
    def test_palette_emits_color_words(self, tmp_path: Path):
        png = make_png(tmp_path / "sky.png", 8, 8)
        src = (
            f'#import palette "{png.name}" as sky_pal colors=16 dither=none;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &sky_pal;\n"
            "        return 0;\n"
            "    }\n"
        )
        _, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        text = (gen_dir / "sky_pal.s").read_text(encoding="utf-8")
        assert "sky_pal:" in text
        assert text.count("DC.W") == 16
        assert "lea sky_pal" in asm


class TestImportSprite:
    def test_sprite_16px_generates_template(self, tmp_path: Path):
        png = make_png(tmp_path / "bullet.png", 16, 8)
        src = (
            f'#import sprite "{png.name}" as bullet dither=none;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &bullet;\n"
            "        return p;\n"
            "    }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        assert mod.asset_imports[0].kind == "sprite"
        assert mod.asset_imports[0].options["planes"] == 2
        text = (gen_dir / "bullet.s").read_text(encoding="utf-8")
        assert "2 bitplanes" in text or "4 colors" in text.lower() or "4 colours" in text.lower()
        assert "bullet:" in text
        assert "sprite_templates" in text.replace("\t", " ")
        assert "lea bullet" in asm

    def test_sprite_rejects_non_16_width(self, tmp_path: Path):
        png = make_png(tmp_path / "wide.png", 32, 8)
        src = (
            f'#import sprite "{png.name}" as wide_spr;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="exactly 16 pixels wide"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_sprite_rejects_planes_not_2(self, tmp_path: Path):
        png = make_png(tmp_path / "s.png", 16, 4)
        src = (
            f'#import sprite "{png.name}" as s planes=5;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="2 bitplanes"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))


class TestImportBobAddWord:
    def test_add_word_widens_stored_header(self, tmp_path: Path):
        png = make_png(tmp_path / "shift.png", 16, 2)
        src = (
            f'#import bob "{png.name}" as shift_bob planes=2 add_word;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        _, _, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        text = (gen_dir / "shift_bob.s").read_text(encoding="utf-8")
        # add_word widens the blit row; the data header keeps the visible width.
        assert "converted width=32px" in text or "converted width=32" in text
        assert "shift_bob_data:" in text
        header = text.split("shift_bob_data:", 1)[1]
        assert "DC.W\t16" in header.split("shift_bob_mask:", 1)[0]


class TestImportCacheAndErrors:
    def test_cache_skips_rewrite(self, tmp_path: Path):
        png = make_png(tmp_path / "c.png", 16, 2)
        src = (
            f'#import bob "{png.name}" as c_bob planes=2;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        mod1, _, gen_dir, _ = _compile(src, tmp_path, tmp_path, force=True)
        gen = Path(mod1.asset_imports[0].gen_path)
        mtime1 = gen.stat().st_mtime
        import time
        time.sleep(0.05)
        mod2, _, _, _ = _compile(src, tmp_path, tmp_path, force=False)
        mtime2 = Path(mod2.asset_imports[0].gen_path).stat().st_mtime
        assert mtime2 == mtime1

    def test_missing_as_errors(self, tmp_path: Path):
        png = make_png(tmp_path / "x.png", 8, 2)
        src = (
            f'#import bob "{png.name}" planes=2;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="as <label>"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_unknown_kind_errors(self, tmp_path: Path):
        png = make_png(tmp_path / "x.png", 8, 2)
        src = (
            f'#import tiles "{png.name}" as t;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="invalid #import"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_missing_file_errors(self, tmp_path: Path):
        src = (
            '#import bob "nope.png" as missing_bob;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="not found"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_ifdef_inactive_skips_import(self, tmp_path: Path):
        png = make_png(tmp_path / "hidden.png", 8, 2)
        src = (
            "#ifdef NEVER_DEFINED\n"
            f'#import bob "{png.name}" as hidden_bob planes=2;\n'
            "#endif\n"
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        mod = parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))
        assert mod.asset_imports == []
        assert not (tmp_path / "gen" / "hidden_bob.s").exists()


class TestImportAtlas:
    def test_atlas_registers_palette_and_frames(self, tmp_path: Path):
        # Build a tiny TexturePacker-compatible atlas in tmp_path.
        from PIL import Image

        sheet = Image.new("RGBA", (32, 4), (255, 0, 0, 255))
        sheet.save(tmp_path / "sheet.png")
        (tmp_path / "sheet.xml").write_text(
            '<?xml version="1.0"?>\n'
            '<TextureAtlas imagePath="sheet.png" width="32" height="4">\n'
            '  <sprite n="a.png" x="0" y="0" w="16" h="4"/>\n'
            '  <sprite n="b.png" x="16" y="0" w="16" h="4"/>\n'
            "</TextureAtlas>\n",
            encoding="utf-8",
        )
        src = (
            '#import atlas "sheet.xml" as hero planes=2 shared_palette add_word;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &hero_palette;\n"
            "        var a: int = &hero_a;\n"
            "        var b: int = &hero_b;\n"
            "        return p;\n"
            "    }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        assert mod.asset_imports[0].kind == "atlas"
        labels = set(mod.asset_imports[0].labels)
        assert "hero_palette" in labels
        assert "hero_a" in labels
        assert "hero_b" in labels
        assert (gen_dir / "hero_atlas.s").is_file()
        assert (gen_dir / "hero_palette.s").is_file()
        assert "hero_atlas.s" in asm
        assert "lea hero_palette" in asm
        assert "lea hero_a" in asm
        master = (gen_dir / "hero_atlas.s").read_text(encoding="utf-8")
        assert "hero_palette.s" in master
        assert "hero_a.s" in master

    def test_atlas_rejects_sprite_kind(self, tmp_path: Path):
        (tmp_path / "x.xml").write_text(
            '<TextureAtlas imagePath="x.png" width="1" height="1"/>\n',
            encoding="utf-8",
        )
        src = (
            '#import atlas "x.xml" as a kind=sprite;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="kind=bob only"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))


class TestImportTilesetTilemap:
    def test_tileset_and_tilemap_separate(self, tmp_path: Path):
        png = make_png(tmp_path / "tiles.png", 32, 16)
        (tmp_path / "map.tmx").write_text(
            '<?xml version="1.0"?>\n'
            '<map orientation="orthogonal" width="2" height="2" '
            'tilewidth="16" tileheight="16">\n'
            ' <tileset firstgid="1" name="t" tilewidth="16" tileheight="16"/>\n'
            ' <layer name="Ground" width="2" height="2">\n'
            "  <data encoding=\"csv\">1,2,2,1</data>\n"
            " </layer>\n"
            "</map>\n",
            encoding="utf-8",
        )
        src = (
            f'#import palette "{png.name}" as level_pal colors=16 dither=none;\n'
            f'#import tileset "{png.name}" as level_tiles '
            "tile_w=16 tile_h=16 planes=4 match_palette=level_pal;\n"
            '#import tilemap "map.tmx" as level_map layer=Ground;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &level_pal;\n"
            "        var t: int = &level_tiles;\n"
            "        var m: int = &level_map;\n"
            "        return p;\n"
            "    }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        kinds = {a.kind for a in mod.asset_imports}
        assert kinds == {"palette", "tileset", "tilemap"}
        tiles_asm = (gen_dir / "level_tiles.s").read_text(encoding="utf-8")
        assert "SECTION tileset,DATA_C" in tiles_asm.replace("\t", " ")
        assert "Palette omitted" in tiles_asm or "level_tiles_palette:" not in tiles_asm
        map_asm = (gen_dir / "level_map.s").read_text(encoding="utf-8")
        assert "SECTION tilemap,DATA" in map_asm.replace("\t", " ")
        assert "DATA_C" not in map_asm
        assert "lea level_tiles" in asm
        assert "lea level_map" in asm
        assert "level_tiles.s" in asm
        assert "level_map.s" in asm

    def test_tileset_match_palette_requires_prior_import(self, tmp_path: Path):
        png = make_png(tmp_path / "tiles.png", 16, 16)
        src = (
            f'#import tileset "{png.name}" as t '
            "tile_w=16 tile_h=16 planes=2 match_palette=missing_pal;\n"
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="match_palette"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_tilemap_rejects_non_tmx(self, tmp_path: Path):
        png = make_png(tmp_path / "x.png", 8, 8)
        src = (
            f'#import tilemap "{png.name}" as m;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="Tiled"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_tileset_tile_w_must_be_8_16_or_32(self, tmp_path: Path):
        png = make_png(tmp_path / "t.png", 24, 8)
        src = (
            f'#import tileset "{png.name}" as t tile_w=24 tile_h=8 planes=2;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="tile_w"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_tileset_tile_w_32_accepted(self, tmp_path: Path):
        png = make_png(tmp_path / "t32.png", 64, 32)
        src = (
            f'#import palette "{png.name}" as pal colors=4 dither=none;\n'
            f'#import tileset "{png.name}" as tiles '
            "tile_w=32 tile_h=32 planes=2 match_palette=pal;\n"
            "code main:\n"
            "    proc main() -> int { return &tiles; }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        tiles_asm = (gen_dir / "tiles.s").read_text(encoding="utf-8")
        assert "tile size=32x32" in tiles_asm
        assert "SECTION tileset,DATA_C" in tiles_asm.replace("\t", " ")
        assert "lea tiles" in asm

    def test_tilemap_layers_all(self, tmp_path: Path):
        png = make_png(tmp_path / "tiles.png", 32, 16)
        (tmp_path / "map.tmx").write_text(
            '<?xml version="1.0"?>\n'
            '<map orientation="orthogonal" width="2" height="2" '
            'tilewidth="16" tileheight="16">\n'
            ' <tileset firstgid="1" name="t" tilewidth="16" tileheight="16" '
            'tilecount="2"/>\n'
            ' <layer name="Ground" width="2" height="2">\n'
            "  <data encoding=\"csv\">1,2,2,1</data>\n"
            " </layer>\n"
            ' <layer name="Objects" width="2" height="2">\n'
            "  <data encoding=\"csv\">0,1,0,0</data>\n"
            " </layer>\n"
            "</map>\n",
            encoding="utf-8",
        )
        src = (
            f'#import palette "{png.name}" as level_pal colors=16 dither=none;\n'
            f'#import tileset "{png.name}" as level_tiles '
            "tile_w=16 tile_h=16 planes=4 match_palette=level_pal;\n"
            '#import tilemap "map.tmx" as level_map layers=all;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var m: int = &level_map;\n"
            "        return m;\n"
            "    }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        map_asm = (gen_dir / "level_map.s").read_text(encoding="utf-8")
        assert "multi-layer" in map_asm or "level_map__l0:" in map_asm
        assert "level_map__l0:" in map_asm
        assert "level_map__l1:" in map_asm
        assert "lea level_map" in asm

    def test_tilemap_layer_and_layers_conflict(self, tmp_path: Path):
        (tmp_path / "map.tmx").write_text(
            '<?xml version="1.0"?>\n'
            '<map orientation="orthogonal" width="1" height="1" '
            'tilewidth="16" tileheight="16">\n'
            ' <tileset firstgid="1" name="t" tilewidth="16" tileheight="16"/>\n'
            ' <layer name="Ground" width="1" height="1">\n'
            "  <data encoding=\"csv\">1</data>\n"
            " </layer>\n"
            "</map>\n",
            encoding="utf-8",
        )
        src = (
            '#import tilemap "map.tmx" as m layer=Ground layers=all;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="mutually exclusive"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))


class TestImportFont:
    def _write_bin(self, path: Path) -> Path:
        # Screen code 1 = crude 'A' (c64_map('A') → 1)
        data = bytearray(16)
        data[8:16] = bytes([0x18, 0x3C, 0x66, 0x7E, 0x66, 0x66, 0x66, 0x00])
        path.write_bytes(data)
        return path

    def _write_asm(self, path: Path) -> Path:
        path.write_text(
            "\tdc.b $00,$00,$00,$00,$00,$00,$00,$00\n"
            "\tdc.b $18,$3C,$66,$7E,$66,$66,$66,$00\n",
            encoding="utf-8",
        )
        return path

    def test_font_bin_generates_data_section_and_label(self, tmp_path: Path):
        bin_path = self._write_bin(tmp_path / "charset.bin")
        src = (
            f'#import font "{bin_path.name}" as my_font;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &my_font;\n"
            "        return p;\n"
            "    }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        assert len(mod.asset_imports) == 1
        assert mod.asset_imports[0].kind == "font"
        assert mod.asset_imports[0].label == "my_font"
        gen = gen_dir / "my_font.s"
        assert gen.exists()
        text = gen.read_text(encoding="utf-8")
        assert "SECTION fonts,DATA" in text.replace("\t", " ")
        assert "DATA_C" not in text
        assert "my_font:" in text
        tokens = [t for t in text.replace(",", " ").split() if t.startswith("$")]
        assert len(tokens) == 96 * 40
        assert "INCLUDE" in asm
        assert "my_font.s" in asm
        assert "lea my_font" in asm

    def test_font_asm_source(self, tmp_path: Path):
        asm_path = self._write_asm(tmp_path / "charset.s")
        src = (
            f'#import font "{asm_path.name}" as asm_font;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        _, out_asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        text = (gen_dir / "asm_font.s").read_text(encoding="utf-8")
        assert "asm_font:" in text
        assert "SECTION fonts,DATA" in text.replace("\t", " ")
        assert "asm_font.s" in out_asm

    def test_font_rejects_unknown_extension(self, tmp_path: Path):
        png = tmp_path / "font.png"
        png.write_bytes(b"not-a-font")
        src = (
            f'#import font "{png.name}" as bad;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match=r"\.bin, \.s, or \.asm"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_font_rejects_unknown_options(self, tmp_path: Path):
        self._write_bin(tmp_path / "c.bin")
        src = (
            '#import font "c.bin" as f planes=5;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="unknown font import option"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_font_cache_reuse(self, tmp_path: Path):
        self._write_bin(tmp_path / "c.bin")
        src = (
            '#import font "c.bin" as cached_font;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        _, _, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        gen = gen_dir / "cached_font.s"
        first = gen.read_text(encoding="utf-8")
        mtime1 = gen.stat().st_mtime
        _, _, gen_dir2, _ = _compile(src, tmp_path, tmp_path, force=False)
        assert gen_dir2 / "cached_font.s" == gen
        assert gen.read_text(encoding="utf-8") == first
        assert gen.stat().st_mtime == mtime1


class TestImportImage:
    def test_lores_generates_interleaved_and_palette(self, tmp_path: Path):
        png = make_png(tmp_path / "title.png", 64, 48)
        src = (
            f'#import image "{png.name}" as title mode=lores dither=fs;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &title;\n"
            "        var pal: int = &title_palette;\n"
            "        return p;\n"
            "    }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        assert mod.asset_imports[0].kind == "image"
        assert mod.asset_imports[0].options["mode"] == "lores"
        assert mod.asset_imports[0].options["dither"] == "fs"
        assert set(mod.asset_imports[0].labels) == {"title", "title_palette"}
        text = (gen_dir / "title.s").read_text(encoding="utf-8")
        assert "SetGraphicsMode(0)" in text or "320x256" in text
        assert "title_palette:" in text
        assert "title:" in text
        assert "line-interleaved" in text
        assert text.count("DC.W") == 32
        # 320*256*5/8 = 51200 bitmap bytes
        assert "51200 bytes" in text
        assert "lea title" in asm
        assert "title_palette" in asm
        assert "INCLUDE" in asm

    def test_hires_size_and_16_colors(self, tmp_path: Path):
        png = make_png(tmp_path / "wide.png", 80, 40)
        src = (
            f'#import image "{png.name}" as hi mode=hires dither=none;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        _, _, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        text = (gen_dir / "hi.s").read_text(encoding="utf-8")
        assert "640x256" in text
        assert "81920 bytes" in text
        assert text.count("DC.W") == 16

    def test_ham6_planar_size(self, tmp_path: Path):
        png = make_png(tmp_path / "ham.png", 40, 30)
        src = (
            f'#import image "{png.name}" as pic mode=ham6;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &pic;\n"
            "        return 0;\n"
            "    }\n"
        )
        mod, _, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        assert mod.asset_imports[0].options["mode"] == "ham6"
        text = (gen_dir / "pic.s").read_text(encoding="utf-8")
        assert "HAM6" in text or "ham6" in text.lower() or "SetGraphicsMode(2)" in text
        assert "61440 bytes" in text
        assert "planar" in text.lower()
        assert text.count("DC.W") == 16
        # Denise reloads COLOR0 each scanline; encoder hold starts at black.
        assert "\tDC.W\t$000\t; COLOR0" in text

    def test_mode_alias_320x256x32(self, tmp_path: Path):
        png = make_png(tmp_path / "a.png", 8, 8)
        src = (
            f'#import image "{png.name}" as pic mode=320x256x32;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        mod, _, _, _ = _compile(src, tmp_path, tmp_path)
        assert mod.asset_imports[0].options["mode"] == "lores"

    def test_rejects_bad_mode(self, tmp_path: Path):
        png = make_png(tmp_path / "a.png", 8, 8)
        src = (
            f'#import image "{png.name}" as pic mode=ega;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="image mode"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_default_dither_is_fs(self, tmp_path: Path):
        png = make_png(tmp_path / "a.png", 8, 8)
        src = (
            f'#import image "{png.name}" as pic mode=lores;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        mod, _, _, _ = _compile(src, tmp_path, tmp_path)
        assert mod.asset_imports[0].options["dither"] == "fs"


class TestAssetImportHelpers:
    def test_parse_import_line_flags(self):
        kind, path, label, opts = aim.parse_import_line(
            '#import bob "a.png" as bob1 planes=4 add_word;',
            1,
        )
        assert (kind, path, label) == ("bob", "a.png", "bob1")
        assert opts["planes"] == "4"
        assert opts["add_word"] is True

    def test_parse_font_line(self):
        kind, path, label, opts = aim.parse_import_line(
            '#import font "charset.bin" as c64_font;',
            1,
        )
        assert (kind, path, label) == ("font", "charset.bin", "c64_font")
        assert opts == {}

    def test_parse_atlas_sprites_list(self):
        kind, path, label, opts = aim.parse_import_line(
            '#import atlas "walk.xml" as walk sprites=walk_0,walk_1 planes=5;',
            1,
        )
        assert kind == "atlas"
        assert opts["sprites"] == "walk_0,walk_1"
        assert opts["planes"] == "5"

    def test_parse_tileset_tilemap_lines(self):
        kind, path, label, opts = aim.parse_import_line(
            '#import tileset "t.png" as tiles tile_w=16 match_palette=pal;',
            1,
        )
        assert (kind, path, label) == ("tileset", "t.png", "tiles")
        assert opts["tile_w"] == "16"
        assert opts["match_palette"] == "pal"
        kind, path, label, opts = aim.parse_import_line(
            '#import tilemap "m.tmx" as map layer=Ground index_size=b;',
            1,
        )
        assert kind == "tilemap"
        assert opts["layer"] == "Ground"
        assert opts["index_size"] == "b"


def _write_atlas(folder: Path, stem: str, color: tuple[int, int, int, int], size: int = 16) -> None:
    from PIL import Image

    sheet = Image.new("RGBA", (size, size), color)
    sheet.save(folder / f"{stem}.png")
    (folder / f"{stem}.xml").write_text(
        '<?xml version="1.0"?>\n'
        f'<TextureAtlas imagePath="{stem}.png" width="{size}" height="{size}">\n'
        f'  <sprite n="{stem}_0.png" x="0" y="0" w="{size}" h="{size}"/>\n'
        "</TextureAtlas>\n",
        encoding="utf-8",
    )


class TestSharedGamePalette:
    def test_atlas_and_xml_tileset_share_one_palette(self, tmp_path: Path):
        _write_atlas(tmp_path, "heroes", (255, 0, 0, 255))
        _write_atlas(tmp_path, "tiles", (0, 204, 0, 255))
        src = (
            '#import atlas "heroes.xml" as heroes planes=5 add_word palette=game;\n'
            '#import tileset "tiles.xml" as level tile_w=16 tile_h=16 planes=5 palette=game;\n'
            "code main:\n"
            "    proc main() -> int {\n"
            "        var p: int = &game;\n"
            "        var t: int = &level;\n"
            "        var b: int = &heroes_heroes_0;\n"
            "        return p;\n"
            "    }\n"
        )
        mod, asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        labels = set()
        for asset in mod.asset_imports:
            labels.update(asset.labels)
        assert "game" in labels
        pal = (gen_dir / "game.s").read_text(encoding="utf-8")
        assert "game:" in pal
        assert "$F00" in pal
        assert "$0C0" in pal
        bob = (gen_dir / "heroes_heroes_0.s").read_text(encoding="utf-8")
        tiles = (gen_dir / "level.s").read_text(encoding="utf-8")
        assert "External shared palette: game" in bob
        assert "Palette omitted" in tiles
        assert "lea game" in asm
        assert (gen_dir / "heroes_palette.s").is_file()

    def test_changing_tile_sheet_rebuilds_bob_indices(self, tmp_path: Path):
        from PIL import Image

        _write_atlas(tmp_path, "heroes", (255, 0, 0, 255))
        _write_atlas(tmp_path, "tiles", (0, 204, 0, 255))
        src = (
            '#import atlas "heroes.xml" as heroes planes=5 palette=game;\n'
            '#import tileset "tiles.xml" as level tile_w=16 tile_h=16 planes=5 palette=game;\n'
            "code main:\n"
            "    proc main() -> int { return &game; }\n"
        )
        _compile(src, tmp_path, tmp_path)
        pal_before = (tmp_path / "gen" / "game.s").read_text(encoding="utf-8")
        assert "$0C0" in pal_before
        Image.new("RGBA", (16, 16), (0, 0, 255, 255)).save(tmp_path / "tiles.png")
        _compile(src, tmp_path, tmp_path)
        pal = (tmp_path / "gen" / "game.s").read_text(encoding="utf-8")
        assert "$00F" in pal
        assert "$0C0" not in pal
        sidecar = (tmp_path / "gen" / "game.palette.json").read_text(encoding="utf-8")
        assert "level" in sidecar

    def test_xml_tileset_rejects_mixed_or_rotated_frames(self, tmp_path: Path):
        from PIL import Image

        sheet = Image.new("RGBA", (32, 16), (10, 20, 30, 255))
        sheet.save(tmp_path / "bad.png")
        (tmp_path / "bad.xml").write_text(
            '<?xml version="1.0"?>\n'
            '<TextureAtlas imagePath="bad.png" width="32" height="16">\n'
            '  <sprite n="a.png" x="0" y="0" w="16" h="16"/>\n'
            '  <sprite n="b.png" x="16" y="0" w="8" h="16"/>\n'
            "</TextureAtlas>\n",
            encoding="utf-8",
        )
        src = (
            '#import tileset "bad.xml" as bad tile_w=16 tile_h=16 planes=5;\n'
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="expected 16x16"):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_palette_and_match_palette_conflict(self, tmp_path: Path):
        png = make_png(tmp_path / "t.png", 16, 16)
        src = (
            f'#import tileset "{png.name}" as t tile_w=16 tile_h=16 '
            "palette=game match_palette=game;\n"
            "code main:\n"
            "    proc main() -> int { return 0; }\n"
        )
        with pytest.raises(SyntaxError, match="palette="):
            parser.parse(src, base_dir=str(tmp_path), asset_outdir=str(tmp_path / "gen"))

    def test_xml_tileset_without_shared_palette_still_imports(self, tmp_path: Path):
        _write_atlas(tmp_path, "tiles", (0, 204, 0, 255))
        src = (
            '#import tileset "tiles.xml" as level tile_w=16 tile_h=16 planes=5;\n'
            "code main:\n"
            "    proc main() -> int { return &level; }\n"
        )
        mod, _asm, gen_dir, _ = _compile(src, tmp_path, tmp_path)
        labels = set()
        for asset in mod.asset_imports:
            labels.update(asset.labels)
        assert "level" in labels
        assert "level_palette" in labels
        tiles = (gen_dir / "level.s").read_text(encoding="utf-8")
        assert "level_palette:" in tiles
