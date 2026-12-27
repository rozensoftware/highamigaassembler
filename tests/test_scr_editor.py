"""RozGEfAC `.scr` screen editor smoke tests."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from tools.scr_export import load_scr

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


def test_scr_suffix_opens_screen_editor(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    src = SCREENS / "maze_lores.scr"
    dest = tmp_path / "maze_lores.scr"
    shutil.copy(src, dest)
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(SCREENS / "assets" / "maze_tiles.png", assets / "maze_tiles.png")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        assert ".scr" in window._editors_by_suffix
        file_menu = next(
            action.menu()
            for action in window.menuBar().actions()
            if action.text().replace("&", "") == "File"
        )
        assert file_menu is not None
        assert all(action.text() != "New Screen" for action in file_menu.actions())
        window.open_document(str(dest))
        widget = window._tabs.currentWidget()
        assert isinstance(widget, ScrEditor)
        assert widget.path == dest.resolve()
    finally:
        window.close()


def test_paint_cell_roundtrip(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    src = SCREENS / "maze_lores.scr"
    dest = tmp_path / "maze_lores.scr"
    shutil.copy(src, dest)
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(SCREENS / "assets" / "maze_tiles.png", assets / "maze_tiles.png")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.open_document(str(dest))
        widget = window._tabs.currentWidget()
        assert isinstance(widget, ScrEditor)
        before = load_scr(dest).map_cells
        assert before is not None
        widget.paint_cell(1, 1, 4)
        assert widget.is_dirty()
        assert widget.save()
        after = load_scr(dest)
        assert after.map_cells is not None
        assert after.map_cells[1][1] == 4
        assert after.format_version == 2
    finally:
        window.close()


def _find_tree_index(panel, target: Path):
    from PySide6.QtCore import Qt

    target = target.resolve()

    def walk(item):
        data = item.data(Qt.ItemDataRole.UserRole)
        if data and Path(data).resolve() == target:
            return panel._model.indexFromItem(item)
        for row in range(item.rowCount()):
            found = walk(item.child(row))
            if found is not None and found.isValid():
                return found
        return None

    root = panel._model.item(0)
    assert root is not None
    index = walk(root)
    assert index is not None and index.isValid()
    return index


def test_double_click_scr_opens_screen_editor(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    src = SCREENS / "maze_lores.scr"
    dest = tmp_path / "maze_lores.scr"
    shutil.copy(src, dest)
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(SCREENS / "assets" / "maze_tiles.png", assets / "maze_tiles.png")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        dock = window.findChild(QDockWidget, "project")
        assert dock is not None
        panel = dock.widget()
        panel.refresh()
        panel._on_activated(_find_tree_index(panel, dest))
        widget = window._tabs.currentWidget()
        assert isinstance(widget, ScrEditor)
        assert widget.path == dest.resolve()
    finally:
        window.close()


def test_sources_filter_lists_scr(tmp_path: Path):
    from rozgefac.services.project_tree_filter import FILTER_SOURCES, file_matches_filter

    scr = tmp_path / "room.scr"
    scr.write_text("SCREEN room\n", encoding="utf-8")
    assert file_matches_filter(scr, filter_id=FILTER_SOURCES, project_root=tmp_path)


def test_write_configured_color_screen(tmp_path: Path):
    from rozgefac.ui.new_screen_dialog import write_configured_screen

    dest = write_configured_screen(
        tmp_path,
        name="mine_room",
        mode="320x256x32",
        background_kind="color",
        color_text="$024",
    )
    assert dest == tmp_path / "assets" / "mine_room.scr"
    doc = load_scr(dest)
    assert doc.name == "mine_room"
    assert doc.format_version == 1
    assert doc.mode == "320x256x32"
    assert doc.color == 0x024
    companion = tmp_path / "assets" / "mine_room.has"
    text = companion.read_text(encoding="utf-8")
    assert "proc scr_mine_room_init()" in text
    assert "proc scr_mine_room_action()" in text
    assert "proc scr_mine_room_destroy()" in text
    companion.write_text(text + "// keep me\n", encoding="utf-8")
    from tools.scr_export import ensure_codebehind

    ensure_codebehind(dest)
    assert "// keep me" in companion.read_text(encoding="utf-8")


def test_write_configured_maze_screen(tmp_path: Path):
    from PIL import Image

    from rozgefac.ui.new_screen_dialog import write_configured_screen

    tiles = tmp_path / "tiles.png"
    Image.new("RGB", (64, 16), (32, 64, 96)).save(tiles)
    dest = write_configured_screen(
        tmp_path,
        name="maze_room",
        mode="320x256x32",
        background_kind="color",
        color_text="$012",
        tileset_path=str(tiles),
        tile_size=16,
    )
    doc = load_scr(dest)
    assert doc.format_version == 2
    assert doc.tile_size == 16
    assert doc.tileset_path == "tiles.png"
    assert (tmp_path / "assets" / "tiles.png").is_file()
    assert doc.map_cells is not None
    assert doc.map_cells[0][0] == 0
    assert len(doc.map_cells) == 16
    assert len(doc.map_cells[0]) == 20


def test_add_asset_screen_kind_creates_configured_scr(qapp, tmp_path: Path):
    from rozgefac.ui.add_asset_dialog import AddAssetDialog
    from rozgefac.ui.new_screen_dialog import ScreenConfigForm

    dlg = AddAssetDialog(None, project_root=tmp_path)
    try:
        idx = dlg._kind.findData("screen")
        assert idx >= 0
        dlg._kind.setCurrentIndex(idx)
        assert dlg._is_screen_kind()
        assert dlg._opts_box.isHidden()
        assert not dlg._screen_box.isHidden()
        form = dlg._screen_form
        assert isinstance(form, ScreenConfigForm)
        form.set_name("title_screen")
        form._mode.setCurrentIndex(1)
        form._color.setText("$123")
        dlg._accept_screen()
        dest = tmp_path / "assets" / "title_screen.scr"
        assert dest.is_file()
        doc = load_scr(dest)
        assert doc.mode == "640x256x16"
        assert doc.color == 0x123
        assert dlg.added_relative_path() == "assets/title_screen.scr"
        companion = tmp_path / "assets" / "title_screen.has"
        assert companion.is_file()
        body = companion.read_text(encoding="utf-8")
        assert "proc scr_title_screen_init()" in body
        assert "proc scr_title_screen_action()" in body
        assert "proc scr_title_screen_destroy()" in body
    finally:
        dlg.close()


def test_background_picture_preview_uses_mode_canvas(qapp, tmp_path: Path):
    from PIL import Image
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    png = tmp_path / "robot.png"
    src = Image.new("RGBA", (16, 8), (0, 0, 0, 0))
    for x in range(4, 12):
        for y in range(2, 6):
            src.putpixel((x, y), (220, 220, 255, 255))
    src.save(png)
    scr = tmp_path / "title.scr"
    scr.write_text(
        "SCREEN title\nFORMAT 1\nMODE 320x256x32\n"
        'BACKGROUND IMAGE "robot.png"\nDITHER none\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        image = editor._canvas.image()
        assert image.width() == 320
        assert image.height() == 256
        assert image.pixelColor(0, 0).getRgb()[:3] == (0, 0, 0)
        assert image.pixelColor(10, 10).getRgb()[:3] == (0, 0, 0)
        center = image.pixelColor(152 + 6, 124 + 3)
        assert center.getRgb()[:3] != (0, 0, 0)
    finally:
        window.close()


def test_stock_makefile_exports_asset_screens():
    text = (ROOT / "rozgefac" / "templates" / "Makefile.project").read_text(encoding="utf-8")
    assert "assets/*.scr" in text
    assert "$(BUILD_DIR)/screens/%.has: assets/%.scr" in text
    assert "screen_main.has" in text
    assert "screen_dispatch.has" in text
    assert "%_code.s" in text
    assert "--ensure-codebehind" in text
    main = (ROOT / "rozgefac" / "templates" / "main.has.template").read_text(encoding="utf-8")
    assert "jsr TakeSystem" in main
    assert "ScreenStart()" in main
    assert "ScreenFrame()" in main
    assert "ScreenStop()" in main
    assert "HeapInit()" in main
    makefile = (ROOT / "rozgefac" / "templates" / "Makefile.project").read_text(
        encoding="utf-8"
    )
    assert "SCREEN_BOB_OBJ" in makefile
    assert "bob.o" in makefile
    assert "bob_manager" in makefile
    assert "bob_catalog" in makefile
    assert "--catalog" in makefile
    screen_main = (ROOT / "rozgefac" / "templates" / "screen_main.has.template").read_text(
        encoding="utf-8"
    )
    assert "proc ScreenStart()" in screen_main
    assert "proc ScreenFrame()" in screen_main
    assert "proc ScreenStop()" in screen_main


def test_place_move_delete_bob_on_screen(qapp, tmp_path: Path):
    from PIL import Image

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import BobPrefab

    Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(tmp_path / "player.png")
    scr = tmp_path / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR $024\n",
        encoding="utf-8",
    )
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "player.png" as player planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        prefab = BobPrefab(
            kind="bob",
            label="player",
            source_path="player.png",
            planes=5,
            palette_label="player_palette",
        )
        placed = editor.place_prefab(prefab, 40, 50)
        assert placed is not None
        assert placed.name == "player"
        assert editor.is_dirty()
        editor._bobs[0].x = 60
        editor._bobs[0].y = 70
        editor._selected_bob = "player"
        editor.delete_selected_bob()
        assert editor.bob_instances() == []
        editor.place_prefab(prefab, 12, 18)
        editor._double_buf.setChecked(False)
        assert editor.save()
        doc = load_scr(scr)
        assert doc.format_version == 3
        assert doc.double_buffer is False
        assert doc.bob_instances[0].x == 12
        assert doc.bob_instances[0].y == 18
    finally:
        window.close()


def test_bob_properties_rename_is_unique(qapp, tmp_path: Path):
    from PIL import Image

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import BobPrefab
    from rozgefac.ui.bob_properties_dialog import BobPropertiesDialog

    Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(tmp_path / "player.png")
    scr = tmp_path / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR $024\n",
        encoding="utf-8",
    )
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "player.png" as player planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        prefab = BobPrefab(
            kind="bob",
            label="player",
            source_path="player.png",
            planes=5,
            palette_label="player_palette",
        )
        first = editor.place_prefab(prefab, 10, 10)
        second = editor.place_prefab(prefab, 40, 10)
        assert first is not None and second is not None
        dialog = BobPropertiesDialog(first, editor, taken_names=[first.name, second.name])
        dialog._name.setText("")
        assert dialog.name_error()
        dialog._name.setText("bad name")
        assert dialog.name_error()
        dialog._name.setText(second.name)
        assert dialog.name_error()
        dialog._name.setText("hero")
        assert dialog.name_error() is None
        first.name = "hero"
        editor._selected_bob = "hero"
        assert editor.save()
        doc = load_scr(scr)
        names = [bob.name for bob in doc.bob_instances]
        assert names == ["hero", "player_2"]
    finally:
        window.close()


def test_picture_dither_survives_save(qapp, tmp_path: Path):
    from PIL import Image

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    Image.new("RGB", (16, 8), (32, 64, 96)).save(tmp_path / "title.png")
    scr = tmp_path / "title.scr"
    scr.write_text(
        "SCREEN title\nFORMAT 1\nMODE 320x256x32\n"
        'BACKGROUND IMAGE "title.png"\nDITHER none\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        editor._color.setText("$001")
        editor._on_changed()
        assert editor.save()
        text = scr.read_text(encoding="utf-8")
        assert "DITHER none" in text
        doc = load_scr(scr)
        assert doc.format_version == 1
        assert doc.dither == "none"
    finally:
        window.close()


def test_bob_browser_lists_linked_prefabs(qapp, tmp_path: Path):
    from PIL import Image
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_bob_browser.panel import BobBrowserPanel
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    Image.new("RGBA", (16, 16), (20, 180, 40, 255)).save(tmp_path / "hero.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "hero.png" as hero planes=5;\n',
        encoding="utf-8",
    )
    prefabs = list_bob_prefabs(tmp_path)
    assert [item.label for item in prefabs] == ["hero"]

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        dock = window.findChild(QDockWidget, "bob_browser")
        assert dock is not None
        panel = dock.widget()
        assert isinstance(panel, BobBrowserPanel)
        panel.refresh()
        assert panel._list.count() == 1
        assert panel._list.item(0).text() == "hero"
        assert core.services.has("screen_edit")
    finally:
        window.close()


def test_bob_prefabs_include_atlas_frames_and_sprites_filter(tmp_path: Path):
    from rozgefac.services.bob_prefabs import atlas_frame_label, list_bob_prefabs

    src = ROOT / "examples" / "tests" / "compiler" / "assets"
    shutil.copy(src / "mini_atlas.xml", tmp_path / "walk.xml")
    shutil.copy(src / "mini_atlas.png", tmp_path / "mini_atlas.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "walk.xml" as walk sprites=frame_0;\n',
        encoding="utf-8",
    )
    prefabs = list_bob_prefabs(tmp_path)
    assert [item.label for item in prefabs] == [atlas_frame_label("frame_0.png", "walk")]
    assert prefabs[0].frame == "frame_0.png"
    assert prefabs[0].kind == "atlas"
    assert prefabs[0].palette_label == "walk_palette"


def test_place_atlas_frame_writes_format3(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    src = ROOT / "examples" / "tests" / "compiler" / "assets"
    shutil.copy(src / "mini_atlas.xml", tmp_path / "walk.xml")
    shutil.copy(src / "mini_atlas.png", tmp_path / "mini_atlas.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "walk.xml" as walk;\n',
        encoding="utf-8",
    )
    scr = tmp_path / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR $024\n",
        encoding="utf-8",
    )
    prefab = list_bob_prefabs(tmp_path)[0]

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        placed = editor.place_prefab(prefab, 20, 30)
        assert placed is not None
        assert placed.frame == "frame_0.png"
        assert editor.save()
        doc = load_scr(scr)
        assert doc.format_version == 3
        assert doc.bob_instances[0].prefab == prefab.label
        assert doc.bob_instances[0].frame == "frame_0.png"
        assert doc.bob_instances[0].x == 20
        assert doc.bob_instances[0].y == 30
    finally:
        window.close()
