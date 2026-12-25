"""Makefile .PHONY discovery for Build → Targets."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from rozgefac.services.makefile_targets import extra_makefile_targets, parse_phony_targets

REPO = Path(__file__).resolve().parents[1]
STOCK = REPO / "rozgefac" / "templates" / "Makefile.project"
ROBOTS = REPO / "examples" / "games" / "robots" / "Makefile"


def test_stock_template_extra_targets():
    extras = [
        name
        for name in parse_phony_targets(STOCK.read_text(encoding="utf-8"))
        if name not in {"all", "clean"}
    ]
    assert extras == ["compile", "assemble", "link", "adf", "help"]


def test_extra_targets_from_project_makefile(tmp_path: Path):
    (tmp_path / "Makefile").write_text(STOCK.read_text(encoding="utf-8"), encoding="utf-8")
    assert extra_makefile_targets(tmp_path) == [
        "compile",
        "assemble",
        "link",
        "adf",
        "help",
    ]


def test_robots_makefile_includes_run_and_libs():
    names = parse_phony_targets(ROBOTS.read_text(encoding="utf-8"))
    extras = [n for n in names if n not in {"all", "clean"}]
    assert "run" in extras
    assert "libs" in extras
    assert "game-objs" in extras
    assert "all" in names
    assert "clean" in names


def test_only_all_and_clean_yields_empty(tmp_path: Path):
    (tmp_path / "Makefile").write_text(
        ".PHONY: all clean\nall:\nclean:\n",
        encoding="utf-8",
    )
    assert extra_makefile_targets(tmp_path) == []


def test_missing_makefile_yields_empty(tmp_path: Path):
    assert extra_makefile_targets(tmp_path) == []


def test_pattern_and_file_rules_are_excluded():
    text = """
.PHONY: all clean compile
all: $(EXE_FILE)
$(BUILD_DIR)/%.o: $(LIB_DIR)/%.s
	$(VASM) $<
build/main.exe: build/main.o
compile: $(ASM_SOURCE)
"""
    assert parse_phony_targets(text) == ["all", "clean", "compile"]


def test_continued_phony_lines():
    text = """
.PHONY: all clean \\
    compile assemble \\
    link
"""
    assert parse_phony_targets(text) == ["all", "clean", "compile", "assemble", "link"]


def test_phony_comments_and_duplicates():
    text = ".PHONY: all compile compile help  # user targets\n"
    assert parse_phony_targets(text) == ["all", "compile", "help"]


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _build_menu_labels(window) -> list[str]:
    menu = window._menus["Build"]
    labels = []
    for act in menu.actions():
        if act.isSeparator():
            labels.append("---")
        else:
            labels.append(act.text().replace("&", ""))
    return labels


def test_build_menu_targets_submenu_for_stock_makefile(qapp, tmp_path: Path):
    from rozgefac.app import AppCore

    (tmp_path / "Makefile").write_text(STOCK.read_text(encoding="utf-8"), encoding="utf-8")
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        labels = _build_menu_labels(window)
        assert "Compile (make compile)" not in labels
        assert "Build Project" in labels
        assert "Clean" in labels
        core.open_project_dir(tmp_path)
        window.rebuild_make_targets_menu()
        assert window._targets_menu.menuAction().isVisible()
        target_names = [a.text() for a in window._targets_menu.actions()]
        assert target_names == ["compile", "assemble", "link", "adf", "help"]
        labels = _build_menu_labels(window)
        assert "Targets" in labels
        assert labels.index("Build Project") < labels.index("Targets") < labels.index("Clean")
    finally:
        from PySide6.QtWidgets import QDockWidget

        term = window.findChild(QDockWidget, "terminal")
        if term is not None and hasattr(term.widget(), "shutdown"):
            term.widget().shutdown()
        window.close()
        qapp.processEvents()


def test_build_menu_hides_targets_when_only_all_clean(qapp, tmp_path: Path):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore

    (tmp_path / "Makefile").write_text(".PHONY: all clean\nall:\nclean:\n", encoding="utf-8")
    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        core.open_project_dir(tmp_path)
        window.rebuild_make_targets_menu()
        assert not window._targets_menu.menuAction().isVisible()
        assert window._targets_menu.actions() == []
    finally:
        term = window.findChild(QDockWidget, "terminal")
        if term is not None and hasattr(term.widget(), "shutdown"):
            term.widget().shutdown()
        window.close()
        qapp.processEvents()
