"""Project Properties library checklist and rozgefac.mk regeneration."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from rozgefac.core.project import ProjectModel
from rozgefac.services.rozgefac_mk import write_rozgefac_mk
from rozgefac.services.toolchain import ToolchainConfig, apply_lib_autodeps
from rozgefac.ui.project_properties_dialog import (
    ProjectPropertiesDialog,
    apply_project_libraries,
)


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _open_project(tmp_path: Path, libs: list[str]) -> ProjectModel:
    cfg = ToolchainConfig(
        mode="source",
        python="/usr/bin/python3",
        has_root=str(Path(__file__).resolve().parents[1]),
        main_has="main.has",
        libs=list(libs),
    )
    project = ProjectModel()
    project.create_new(tmp_path, "demo", settings={"toolchain": cfg.to_dict()})
    write_rozgefac_mk(tmp_path, cfg)
    return project


def test_apply_lib_autodeps_adds_sprite_and_ptplayer():
    assert apply_lib_autodeps(["graphics"]) == ["graphics", "sprite"]
    assert apply_lib_autodeps(["audio"]) == ["audio", "ptplayer"]
    assert apply_lib_autodeps(["bob", "graphics"]) == ["bob", "graphics", "sprite"]


def test_apply_project_libraries_writes_rozproj_and_mk(tmp_path: Path):
    project = _open_project(tmp_path, ["takeover", "graphics", "sprite"])
    apply_project_libraries(project, ["takeover", "graphics", "bob", "heap"])
    data = json.loads((tmp_path / "demo.rozproj").read_text(encoding="utf-8"))
    assert "bob" in data["settings"]["toolchain"]["libs"]
    assert "heap" in data["settings"]["toolchain"]["libs"]
    assert "sprite" in data["settings"]["toolchain"]["libs"]
    mk = (tmp_path / "rozgefac.mk").read_text(encoding="utf-8")
    assert "$(BUILD_DIR)/bob.o" in mk
    assert "$(BUILD_DIR)/heap.o" in mk
    assert "$(BUILD_DIR)/graphics.o" in mk
    assert "-I$(BUILD_DIR)" in mk
    assert "-I$(BUILD_DIR)/gen" in mk


def test_project_properties_dialog_sets_and_unsets_libs(qapp, tmp_path: Path):
    project = _open_project(tmp_path, ["takeover", "graphics", "sprite", "heap"])
    dlg = ProjectPropertiesDialog(project)
    try:
        assert "bob" not in dlg.selected_libs()
        dlg._libs.set_selected(["takeover", "graphics", "sprite", "heap", "bob"])
        dlg._accept()
        assert dlg.result() == ProjectPropertiesDialog.DialogCode.Accepted
        cfg = project.toolchain()
        assert "bob" in cfg.libs
        mk = (tmp_path / "rozgefac.mk").read_text(encoding="utf-8")
        assert "$(BUILD_DIR)/bob.o" in mk

        again = ProjectPropertiesDialog(project)
        try:
            again._libs.set_selected(["takeover", "graphics", "sprite"])
            again._accept()
            cfg = project.toolchain()
            assert "bob" not in cfg.libs
            assert "heap" not in cfg.libs
            mk = (tmp_path / "rozgefac.mk").read_text(encoding="utf-8")
            assert "$(BUILD_DIR)/bob.o" not in mk
            assert "$(BUILD_DIR)/heap.o" not in mk
        finally:
            again.close()
    finally:
        dlg.close()


def test_file_menu_has_project_properties(qapp, tmp_path: Path):
    from rozgefac.app import AppCore

    _open_project(tmp_path, ["takeover", "graphics"])
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        file_menu = next(
            action.menu()
            for action in window.menuBar().actions()
            if action.text().replace("&", "") == "File"
        )
        labels = [action.text() for action in file_menu.actions()]
        assert "Project Properties…" in labels
        assert window._project_props.isEnabled() is False
        core.open_project_dir(tmp_path)
        assert window._project_props.isEnabled() is True
    finally:
        window.close()
