"""Project-folder editor settings and global View window layout."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from rozgefac.services import ide_settings as ide_mod
from rozgefac.services.ide_settings import (
    IdeSettings,
    clone_ide_settings,
    load_view_windows,
    save_view_windows,
)
from rozgefac.services.project_ide_settings import (
    PROJECT_IDE_FILENAME,
    load_project_ide_state,
    project_ide_path,
    save_project_ide_state,
)


@pytest.fixture()
def isolated_qsettings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ide_mod, "ORG", "RozensoftwareTest")
    monkeypatch.setattr(ide_mod, "APP", f"RozGEfACIde-{tmp_path.name}")
    from PySide6.QtCore import QSettings

    settings = QSettings(ide_mod.ORG, ide_mod.APP)
    settings.clear()
    settings.sync()
    yield tmp_path
    settings.clear()
    settings.sync()


def test_save_and_load_project_ide_roundtrip(tmp_path: Path):
    ide = IdeSettings(
        build_log_word_wrap=True,
        musashi_cpu="68020",
        emulator_backend="winuae",
        emulator_kickstart="/roms/kick.rom",
        emulator_amiga_model="A500",
        emulator_chip_memory_kb=1024,
        emulator_slow_memory_kb=512,
        emulator_fast_memory_kb=2048,
        emulator_keyboard_joystick=False,
        emulator_extra_args="-s",
    )
    path = save_project_ide_state(tmp_path, ide=ide)
    assert path == tmp_path / PROJECT_IDE_FILENAME
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["ide"]["emulator_backend"] == "winuae"
    assert data["ide"]["emulator_amiga_model"] == "A500"
    assert data["ide"]["emulator_chip_memory_kb"] == 1024
    assert data["ide"]["emulator_slow_memory_kb"] == 512
    assert data["ide"]["emulator_fast_memory_kb"] == 2048
    assert "view" not in data

    loaded = load_project_ide_state(tmp_path)
    assert loaded is not None
    assert loaded.ide is not None
    assert loaded.ide.emulator_backend == "winuae"
    assert loaded.ide.musashi_cpu == "68020"
    assert loaded.ide.build_log_word_wrap is True
    assert loaded.ide.emulator_chip_memory_kb == 1024
    assert loaded.ide.emulator_slow_memory_kb == 512
    assert loaded.ide.emulator_fast_memory_kb == 2048


def test_missing_project_ide_file_returns_none(tmp_path: Path):
    assert load_project_ide_state(tmp_path) is None
    assert not project_ide_path(tmp_path).is_file()


def test_partial_ide_mapping_keeps_fallback_emulator_path(tmp_path: Path):
    project_ide_path(tmp_path).write_text(
        json.dumps(
            {
                "ide": {"emulator_backend": "winuae"},
                "view": {"windows": {"terminal": False}},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    fallback = IdeSettings(emulator_kickstart="/roms/retail.rom", emulator_backend="fs-uae")
    loaded = load_project_ide_state(tmp_path, fallback=fallback)
    assert loaded is not None and loaded.ide is not None
    assert loaded.ide.emulator_backend == "winuae"
    assert loaded.ide.emulator_kickstart == "/roms/retail.rom"
    assert loaded.ide.emulator_chip_memory_kb == 2048
    assert loaded.ide.emulator_slow_memory_kb == 0
    assert loaded.ide.emulator_fast_memory_kb == 0


def test_view_windows_roundtrip_qsettings(isolated_qsettings: Path):
    save_view_windows({"terminal": False, "project": True, "welcome": False})
    loaded = load_view_windows()
    assert loaded["terminal"] is False
    assert loaded["project"] is True
    assert loaded["welcome"] is False


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _shutdown_window(window, qapp) -> None:
    from PySide6.QtWidgets import QDockWidget

    term = window.findChild(QDockWidget, "terminal")
    if term is not None and hasattr(term.widget(), "shutdown"):
        term.widget().shutdown()
    window.close()
    qapp.processEvents()


def test_open_project_writes_ide_prefs_view_goes_to_qsettings(
    qapp, isolated_qsettings: Path, tmp_path: Path
):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore

    project = tmp_path / "game"
    project.mkdir()
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(project)
        path = project / PROJECT_IDE_FILENAME
        assert path.is_file()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert "emulator_backend" in data["ide"]
        assert "emulator_kickstart" in data["ide"]
        assert "view" not in data

        ide = core.services.get("ide_settings")
        ide.apply(
            clone_ide_settings(
                ide.settings,
                emulator_backend="winuae",
                emulator_amiga_model="A1200",
            ),
            persist_global=False,
        )
        term = window.findChild(QDockWidget, "terminal")
        assert term is not None
        term.hide()
        qapp.processEvents()

        saved = json.loads(path.read_text(encoding="utf-8"))
        assert saved["ide"]["emulator_backend"] == "winuae"
        assert saved["ide"]["emulator_amiga_model"] == "A1200"
        assert "view" not in saved
        assert load_view_windows()["terminal"] is False
    finally:
        _shutdown_window(window, qapp)


def test_reopen_restores_project_emulator_and_global_view(
    qapp, isolated_qsettings: Path, tmp_path: Path
):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore

    project = tmp_path / "game"
    project.mkdir()
    save_project_ide_state(
        project,
        ide=IdeSettings(
            emulator_backend="winuae",
            emulator_amiga_model="A4000",
            emulator_kickstart="/roms/a4000.rom",
        ),
    )
    save_view_windows({"terminal": False, "welcome": False, "project": True})

    core = AppCore()
    window = core.bootstrap(qapp)
    window.show()
    qapp.processEvents()
    try:
        core.open_project_dir(project)
        qapp.processEvents()
        ide = core.services.get("ide_settings").settings
        assert ide.emulator_backend == "winuae"
        assert ide.emulator_amiga_model == "A4000"
        assert ide.emulator_kickstart == "/roms/a4000.rom"
        term = window.findChild(QDockWidget, "terminal")
        welcome = window.findChild(QDockWidget, "welcome")
        project_dock = window.findChild(QDockWidget, "project")
        assert term is not None and term.isHidden()
        assert welcome is not None and welcome.isHidden()
        assert project_dock is not None and not project_dock.isHidden()
    finally:
        _shutdown_window(window, qapp)


def test_switching_projects_keeps_global_view(
    qapp, isolated_qsettings: Path, tmp_path: Path
):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore

    first = tmp_path / "one"
    second = tmp_path / "two"
    first.mkdir()
    second.mkdir()
    save_project_ide_state(first, ide=IdeSettings(emulator_amiga_model="A500"))
    save_project_ide_state(second, ide=IdeSettings(emulator_amiga_model="A1200"))

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(first)
        term = window.findChild(QDockWidget, "terminal")
        assert term is not None
        term.hide()
        qapp.processEvents()
        core.open_project_dir(second)
        qapp.processEvents()
        assert core.services.get("ide_settings").settings.emulator_amiga_model == "A1200"
        assert term.isHidden()
        assert load_view_windows()["terminal"] is False
        second_data = json.loads((second / PROJECT_IDE_FILENAME).read_text(encoding="utf-8"))
        assert "view" not in second_data
    finally:
        _shutdown_window(window, qapp)
