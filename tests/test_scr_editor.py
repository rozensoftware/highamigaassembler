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
        color_text="4",
    )
    assert dest == tmp_path / "assets" / "mine_room.scr"
    doc = load_scr(dest)
    assert doc.name == "mine_room"
    assert doc.format_version == 1
    assert doc.mode == "320x256x32"
    assert doc.color == 4
    assert doc.first is True
    later = write_configured_screen(
        tmp_path,
        name="later_room",
        mode="320x256x32",
        background_kind="color",
        color_text="1",
    )
    assert load_scr(later).first is False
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
        color_text="0",
        tileset_path=str(tiles),
        tile_size=16,
    )
    doc = load_scr(dest)
    assert doc.format_version == 2
    assert doc.first is True
    assert doc.tile_size == 16
    assert doc.tileset_path == "tiles.png"
    assert (tmp_path / "assets" / "tiles.png").is_file()


def test_write_configured_xml_tileset_copies_companion_png(tmp_path: Path):
    from rozgefac.ui.new_screen_dialog import write_configured_screen

    _write_xml_tiles(tmp_path)
    dest = write_configured_screen(
        tmp_path,
        name="xml_room",
        mode="320x256x32",
        background_kind="color",
        color_text="0",
        tileset_path=str(tmp_path / "tiles.xml"),
        tile_size=16,
    )
    doc = load_scr(dest)
    assert doc.tileset_path == "tiles.xml"
    assert (tmp_path / "assets" / "tiles.xml").is_file()
    assert (tmp_path / "assets" / "tiles.png").is_file()
    assert doc.tileset_tile_count == 2
    assert doc.map_cells is not None
    assert doc.map_cells[0][0] == 0
    assert len(doc.map_cells) == 16
    assert len(doc.map_cells[0]) == 20


def test_add_asset_screen_kind_creates_configured_scr(qapp, tmp_path: Path):
    from rozgefac.ui.add_asset_dialog import AddAssetDialog
    from rozgefac.ui.new_screen_dialog import ScreenConfigForm

    (tmp_path / f"{tmp_path.name}.rozproj").write_text(
        '{"name":"%s","root":".","settings":{"screen_mode":"640x256x16"},'
        '"open_files":[],"format":1}\n' % tmp_path.name,
        encoding="utf-8",
    )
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
        assert form._mode.isEnabled() is False
        assert form._mode.currentData() == "640x256x16"
        form.set_name("title_screen")
        form._color.setCurrentIndex(3)
        dlg._accept_screen()
        dest = tmp_path / "assets" / "title_screen.scr"
        assert dest.is_file()
        doc = load_scr(dest)
        assert doc.mode == "640x256x16"
        assert doc.color == 3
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
    assert "SCREEN_BOB_ANIM_OBJ" in makefile
    assert "bob_animation.o" in makefile
    assert "(BOB|ANIM)" in makefile
    assert "empty_manager" in makefile
    assert "EMPTY_MANAGER" in makefile
    assert "EMPTY" in makefile
    assert "ANIM_DOCS" in makefile
    assert "$(BUILD_DIR)/%.o: $(LIB_DIR)/%.s rozgefac.mk" in makefile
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
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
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


def test_first_screen_tick_clears_the_other_screen(qapp, tmp_path: Path):
    from PIL import Image

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.plugins.builtin_sscr_editor.editor import SscrEditor
    from tools.sscr_export import load_sscr

    assets = tmp_path / "assets"
    assets.mkdir()
    title = assets / "title.scr"
    title.write_text(
        "SCREEN title\nFORMAT 1\nMODE 320x256x32\nFIRST yes\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    Image.new("RGB", (32, 16), (10, 20, 30)).save(assets / "tiles.png")
    level = assets / "level1.sscr"
    rows = "\n".join(" ".join("0" for _ in range(20)) for _ in range(16))
    level.write_text(
        "SSCR level1\nFORMAT 1\nMODE 320x256x32\nFIRST no\nSCREENS 1 1\nSCROLL 2\n"
        'BACKGROUND COLOR 0\nTILESET "tiles.png"\nTILE 16\nDOUBLEBUFFER yes\n'
        f"MAP\n{rows}\n",
        encoding="utf-8",
    )
    (tmp_path / "rozgefac_assets.has").write_text("// empty\n", encoding="utf-8")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(title))
        title_editor = window._tabs.currentWidget()
        assert isinstance(title_editor, ScrEditor)
        assert title_editor._first.isChecked()
        window.open_document(str(level))
        level_editor = window._tabs.currentWidget()
        assert isinstance(level_editor, SscrEditor)
        assert not level_editor._first.isChecked()
        level_editor._first.setChecked(True)
        assert not title_editor._first.isChecked()
        assert load_scr(title).first is False
        assert level_editor.save()
        assert load_sscr(level).first is True
        assert "FIRST no" in title.read_text(encoding="utf-8")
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
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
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
        assert dialog.minimumWidth() == 3 * dialog.sizeHint().width()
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


