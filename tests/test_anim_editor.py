"""RozGEfAC animation editor, BOBs list, and screen placement tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from PIL import Image

pytest.importorskip("PySide6")

from tools.anim_export import load_anim
from tools.scr_export import load_scr

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _write_linked_hero(root: Path) -> None:
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    Image.new("RGBA", (16, 16), (40, 180, 80, 255)).save(assets / "hero.png")
    Image.new("RGBA", (16, 16), (220, 40, 40, 255)).save(assets / "hero2.png")
    (root / "rozgefac_assets.has").write_text(
        '#import bob "assets/hero.png" as hero planes=5;\n'
        '#import bob "assets/hero2.png" as hero2 planes=5;\n',
        encoding="utf-8",
    )


def test_anim_suffix_opens_animation_editor(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_anim_editor.editor import AnimEditor

    _write_linked_hero(tmp_path)
    anim = tmp_path / "assets" / "walk.anim"
    anim.write_text("ANIM walk\nDELAY 4\nTYPE loop\n", encoding="utf-8")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(anim))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, AnimEditor)
        assert editor._name.text() == "walk"
        assert core.services.has("anim_edit")
    finally:
        window.close()


def test_anim_editor_add_remove_delay_and_type(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_anim_editor.editor import AnimEditor
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    _write_linked_hero(tmp_path)
    anim = tmp_path / "assets" / "walk.anim"
    anim.write_text("ANIM walk\nDELAY 4\nTYPE loop\n", encoding="utf-8")
    prefabs = {item.label: item for item in list_bob_prefabs(tmp_path, include_anims=False)}

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(anim))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, AnimEditor)
        assert editor.add_prefab_frame(prefabs["hero"]) is not None
        assert editor.add_prefab_frame(prefabs["hero2"]) is not None
        assert [frame.prefab for frame in editor.frames()] == ["hero", "hero2"]
        editor._list.setCurrentRow(1)
        editor.move_selected_frame(-1)
        assert [frame.prefab for frame in editor.frames()] == ["hero2", "hero"]
        editor.remove_selected_frame()
        assert [frame.prefab for frame in editor.frames()] == ["hero"]
        editor._delay.setValue(6)
        editor._type.setCurrentIndex(1)
        assert editor.save()
        doc = load_anim(anim)
        assert doc.delay == 6
        assert doc.anim_type == "once"
        assert [frame.prefab for frame in doc.frames] == ["hero"]
        editor._delay.setValue(2)
        editor._type.setCurrentIndex(0)
        assert editor.save()
        doc = load_anim(anim)
        assert doc.delay == 2
        assert doc.anim_type == "loop"
    finally:
        window.close()


def test_bob_browser_lists_saved_animations(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_bob_browser.panel import BobBrowserPanel
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    _write_linked_hero(tmp_path)
    (tmp_path / "assets" / "walk.anim").write_text(
        "ANIM walk\nDELAY 4\nTYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png"\n',
        encoding="utf-8",
    )
    labels = [item.label for item in list_bob_prefabs(tmp_path)]
    assert "hero" in labels
    assert "walk" in labels
    anims = [item for item in list_bob_prefabs(tmp_path) if item.kind == "anim"]
    assert anims[0].label == "walk"
    assert anims[0].frame == "hero"

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        dock = window.findChild(QDockWidget, "bob_browser")
        assert dock is not None
        panel = dock.widget()
        assert isinstance(panel, BobBrowserPanel)
        panel.refresh()
        texts = [panel._list.item(i).text() for i in range(panel._list.count())]
        assert texts[0] == "Empty"
        assert "hero" in texts
        assert any("walk" in text for text in texts)
    finally:
        window.close()


def test_add_animation_creates_second_clip_when_one_is_selected(qapp, tmp_path: Path):
    from rozgefac.ui.add_asset_dialog import AddAssetDialog

    _write_linked_hero(tmp_path)
    existing = tmp_path / "assets" / "test.anim"
    existing.write_text(
        "ANIM test\nDELAY 4\nTYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png"\n',
        encoding="utf-8",
    )

    dialog = AddAssetDialog(None, project_root=tmp_path, initial_source=existing)
    try:
        assert dialog._kind.currentData() == "animation"
        assert dialog._anim_form.name() == "test"
        dialog._anim_form.set_name("idle")
        dialog._accept()
        created = tmp_path / "assets" / "idle.anim"
        assert created.is_file()
        assert dialog.added_relative_path() == "assets/idle.anim"
        assert "ANIM idle" in created.read_text(encoding="utf-8")
        assert existing.read_text(encoding="utf-8").startswith("ANIM test")
    finally:
        dialog.close()


def test_place_animation_writes_format3_anim(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    _write_linked_hero(tmp_path)
    (tmp_path / "assets" / "walk.anim").write_text(
        "ANIM walk\nDELAY 4\nTYPE once\n"
        'FRAME PREFAB hero FROM "hero.png"\n'
        'FRAME PREFAB hero2 FROM "hero2.png"\n',
        encoding="utf-8",
    )
    scr = tmp_path / "assets" / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    prefab = next(item for item in list_bob_prefabs(tmp_path) if item.kind == "anim")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        placed = editor.place_prefab(prefab, 20, 30)
        assert placed is not None
        assert placed.kind == "anim"
        assert editor.save()
        doc = load_scr(scr)
        assert doc.format_version == 3
        assert doc.anim_instances[0].prefab == "walk"
        assert doc.anim_instances[0].x == 20
        assert doc.anim_instances[0].y == 30
        assert "ANIM walk" in scr.read_text(encoding="utf-8") or "ANIM " in scr.read_text(
            encoding="utf-8"
        )
    finally:
        window.close()


def _canvas_rgb(editor, x: int, y: int) -> tuple[int, int, int]:
    color = editor._canvas.image().pixelColor(x, y)
    return color.red(), color.green(), color.blue()


def test_placed_animation_plays_on_screen_canvas(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    _write_linked_hero(tmp_path)
    anim = tmp_path / "assets" / "walk.anim"
    anim.write_text(
        "ANIM walk\nDELAY 1\nTYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png"\n'
        'FRAME PREFAB hero2 FROM "hero2.png"\n',
        encoding="utf-8",
    )
    scr = tmp_path / "assets" / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    prefab = next(item for item in list_bob_prefabs(tmp_path) if item.kind == "anim")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        placed = editor.place_prefab(prefab, 20, 30)
        assert placed is not None
        editor._anim_timer.stop()
        assert _canvas_rgb(editor, 22, 32) == (40, 180, 80)
        assert editor.save()
        assert not editor.is_dirty()
        editor.advance_anim_preview(1)
        assert _canvas_rgb(editor, 22, 32) == (220, 40, 40)
        assert not editor.is_dirty()
        editor.advance_anim_preview(1)
        assert _canvas_rgb(editor, 22, 32) == (40, 180, 80)

        anim.write_text(
            "ANIM walk\nDELAY 1\nTYPE once\n"
            'FRAME PREFAB hero FROM "hero.png"\n'
            'FRAME PREFAB hero2 FROM "hero2.png"\n',
            encoding="utf-8",
        )
        editor.advance_anim_preview(1)
        assert _canvas_rgb(editor, 22, 32) == (40, 180, 80)
        editor.advance_anim_preview(1)
        assert _canvas_rgb(editor, 22, 32) == (220, 40, 40)
        editor.advance_anim_preview(2)
        assert _canvas_rgb(editor, 22, 32) == (220, 40, 40)
        assert not editor.is_dirty()
    finally:
        window.close()


def test_show_animation_checkbox_stops_screen_preview(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor
    from rozgefac.services.bob_prefabs import list_bob_prefabs

    _write_linked_hero(tmp_path)
    anim = tmp_path / "assets" / "walk.anim"
    anim.write_text(
        "ANIM walk\nDELAY 1\nTYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png"\n'
        'FRAME PREFAB hero2 FROM "hero2.png"\n',
        encoding="utf-8",
    )
    scr = tmp_path / "assets" / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 4\n",
        encoding="utf-8",
    )
    prefab = next(item for item in list_bob_prefabs(tmp_path) if item.kind == "anim")

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        assert editor._show_anim.isChecked()
        placed = editor.place_prefab(prefab, 20, 30)
        assert placed is not None
        editor._anim_timer.stop()
        editor.advance_anim_preview(1)
        assert _canvas_rgb(editor, 22, 32) == (220, 40, 40)
        assert editor.save()
        saved = scr.read_text(encoding="utf-8")

        editor._show_anim.setChecked(False)
        assert not editor._anim_timer.isActive()
        editor.advance_anim_preview(1)
        assert _canvas_rgb(editor, 22, 32) == (220, 40, 40)
        assert not editor.is_dirty()
        assert editor.save()
        assert scr.read_text(encoding="utf-8") == saved

        editor._show_anim.setChecked(True)
        editor.advance_anim_preview(1)
        assert _canvas_rgb(editor, 22, 32) == (40, 180, 80)
        assert not editor.is_dirty()
    finally:
        window.close()
