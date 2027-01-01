"""RozGEfAC theme packs and token-driven editor colors."""

from __future__ import annotations

import json
import re

import pytest

from rozgefac.core.theme import ThemeEngine, themes_root, token_str

pytest.importorskip("PySide6")

_TOKEN_RE = re.compile(r"\$\{([A-Za-z0-9_]+)\}")
_REQUIRED = (
    "bg_window",
    "bg_panel",
    "bg_input",
    "fg_primary",
    "fg_muted",
    "accent",
    "amiga_blue",
    "border",
    "font_ui",
    "font_mono",
)


@pytest.fixture()
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _pack_tokens(name: str) -> dict:
    data = json.loads((themes_root() / name / "theme.json").read_text(encoding="utf-8"))
    return dict(data.get("tokens") or data)


def test_list_themes_includes_dark_and_grey_white():
    names = ThemeEngine().list_themes()
    assert "rozgefac-dark" in names
    assert "grey-white" in names


def test_theme_packs_define_qss_tokens():
    for name in ("rozgefac-dark", "grey-white"):
        pack = themes_root() / name
        tokens = _pack_tokens(name)
        qss = (pack / "style.qss").read_text(encoding="utf-8")
        for key in _REQUIRED:
            assert key in tokens, f"{name} missing token {key}"
        missing = [key for key in _TOKEN_RE.findall(qss) if key not in tokens]
        assert missing == [], f"{name} QSS references missing tokens: {missing}"


def test_apply_grey_white_substitutes_light_stylesheet(qapp):
    engine = ThemeEngine()
    engine.apply("grey-white", qapp)
    sheet = qapp.styleSheet()
    assert engine.current == "grey-white"
    assert "#ffffff" in sheet
    assert "#ececef" in sheet
    assert "${" not in sheet
    assert engine.color("bg_input") == "#ffffff"
    assert engine.tokens["terminal_scheme"] == "light"


def test_has_highlighter_uses_grey_white_type_color(qapp):
    from PySide6.QtGui import QTextDocument

    from rozgefac.plugins.builtin_has_editor.highlighter import HasSyntaxHighlighter

    tokens = _pack_tokens("grey-white")
    doc = QTextDocument()
    hl = HasSyntaxHighlighter(doc, tokens)
    doc.setPlainText("    word score\n")
    block = doc.findBlockByLineNumber(0)
    hl.rehighlightBlock(block)
    layout = block.layout()
    formats = list(layout.formats()) if layout is not None else []
    colors = {item.format.foreground().color().name().lower() for item in formats}
    assert tokens["syn_type"].lower() in colors


def test_asm_highlighter_uses_grey_white_pseudo_color(qapp):
    from PySide6.QtGui import QTextDocument

    from rozgefac.plugins.builtin_asm_editor.highlighter import AsmSyntaxHighlighter

    tokens = _pack_tokens("grey-white")
    doc = QTextDocument()
    hl = AsmSyntaxHighlighter(doc, tokens)
    doc.setPlainText("\tSECTION code,code\n")
    block = doc.findBlockByLineNumber(0)
    hl.rehighlightBlock(block)
    layout = block.layout()
    formats = list(layout.formats()) if layout is not None else []
    colors = {item.format.foreground().color().name().lower() for item in formats}
    assert tokens["syn_pseudo"].lower() in colors


def test_token_str_falls_back_when_missing():
    assert token_str({}, "accent", "#e8a838") == "#e8a838"
    assert token_str({"accent": "#3f4650"}, "accent", "#e8a838") == "#3f4650"
