"""HAS / plain text document editor with breakpoint gutter."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, Signal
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

from .highlighter import HasSyntaxHighlighter


class _LineNumberArea(QWidget):
    def __init__(self, editor: "HasCodeEdit") -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self._editor.line_number_area_paint_event(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        block = self._editor.firstVisibleBlock()
        top = int(
            self._editor.blockBoundingGeometry(block).translated(self._editor.contentOffset()).top()
        )
        bottom = top + int(self._editor.blockBoundingRect(block).height())
        y = int(event.position().y()) if hasattr(event, "position") else int(event.y())
        while block.isValid() and top <= y:
            if block.isVisible() and bottom >= y:
                line = block.blockNumber() + 1
                self._editor.toggle_breakpoint(line)
                break
            block = block.next()
            top = bottom
            bottom = top + int(self._editor.blockBoundingRect(block).height())


class HasCodeEdit(QPlainTextEdit):
    """QPlainTextEdit with line numbers, red-bullet breakpoints, and current-line mark."""

    breakpoints_changed = Signal(object)  # set[int]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._breakpoints: set[int] = set()
        self._current_line: int | None = None
        self._gutter_bg = QColor("#282c34")
        self._gutter_fg = QColor("#8c96a0")
        self._gutter_active = QColor("#ffc850")
        self._current_line_bg = QColor("#3c4628")
        self._line_number_area = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self._update_line_number_area_width(0)

    def apply_theme_tokens(self, tokens: dict | None = None) -> None:
        tokens = tokens or {}
        self._gutter_bg = QColor(token_str(tokens, "bg_gutter", "#282c34"))
        self._gutter_fg = QColor(token_str(tokens, "fg_gutter", "#8c96a0"))
        self._gutter_active = QColor(token_str(tokens, "fg_line_active", "#ffc850"))
        self._current_line_bg = QColor(token_str(tokens, "bg_current_line", "#3c4628"))
        self._highlight_current_line()
        self._line_number_area.update()

    def breakpoints(self) -> set[int]:
        return set(self._breakpoints)

    def set_breakpoints(self, lines: set[int]) -> None:
        self._breakpoints = {int(x) for x in lines if int(x) > 0}
        self._line_number_area.update()
        self.breakpoints_changed.emit(self.breakpoints())

    def toggle_breakpoint(self, line: int) -> None:
        line = int(line)
        if line in self._breakpoints:
            self._breakpoints.discard(line)
        else:
            self._breakpoints.add(line)
        self._line_number_area.update()
        self.breakpoints_changed.emit(self.breakpoints())

    def set_current_line(self, line: int | None) -> None:
        self._current_line = int(line) if line else None
        self._highlight_current_line()
        self._line_number_area.update()
        if self._current_line:
            block = self.document().findBlockByNumber(self._current_line - 1)
            if block.isValid():
                cursor = QTextCursor(block)
                self.setTextCursor(cursor)
                self.centerCursor()

    def line_number_area_width(self) -> int:
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 18 + self.fontMetrics().horizontalAdvance("9") * digits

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

    def line_number_area_paint_event(self, event) -> None:
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), self._gutter_bg)
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                line = block_number + 1
                # Breakpoint bullet
                if line in self._breakpoints:
                    painter.setBrush(QColor(220, 50, 50))
                    painter.setPen(Qt.PenStyle.NoPen)
                    r = 5
                    cx = 8
                    cy = top + self.fontMetrics().height() // 2
                    painter.drawEllipse(cx - r, cy - r, r * 2, r * 2)
                # Line number
                painter.setPen(self._gutter_fg)
                if line == self._current_line:
                    painter.setPen(self._gutter_active)
                painter.drawText(
                    14,
                    top,
                    self._line_number_area.width() - 16,
                    self.fontMetrics().height(),
                    Qt.AlignmentFlag.AlignRight,
                    str(line),
                )
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1

    def _highlight_current_line(self) -> None:
        extras = []
        if self._current_line:
            block = self.document().findBlockByNumber(self._current_line - 1)
            if block.isValid():
                sel = QTextEdit.ExtraSelection()
                sel.format.setBackground(self._current_line_bg)
                sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                sel.cursor = QTextCursor(block)
                sel.cursor.clearSelection()
                extras.append(sel)
        self.setExtraSelections(extras)


class PlainTextEditor(QWidget):
    def __init__(self, host: HostAPI, path: str, parent=None) -> None:
        super().__init__(parent)
        self._host = host
        self.path = Path(path)
        self._dirty = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._editor = HasCodeEdit()
        self._editor.apply_theme_tokens(host.theme.tokens)
        font = QFont(host.theme.tokens.get("font_mono", "monospace"))
        font.setPointSize(11)
        self._editor.setFont(font)
        layout.addWidget(self._editor)

        self._highlighter: HasSyntaxHighlighter | None = None
        if self.path.suffix.lower() == ".has":
            self._highlighter = HasSyntaxHighlighter(self._editor.document(), host.theme.tokens)

        if self.path.is_file():
            try:
                text = self.path.read_text(encoding="utf-8")
            except OSError as exc:
                text = f"// Failed to read {self.path}: {exc}\n"
        else:
            text = (
                "// New HAS file\n\n"
                "code main:\n"
                "    proc main() -> int {\n"
                "        return 0;\n"
                "    }\n"
            )
        self._editor.setPlainText(text)
        self._editor.document().setModified(False)
        self._editor.document().modificationChanged.connect(self._on_modified)
        self._editor.breakpoints_changed.connect(self._on_breakpoints_changed)

        if host.services.has("debug"):
            dbg = host.services.get("debug")
            dbg.stopped.connect(self._on_debug_stopped)
            dbg.session_ended.connect(self._on_session_ended)
            dbg.line_maps_changed.connect(self._on_line_maps_changed)

    def apply_theme_tokens(self, tokens: dict | None = None) -> None:
        tokens = tokens or {}
        font = QFont(str(tokens.get("font_mono", "monospace")))
        font.setPointSize(11)
        self._editor.setFont(font)
        self._editor.apply_theme_tokens(tokens)
        if self._highlighter is not None:
            self._highlighter.apply_theme_tokens(tokens)

    def _on_modified(self, modified: bool) -> None:
        self._dirty = modified
        tabs = self._host.main_window.centralWidget()
        from PySide6.QtWidgets import QTabWidget

        if isinstance(tabs, QTabWidget):
            idx = tabs.indexOf(self)
            if idx >= 0:
                name = self.path.name + (" *" if modified else "")
                tabs.setTabText(idx, name)

    def _on_breakpoints_changed(self, lines: set) -> None:
        if not self._host.services.has("debug"):
            return
        dbg = self._host.services.get("debug")
        if not dbg.is_active:
            return
        src = dbg.source_path()
        if src is None or Path(src).resolve() != self.path.resolve():
            return
        dbg.sync_breakpoint_lines(set(lines))

    def _on_debug_stopped(self, stopped) -> None:  # noqa: ANN001
        if not self._host.services.has("debug"):
            return
        dbg = self._host.services.get("debug")
        src = dbg.source_path()
        if src is None or Path(src).resolve() != self.path.resolve():
            return
        line = getattr(stopped, "has_line", None)
        if line is None:
            line = dbg.line_for_pc(getattr(stopped, "pc", 0))
        self._editor.set_current_line(line)

    def _on_session_ended(self, _code: int) -> None:
        self._editor.set_current_line(None)

    def _on_line_maps_changed(self) -> None:
        # Re-sync gutter BPs once maps are available after Run.
        self._on_breakpoints_changed(self._editor.breakpoints())

    def breakpoints(self) -> set[int]:
        return self._editor.breakpoints()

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
            "HAS (*.has);;Text (*.*);;All (*.*)",
        )
        if not path:
            return False
        self.path = Path(path)
        return self.save()

    def source_path(self) -> Path:
        return self.path

    def text_edit(self) -> HasCodeEdit:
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


def create_has_editor(host: HostAPI, path: str) -> QWidget:
    return PlainTextEditor(host, path)
