"""Recent project list (QSettings MRU, max 5)."""

from __future__ import annotations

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
