"""Assembly highlighter + project tree filter."""

from __future__ import annotations

from pathlib import Path

import pytest

from rozgefac.services.project_tree_filter import (
    FILTER_ALL,
    FILTER_ASSEMBLY,
    FILTER_ASSETS,
    FILTER_SOURCES,
    dir_may_contain_matches,
    file_matches_filter,
    skip_dirs_for_filter,
)


def test_skip_dirs_all_and_assembly_allow_build():
    assert "build" not in skip_dirs_for_filter(FILTER_ALL)
    assert "build" not in skip_dirs_for_filter(FILTER_ASSEMBLY)
    assert "build" in skip_dirs_for_filter(FILTER_SOURCES)
    assert "build" in skip_dirs_for_filter(FILTER_ASSETS)


def test_file_matches_filter(tmp_path: Path):
    root = tmp_path
    has = root / "main.has"
    asm = root / "build" / "main.s"
    obj = root / "build" / "main.o"
    png = root / "assets" / "x.png"
    scr = root / "room.scr"
    anim = root / "walk.anim"
    has.write_text("x\n")
    asm.parent.mkdir()
    asm.write_text("rts\n")
    obj.write_bytes(b"x")
    png.parent.mkdir()
    png.write_bytes(b"x")
    scr.write_text("SCREEN room\n", encoding="utf-8")
    anim.write_text("ANIM walk\n", encoding="utf-8")

    assert file_matches_filter(has, filter_id=FILTER_SOURCES, project_root=root)
    assert file_matches_filter(scr, filter_id=FILTER_SOURCES, project_root=root)
    assert file_matches_filter(anim, filter_id=FILTER_SOURCES, project_root=root)
    assert not file_matches_filter(asm, filter_id=FILTER_SOURCES, project_root=root)
    assert file_matches_filter(asm, filter_id=FILTER_ASSEMBLY, project_root=root)
    assert not file_matches_filter(has, filter_id=FILTER_ASSEMBLY, project_root=root)
    assert file_matches_filter(png, filter_id=FILTER_ASSETS, project_root=root)
    assert file_matches_filter(asm, filter_id=FILTER_ALL, project_root=root)
    assert not file_matches_filter(obj, filter_id=FILTER_ALL, project_root=root)


def test_dir_may_contain_assembly(tmp_path: Path):
    root = tmp_path
    build = root / "build"
    build.mkdir()
    (build / "out.s").write_text("nop\n")
    (root / "src").mkdir()
    (root / "src" / "main.has").write_text("x\n")

    assert dir_may_contain_matches(build, filter_id=FILTER_ASSEMBLY, project_root=root)
    assert not dir_may_contain_matches(
        root / "src", filter_id=FILTER_ASSEMBLY, project_root=root
    )
    assert dir_may_contain_matches(root / "src", filter_id=FILTER_SOURCES, project_root=root)


@pytest.fixture()
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_asm_highlighter_colors_tokens(qapp):
    from PySide6.QtGui import QTextDocument

    from rozgefac.plugins.builtin_asm_editor.highlighter import AsmSyntaxHighlighter

    doc = QTextDocument()
    hl = AsmSyntaxHighlighter(doc, {})
    sample = (
        "; comment here\n"
        "DrawMissiles:\n"
        "\tmove.w d0,a5\n"
        "\tSECTION code,code\n"
        "\tjsr TakeSystem ; call\n"
        "\tmove.l #$dff000,a0\n"
        "\tbeq.s .local\n"
        ".local:\n"
        "\trts\n"
    )
    doc.setPlainText(sample)

    def _formats(line: int):
        block = doc.findBlockByLineNumber(line)
        hl.rehighlightBlock(block)
        layout = block.layout()
        return list(layout.formats()) if layout is not None else []

    # Line 0: comment — should have a format covering ';'
    formats0 = _formats(0)
    assert formats0, "expected comment formatting"
    assert any(r.format.foreground().color().name().lower() != "#000000" for r in formats0)

    formats2 = _formats(2)  # move.w d0,a5
    assert formats2, "expected instruction/register formatting on move.w line"

    formats3 = _formats(3)  # SECTION
    assert formats3, "expected SECTION pseudo-op formatting"

    assert "move" in doc.findBlockByLineNumber(2).text().lower()