def test_bob_spot_presets_and_visual_origin(qapp, tmp_path: Path):
    from PIL import Image
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import BobPrefab
    from rozgefac.ui.bob_properties_dialog import BobPropertiesDialog

    Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(tmp_path / "player.png")
    scr = tmp_path / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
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
        placed = editor.place_prefab(prefab, 40, 40)
        assert placed is not None
        dialog = BobPropertiesDialog(placed, editor)
        dialog._spot.set_preset("center")
        assert dialog.values()["spot_kind"] == "center"
        dialog._spot.set_preset("br")
        assert dialog.values()["spot_kind"] == "br"
        dialog.show()
        scale = dialog._spot._scale
        click = QPoint(1 + 3 * scale + scale // 2, 1 + 5 * scale + scale // 2)
        QTest.mouseClick(
            dialog._spot,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            click,
        )
        values = dialog.values()
        assert values["spot_kind"] == "custom"
        assert values["spot_x"] == 3
        assert values["spot_y"] == 5

        placed.spot_kind = "center"
        placed.x, placed.y = 40, 40
        editor._rebuild_preview()
        assert editor._bob_visual(placed) == (32, 32)
        assert editor._hit_bob(33, 33) is placed
        assert editor._hit_bob(40, 40) is placed
        assert editor._hit_bob(31, 40) is None
        assert editor.save()
        doc = load_scr(scr)
        assert doc.bob_instances[0].spot_kind == "center"
        assert doc.bob_instances[0].x == 40
        assert doc.bob_instances[0].y == 40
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
        editor._color.setCurrentIndex(1)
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
        assert panel._list.count() == 2
        assert panel._list.item(0).text() == "Empty"
        assert panel._list.item(1).text() == "hero"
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
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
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


def test_color_background_selects_register_index(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QComboBox

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    scr = tmp_path / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        assert isinstance(editor._color, QComboBox)
        assert editor._mode.isEnabled() is False
        assert editor._color.count() == 32
        assert editor._color.itemText(4) == "COLOR 4"
        assert editor._selected_color_index() == 4
        editor._color.setCurrentIndex(8)
        assert editor.save()
        text = scr.read_text(encoding="utf-8")
        assert "BACKGROUND COLOR 8\n" in text
        assert "$" not in text.split("BACKGROUND", 1)[1]
        doc = load_scr(scr)
        assert doc.color == 8
        hires = tmp_path / "hires.scr"
        hires.write_text(
            "SCREEN hires\nFORMAT 1\nMODE 640x256x16\nBACKGROUND COLOR 8\n",
            encoding="utf-8",
        )
        window.open_document(str(hires))
        hires_editor = window._tabs.currentWidget()
        assert isinstance(hires_editor, ScrEditor)
        assert hires_editor._mode.isEnabled() is False
        assert hires_editor._color.count() == 16
        assert hires_editor._selected_color_index() == 8
    finally:
        window.close()


def _atlas_checklist(props):
    spec = props._prop_opts._controls.get("sprites")
    assert spec is not None and spec[0] == "atlas_sprites"
    return spec[1]


def _set_atlas_frame_checked(props, name: str, checked: bool) -> None:
    from PySide6.QtCore import Qt

    lst = _atlas_checklist(props)
    for i in range(lst.count()):
        item = lst.item(i)
        if item is not None and item.text() == name:
            item.setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
            return
    raise AssertionError(f"atlas frame {name!r} not in checklist")


def _checked_atlas_frames(props) -> list[str]:
    from PySide6.QtCore import Qt

    lst = _atlas_checklist(props)
    return [
        lst.item(i).text()
        for i in range(lst.count())
        if lst.item(i) is not None and lst.item(i).checkState() == Qt.CheckState.Checked
    ]


def test_atlas_frame_checks_update_bob_list_and_import(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_asset_browser.project_panel import ProjectPanel
    from rozgefac.plugins.builtin_asset_browser.properties_panel import PropertiesPanel
    from rozgefac.plugins.builtin_bob_browser.panel import BobBrowserPanel

    src = ROOT / "examples" / "tests" / "compiler" / "assets"
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(src / "mini_atlas.xml", assets / "walk.xml")
    shutil.copy(src / "mini_atlas.png", assets / "mini_atlas.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/walk.xml" as walk planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        xml = assets / "walk.xml"
        core.services.get("selection").select(xml)
        props = window.findChild(QDockWidget, "properties").widget()
        bob = window.findChild(QDockWidget, "bob_browser").widget()
        project = window.findChild(QDockWidget, "project").widget()
        assert isinstance(props, PropertiesPanel)
        assert isinstance(bob, BobBrowserPanel)
        assert isinstance(project, ProjectPanel)
        assert bob._list.count() == 3
        assert bob._list.item(0).text() == "Empty"
        assert _checked_atlas_frames(props) == ["frame_0.png", "frame_1.png"]
        assert _atlas_checklist(props).isEnabled()

        _set_atlas_frame_checked(props, "frame_1.png", False)
        qapp.processEvents()
        has_text = (tmp_path / "rozgefac_assets.has").read_text(encoding="utf-8")
        assert "sprites=frame_0.png" in has_text
        assert bob._list.count() == 2
        assert bob._list.item(0).text() == "Empty"
        assert bob._list.item(1).text() == "walk/frame_0.png"

        _set_atlas_frame_checked(props, "frame_1.png", True)
        qapp.processEvents()
        has_text = (tmp_path / "rozgefac_assets.has").read_text(encoding="utf-8")
        assert "sprites=" not in has_text
        assert bob._list.count() == 3

        (tmp_path / "rozgefac_assets.has").write_text(
            '#import atlas "assets/walk.xml" as walk planes=5 sprites=frame_1.png;\n',
            encoding="utf-8",
        )
        project._refresh_project()
        assert _checked_atlas_frames(props) == ["frame_1.png"]
        assert bob._list.count() == 2
        assert bob._list.item(0).text() == "Empty"
        assert bob._list.item(1).text() == "walk/frame_1.png"
    finally:
        window.close()


def test_atlas_checkbox_click_does_not_crash(qapp, tmp_path: Path):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDockWidget, QStyle, QStyleOptionViewItem

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_asset_browser.properties_panel import PropertiesPanel
    from rozgefac.plugins.builtin_bob_browser.panel import BobBrowserPanel

    src = ROOT / "examples" / "tests" / "compiler" / "assets"
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(src / "mini_atlas.xml", assets / "walk.xml")
    shutil.copy(src / "mini_atlas.png", assets / "mini_atlas.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/walk.xml" as walk planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    window.show()
    try:
        core.open_project_dir(tmp_path)
        xml = assets / "walk.xml"
        core.services.get("selection").select(xml)
        props = window.findChild(QDockWidget, "properties").widget()
        bob = window.findChild(QDockWidget, "bob_browser").widget()
        assert isinstance(props, PropertiesPanel)
        assert isinstance(bob, BobBrowserPanel)
        lst = _atlas_checklist(props)
        QTest.qWait(20)
        item = lst.item(1)
        assert item is not None and item.text() == "frame_1.png"
        lst.scrollToItem(item)
        rect = lst.visualItemRect(item)
        opt = QStyleOptionViewItem()
        opt.rect = rect
        opt.features |= QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
        check = lst.style().subElementRect(
            QStyle.SubElement.SE_ItemViewItemCheckIndicator, opt, lst
        )
        pos = check.center() if check.isValid() else QPoint(rect.left() + 8, rect.center().y())
        QTest.mouseClick(
            lst.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            pos,
        )
        QTest.qWait(50)
        has_text = (tmp_path / "rozgefac_assets.has").read_text(encoding="utf-8")
        assert "sprites=frame_0.png" in has_text
        assert bob._list.count() == 2
        assert bob._list.item(0).text() == "Empty"
        assert bob._list.item(1).text() == "walk/frame_0.png"
        assert _checked_atlas_frames(props) == ["frame_0.png"]
    finally:
        window.close()


def test_atlas_add_word_survives_reselect(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_asset_browser.properties_panel import PropertiesPanel

    src = ROOT / "examples" / "tests" / "compiler" / "assets"
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(src / "mini_atlas.xml", assets / "walk.xml")
    shutil.copy(src / "mini_atlas.png", assets / "mini_atlas.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/walk.xml" as walk planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        xml = assets / "walk.xml"
        selection = core.services.get("selection")
        selection.select(xml)
        props = window.findChild(QDockWidget, "properties").widget()
        assert isinstance(props, PropertiesPanel)
        box = props._prop_opts._controls["add_word"][1]
        assert not box.isChecked()
        box.setChecked(True)
        qapp.processEvents()
        has_text = (tmp_path / "rozgefac_assets.has").read_text(encoding="utf-8")
        assert "add_word" in has_text

        selection.select(assets / "mini_atlas.png")
        selection.select(xml)
        box = props._prop_opts._controls["add_word"][1]
        assert box.isChecked()
    finally:
        window.close()


def test_atlas_shared_palette_off_is_saved_and_used(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_asset_browser.properties_panel import PropertiesPanel
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    src = ROOT / "examples" / "tests" / "compiler" / "assets"
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(src / "mini_atlas.xml", assets / "walk.xml")
    shutil.copy(src / "mini_atlas.png", assets / "mini_atlas.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/walk.xml" as walk planes=5 add_word;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        xml = assets / "walk.xml"
        core.services.get("selection").select(xml)
        props = window.findChild(QDockWidget, "properties").widget()
        assert isinstance(props, PropertiesPanel)
        box = props._prop_opts._controls["shared_palette"][1]
        assert box.isChecked()
        assert all(item.palette_label == "walk_palette" for item in list_bob_prefabs(tmp_path))

        box.setChecked(False)
        props._apply_properties()
        has_text = (tmp_path / "rozgefac_assets.has").read_text(encoding="utf-8")
        assert "shared_palette=no" in has_text
        box = props._prop_opts._controls["shared_palette"][1]
        assert not box.isChecked()
        labels = {item.palette_label for item in list_bob_prefabs(tmp_path)}
        assert "walk_palette" not in labels
        assert labels
    finally:
        window.close()


def test_atlas_slash_frame_names_filter_bob_list(qapp, tmp_path: Path):
    from PIL import Image
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_asset_browser.properties_panel import PropertiesPanel
    from rozgefac.plugins.builtin_bob_browser.panel import BobBrowserPanel
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    assets = tmp_path / "assets"
    assets.mkdir()
    Image.new("RGBA", (32, 8), (20, 180, 40, 255)).save(assets / "sheet.png")
    (assets / "pack.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<TextureAtlas imagePath="sheet.png" width="32" height="8">\n'
        '    <sprite n="assets/fish" x="0" y="0" w="16" h="8"/>\n'
        '    <sprite n="assets/ship1" x="16" y="0" w="16" h="8"/>\n'
        "</TextureAtlas>\n",
        encoding="utf-8",
    )
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/pack.xml" as pack planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        xml = assets / "pack.xml"
        core.services.get("selection").select(xml)
        props = window.findChild(QDockWidget, "properties").widget()
        bob = window.findChild(QDockWidget, "bob_browser").widget()
        assert isinstance(props, PropertiesPanel)
        assert isinstance(bob, BobBrowserPanel)
        assert [item.frame for item in list_bob_prefabs(tmp_path)] == [
            "assets/fish",
            "assets/ship1",
        ]

        _set_atlas_frame_checked(props, "assets/ship1", False)
        qapp.processEvents()
        has_text = (tmp_path / "rozgefac_assets.has").read_text(encoding="utf-8")
        assert "sprites=assets/fish" in has_text
        assert [item.frame for item in list_bob_prefabs(tmp_path)] == ["assets/fish"]
        assert bob._list.count() == 2
        assert bob._list.item(0).text() == "Empty"
        assert bob._list.item(1).text() == "pack/assets/fish"

        core.services.get("selection").notify_project_changed()
        assert _checked_atlas_frames(props) == ["assets/fish"]
        props._apply_properties()
        assert "sprites=assets/fish" in (tmp_path / "rozgefac_assets.has").read_text(
            encoding="utf-8"
        )
    finally:
        window.close()


def test_screen_selection_is_tile_or_bob_or_nothing(qapp, tmp_path: Path):
    from PIL import Image

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import BobPrefab

    src = SCREENS / "maze_lores.scr"
    dest = tmp_path / "maze_lores.scr"
    shutil.copy(src, dest)
    assets = tmp_path / "assets"
    assets.mkdir()
    shutil.copy(SCREENS / "assets" / "maze_tiles.png", assets / "maze_tiles.png")
    Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(assets / "hero.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "assets/hero.png" as hero planes=5;\n',
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        assert editor.selection_text() == "Selected: nothing"
        assert editor._palette.currentRow() == -1
        before = [row[:] for row in editor._map]
        editor._on_canvas_pressed(24, 24)
        editor._on_canvas_released(24, 24)
        assert editor._map == before
        assert editor.selection_text() == "Selected: nothing"

        editor._palette.setCurrentRow(0)
        assert editor.selection_text() == "Selected: tile 1"
        editor._on_canvas_pressed(24, 24)
        editor._on_canvas_released(24, 24)
        assert editor._map[1][1] == 1

        prefab = BobPrefab(
            kind="bob",
            label="hero",
            source_path="assets/hero.png",
            planes=5,
            palette_label="hero_palette",
        )
        placed = editor.place_prefab(prefab, 80, 80)
        assert placed is not None
        assert editor.selection_text() == "Selected: BOB hero"
        assert editor._palette.currentRow() == -1
        painted = editor._map[1][1]
        editor._on_canvas_pressed(24, 24)
        editor._on_canvas_released(24, 24)
        assert editor._map[1][1] == painted
        assert editor.selection_text() == "Selected: nothing"

        editor._on_canvas_pressed(84, 84)
        editor._on_canvas_released(84, 84)
        assert editor.selection_text() == "Selected: BOB hero"
        editor._palette.setCurrentRow(0)
        assert editor._selected_bob is None
        assert editor.selection_text() == "Selected: tile 1"

        core.services.get("screen_edit").arm_prefab(prefab)
        assert editor._selected_bob is None
        assert editor._palette.currentRow() == -1
        assert editor.selection_text() == "Selected: place hero"
        editor._on_canvas_pressed(120, 40)
        assert editor.selection_text() == "Selected: BOB hero_2"
        assert editor._map[2][7] == before[2][7]
    finally:
        window.close()


def test_bob_properties_open_on_right_click_only(qapp, tmp_path: Path):
    from PIL import Image
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QContextMenuEvent, QMouseEvent

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import BobPrefab

    scr = tmp_path / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    assets = tmp_path / "assets"
    assets.mkdir()
    Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(assets / "hero.png")
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import bob "assets/hero.png" as hero planes=5;\n',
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
            label="hero",
            source_path="assets/hero.png",
            planes=5,
            palette_label="hero_palette",
        )
        placed = editor.place_prefab(prefab, 80, 80)
        assert placed is not None

        opened: list[str] = []
        menus: list[tuple[str, object]] = []

        def fake_properties(name=None):
            opened.append(name or "")

        def fake_actions(name, global_pos=None):
            menus.append((name, global_pos))
            fake_properties(name)

        editor.open_bob_properties = fake_properties
        editor.show_placed_object_actions = fake_actions

        editor._on_canvas_pressed(84, 84)
        editor._on_canvas_released(84, 84)
        assert opened == []
        assert menus == []
        assert editor.selection_text() == "Selected: BOB hero"

        editor._on_canvas_context(84, 84, QPoint(10, 20))
        assert opened == ["hero"]
        assert menus == [("hero", QPoint(10, 20))]
        assert editor.selection_text() == "Selected: BOB hero"

        editor.clear_selection()
        editor._on_canvas_context(24, 24, QPoint(1, 1))
        assert opened == ["hero"]
        assert editor.selection_text() == "Selected: nothing"

        widget_pos = QPoint(84 * editor._canvas._scale, 84 * editor._canvas._scale)
        local = QPointF(widget_pos)
        global_pos = QPointF(editor._canvas.mapToGlobal(widget_pos))
        qapp.sendEvent(
            editor._canvas,
            QMouseEvent(
                QEvent.Type.MouseButtonPress,
                local,
                global_pos,
                Qt.MouseButton.RightButton,
                Qt.MouseButton.RightButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        qapp.sendEvent(
            editor._canvas,
            QMouseEvent(
                QEvent.Type.MouseButtonRelease,
                local,
                global_pos,
                Qt.MouseButton.RightButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        assert opened == ["hero"]
        assert editor.selection_text() == "Selected: nothing"

        event = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse,
            widget_pos,
            editor._canvas.mapToGlobal(widget_pos),
        )
        qapp.sendEvent(editor._canvas, event)
        assert opened == ["hero", "hero"]
        assert editor.selection_text() == "Selected: BOB hero"
    finally:
        window.close()


def _write_xml_tiles(folder: Path) -> None:
    from PIL import Image

    sheet = Image.new("RGBA", (32, 16), (0, 180, 40, 255))
    sheet.paste(Image.new("RGBA", (16, 16), (20, 40, 200, 255)), (16, 0))
    sheet.save(folder / "tiles.png")
    (folder / "tiles.xml").write_text(
        '<?xml version="1.0"?>\n'
        '<TextureAtlas imagePath="tiles.png" width="32" height="16">\n'
        '  <sprite n="grass.png" x="0" y="0" w="16" h="16"/>\n'
        '  <sprite n="water.png" x="16" y="0" w="16" h="16"/>\n'
        "</TextureAtlas>\n",
        encoding="utf-8",
    )


def test_xml_tileset_paints_frames_in_xml_order(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    _write_xml_tiles(tmp_path)
    cols = 20
    rows = [" ".join("0" for _ in range(cols)) for _ in range(16)]
    dest = tmp_path / "maze.scr"
    dest.write_text(
        "SCREEN maze\nFORMAT 2\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        'TILESET "tiles.xml"\nTILE 16\nMAP\n' + "\n".join(rows) + "\n",
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        assert editor._palette.count() == 2
        assert len(editor._tile_frames) == 2
        editor.paint_cell(0, 0, 2)
        assert editor.save()
        doc = load_scr(dest)
        assert doc.map_cells is not None
        assert doc.map_cells[0][0] == 2
        assert doc.tileset_path == "tiles.xml"
    finally:
        window.close()


def test_tileset_picker_is_packed_sheet(qapp, tmp_path: Path):
    from PIL import Image
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QColor
    from PySide6.QtTest import QTest

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    sheet = Image.new("RGBA", (32, 16), (220, 30, 30, 255))
    sheet.paste(Image.new("RGBA", (16, 16), (20, 40, 210, 255)), (16, 0))
    sheet.save(tmp_path / "tiles.png")
    cols = 20
    rows = [" ".join("0" for _ in range(cols)) for _ in range(16)]
    dest = tmp_path / "maze.scr"
    dest.write_text(
        "SCREEN maze\nFORMAT 2\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        'TILESET "tiles.png"\nTILE 16\nMAP\n' + "\n".join(rows) + "\n",
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        window.show()
        editor.show()
        qapp.processEvents()
        palette = editor._palette
        assert palette.count() == 2
        assert palette.scale() == 2
        assert palette.width() == 64
        assert palette.height() == 32
        first = palette.tile_rect(0)
        second = palette.tile_rect(1)
        assert first.right() + 1 == second.left()
        grabbed = palette.grab().toImage()
        left = QColor(grabbed.pixel(first.right(), first.center().y()))
        right = QColor(grabbed.pixel(second.left(), second.center().y()))
        assert left.red() > left.blue()
        assert right.blue() > right.red()
        click = QPoint(second.center())
        QTest.mouseClick(
            palette,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            click,
        )
        assert editor.selection_text() == "Selected: tile 2"
        assert palette.currentRow() == 1
    finally:
        window.close()


def test_xml_tileset_picker_uses_companion_sheet(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    _write_xml_tiles(tmp_path)
    cols = 20
    rows = [" ".join("0" for _ in range(cols)) for _ in range(16)]
    dest = tmp_path / "maze.scr"
    dest.write_text(
        "SCREEN maze\nFORMAT 2\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        'TILESET "tiles.xml"\nTILE 16\nMAP\n' + "\n".join(rows) + "\n",
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        assert editor._palette.count() == 2
        assert editor._palette.width() == 64
        assert editor._palette.height() == 32
        first = editor._palette.tile_rect(0)
        second = editor._palette.tile_rect(1)
        assert first.right() + 1 == second.left()
    finally:
        window.close()


def test_shared_palette_preview_includes_bob_and_tile_colors(qapp, tmp_path: Path):
    from PIL import Image

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    assets = tmp_path / "assets"
    assets.mkdir()
    _write_xml_tiles(assets)
    Image.new("RGBA", (16, 16), (255, 0, 0, 255)).save(assets / "heroes.png")
    (assets / "heroes.xml").write_text(
        '<?xml version="1.0"?>\n'
        '<TextureAtlas imagePath="heroes.png" width="16" height="16">\n'
        '  <sprite n="hero.png" x="0" y="0" w="16" h="16"/>\n'
        "</TextureAtlas>\n",
        encoding="utf-8",
    )
    (tmp_path / "rozgefac_assets.has").write_text(
        '#import atlas "assets/heroes.xml" as heroes planes=5 palette=game;\n'
        '#import tileset "assets/tiles.xml" as level tile_w=16 tile_h=16 planes=5 palette=game;\n',
        encoding="utf-8",
    )
    cols = 20
    rows = [" ".join("0" for _ in range(cols)) for _ in range(16)]
    dest = assets / "room.scr"
    dest.write_text(
        "SCREEN room\nFORMAT 3\nMODE 320x256x32\nBACKGROUND COLOR 0\n"
        "DOUBLEBUFFER yes\n"
        'BOB player PREFAB heroes_hero FROM "heroes.xml" FRAME hero.png X 16 Y 16\n'
        'TILESET "tiles.xml"\nTILE 16\nMAP\n' + "\n".join(rows) + "\n",
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(dest))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        assert editor._shared_palette_name() == "game"
        words = editor._active_palette_words()
        assert 0xF00 in words
        assert any((word & 0x0F0) >= 0x0A0 for word in words)
        assert "shared game palette" in editor._bob_warning.text()
    finally:
        window.close()


def test_empty_prefab_is_always_first_in_bobs_dock(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_bob_browser.panel import BobBrowserPanel
    from rozgefac.services.bob_prefabs import empty_prefab, list_bob_prefabs, prefab_from_mime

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
        assert panel._list.item(0).text() == "Empty"
        assert list_bob_prefabs(tmp_path) == []
        decoded = prefab_from_mime("empty|empty||")
        assert decoded is not None
        assert decoded.kind == "empty"
        assert empty_prefab().display_name == "Empty"
    finally:
        window.close()


def test_place_move_scale_empty_writes_format3(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import empty_prefab
    from rozgefac.ui.empty_properties_dialog import EmptyPropertiesDialog

    scr = tmp_path / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        placed = editor.place_prefab(empty_prefab(), 40, 50)
        assert placed is not None
        assert placed.name == "empty"
        assert placed.width == 32
        assert editor.selection_text() == "Selected: Empty empty"
        editor._on_canvas_pressed(48, 58)
        editor._on_canvas_moved(70, 80)
        editor._on_canvas_released(70, 80)
        assert editor._empties[0].x == 62
        assert editor._empties[0].y == 72
        editor._selected_empty = "empty"
        editor._on_canvas_pressed(62 + 31, 72 + 31)
        editor._on_canvas_moved(62 + 47, 72 + 39)
        editor._on_canvas_released(62 + 47, 72 + 39)
        assert editor._empties[0].width == 48
        assert editor._empties[0].height == 40
        dialog = EmptyPropertiesDialog(editor._empties[0], editor, taken_names=["empty"])
        dialog._name.setText("door")
        dialog._active.setChecked(False)
        dialog._w.setValue(48)
        dialog._h.setValue(40)
        values = dialog.values()
        editor._empties[0].name = values["name"]
        editor._empties[0].active = values["active"]
        editor._empties[0].width = values["width"]
        editor._empties[0].height = values["height"]
        editor._selected_empty = "door"
        assert editor.save()
        doc = load_scr(scr)
        assert doc.format_version == 3
        assert doc.empty_instances[0].name == "door"
        assert doc.empty_instances[0].active is False
        assert doc.empty_instances[0].width == 48
        assert doc.empty_instances[0].height == 40
        assert doc.empty_instances[0].x == 62
        assert doc.empty_instances[0].y == 72
    finally:
        window.close()


def test_animation_editor_rejects_empty_prefab(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_anim_editor.editor import AnimEditor
    from rozgefac.services.bob_prefabs import empty_prefab

    assets = tmp_path / "assets"
    assets.mkdir()
    anim = assets / "walk.anim"
    anim.write_text("ANIM walk\nDELAY 4\nTYPE loop\n", encoding="utf-8")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(anim))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, AnimEditor)
        assert editor.add_prefab_frame(empty_prefab()) is None
        assert editor.frames() == []
    finally:
        window.close()
