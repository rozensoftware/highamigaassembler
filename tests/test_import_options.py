"""Import option form load/save, including compiler aliases and off states."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from rozgefac.ui.import_options_form import ImportOptionsForm

ROOT = Path(__file__).resolve().parents[1]
ATLAS_ASSETS = ROOT / "examples" / "tests" / "compiler" / "assets"


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _load(kind: str, options: str, xml: Path | None = None) -> ImportOptionsForm:
    form = ImportOptionsForm()
    form.set_kind(kind, apply_defaults=False)
    if xml is not None:
        form.set_atlas_xml(xml)
    form.set_from_options_string(options)
    return form


def _checked_frames(form: ImportOptionsForm) -> list[str]:
    from PySide6.QtCore import Qt

    lst = form._controls["sprites"][1]
    return [
        lst.item(i).text()
        for i in range(lst.count())
        if lst.item(i) is not None and lst.item(i).checkState() == Qt.CheckState.Checked
    ]


@pytest.mark.parametrize(
    ("kind", "options", "expected"),
    [
        ("bob", "planes=3 dither=fs add_word", "planes=3 dither=fs add_word"),
        ("bob", "planes=5", "planes=5"),
        ("bob", "planes=5 palette=game", "planes=5 palette=game"),
        ("sprite", "dither=fs vstart=40 vstop=56", "dither=fs vstart=40 vstop=56"),
        ("sprite", "", ""),
        ("image", "mode=hires dither=none", "mode=hires dither=none"),
        ("image", "mode=lores dither=fs", "mode=lores dither=fs"),
        ("sound", "period=200 vol=10 pri=1 channel=3", "period=200 vol=10 pri=1 channel=3"),
        ("sound", "", ""),
        (
            "palette",
            "colors=16 dither=fs index0=transparent requantize",
            "colors=16 dither=fs index0=transparent requantize",
        ),
        ("palette", "planes=4 index0=none", "planes=4 index0=none"),
        ("palette", "requantize=no", "colors=32"),
        (
            "tileset",
            "tile_w=32 tile_h=8 planes=4 dither=fs match_palette=tiles strict_palette",
            "tile_w=32 tile_h=8 planes=4 dither=fs match_palette=tiles strict_palette",
        ),
        (
            "tileset",
            "tile_w=16 tile_h=16 planes=5 palette=game atlas_png=tiles.png",
            "tile_w=16 tile_h=16 planes=5 palette=game atlas_png=tiles.png",
        ),
        (
            "tilemap",
            "layer=Ground allow_flip index_size=b firstgid=7 tileset=maze",
            "layer=Ground allow_flip index_size=b firstgid=7 tileset=maze",
        ),
        ("tilemap", "layers=all", "layers=all"),
        ("tilemap", "", ""),
        (
            "atlas",
            "planes=4 dither=fs add_word shared_palette=no dedupe restore_original_size atlas_png=sheet.png",
            "planes=4 dither=fs add_word shared_palette=no dedupe restore_original_size atlas_png=sheet.png",
        ),
        ("atlas", "planes=5", "planes=5 shared_palette"),
        (
            "atlas",
            "planes=5 shared_palette palette=game",
            "planes=5 shared_palette palette=game",
        ),
    ],
)
def test_import_options_round_trip(qapp, kind: str, options: str, expected: str):
    form = _load(kind, options)
    assert form.to_options_string() == expected


def test_import_options_clear_restores_defaults(qapp):
    bob = _load("bob", "planes=3 dither=fs add_word")
    bob._controls["add_word"][1].setChecked(False)
    bob._controls["dither"][1].setCurrentIndex(bob._controls["dither"][1].findData("none"))
    bob._controls["planes"][1].setValue(5)
    assert bob.to_options_string() == "planes=5"

    atlas = _load(
        "atlas",
        "dither=fs add_word shared_palette=no dedupe restore_original_size atlas_png=alt.png",
    )
    atlas._controls["add_word"][1].setChecked(False)
    atlas._controls["dedupe"][1].setChecked(False)
    atlas._controls["restore_original_size"][1].setChecked(False)
    atlas._controls["shared_palette"][1].setChecked(True)
    atlas._controls["dither"][1].setCurrentIndex(0)
    atlas._controls["atlas_png"][1].setChecked(False)
    assert atlas.to_options_string() == "planes=5 shared_palette"

    sound = _load("sound", "period=200 vol=10")
    sound._controls["period"][1].setChecked(False)
    sound._controls["vol"][1].setChecked(False)
    assert sound.to_options_string() == ""

    tilemap = _load("tilemap", "layer=Ground allow_flip index_size=b")
    tilemap._controls["allow_flip"][1].setChecked(False)
    tilemap._controls["index_size"][1].setCurrentIndex(0)
    tilemap._controls["layer"][1].setChecked(False)
    assert tilemap.to_options_string() == ""


def test_compiler_aliases_load_and_save_canonical(qapp):
    tiles = _load("tileset", "tile_width=32 tile_height=8 planes=5")
    assert tiles._controls["tile_w"][1].currentData() == "32"
    assert tiles._controls["tile_h"][1].currentData() == "8"
    assert tiles.to_options_string() == "tile_w=32 tile_h=8 planes=5"

    image = _load("image", "mode=640x256x16 dither=none")
    assert image._controls["mode"][1].currentData() == "hires"
    assert image.to_options_string() == "mode=hires dither=none"

    image_mode1 = _load("image", "mode=mode1")
    assert image_mode1._controls["mode"][1].currentData() == "hires"

    tilemap = _load("tilemap", "index_size=byte")
    assert tilemap._controls["index_size"][1].currentData() == "b"
    assert tilemap.to_options_string() == "index_size=b"

    word = _load("tilemap", "index_size=word")
    assert word._controls["index_size"][1].currentData() == "w"
    assert word.to_options_string() == ""


def test_atlas_sprite_separators_and_restore_all(qapp):
    xml = ATLAS_ASSETS / "mini_atlas.xml"
    plus = _load("atlas", "planes=5 sprites=frame_0.png+frame_1.png", xml)
    assert _checked_frames(plus) == ["frame_0.png", "frame_1.png"]
    assert "sprites=" not in plus.to_options_string()

    subset = _load("atlas", "planes=5 sprites=frame_0.png", xml)
    assert _checked_frames(subset) == ["frame_0.png"]
    subset.set_from_options_string("planes=5")
    assert _checked_frames(subset) == ["frame_0.png", "frame_1.png"]
    assert "sprites=" not in subset.to_options_string()


def test_invalid_option_pairs_are_rejected(qapp):
    tiles = _load("tileset", "tile_w=16 tile_h=16 planes=5 strict_palette")
    assert tiles.options_error() == "strict_palette needs match_palette."

    tilemap = _load("tilemap", "layer=A layers=B")
    assert tilemap.options_error() == "Use either layer or layers, not both."

    tiles_both = _load(
        "tileset",
        "tile_w=16 tile_h=16 planes=5 palette=game match_palette=game",
    )
    assert tiles_both.options_error() == "Use either palette or match_palette, not both."

    atlas_private = _load("atlas", "planes=5 shared_palette=no palette=game")
    assert atlas_private.options_error() == "palette needs shared_palette."


def test_new_graphics_imports_default_to_game_palette(qapp):
    bob = ImportOptionsForm()
    bob.set_kind("bob", apply_defaults=True)
    assert bob.to_options_string() == "planes=5 palette=game"

    atlas = ImportOptionsForm()
    atlas.set_kind("atlas", apply_defaults=True)
    assert atlas.to_options_string() == "planes=5 shared_palette palette=game"

    tiles = ImportOptionsForm()
    tiles.set_kind("tileset", apply_defaults=True)
    assert tiles.to_options_string() == "tile_w=16 tile_h=16 planes=5 palette=game"


def test_properties_apply_keeps_tileset_aliases(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_asset_browser.properties_panel import PropertiesPanel

    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(ATLAS_ASSETS / "mini_atlas.png", assets / "tiles.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import tileset "assets/tiles.png" as tiles tile_width=32 tile_height=8 planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        core.services.get("selection").select(assets / "tiles.png")
        props = window.findChild(QDockWidget, "properties").widget()
        assert isinstance(props, PropertiesPanel)
        assert props._prop_opts._controls["tile_w"][1].currentData() == "32"
        assert props._prop_opts._controls["tile_h"][1].currentData() == "8"
        props._apply_properties()
        text = (tmp_path / "rozgefac_assets.has").read_text(encoding="utf-8")
        assert "tile_w=32" in text
        assert "tile_h=8" in text
        assert "tile_w=16" not in text
    finally:
        window.close()
