"""RozGEfAC `.sscr` scrolling-screen editor smoke tests."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from PIL import Image

pytest.importorskip("PySide6")

from tools.sscr_export import load_sscr

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "examples" / "screens"


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _copy_example(tmp_path: Path) -> Path:
    dest = tmp_path / "scroll_lores.sscr"
    shutil.copy(SCREENS / "scroll_lores.sscr", dest)
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(SCREENS / "assets" / "maze_tiles.png", assets / "maze_tiles.png")
    return dest


def test_sscr_suffix_opens_scrolling_editor(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_sscr_editor.editor import SscrEditor

    dest = _copy_example(tmp_path)
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        assert ".sscr" in window._editors_by_suffix
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, SscrEditor)
        image = editor._canvas.image()
        assert image.width() == 640
        assert image.height() == 512
        assert editor._screens_w.value() == 2
        assert editor._screens_h.value() == 2
        assert editor._scroll.value() == 2
    finally:
        window.close()


def test_sources_filter_lists_sscr(tmp_path: Path):
    from rozgefac.services.project_tree_filter import FILTER_SOURCES, file_matches_filter

    path = tmp_path / "level1.sscr"
    path.write_text("SSCR level1\n", encoding="utf-8")
    assert file_matches_filter(path, filter_id=FILTER_SOURCES, project_root=tmp_path)


def test_write_configured_scrolling_screen(tmp_path: Path):
    from rozgefac.ui.new_sscr_dialog import write_configured_sscr

    Image.new("RGB", (64, 16), (20, 40, 80)).save(tmp_path / "tiles.png")
    dest = write_configured_sscr(
        tmp_path,
        name="level1",
        mode="320x256x32",
        screens_w=2,
        screens_h=1,
        scroll=3,
        color=0,
        tileset_path=str(tmp_path / "tiles.png"),
        tile_size=16,
    )
    assert dest == tmp_path / "assets" / "level1.sscr"
    doc = load_sscr(dest)
    assert doc.screens_w == 2
    assert doc.screens_h == 1
    assert doc.scroll == 3
    assert doc.first is True
    assert (tmp_path / "assets" / "level1.has").is_file()


def test_editor_paints_tile_and_saves(qapp, tmp_path: Path):
    from rozgefac.plugins.builtin_sscr_editor.editor import SscrEditor
    from rozgefac.app import AppCore

    dest = _copy_example(tmp_path)
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, SscrEditor)
        editor._screens_w.setValue(3)
        editor._scroll.setValue(4)
        editor.paint_cell(0, 0, 2)
        assert editor.save()
        doc = load_sscr(dest)
        assert doc.screens_w == 3
        assert doc.scroll == 4
        assert doc.map_cells[0][0] == 2
        assert doc.map_cols == 60
    finally:
        window.close()


def test_placed_bob_saves_path_beside_document(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_sscr_editor.editor import SscrEditor
    from rozgefac.services.bob_prefabs import BobPrefab

    assets = tmp_path / "assets"
    assets.mkdir()
    Image.new("RGB", (64, 16), (20, 40, 80)).save(assets / "tiles.png")
    Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(assets / "player.png")
    dest = assets / "level1.sscr"
    rows = "\n".join(" ".join("0" for _ in range(20)) for _ in range(16))
    dest.write_text(
        "SSCR level1\nFORMAT 1\nMODE 320x256x32\nSCREENS 1 1\nSCROLL 2\n"
        'BACKGROUND COLOR 0\nTILESET "tiles.png"\nTILE 16\nDOUBLEBUFFER yes\n'
        f"MAP\n{rows}\n",
        encoding="utf-8",
    )
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "assets/player.png" as player planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, SscrEditor)
        prefab = BobPrefab(
            kind="bob",
            label="player",
            source_path="assets/player.png",
            planes=5,
            palette_label="player_palette",
        )
        assert editor.place_prefab(prefab, 40, 50) is not None
        assert editor.save()
        text = dest.read_text(encoding="utf-8")
        assert 'FROM "player.png"' in text
        assert 'FROM "assets/player.png"' not in text
        doc = load_sscr(dest)
        assert doc.bob_instances[0].source_resolved == (assets / "player.png").resolve()
    finally:
        window.close()


def test_editor_background_uses_loaded_palette(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import _rgb4_to_qcolor
    from rozgefac.plugins.builtin_sscr_editor.editor import SscrEditor

    assets = tmp_path / "assets"
    assets.mkdir()
    sheet = Image.new("RGB", (32, 16), (238, 255, 255))
    sheet.paste((32, 48, 64), (16, 0, 32, 16))
    sheet.save(assets / "tiles.png")
    rows = "\n".join(" ".join("0" for _ in range(20)) for _ in range(16))
    dest = assets / "level1.sscr"
    dest.write_text(
        "SSCR level1\nFORMAT 1\nMODE 320x256x32\nSCREENS 1 1\nSCROLL 2\n"
        'BACKGROUND COLOR 0\nTILESET "tiles.png"\nTILE 16\nDOUBLEBUFFER yes\n'
        f"MAP\n{rows}\n",
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, SscrEditor)
        words = editor._active_palette_words()
        assert words[0] != 0
        background = editor._canvas.image().pixelColor(0, 0)
        expected = _rgb4_to_qcolor(words[0])
        assert (background.red(), background.green(), background.blue()) == (
            expected.red(),
            expected.green(),
            expected.blue(),
        )
        assert background.red() > 180
        assert editor._color.itemText(0) == "COLOR 0"
        assert not editor._color.itemIcon(0).isNull()
        editor._color.setCurrentIndex(1)
        other = editor._canvas.image().pixelColor(0, 0)
        expected_other = _rgb4_to_qcolor(words[1])
        assert (other.red(), other.green(), other.blue()) == (
            expected_other.red(),
            expected_other.green(),
            expected_other.blue(),
        )
    finally:
        window.close()


def test_editor_shared_tileset_palette_matches_registry(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import _rgb4_to_qcolor
    from rozgefac.plugins.builtin_sscr_editor.editor import SscrEditor
    from tools.scr_export import shared_palette_words

    assets = tmp_path / "assets"
    assets.mkdir()
    Image.new("RGB", (32, 16), (238, 255, 255)).save(assets / "tiles.png")
    Image.new("RGBA", (16, 16), (255, 0, 0, 255)).save(assets / "hero.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "assets/hero.png" as hero planes=5 palette=game;\n'
        '#import tileset "assets/tiles.png" as level tile_w=16 tile_h=16 planes=5 palette=game;\n',
        encoding="utf-8",
    )
    rows = "\n".join(" ".join("0" for _ in range(20)) for _ in range(16))
    dest = assets / "level1.sscr"
    dest.write_text(
        "SSCR level1\nFORMAT 1\nMODE 320x256x32\nSCREENS 1 1\nSCROLL 2\n"
        'BACKGROUND COLOR 0\nTILESET "tiles.png"\nTILE 16\nDOUBLEBUFFER yes\n'
        f"MAP\n{rows}\n",
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, SscrEditor)
        assert editor._shared_palette_name() == "game"
        words = shared_palette_words(tmp_path, "game")
        assert editor._active_palette_words() == words[:32]
        background = editor._canvas.image().pixelColor(0, 0)
        expected = _rgb4_to_qcolor(words[0])
        assert (background.red(), background.green(), background.blue()) == (
            expected.red(),
            expected.green(),
            expected.blue(),
        )
    finally:
        window.close()


def test_stock_makefile_exports_sscr():
    text = (ROOT / "rozgefac" / "templates" / "Makefile.project").read_text(encoding="utf-8")
    assert "assets/*.sscr" in text
    assert "$(BUILD_DIR)/screens/%.has: assets/%.sscr" in text
    assert "sscr_runtime" in text
    assert "SCREEN_BLITTER_OBJ" in text
    mk = (ROOT / "rozgefac" / "services" / "rozgefac_mk.py").read_text(encoding="utf-8")
    assert "SSCR_EXPORT" in mk
    assert "SSCR_RUNTIME" in mk
