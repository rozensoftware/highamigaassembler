"""Lightweight HAS syntax highlighter (TextMate-inspired regex rules)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


class HasSyntaxHighlighter(QSyntaxHighlighter):
    def __init__(self, document, theme_tokens: dict | None = None) -> None:
        super().__init__(document)
        tokens = theme_tokens or {}
        self._rules: list[tuple[object, QTextCharFormat]] = []

        def fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        accent = tokens.get("accent", "#e8a838")
        amiga_blue = tokens.get("amiga_blue", "#6aa0e8")
        muted = tokens.get("fg_muted", "#9aa3b2")
        success = tokens.get("success", "#5aaf6a")
        danger = tokens.get("danger", "#d45454")
        fg = tokens.get("fg_primary", "#e6e2d6")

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
            (r"\b(byte|word|long|int|char|void|bool|pointer)\b", fmt("#c9a0dc")),
            (r"\b([dD][0-7]|[aA][0-7]|[sS][pP]|[pP][cC])\b", fmt(danger)),
            (r"\$[0-9a-fA-F]+\b|0x[0-9a-fA-F]+\b|\b[0-9]+\b|%[01]+\b", fmt("#d4c08a")),
            (r"\.(b|w|l)\b", fmt(fg)),
        ]
        for pattern, format_ in patterns:
            self._rules.append((re.compile(pattern), format_))

    def highlightBlock(self, text: str) -> None:  # noqa: N802 — Qt API
        for regex, format_ in self._rules:
            for match in regex.finditer(text):
                start, end = match.start(), match.end()
                self.setFormat(start, end - start, format_)
