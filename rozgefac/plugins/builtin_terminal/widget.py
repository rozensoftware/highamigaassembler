"""Painted VT terminal surface backed by pyte + a PTY session."""

from __future__ import annotations

from typing import Optional

import pyte
from PySide6.QtCore import Qt, QSocketNotifier, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
)
from PySide6.QtWidgets import QWidget

from rozgefac.core.plugin_api import HostAPI
from rozgefac.core.theme import token_str
from rozgefac.services.terminal_session import TerminalSession, TerminalSessionError

_NAMED_COLORS_DARK = {
    "black": "#000000",
    "red": "#cd3131",
    "green": "#0dbc79",
    "brown": "#e5e510",
    "yellow": "#e5e510",
    "blue": "#2472c8",
    "magenta": "#bc3fbc",
    "cyan": "#11a8cd",
    "white": "#e5e5e5",
    "brightblack": "#666666",
    "brightred": "#f14c4c",
    "brightgreen": "#23d18b",
    "brightbrown": "#f5f543",
    "brightyellow": "#f5f543",
    "brightblue": "#3b8eea",
    "brightmagenta": "#d670d6",
    "brightcyan": "#29b8db",
    "brightwhite": "#ffffff",
}

_NAMED_COLORS_LIGHT = {
    "black": "#2c2c30",
    "red": "#b42318",
    "green": "#1f7a32",
    "brown": "#8a6d00",
    "yellow": "#8a6d00",
    "blue": "#1d4f91",
    "magenta": "#8a2a8a",
    "cyan": "#0e6e82",
    "white": "#5a5a62",
    "brightblack": "#6a6a72",
    "brightred": "#d92d20",
    "brightgreen": "#2f9e44",
    "brightbrown": "#a07a00",
    "brightyellow": "#a07a00",
    "brightblue": "#2463b0",
    "brightmagenta": "#a33aa3",
    "brightcyan": "#1488a0",
    "brightwhite": "#1a1a1e",
}

_CSI_KEYS = {
    Qt.Key.Key_Up: b"\x1b[A",
    Qt.Key.Key_Down: b"\x1b[B",
    Qt.Key.Key_Right: b"\x1b[C",
    Qt.Key.Key_Left: b"\x1b[D",
    Qt.Key.Key_Home: b"\x1b[H",
    Qt.Key.Key_End: b"\x1b[F",
    Qt.Key.Key_Insert: b"\x1b[2~",
    Qt.Key.Key_Delete: b"\x1b[3~",
    Qt.Key.Key_PageUp: b"\x1b[5~",
    Qt.Key.Key_PageDown: b"\x1b[6~",
    Qt.Key.Key_F1: b"\x1bOP",
    Qt.Key.Key_F2: b"\x1bOQ",
    Qt.Key.Key_F3: b"\x1bOR",
    Qt.Key.Key_F4: b"\x1bOS",
    Qt.Key.Key_F5: b"\x1b[15~",
    Qt.Key.Key_F6: b"\x1b[17~",
    Qt.Key.Key_F7: b"\x1b[18~",
    Qt.Key.Key_F8: b"\x1b[19~",
    Qt.Key.Key_F9: b"\x1b[20~",
    Qt.Key.Key_F10: b"\x1b[21~",
    Qt.Key.Key_F11: b"\x1b[23~",
    Qt.Key.Key_F12: b"\x1b[24~",
}


def _named_colors(scheme: str) -> dict[str, str]:
    if scheme == "light":
        return _NAMED_COLORS_LIGHT
    return _NAMED_COLORS_DARK


def _parse_color(value: str, fallback: QColor, named_colors: dict[str, str] | None = None) -> QColor:
    if not value or value == "default":
        return fallback
    named = (named_colors or _NAMED_COLORS_DARK).get(value)
    if named is not None:
        return QColor(named)
    if len(value) == 6:
        try:
            return QColor(f"#{value}")
        except Exception:  # noqa: BLE001
            return fallback
    color = QColor(value)
    return color if color.isValid() else fallback


