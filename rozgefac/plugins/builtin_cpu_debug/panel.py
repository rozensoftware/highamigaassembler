"""CPU Debug dock: registers, memory, disassembly, breakpoints + Run controls."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from rozgefac.core.plugin_api import HostAPI


REG_ORDER = [
    "d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7",
    "a0", "a1", "a2", "a3", "a4", "a5", "a6", "sp",
    "pc", "sr",
]


class CpuDebugPanel(QWidget):
    def __init__(self, host: "HostAPI") -> None:
        super().__init__()
        self._host = host
        self._dbg = host.services.get("debug")

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)

        tb = QToolBar()
        self._btn_run = QPushButton("Run…")
        self._btn_step_over = QPushButton("Step Over")
        self._btn_step_over.setToolTip("HAS statement Step Over (next source line)")
        self._btn_step = QPushButton("Step Inst")
        self._btn_step.setToolTip("Single CPU instruction step")
        self._btn_cont = QPushButton("Continue")
        self._btn_stop = QPushButton("Stop")
        self._btn_reset = QPushButton("Reset")
        for b in (
            self._btn_run,
            self._btn_step_over,
            self._btn_step,
            self._btn_cont,
            self._btn_reset,
            self._btn_stop,
        ):
            tb.addWidget(b)
        root.addWidget(tb)

        self._status = QLabel("No session")
        self._status.setWordWrap(True)
        root.addWidget(self._status)

        tabs = QTabWidget()
        root.addWidget(tabs, 1)

        # Registers
        reg_w = QWidget()
        reg_l = QVBoxLayout(reg_w)
        self._regs = QTableWidget(len(REG_ORDER), 2)
        self._regs.setHorizontalHeaderLabels(["Register", "Value"])
        self._regs.verticalHeader().setVisible(False)
        self._regs.horizontalHeader().setStretchLastSection(True)
        mono = QFont("monospace")
        self._regs.setFont(mono)
        for i, name in enumerate(REG_ORDER):
            self._regs.setItem(i, 0, QTableWidgetItem(name.upper()))
            self._regs.setItem(i, 1, QTableWidgetItem("—"))
            self._regs.item(i, 0).setFlags(Qt.ItemFlag.ItemIsEnabled)
        reg_l.addWidget(self._regs)
        tabs.addTab(reg_w, "Registers")

        # Variables (locals / params / globals from hasmap format 2)
        var_w = QWidget()
        var_l = QVBoxLayout(var_w)
        self._var_hint = QLabel("Locals / params for the current proc, plus globals.")
        self._var_hint.setWordWrap(True)
        var_l.addWidget(self._var_hint)
        self._vars = QTableWidget(0, 5)
        self._vars.setHorizontalHeaderLabels(["Scope", "Name", "Type", "Value", "Location"])
        self._vars.verticalHeader().setVisible(False)
        self._vars.horizontalHeader().setStretchLastSection(True)
        self._vars.setFont(mono)
        self._vars.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        var_l.addWidget(self._vars)
        tabs.addTab(var_w, "Variables")

        # Memory
        mem_w = QWidget()
        mem_l = QVBoxLayout(mem_w)
        mem_form = QHBoxLayout()
        self._mem_addr = QLineEdit("0x10000")
        self._mem_len = QSpinBox()
        self._mem_len.setRange(1, 1024)
        self._mem_len.setValue(64)
        self._mem_refresh = QPushButton("Read")
        mem_form.addWidget(QLabel("Addr"))
        mem_form.addWidget(self._mem_addr)
        mem_form.addWidget(QLabel("Len"))
        mem_form.addWidget(self._mem_len)
        mem_form.addWidget(self._mem_refresh)
        mem_l.addLayout(mem_form)
        self._mem_view = QPlainTextEdit()
        self._mem_view.setReadOnly(True)
        self._mem_view.setFont(mono)
        self._mem_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        mem_l.addWidget(self._mem_view)
        tabs.addTab(mem_w, "Memory")

        # Disassembly
        dis_w = QWidget()
        dis_l = QVBoxLayout(dis_w)
        dis_form = QHBoxLayout()
        self._dis_addr = QLineEdit("")
        self._dis_addr.setPlaceholderText("PC")
        self._dis_count = QSpinBox()
        self._dis_count.setRange(1, 64)
        self._dis_count.setValue(16)
        self._dis_refresh = QPushButton("Disassemble")
        dis_form.addWidget(QLabel("Addr"))
        dis_form.addWidget(self._dis_addr)
        dis_form.addWidget(QLabel("Count"))
        dis_form.addWidget(self._dis_count)
        dis_form.addWidget(self._dis_refresh)
        dis_l.addLayout(dis_form)
        self._dis_view = QPlainTextEdit()
        self._dis_view.setReadOnly(True)
        self._dis_view.setFont(mono)
        self._dis_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        dis_l.addWidget(self._dis_view)
        tabs.addTab(dis_w, "Disassembly")

        # Breakpoints
        bp_w = QWidget()
        bp_l = QVBoxLayout(bp_w)
        bp_form = QFormLayout()
        self._bp_input = QLineEdit()
        self._bp_input.setPlaceholderText("label or 0xaddr")
        bp_row = QHBoxLayout()
        self._bp_add = QPushButton("Add")
        self._bp_remove = QPushButton("Remove")
        self._bp_refresh = QPushButton("Refresh")
        bp_row.addWidget(self._bp_add)
        bp_row.addWidget(self._bp_remove)
        bp_row.addWidget(self._bp_refresh)
        bp_form.addRow("Breakpoint", self._bp_input)
        bp_l.addLayout(bp_form)
        bp_l.addLayout(bp_row)
        self._bp_list = QListWidget()
        self._bp_list.setFont(mono)
        bp_l.addWidget(self._bp_list)
        self._sym_list = QListWidget()
        self._sym_list.setFont(mono)
        bp_l.addWidget(QLabel("Symbols"))
        bp_l.addWidget(self._sym_list)
        tabs.addTab(bp_w, "Breakpoints")

        self._btn_run.clicked.connect(self.run_current_has)
        self._btn_step_over.clicked.connect(self._step_over_has)
        self._btn_step.clicked.connect(lambda: self._safe(self._dbg.step))
        self._btn_cont.clicked.connect(lambda: self._safe(self._dbg.cont))
        self._btn_reset.clicked.connect(lambda: self._safe(self._dbg.reset))
        self._btn_stop.clicked.connect(self._dbg.stop)
        self._mem_refresh.clicked.connect(self._read_mem)
        self._dis_refresh.clicked.connect(self._read_disasm)
        self._bp_add.clicked.connect(self._add_break)
        self._bp_remove.clicked.connect(self._remove_break)
        self._bp_refresh.clicked.connect(self._refresh_breaks)
        self._sym_list.itemDoubleClicked.connect(self._break_from_symbol)

        self._dbg.ready.connect(self._on_ready)
        self._dbg.stopped.connect(self._on_stopped)
        self._dbg.response.connect(self._on_response)
        self._dbg.session_ended.connect(self._on_ended)
        self._dbg.error.connect(self._on_error)
        if hasattr(self._dbg, "variables_updated"):
            self._dbg.variables_updated.connect(self._on_variables)

        self._set_controls_enabled(False)

    def _set_controls_enabled(self, active: bool) -> None:
        for b in (
            self._btn_step_over,
            self._btn_step,
            self._btn_cont,
            self._btn_reset,
            self._btn_stop,
        ):
            b.setEnabled(active)
        self._mem_refresh.setEnabled(active)
        self._dis_refresh.setEnabled(active)
        self._bp_add.setEnabled(active)
        self._bp_remove.setEnabled(active)
        self._bp_refresh.setEnabled(active)

    def _safe(self, fn) -> None:  # noqa: ANN001
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Musashi", str(exc))

    def _step_over_has(self) -> None:
        try:
            msg = self._dbg.step_over_has()
            self._status.setText(msg)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Musashi", str(exc))

    def run_current_has(self) -> None:
        from PySide6.QtWidgets import QTabWidget

        from rozgefac.services.musashi_debug import build_sandbox

        win = self._host.main_window
        tabs = win.findChild(QTabWidget)
        path: Path | None = None
        if tabs is not None and tabs.currentWidget() is not None:
            widget = tabs.currentWidget()
            raw = getattr(widget, "path", None) or (
                widget.source_path() if hasattr(widget, "source_path") else None
            )
            if raw is not None:
                path = Path(raw)
                if hasattr(widget, "is_dirty") and widget.is_dirty():
                    widget.save()
        if path is None or path.suffix.lower() != ".has":
            QMessageBox.information(
                self,
                "Run in Musashi",
                "Open a .has file tab first (CPU sandbox runs the current HAS file).",
            )
            return

        cfg = self._host.project.toolchain() if self._host.project.is_open else None
        if cfg is None:
            from rozgefac.services.toolchain import load_app_toolchain

            cfg = load_app_toolchain()
        ide = self._host.services.get("ide_settings").settings
        cpu = ide.musashi_cpu or "68000"
        out_dir = None
        if self._host.project.root:
            out_dir = self._host.project.root / "build" / "musashi"

        self._status.setText(f"Building sandbox for {path.name}…")
        try:
            artifacts = build_sandbox(
                path,
                cfg=cfg,
                out_dir=out_dir,
                cpu=cpu,
            )
            self._dbg.start(artifacts, cfg=cfg, ide=ide)
        except Exception as exc:  # noqa: BLE001
            self._status.setText("Build/start failed")
            QMessageBox.warning(self, "Run in Musashi", str(exc))
            return
        self._status.setText(f"Session: {artifacts.binary.name}")
        self._set_controls_enabled(True)
        self._host.main_window.set_status(f"Musashi debug: {artifacts.binary}")

    def _on_ready(self, msg: dict) -> None:
        nmap = len(self._dbg.line_to_pc)
        self._status.setText(
            f"Ready cpu={msg.get('cpu')} entry=0x{int(msg.get('entry', 0)):X} "
            f"symbols={msg.get('symbols', 0)} has_lines={nmap}"
        )
        self._set_controls_enabled(True)
        self._sync_editor_breakpoints()
        self._safe(self._dbg.status)
        self._safe(self._dbg.symbols_list)
        self._safe(self._dbg.break_list)
        self._safe(lambda: self._dbg.disasm(count=self._dis_count.value()))

    def _sync_editor_breakpoints(self) -> None:
        from PySide6.QtWidgets import QTabWidget

        tabs = self._host.main_window.findChild(QTabWidget)
        if tabs is None:
            return
        src = self._dbg.source_path()
        if src is None:
            return
        for i in range(tabs.count()):
            w = tabs.widget(i)
            if w is None or not hasattr(w, "breakpoints"):
                continue
            path = getattr(w, "path", None) or (
                w.source_path() if hasattr(w, "source_path") else None
            )
            if path is None:
                continue
            if Path(path).resolve() != Path(src).resolve():
                continue
            self._dbg.sync_breakpoint_lines(set(w.breakpoints()))
            break

    def _on_stopped(self, stopped) -> None:  # noqa: ANN001
        self._apply_regs(stopped.regs)
        has_line = getattr(stopped, "has_line", None)
        line_txt = f"  HAS L{has_line}" if has_line else ""
        self._status.setText(
            f"Stopped: {stopped.reason}  PC=0x{stopped.pc:08X}{line_txt}  "
            f"pass={stopped.pass_count} fail={stopped.fail_count} cycles={stopped.cycles}"
        )
        if not self._dis_addr.text().strip():
            self._safe(lambda: self._dbg.disasm(addr=stopped.pc, count=self._dis_count.value()))

    def _on_variables(self, views) -> None:  # noqa: ANN001
        self._vars.setRowCount(0)
        if not views:
            self._var_hint.setText("No variables (need hasc --debug hasmap format 2).")
            return
        proc_names = {getattr(v, "proc", None) for v in views if getattr(v, "proc", None)}
        proc_txt = ", ".join(sorted(n for n in proc_names if n)) or "(none)"
        self._var_hint.setText(f"Current proc: {proc_txt}")
        scope_order = {"param": 0, "local": 1, "global": 2}
        ordered = sorted(
            views,
            key=lambda v: (scope_order.get(getattr(v, "scope", ""), 9), getattr(v, "name", "")),
        )
        self._vars.setRowCount(len(ordered))
        for row, view in enumerate(ordered):
            scope = getattr(view, "scope", "")
            name = getattr(view, "name", "")
            typ = getattr(view, "type", "")
            value = getattr(view, "value", "")
            if getattr(view, "reg", None):
                loc = str(view.reg)
            elif getattr(view, "addr", None) is not None:
                loc = f"0x{int(view.addr):08X}"
            else:
                loc = "—"
            for col, text in enumerate((scope, name, typ, value, loc)):
                item = QTableWidgetItem(str(text))
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self._vars.setItem(row, col, item)

    def _on_response(self, msg: dict) -> None:
        if not msg.get("ok"):
            err = msg.get("error", "error")
            self._status.setText(f"Error: {err}")
            return
        result = msg.get("result")
        if not isinstance(result, dict):
            return
        if "regs" in result and isinstance(result["regs"], dict):
            self._apply_regs(result["regs"])
        if "data" in result and "addr" in result:
            self._show_mem(int(result["addr"]), str(result["data"]))
        if "lines" in result:
            self._show_disasm(result["lines"])
        if "breakpoints" in result:
            self._bp_list.clear()
            for addr in result["breakpoints"]:
                self._bp_list.addItem(f"0x{int(addr):08X}")
        if "symbols" in result:
            self._sym_list.clear()
            for sym in result["symbols"]:
                if isinstance(sym, dict):
                    self._sym_list.addItem(f"{sym.get('name')}  0x{int(sym.get('addr', 0)):08X}")

    def _on_ended(self, code: int) -> None:
        self._status.setText(f"Session ended (exit {code})")
        self._set_controls_enabled(False)
        self._vars.setRowCount(0)

    def _on_error(self, message: str) -> None:
        self._status.setText(message)
        QMessageBox.warning(self, "Musashi", message)

    def _apply_regs(self, regs: dict[str, Any]) -> None:
        for i, name in enumerate(REG_ORDER):
            if name in regs:
                val = int(regs[name])
                item = self._regs.item(i, 1)
                if item is not None:
                    item.setText(f"0x{val:08X}  ({val})")

    def _read_mem(self) -> None:
        try:
            addr = int(self._mem_addr.text().strip(), 0)
        except ValueError:
            QMessageBox.information(self, "Memory", "Invalid address")
            return
        self._safe(lambda: self._dbg.mem_read(addr, self._mem_len.value()))

    def _show_mem(self, addr: int, hexdata: str) -> None:
        lines = []
        raw = bytes.fromhex(hexdata)
        for off in range(0, len(raw), 16):
            chunk = raw[off : off + 16]
            hexpart = " ".join(f"{b:02X}" for b in chunk)
            asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append(f"{addr + off:08X}  {hexpart:<47}  {asc}")
        self._mem_view.setPlainText("\n".join(lines))

    def _read_disasm(self) -> None:
        text = self._dis_addr.text().strip()
        addr = None
        if text:
            try:
                addr = int(text, 0)
            except ValueError:
                QMessageBox.information(self, "Disasm", "Invalid address")
                return
        self._safe(lambda: self._dbg.disasm(addr=addr, count=self._dis_count.value()))

    def _show_disasm(self, lines: list) -> None:
        out = []
        for line in lines:
            if not isinstance(line, dict):
                continue
            addr = int(line.get("addr", 0))
            text = str(line.get("text", ""))
            out.append(f"{addr:08X}  {text}")
        self._dis_view.setPlainText("\n".join(out))

    def _parse_bp_target(self) -> tuple[int | None, str | None]:
        text = self._bp_input.text().strip()
        if not text:
            return None, None
        if text.lower().startswith("0x") or text.isdigit():
            try:
                return int(text, 0), None
            except ValueError:
                return None, None
        return None, text

    def _add_break(self) -> None:
        addr, label = self._parse_bp_target()
        if label:
            self._safe(lambda: self._dbg.break_add(label=label))
        elif addr is not None:
            self._safe(lambda: self._dbg.break_add(addr=addr))
        else:
            QMessageBox.information(self, "Breakpoint", "Enter a label or address")
            return
        self._refresh_breaks()

    def _remove_break(self) -> None:
        addr, label = self._parse_bp_target()
        item = self._bp_list.currentItem()
        if item and addr is None and label is None:
            try:
                addr = int(item.text().strip(), 16)
            except ValueError:
                addr = None
        if label:
            self._safe(lambda: self._dbg.break_remove(label=label))
        elif addr is not None:
            self._safe(lambda: self._dbg.break_remove(addr=addr))
        else:
            QMessageBox.information(self, "Breakpoint", "Select or enter a breakpoint")
            return
        self._refresh_breaks()

    def _refresh_breaks(self) -> None:
        self._safe(self._dbg.break_list)
        self._safe(self._dbg.symbols_list)

    def _break_from_symbol(self, item) -> None:  # noqa: ANN001
        text = item.text().strip()
        name = text.split()[0] if text else ""
        if name:
            self._bp_input.setText(name)
            self._safe(lambda: self._dbg.break_add(label=name))
            self._refresh_breaks()
