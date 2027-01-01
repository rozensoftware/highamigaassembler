"""Motorola 68000/68020 / vasm Mot syntax highlighter (TextMate-inspired)."""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from rozgefac.core.theme import token_str

# Mirrored from vscode-highamigassembler tmLanguage #pseudo-ops / #instructions.
PSEUDO_OPS = (
    "dc|dcb|ds|even|cnop|section|xdef|xref|equ|set|org|end|incbin|rept|endr|"
    "macro|endm|ifd|ifnd|ifne|ifeq|else|endif|include"
)

INSTRUCTIONS = (
    "move|movem|moveq|add|addi|addq|addx|sub|subi|subq|subx|mulu|muls|divu|divs|"
    "and|andi|or|ori|eor|eori|not|clr|lea|pea|jsr|jmp|rts|rtr|rte|"
    "bra|bsr|bcc|bcs|bne|beq|bge|bgt|ble|blt|bhi|bls|bvc|bvs|bpl|bmi|"
    "dbra|dbf|dbne|dbeq|scc|scs|sne|seq|sge|sgt|sle|slt|shi|sls|svc|svs|spl|smi|"
    "tst|swap|ext|extb|neg|negx|nop|link|unlk|chk|trap|stop|reset|"
    "btst|bset|bclr|bchg|asl|asr|lsl|lsr|rol|ror|roxl|roxr|"
    "abcd|sbcd|nbcd|cmp|cmpi|cmpa|cmpm|exg|"
    # Light 68020 extras
    "bfextu|bfexts|bfins|bfchg|bfclr|bfset|bftst|cas|cas2|chk2|cmp2|"
    "divul|divsl|pack|unpk|callm|rtm|trapcc"
)


class AsmSyntaxHighlighter(QSyntaxHighlighter):
    """Line-oriented Mot/vasm coloring for standalone ``.s`` files."""

    def __init__(self, document, theme_tokens: dict | None = None) -> None:
        super().__init__(document)
        self._rules: list[tuple[re.Pattern[str], QTextCharFormat]] = []
        self.apply_theme_tokens(theme_tokens)

    def apply_theme_tokens(self, theme_tokens: dict | None = None) -> None:
        tokens = theme_tokens or {}
        self._rules = []

        def fmt(
            color: str,
            *,
            bold: bool = False,
            italic: bool = False,
        ) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        # Align with VS Code HAS asm theme scopes (instructions vs muted pseudo-ops).
        comment = token_str(tokens, "fg_muted", "#6A9955")
        string_c = token_str(tokens, "success", "#CE9178")
        insn = token_str(tokens, "syn_insn", "#3FA34D")
        pseudo = token_str(tokens, "syn_pseudo", "#B5CEA8")
        register = token_str(tokens, "amiga_blue", "#9CDCFE")
        label_c = token_str(tokens, "accent", "#e8a838")
        number = token_str(tokens, "syn_number", "#d4c08a")
        suffix_c = token_str(tokens, "fg_primary", "#e6e2d6")

        # Order: comment, string, pseudo, insn, suffix, reg, label, number
        patterns: list[tuple[str, QTextCharFormat]] = [
            (r";.*$", fmt(comment, italic=True)),
            (r'"([^"\\]|\\.)*"', fmt(string_c)),
            (rf"(?i)\b(?:{PSEUDO_OPS})\b", fmt(pseudo, italic=True)),
            (rf"(?i)\b(?:{INSTRUCTIONS})\b", fmt(insn, bold=True)),
            (r"(?i)\.[bwls]\b", fmt(suffix_c)),
            (r"(?i)\b(?:d[0-7]|a[0-7]|sp|pc|sr|ccr)\b", fmt(register)),
            (r"^\s*\.?[A-Za-z_][\w.]*:", fmt(label_c, bold=True)),
            (
                r"(?i)(?:\#)?(?:0x[0-9a-f]+|\$[0-9a-f]+|%[01]+|\b[0-9]+\b)",
                fmt(number),
            ),
        ]
        for pattern, format_ in patterns:
            self._rules.append((re.compile(pattern), format_))
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:  # noqa: N802 — Qt API
        for regex, format_ in self._rules:
            for match in regex.finditer(text):
                start, end = match.start(), match.end()
                self.setFormat(start, end - start, format_)