class TerminalView(QWidget):
    """Interactive terminal widget: keys go to the PTY, output is painted."""

    session_exited = Signal(int)

    def __init__(self, host: HostAPI, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._host = host
        self._session: Optional[TerminalSession] = None
        self._notifier: Optional[QSocketNotifier] = None
        self._screen = pyte.Screen(80, 24)
        self._stream = pyte.ByteStream(self._screen)
        self._sel_anchor: Optional[tuple[int, int]] = None
        self._sel_end: Optional[tuple[int, int]] = None
        self._selecting = False

        self.apply_theme_tokens(host.theme.tokens)

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.setMinimumSize(self._cell_w * 20, self._cell_h * 4)

    def apply_theme_tokens(self, tokens: dict | None = None) -> None:
        tokens = tokens or {}
        self._bg = QColor(token_str(tokens, "bg_input", "#12151a"))
        self._fg = QColor(token_str(tokens, "fg_primary", "#e6e2d6"))
        self._sel_bg = QColor(token_str(tokens, "amiga_blue", "#0055aa"))
        self._sel_fg = QColor(token_str(tokens, "fg_selection", token_str(tokens, "fg_primary", "#e6e2d6")))
        self._named_colors = _named_colors(token_str(tokens, "terminal_scheme", "dark"))
        font = QFont(token_str(tokens, "font_mono", "monospace"))
        font.setPointSize(10)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        self._metrics = QFontMetrics(font)
        self._cell_w = max(1, self._metrics.horizontalAdvance("M"))
        self._cell_h = max(1, self._metrics.height())
        self.update()

    @property
    def session(self) -> Optional[TerminalSession]:
        return self._session

    def start_session(self, session: TerminalSession) -> None:
        self.stop_session()
        self._screen.reset()
        cols, rows = self.grid_size()
        self._screen.resize(rows, cols)
        session.resize(cols, rows)
        try:
            session.start()
        except (TerminalSessionError, OSError) as exc:
            self._feed_text(f"\r\n[terminal] {exc}\r\n")
            self.update()
            return
        self._session = session
        fd = session.master_fd
        if fd is None:
            return
        self._notifier = QSocketNotifier(fd, QSocketNotifier.Type.Read, self)
        self._notifier.activated.connect(self._on_pty_ready)
        self.update()

    def stop_session(self) -> None:
        if self._notifier is not None:
            self._notifier.setEnabled(False)
            self._notifier.deleteLater()
            self._notifier = None
        if self._session is not None:
            self._session.stop()
            self._session = None

    def selected_text(self) -> str:
        bounds = self._normalized_selection()
        if bounds is None:
            return ""
        (r0, c0), (r1, c1) = bounds
        lines: list[str] = []
        display = self._screen.display
        for row in range(r0, r1 + 1):
            if row < 0 or row >= len(display):
                continue
            line = display[row]
            start = c0 if row == r0 else 0
            end = c1 if row == r1 else len(line)
            lines.append(line[start:end].rstrip())
        return "\n".join(lines)

    def copy_selection(self) -> None:
        text = self.selected_text()
        if not text:
            # No selection: copy the visible screen so Ctrl+Shift+C still helps.
            text = "\n".join(line.rstrip() for line in self._screen.display).rstrip()
        if text:
            QGuiApplication.clipboard().setText(text)

    def paste_clipboard(self) -> None:
        text = QGuiApplication.clipboard().text()
        if not text or self._session is None:
            return
        payload = text.replace("\r\n", "\n").replace("\n", "\r")
        self._session.write(payload.encode("utf-8", errors="replace"))

    def _feed_text(self, text: str) -> None:
        self._stream.feed(text.encode("utf-8", errors="replace"))

    def grid_size(self) -> tuple[int, int]:
        cols = max(2, self.width() // self._cell_w)
        rows = max(2, self.height() // self._cell_h)
        return cols, rows

    def _on_pty_ready(self, *_args) -> None:  # noqa: ANN002
        session = self._session
        if session is None:
            return
        while True:
            chunk = session.read()
            if not chunk:
                break
            self._stream.feed(chunk)
        code = session.poll_exit()
        if code is not None:
            # Drain any remainder after exit.
            leftover = session.read()
            if leftover:
                self._stream.feed(leftover)
            if self._notifier is not None:
                self._notifier.setEnabled(False)
            self.session_exited.emit(int(code))
        self.update()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        cols, rows = self.grid_size()
        if cols != self._screen.columns or rows != self._screen.lines:
            self._screen.resize(rows, cols)
            if self._session is not None:
                self._session.resize(cols, rows)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), self._bg)
        painter.setFont(self.font())
        sel = self._normalized_selection()
        cursor = self._screen.cursor
        show_cursor = self.hasFocus() and not cursor.hidden

        for row in range(self._screen.lines):
            y = row * self._cell_h
            line = self._screen.buffer[row]
            for col in range(self._screen.columns):
                cell = line[col]
                x = col * self._cell_w
                fg = _parse_color(str(cell.fg), self._fg, self._named_colors)
                bg = _parse_color(str(cell.bg), self._bg, self._named_colors)
                if cell.reverse:
                    fg, bg = bg, fg
                selected = sel is not None and self._cell_selected(row, col, sel)
                if selected:
                    bg = self._sel_bg
                    fg = self._sel_fg
                if bg != self._bg or selected:
                    painter.fillRect(x, y, self._cell_w, self._cell_h, bg)
                if show_cursor and row == cursor.y and col == cursor.x:
                    painter.fillRect(x, y, self._cell_w, self._cell_h, self._fg)
                    painter.setPen(self._bg)
                else:
                    painter.setPen(fg)
                ch = cell.data or " "
                if ch != " ":
                    painter.drawText(
                        x,
                        y,
                        self._cell_w,
                        self._cell_h,
                        int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                        ch,
                    )
        painter.end()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        mods = event.modifiers()
        key = event.key()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)

        if ctrl and shift and key == Qt.Key.Key_C:
            self.copy_selection()
            return
        if ctrl and shift and key == Qt.Key.Key_V:
            self.paste_clipboard()
            return
        if key == Qt.Key.Key_Insert and shift and not ctrl:
            self.paste_clipboard()
            return

        payload = self._encode_key(event)
        if payload and self._session is not None and self._session.alive:
            if alt and not payload.startswith(b"\x1b"):
                payload = b"\x1b" + payload
            self._session.write(payload)
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        if event.button() == Qt.MouseButton.LeftButton:
            cell = self._pos_to_cell(event.position().x(), event.position().y())
            self._sel_anchor = cell
            self._sel_end = cell
            self._selecting = True
            self.update()
        elif event.button() == Qt.MouseButton.MiddleButton:
            self.paste_clipboard()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._selecting:
            self._sel_end = self._pos_to_cell(event.position().x(), event.position().y())
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._selecting = False
            self._sel_end = self._pos_to_cell(event.position().x(), event.position().y())
            self.update()
        super().mouseReleaseEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: ANN001, N802
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: ANN001, N802
        super().focusOutEvent(event)
        self.update()

    def _encode_key(self, event: QKeyEvent) -> bytes:
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return b"\r"
        if key == Qt.Key.Key_Backspace:
            return b"\x7f"
        if key == Qt.Key.Key_Tab:
            return b"\t"
        if key == Qt.Key.Key_Backtab:
            return b"\x1b[Z"
        if key == Qt.Key.Key_Escape:
            return b"\x1b"
        mapped = _CSI_KEYS.get(key)
        if mapped is not None:
            return mapped
        if ctrl and Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            return bytes([key - Qt.Key.Key_A + 1])
        text = event.text()
        if text:
            return text.encode("utf-8", errors="replace")
        return b""

    def _pos_to_cell(self, x: float, y: float) -> tuple[int, int]:
        col = min(max(0, int(x) // self._cell_w), max(0, self._screen.columns - 1))
        row = min(max(0, int(y) // self._cell_h), max(0, self._screen.lines - 1))
        return row, col

    def _normalized_selection(
        self,
    ) -> Optional[tuple[tuple[int, int], tuple[int, int]]]:
        if self._sel_anchor is None or self._sel_end is None:
            return None
        a, b = self._sel_anchor, self._sel_end
        if a == b:
            return None
        if a <= b:
            return a, b
        return b, a

    @staticmethod
    def _cell_selected(
        row: int,
        col: int,
        bounds: tuple[tuple[int, int], tuple[int, int]],
    ) -> bool:
        (r0, c0), (r1, c1) = bounds
        if row < r0 or row > r1:
            return False
        if row == r0 and row == r1:
            return c0 <= col < c1 or (c0 == c1 and col == c0)
        if row == r0:
            return col >= c0
        if row == r1:
            return col < c1
        return True
