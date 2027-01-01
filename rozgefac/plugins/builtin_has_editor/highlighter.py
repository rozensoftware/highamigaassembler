"""Lightweight HAS syntax highlighter (TextMate-inspired regex rules)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from rozgefac.core.theme import token_str


class HasSyntaxHighlighter(QSyntaxHighlighter):
    def __init__(self, document, theme_tokens: dict | None = None) -> None:
        super().__init__(document)
        self._rules: list[tuple[object, QTextCharFormat]] = []
        self.apply_theme_tokens(theme_tokens)

    def apply_theme_tokens(self, theme_tokens: dict | None = None) -> None:
        tokens = theme_tokens or {}
        self._rules = []

        def fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        accent = token_str(tokens, "accent", "#e8a838")
        amiga_blue = token_str(tokens, "amiga_blue", "#6aa0e8")
        muted = token_str(tokens, "fg_muted", "#9aa3b2")
        success = token_str(tokens, "success", "#5aaf6a")
        danger = token_str(tokens, "danger", "#d45454")
        fg = token_str(tokens, "fg_primary", "#e6e2d6")
        syn_type = token_str(tokens, "syn_type", "#c9a0dc")
        syn_number = token_str(tokens, "syn_number", "#d4c08a")

        import re

        patterns = [
            (r"//.*$", fmt(muted, italic=True)),
            (r'"([^"\\]|\\.)*"', fmt(success)),
            (r"^\s*#\w+\b", fmt(accent, bold=True)),
            (
                r"\b(proc|func|interrupt|return|if|else|while|for|break|continue|"
                r"asm|native|inline|const|struct|extern|sizeof|getreg|setreg)\b",
                fmt(amiga_blue, bold=True),
            ),
            (r"\b(code|data|bss|data_chip|bss_chip)\b", fmt(accent)),
            (r"\b(byte|word|long|int|char|void|bool|pointer)\b", fmt(syn_type)),
            (r"\b([dD][0-7]|[aA][0-7]|[sS][pP]|[pP][cC])\b", fmt(danger)),
            (r"\$[0-9a-fA-F]+\b|0x[0-9a-fA-F]+\b|\b[0-9]+\b|%[01]+\b", fmt(syn_number)),
            (r"\.(b|w|l)\b", fmt(fg)),
        ]
        for pattern, format_ in patterns:
            self._rules.append((re.compile(pattern), format_))
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:  # noqa: N802 — Qt API
        for regex, format_ in self._rules:
            for match in regex.finditer(text):
                start, end = match.start(), match.end()
                self.setFormat(start, end - start, format_)
