"""Project screen-mode lock and graphics.s DISABLE_* makefile flags."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from rozgefac.core.project import ProjectModel
from rozgefac.services.project_screen_mode import (
    MODE_HIRES,
    MODE_LORES,
    ensure_project_screen_mode,
    graphics_disable_flags,
    resolve_project_screen_mode,
)
from rozgefac.services.rozgefac_mk import write_rozgefac_mk
from rozgefac.services.toolchain import ToolchainConfig
from rozgefac.ui.new_screen_dialog import write_configured_screen


def _cfg() -> ToolchainConfig:
    return ToolchainConfig(
        mode="source",
        python="/usr/bin/python3",
        has_root=str(Path(__file__).resolve().parents[1]),
        main_has="main.has",
        libs=["graphics"],
    )


def test_lores_flags_drop_hires_ham_and_dualpf():
    flags = graphics_disable_flags(MODE_LORES)
    assert flags == ["DISABLE_640x256=1", "DISABLE_HAM=1", "DISABLE_DUALPF=1"]
    assert "DISABLE_320x256=1" not in flags


def test_hires_flags_drop_lores_ham_and_dualpf():
    flags = graphics_disable_flags(MODE_HIRES)
    assert flags == ["DISABLE_320x256=1", "DISABLE_HAM=1", "DISABLE_DUALPF=1"]
    assert "DISABLE_640x256=1" not in flags


def test_mixed_flags_keep_both_playfields():
    flags = graphics_disable_flags(None, mixed=True)
    assert flags == ["DISABLE_HAM=1", "DISABLE_DUALPF=1"]


def test_write_mk_lores_and_hires_flags(tmp_path: Path):
    write_rozgefac_mk(tmp_path, _cfg(), screen_mode=MODE_LORES)
    lores = (tmp_path / "rozgefac.mk").read_text(encoding="utf-8")
    assert "-D DISABLE_640x256=1" in lores
    assert "-D DISABLE_HAM=1" in lores
    assert "-D DISABLE_DUALPF=1" in lores
    assert "DISABLE_320x256" not in lores

    write_rozgefac_mk(tmp_path, _cfg(), screen_mode=MODE_HIRES)
    hires = (tmp_path / "rozgefac.mk").read_text(encoding="utf-8")
    assert "-D DISABLE_320x256=1" in hires
    assert "-D DISABLE_HAM=1" in hires
    assert "-D DISABLE_DUALPF=1" in hires
    assert "DISABLE_640x256" not in hires


def test_infer_hires_from_existing_scr(tmp_path: Path):
    (tmp_path / "title.scr").write_text(
        "SCREEN title\nFORMAT 1\nMODE 640x256x16\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    state = resolve_project_screen_mode(tmp_path)
    assert state.mode == MODE_HIRES
    assert state.mixed is False


def test_mixed_scr_modes_keep_both_buffers(tmp_path: Path):
    (tmp_path / "lores.scr").write_text(
        "SCREEN lores\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "hires.scr").write_text(
        "SCREEN hires\nFORMAT 1\nMODE 640x256x16\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    state = resolve_project_screen_mode(tmp_path)
    assert state.mixed is True
    write_rozgefac_mk(tmp_path, _cfg())
    mk = (tmp_path / "rozgefac.mk").read_text(encoding="utf-8")
    assert "DISABLE_320x256" not in mk
    assert "DISABLE_640x256" not in mk
    assert "-D DISABLE_HAM=1" in mk
    assert "-D DISABLE_DUALPF=1" in mk


def test_open_project_persists_inferred_mode_and_regenerates_mk(qapp, tmp_path: Path):
    from rozgefac.app import AppCore

    project = ProjectModel()
    project.create_new(tmp_path, tmp_path.name, settings={"toolchain": _cfg().to_dict()})
    write_rozgefac_mk(tmp_path, _cfg(), screen_mode=MODE_LORES)
    (tmp_path / "title.scr").write_text(
        "SCREEN title\nFORMAT 1\nMODE 640x256x16\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        data = json.loads((tmp_path / f"{tmp_path.name}.rozproj").read_text(encoding="utf-8"))
        assert data["settings"]["screen_mode"] == MODE_HIRES
        mk = (tmp_path / "rozgefac.mk").read_text(encoding="utf-8")
        assert "-D DISABLE_320x256=1" in mk
        assert "DISABLE_640x256" not in mk
    finally:
        window.close()


def test_write_configured_screen_refuses_other_mode(tmp_path: Path):
    project = ProjectModel()
    project.create_new(
        tmp_path,
        "demo",
        settings={"screen_mode": MODE_LORES, "toolchain": _cfg().to_dict()},
    )
    with pytest.raises(ValueError, match="Create a new project"):
        write_configured_screen(
            tmp_path,
            name="title",
            mode=MODE_HIRES,
            background_kind="color",
        )


@pytest.fixture()
def qapp():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_screen_editor_locks_project_mode(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    project = ProjectModel()
    project.create_new(
        tmp_path,
        tmp_path.name,
        settings={"screen_mode": MODE_LORES, "toolchain": _cfg().to_dict()},
    )
    scr = tmp_path / "room.scr"
    scr.write_text(
        "SCREEN room\nFORMAT 1\nMODE 320x256x32\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        assert editor._mode.isEnabled() is False
        assert editor._mode.currentData() == MODE_LORES
        editor._mode.setCurrentIndex(1)
        assert editor._mode.currentData() == MODE_LORES
    finally:
        window.close()


def test_screen_editor_rejects_mode_mismatch(qapp, tmp_path: Path):
    from rozgefac.app import AppCore
    from rozgefac.plugins.builtin_scr_editor.editor import ScrEditor

    project = ProjectModel()
    project.create_new(
        tmp_path,
        tmp_path.name,
        settings={"screen_mode": MODE_LORES, "toolchain": _cfg().to_dict()},
    )
    scr = tmp_path / "bad.scr"
    scr.write_text(
        "SCREEN bad\nFORMAT 1\nMODE 640x256x16\nBACKGROUND COLOR 0\n",
        encoding="utf-8",
    )
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.open_document(str(scr))
        editor = window._tabs.currentWidget()
        assert isinstance(editor, ScrEditor)
        assert editor._mode_mismatch is True
        assert "Create a new project" in editor._error.text()
        assert editor.save() is False
    finally:
        window.close()


def test_new_project_wizard_defaults_to_lores(qapp):
    from rozgefac.ui.new_project_wizard import NewProjectWizard

    wiz = NewProjectWizard()
    try:
        assert wiz._libs.selected_screen_mode() == MODE_LORES
        wiz._libs.screen_mode.setCurrentIndex(1)
        assert wiz._libs.selected_screen_mode() == MODE_HIRES
    finally:
        wiz.close()


def test_ensure_project_screen_mode_defaults_without_screens(tmp_path: Path):
    project = ProjectModel()
    project.create_new(tmp_path, "demo", settings={})
    state = ensure_project_screen_mode(project)
    assert state.mode == MODE_LORES
    data = json.loads((tmp_path / "demo.rozproj").read_text(encoding="utf-8"))
    assert data["settings"]["screen_mode"] == MODE_LORES
