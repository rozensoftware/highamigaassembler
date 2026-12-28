"""Editor Find dialog, F3/Next, project search, and Search Results."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from rozgefac.core.registry import BUILTIN_PLUGIN_MODULES
from rozgefac.services.find import (
    find_in_text,
    is_project_text_file,
    iter_project_text_files,
    phrase_from_selection,
)

pytest.importorskip("PySide6")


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


def _bootstrap(qapp):
    from rozgefac.app import AppCore

    core = AppCore()
    window = core.bootstrap(qapp)
    window.show()
    qapp.processEvents()
    plugin = getattr(core.host, "_search_plugin", None)
    assert plugin is not None
    return core, window, plugin


def _open_text(core, window, path: Path, text: str):
    path.write_text(text, encoding="utf-8")
    core.open_document(str(path))
    widget = window.widget_for_path(str(path))
    assert widget is not None
    return widget


def test_builtin_search_plugin_registered():
    assert "rozgefac.plugins.builtin_search.plugin" in BUILTIN_PLUGIN_MODULES
    build = BUILTIN_PLUGIN_MODULES.index("rozgefac.plugins.builtin_build_log.plugin")
    term = BUILTIN_PLUGIN_MODULES.index("rozgefac.plugins.builtin_terminal.plugin")
    assert term == build + 1


def test_phrase_from_selection_uses_first_line():
    assert phrase_from_selection("hello world") == "hello world"
    assert phrase_from_selection("one\ntwo") == "one"
    assert phrase_from_selection("one\u2029two") == "one"


def test_find_in_text_is_case_sensitive_and_finds_all():
    text = "TakeSystem\nTakeSystem again\ntakesystem\n"
    hits = find_in_text(text, "TakeSystem", "main.has")
    assert [h.line for h in hits] == [1, 2]
    assert hits[0].start == 0
    assert hits[1].column == 1


def test_project_text_walk_skips_non_text(tmp_path: Path):
    (tmp_path / "main.has").write_text("code\n", encoding="utf-8")
    (tmp_path / "Makefile").write_text("all:\n", encoding="utf-8")
    (tmp_path / "room.scr").write_text("SCREEN room\n", encoding="utf-8")
    (tmp_path / "pic.png").write_bytes(b"\x89PNG")
    build = tmp_path / "build"
    build.mkdir()
    (build / "main.s").write_text("rts\n", encoding="utf-8")
    (build / "main.o").write_bytes(b"obj")
    git = tmp_path / ".git"
    git.mkdir()
    (git / "config").write_text("x\n", encoding="utf-8")

    files = {p.name for p in iter_project_text_files(tmp_path)}
    assert "main.has" in files
    assert "Makefile" in files
    assert "main.s" in files
    assert "room.scr" not in files
    assert "pic.png" not in files
    assert "main.o" not in files
    assert is_project_text_file(tmp_path / "main.has")
    assert not is_project_text_file(tmp_path / "room.scr")


def test_bootstrap_has_search_results_and_terminal_layout(qapp):
    from PySide6.QtWidgets import QDockWidget

    core, window, _plugin = _bootstrap(qapp)
    try:
        results = window.findChild(QDockWidget, "search_results")
        build = window.findChild(QDockWidget, "build_log")
        term = window.findChild(QDockWidget, "terminal")
        assert results is not None
        assert build is not None
        assert term is not None
        assert term.geometry().x() > build.geometry().x()
        assert abs(term.geometry().y() - build.geometry().y()) < 48
    finally:
        _shutdown_window(window, qapp)


def test_selected_text_prefills_find_dialog(qapp, tmp_path: Path):
    core, window, plugin = _bootstrap(qapp)
    try:
        widget = _open_text(core, window, tmp_path / "main.has", "alpha beta gamma\n")
        edit = widget.text_edit()
        cursor = edit.textCursor()
        cursor.setPosition(6)
        cursor.setPosition(10, cursor.MoveMode.KeepAnchor)
        edit.setTextCursor(cursor)
        plugin.show_find()
        qapp.processEvents()
        assert plugin._dialog is not None
        assert plugin._dialog.phrase() == "beta"
    finally:
        _shutdown_window(window, qapp)


def test_current_document_find_selects_and_next_wraps(qapp, tmp_path: Path):
    core, window, plugin = _bootstrap(qapp)
    try:
        widget = _open_text(
            core, window, tmp_path / "main.has", "foo xx foo yy foo\n"
        )
        plugin.run_find("foo", False)
        qapp.processEvents()
        edit = widget.text_edit()
        assert edit.textCursor().selectedText() == "foo"
        assert edit.textCursor().selectionStart() == 0
        find = core.services.get("find")
        assert len(find.matches) == 3
        plugin.find_next()
        assert edit.textCursor().selectionStart() == 7
        plugin.find_next()
        assert edit.textCursor().selectionStart() == 14
        plugin.find_next()
        assert edit.textCursor().selectionStart() == 0
    finally:
        _shutdown_window(window, qapp)


def test_unchecked_checkbox_does_not_search_other_files(qapp, tmp_path: Path):
    core, window, plugin = _bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        _open_text(core, window, tmp_path / "a.has", "needle here\n")
        (tmp_path / "b.has").write_text("needle there\n", encoding="utf-8")
        plugin.run_find("needle", False)
        find = core.services.get("find")
        assert len(find.matches) == 1
        assert Path(find.matches[0].path).name == "a.has"
    finally:
        _shutdown_window(window, qapp)


def test_project_search_uses_dirty_buffer_and_other_files(qapp, tmp_path: Path):
    core, window, plugin = _bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        widget = _open_text(core, window, tmp_path / "a.has", "disk only\n")
        widget.text_edit().setPlainText("buffer needle\n")
        (tmp_path / "b.has").write_text("file needle\n", encoding="utf-8")
        (tmp_path / "skip.scr").write_text("needle screen\n", encoding="utf-8")
        plugin.run_find("needle", True)
        find = core.services.get("find")
        paths = {Path(m.path).name for m in find.matches}
        assert paths == {"a.has", "b.has"}
        assert any("buffer needle" in m.line_text for m in find.matches)
        assert not any("disk only" in m.line_text for m in find.matches)
    finally:
        _shutdown_window(window, qapp)


def test_search_results_click_opens_and_selects(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget, QListWidget

    core, window, plugin = _bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        _open_text(core, window, tmp_path / "a.has", "alpha\n")
        other = tmp_path / "b.s"
        other.write_text("move needle,d0\n", encoding="utf-8")
        plugin.run_find("needle", True)
        qapp.processEvents()
        dock = window.findChild(QDockWidget, "search_results")
        assert dock is not None
        listing = dock.widget().findChild(QListWidget)
        assert listing is not None
        assert listing.count() == 1
        listing.itemClicked.emit(listing.item(0))
        qapp.processEvents()
        widget = window.current_document()
        assert Path(widget.path).name == "b.s"
        assert widget.text_edit().textCursor().selectedText() == "needle"
        find = core.services.get("find")
        assert find.index == 0
    finally:
        _shutdown_window(window, qapp)
