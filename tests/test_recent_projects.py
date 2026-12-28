"""Recent project list (QSettings MRU, max 5)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from rozgefac.services import ide_settings as ide


@pytest.fixture()
def recent_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ide, "ORG", "RozensoftwareTest")
    monkeypatch.setattr(ide, "APP", f"RozGEfACRecent-{tmp_path.name}")
    # Clear any leftover keys for this APP name
    from PySide6.QtCore import QSettings

    s = QSettings(ide.ORG, ide.APP)
    s.clear()
    s.sync()
    yield tmp_path
    s.clear()
    s.sync()


def test_remember_recent_project_mru_and_cap(recent_settings: Path):
    roots = []
    for i in range(6):
        d = recent_settings / f"proj{i}"
        d.mkdir()
        roots.append(d)
        ide.remember_recent_project(d)

    paths = ide.load_recent_projects()
    assert len(paths) == ide.RECENT_PROJECTS_MAX
    assert paths[0] == str(roots[5].resolve())
    assert paths[-1] == str(roots[1].resolve())
    assert str(roots[0].resolve()) not in paths


def test_remember_moves_existing_to_front(recent_settings: Path):
    a = recent_settings / "a"
    b = recent_settings / "b"
    a.mkdir()
    b.mkdir()
    ide.remember_recent_project(a)
    ide.remember_recent_project(b)
    ide.remember_recent_project(a)
    paths = ide.load_recent_projects()
    assert paths[0] == str(a.resolve())
    assert paths[1] == str(b.resolve())
    assert paths.count(str(a.resolve())) == 1


def test_prune_missing_recent_projects(recent_settings: Path):
    keep = recent_settings / "keep"
    gone = recent_settings / "gone"
    keep.mkdir()
    gone.mkdir()
    ide.remember_recent_project(keep)
    ide.remember_recent_project(gone)
    gone.rmdir()
    kept = ide.prune_missing_recent_projects()
    assert kept == [str(keep.resolve())]
    assert ide.load_recent_projects() == kept


def test_remove_recent_project(recent_settings: Path):
    a = recent_settings / "a"
    b = recent_settings / "b"
    a.mkdir()
    b.mkdir()
    ide.remember_recent_project(a)
    ide.remember_recent_project(b)
    ide.remove_recent_project(a)
    assert ide.load_recent_projects() == [str(b.resolve())]


def test_remember_inserts_opened_path_once(recent_settings: Path):
    first = recent_settings / "first"
    second = recent_settings / "second"
    first.mkdir()
    second.mkdir()
    ide.remember_recent_project(first)
    ide.remember_recent_project(second)
    ide.remember_recent_project(first)
    paths = ide.load_recent_projects()
    assert paths == [str(first.resolve()), str(second.resolve())]


def test_ephemeral_pytest_path_detection(tmp_path: Path):
    assert ide.is_ephemeral_recent_path(tmp_path)
    assert not ide.is_ephemeral_recent_path(Path("/tmp/real-rozgefac-project"))


def test_load_recent_projects_splits_comma_separated_ini(recent_settings: Path):
    from PySide6.QtCore import QSettings

    a = recent_settings / "a"
    b = recent_settings / "b"
    a.mkdir()
    b.mkdir()
    settings = QSettings(ide.ORG, ide.APP)
    settings.setValue(
        ide.RECENT_PROJECTS_KEY,
        f"{a.resolve()}, {b.resolve()}",
    )
    settings.sync()
    assert ide.load_recent_projects() == [str(a.resolve()), str(b.resolve())]


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _file_menu_labels(window) -> list[str]:
    file_menu = window._menus["File"]
    return [act.text() for act in file_menu.actions() if not act.isSeparator()]


def test_file_menu_inserts_opened_project_path(qapp, recent_settings: Path):
    from rozgefac.app import AppCore

    project = recent_settings / "opened_game"
    project.mkdir()
    other = recent_settings / "other_game"
    other.mkdir()
    ide.remember_recent_project(other)

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        window.rebuild_recent_projects_menu()
        labels = _file_menu_labels(window)
        assert str(other.resolve()) in labels
        assert str(project.resolve()) not in labels

        core.open_project_dir(project)
        window.rebuild_recent_projects_menu()
        labels = _file_menu_labels(window)
        assert str(project.resolve()) in labels
        assert str(other.resolve()) in labels
        assert labels.index(str(project.resolve())) < labels.index(str(other.resolve()))
        recent = [
            text
            for text in labels
            if text.startswith(str(recent_settings.resolve()))
        ]
        assert recent == [str(project.resolve()), str(other.resolve())]
    finally:
        from PySide6.QtWidgets import QDockWidget

        term = window.findChild(QDockWidget, "terminal")
        if term is not None and hasattr(term.widget(), "shutdown"):
            term.widget().shutdown()
        window.close()
        qapp.processEvents()
