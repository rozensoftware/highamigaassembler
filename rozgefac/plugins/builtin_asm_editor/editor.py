"""Motorola 68000/68020 assembly document editor (no debug breakpoint gutter)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QFileDialog,
    QMessageBox,
    QPlainTextEdit,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.plugin_api import HostAPI
from rozgefac.core.theme import token_str

from .highlighter import AsmSyntaxHighlighter


class _LineNumberArea(QWidget):
    def __init__(self, editor: "AsmCodeEdit") -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self._editor.line_number_area_paint_event(event)


class AsmCodeEdit(QPlainTextEdit):
    """QPlainTextEdit with line numbers only (no Musashi breakpoints)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._gutter_bg = QColor("#2a2a2e")
        self._gutter_fg = QColor("#888888")
        self._cursor_line_bg = QColor("#32323a")
        self._line_number_area = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._highlight_current_line)
        self._update_line_number_area_width(0)
        self._highlight_current_line()

    def apply_theme_tokens(self, tokens: dict | None = None) -> None:
        tokens = tokens or {}
        self._gutter_bg = QColor(token_str(tokens, "bg_gutter", "#2a2a2e"))
        self._gutter_fg = QColor(token_str(tokens, "fg_gutter", "#888888"))
        self._cursor_line_bg = QColor(token_str(tokens, "bg_cursor_line", "#32323a"))
        self._highlight_current_line()
        self._line_number_area.update()

    def line_number_area_width(self) -> int:
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 8 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_line_number_area_width(self, _count: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(0, rect.y(), self._line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height())
        )

    def line_number_area_paint_event(self, event) -> None:  # noqa: ANN001
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), self._gutter_bg)
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.setPen(self._gutter_fg)
                painter.drawText(
                    0,
                    top,
                    self._line_number_area.width() - 4,
                    self.fontMetrics().height(),
                    Qt.AlignmentFlag.AlignRight,
                    str(block_number + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1

    def _highlight_current_line(self) -> None:
        extras: list[QTextEdit.ExtraSelection] = []
        if not self.isReadOnly():
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(self._cursor_line_bg)
            sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            sel.cursor = self.textCursor()
            sel.cursor.clearSelection()
            extras.append(sel)
        self.setExtraSelections(extras)


class AsmEditor(QWidget):
    def __init__(self, host: HostAPI, path: str, parent=None) -> None:
        super().__init__(parent)
        self._host = host
        self.path = Path(path)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._editor = AsmCodeEdit()
        self._editor.apply_theme_tokens(host.theme.tokens)
        font = QFont(host.theme.tokens.get("font_mono", "monospace"))
        font.setPointSize(11)
        self._editor.setFont(font)
        layout.addWidget(self._editor)

        self._highlighter = AsmSyntaxHighlighter(self._editor.document(), host.theme.tokens)

        if self.path.is_file():
            try:
                text = self.path.read_text(encoding="utf-8")
            except OSError as exc:
                text = f"; Failed to read {self.path}: {exc}\n"
        else:
            text = "; New assembly file\n\n"
        self._editor.setPlainText(text)
        self._editor.document().setModified(False)
        self._editor.document().modificationChanged.connect(self._on_modified)

    def apply_theme_tokens(self, tokens: dict | None = None) -> None:
        tokens = tokens or {}
        font = QFont(str(tokens.get("font_mono", "monospace")))
        font.setPointSize(11)
        self._editor.setFont(font)
        self._editor.apply_theme_tokens(tokens)
        self._highlighter.apply_theme_tokens(tokens)

    def _on_modified(self, modified: bool) -> None:
        tabs = self._host.main_window.centralWidget()
        from PySide6.QtWidgets import QTabWidget

        if isinstance(tabs, QTabWidget):
            idx = tabs.indexOf(self)
            if idx >= 0:
                name = self.path.name + (" *" if modified else "")
                tabs.setTabText(idx, name)

    def is_dirty(self) -> bool:
        return self._editor.document().isModified()

    def save(self) -> bool:
        if not self.path or str(self.path) == "" or self.path.name.startswith("untitled"):
            return self.save_as()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(self._editor.toPlainText(), encoding="utf-8")
            self._editor.document().setModified(False)
            return True
        except OSError as exc:
            QMessageBox.critical(self, "Save", str(exc))
            return False

    def save_as(self) -> bool:
        start = str(self._host.project.root or self.path.parent or Path.cwd())
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save As",
            str(Path(start) / self.path.name),
            "Assembly (*.s);;All (*.*)",
        )
        if not path:
            return False
        self.path = Path(path)
        return self.save()

    def source_path(self) -> Path:
        return self.path

    def text_edit(self):
        return self._editor

    def selected_text(self) -> str:
        return self._editor.textCursor().selectedText().replace("\u2029", "\n")

    def document_text(self) -> str:
        return self._editor.toPlainText()

    def select_match(self, start: int, length: int) -> None:
        cursor = QTextCursor(self._editor.document())
        cursor.setPosition(int(start))
        cursor.setPosition(int(start) + int(length), QTextCursor.MoveMode.KeepAnchor)
        self._editor.setTextCursor(cursor)
        self._editor.setFocus()
        self._editor.centerCursor()


def create_asm_editor(host: HostAPI, path: str) -> QWidget:
    return AsmEditor(host, path)
