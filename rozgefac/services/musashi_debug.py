"""Musashi CPU sandbox: build flat binaries and drive the JSON-lines debug daemon."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QObject, QProcess, Signal

from .ide_settings import IdeSettings
from .toolchain import ToolchainConfig, load_app_toolchain

log = logging.getLogger(__name__)

DEFAULT_LOAD = 0x00010000
DEFAULT_ENTRY = 0x00010000
DEFAULT_STACK = 0x00003FF0


@dataclass
class SandboxArtifacts:
    source: Path
    asm: Path
    flat_asm: Path
    binary: Path
    listing: Path
    symbols: Path
    cpu: str
    hasmap: Path | None = None


@dataclass
class DebugStopped:
    reason: str
    pc: int
    pass_count: int = 0
    fail_count: int = 0
    cycles: int = 0
    regs: dict[str, int] = field(default_factory=dict)
    has_line: int | None = None


@dataclass
class VarView:
    """One resolved (or pending) variable for the Variables pane."""

    scope: str  # "global" | "local" | "param"
    name: str
    type: str
    size: int
    addr: int | None = None
    reg: str | None = None
    value: str = "<pending>"
    raw_hex: str = ""
    proc: str | None = None


def repo_root_from_toolchain(cfg: ToolchainConfig) -> Path:
    return Path(cfg.has_root).expanduser().resolve()


def default_runner_path(cfg: ToolchainConfig) -> Path:
    return repo_root_from_toolchain(cfg) / "build" / "has-musashi-runner"


def _is_pointer_type(type_name: str) -> bool:
    t = (type_name or "").strip()
    return t in {"ptr", "APTR"} or t.endswith("*")


def _is_scalar_debug_type(type_name: str, size: int) -> bool:
    if _is_pointer_type(type_name):
        return True
    if type_name in {"struct"}:
        return False
    return size in (1, 2, 4)


def decode_be_value(data: bytes, type_name: str, size: int) -> tuple[str, str]:
    """Decode big-endian memory into (display_value, raw_hex)."""
    raw = bytes(data[: max(0, int(size))])
    raw_hex = raw.hex()
    if not raw:
        return "<unreadable>", ""
    if not _is_scalar_debug_type(type_name, size) or len(raw) < size:
        # Structs / arrays / short reads: opaque hex (cap display).
        shown = raw[: min(len(raw), 32)]
        suffix = "…" if len(raw) > 32 else ""
        return f"[{shown.hex()}{suffix}]", raw_hex

    unsigned = int.from_bytes(raw, byteorder="big", signed=False)
    if _is_pointer_type(type_name):
        return f"0x{unsigned:08X}", raw_hex

    signed = False
    try:
        from hasc import ast as has_ast

        signed = bool(has_ast.is_signed(type_name))
    except Exception:  # noqa: BLE001
        signed = type_name in {
            "byte", "i8", "i16", "i32", "word", "long", "int", "short", "char",
            "BYTE", "WORD", "LONG",
        }
    if signed:
        sval = int.from_bytes(raw, byteorder="big", signed=True)
        if size == 1:
            return f"{sval} (0x{unsigned:02X})", raw_hex
        if size == 2:
            return f"{sval} (0x{unsigned:04X})", raw_hex
        return f"{sval} (0x{unsigned:08X})", raw_hex
    if size == 1:
        return f"{unsigned} (0x{unsigned:02X})", raw_hex
    if size == 2:
        return f"{unsigned} (0x{unsigned:04X})", raw_hex
    return f"{unsigned} (0x{unsigned:08X})", raw_hex


def decode_reg_value(value: int, type_name: str, size: int) -> tuple[str, str]:
    """Decode a register-held value using the declared width (low bytes)."""
    value = int(value) & 0xFFFFFFFF
    if size == 1:
        data = (value & 0xFF).to_bytes(1, "big")
    elif size == 2:
        data = (value & 0xFFFF).to_bytes(2, "big")
    else:
        data = value.to_bytes(4, "big")
    return decode_be_value(data, type_name, size)


def load_hasmap_vars(
    hasmap_path: Path | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (globals, procs) from hasmap format 2; empty lists if absent."""
    if not hasmap_path or not hasmap_path.is_file():
        return [], []
    try:
        data = json.loads(hasmap_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        log.warning("Failed to load hasmap vars %s: %s", hasmap_path, exc)
        return [], []
    globals_list = [g for g in (data.get("globals") or []) if isinstance(g, dict)]
    procs_list = [p for p in (data.get("procs") or []) if isinstance(p, dict)]
    return globals_list, procs_list


def find_proc_for_pc(
    procs: list[dict[str, Any]],
    symbols: dict[str, int],
    pc: int,
) -> dict[str, Any] | None:
    """Largest procedure symbol address at or below ``pc``."""
    pc = int(pc)
    best: dict[str, Any] | None = None
    best_addr = -1
    for proc in procs:
        name = str(proc.get("name") or "")
        if not name:
            continue
        addr = symbols.get(name)
        if addr is None:
            continue
        addr = int(addr)
        if addr <= pc and addr > best_addr:
            best_addr = addr
            best = proc
    return best


def plan_variables(
    *,
    globals_list: list[dict[str, Any]],
    procs: list[dict[str, Any]],
    symbols: dict[str, int],
    pc: int,
    regs: dict[str, int],
) -> list[VarView]:
    """Build variable rows from maps + regs (memory values left pending)."""
    out: list[VarView] = []
    for g in globals_list:
        name = str(g.get("name") or "")
        label = str(g.get("label") or name)
        type_name = str(g.get("type") or "long")
        size = int(g.get("size") or 4)
        addr = symbols.get(label)
        view = VarView(
            scope="global",
            name=name,
            type=type_name,
            size=size,
            addr=int(addr) if addr is not None else None,
            value="<unresolved>" if addr is None else "<pending>",
        )
        out.append(view)

    proc = find_proc_for_pc(procs, symbols, pc)
    if proc is None:
        return out

    frame_reg = str(proc.get("frame_reg") or "a6")
    proc_name = str(proc.get("name") or "")

    def _append_frame_like(scope: str, entry: dict[str, Any]) -> None:
        name = str(entry.get("name") or "")
        type_name = str(entry.get("type") or "int")
        size = int(entry.get("size") or 4)
        kind = str(entry.get("kind") or "frame")
        if kind == "reg":
            reg = str(entry.get("reg") or "")
            if reg and reg in regs:
                val, raw = decode_reg_value(int(regs[reg]), type_name, size)
                out.append(
                    VarView(
                        scope=scope,
                        name=name,
                        type=type_name,
                        size=size,
                        reg=reg,
                        value=val,
                        raw_hex=raw,
                        proc=proc_name,
                    )
                )
            else:
                out.append(
                    VarView(
                        scope=scope,
                        name=name,
                        type=type_name,
                        size=size,
                        reg=reg or None,
                        value="<unresolved>",
                        proc=proc_name,
                    )
                )
            return

        offset = int(entry.get("offset") or 0)
        if kind == "stack":
            base = regs.get("a6")
        else:
            base = regs.get(frame_reg)
            if base is None:
                base = regs.get("a6")
        if base is None:
            out.append(
                VarView(
                    scope=scope,
                    name=name,
                    type=type_name,
                    size=size,
                    value="<no frame>",
                    proc=proc_name,
                )
            )
            return
        addr = int(base) + offset
        out.append(
            VarView(
                scope=scope,
                name=name,
                type=type_name,
                size=size,
                addr=addr,
                value="<pending>",
                proc=proc_name,
            )
        )

    for entry in proc.get("params") or []:
        if isinstance(entry, dict):
            _append_frame_like("param", entry)
    for entry in proc.get("locals") or []:
        if isinstance(entry, dict):
            _append_frame_like("local", entry)
    return out


def apply_mem_to_variables(views: list[VarView], addr: int, hexdata: str) -> bool:
    """Fill any pending views whose ``addr`` matches. Returns True if any updated."""
    try:
        raw = bytes.fromhex(hexdata)
    except ValueError:
        raw = b""
    updated = False
    for view in views:
        if view.addr is None or int(view.addr) != int(addr):
            continue
        if view.value not in ("<pending>",):
            # Allow refresh overwrite when still pending only; always refresh match.
            pass
        val, hx = decode_be_value(raw, view.type, view.size)
        view.value = val
        view.raw_hex = hx
        updated = True
    return updated


def load_line_maps(
    hasmap_path: Path | None,
    symbols_path: Path | None,
) -> tuple[dict[int, int], dict[int, int], dict[str, int]]:
    """Return (line_to_pc, pc_to_line, symbol_name_to_addr)."""
    symbols: dict[str, int] = {}
    if symbols_path and symbols_path.is_file():
        try:
            data = json.loads(symbols_path.read_text(encoding="utf-8"))
            for entry in data.get("symbols") or []:
                if isinstance(entry, dict) and "name" in entry and "addr" in entry:
                    symbols[str(entry["name"])] = int(entry["addr"])
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            log.warning("Failed to load symbols %s: %s", symbols_path, exc)

    line_to_pc: dict[int, int] = {}
    if hasmap_path and hasmap_path.is_file():
        try:
            data = json.loads(hasmap_path.read_text(encoding="utf-8"))
            for entry in data.get("entries") or []:
                if not isinstance(entry, dict):
                    continue
                line = int(entry.get("line", 0))
                label = str(entry.get("label", ""))
                if line <= 0 or not label:
                    continue
                addr = symbols.get(label)
                if addr is None:
                    continue
                # First wins (codegen already emits once per line).
                line_to_pc.setdefault(line, int(addr))
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            log.warning("Failed to load hasmap %s: %s", hasmap_path, exc)

    pc_to_line = {pc: line for line, pc in line_to_pc.items()}
    return line_to_pc, pc_to_line, symbols


def build_sandbox(
    source: Path,
    *,
    cfg: ToolchainConfig | None = None,
    out_dir: Path | None = None,
    cpu: str = "68000",
    load: int = DEFAULT_LOAD,
    entry: int = DEFAULT_ENTRY,
) -> SandboxArtifacts:
    """Compile ``.has`` → flat ``.bin`` + symbols + hasmap for Musashi."""
    cfg = cfg or load_app_toolchain()
    source = Path(source).resolve()
    root = repo_root_from_toolchain(cfg)
    if out_dir is None:
        out_dir = source.parent / "build" / "musashi"
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    base = source.stem
    asm = out_dir / f"{base}.s"
    flat = out_dir / f"{base}.flat.s"
    binary = out_dir / f"{base}.bin"
    listing = out_dir / f"{base}.lst"
    symbols = out_dir / f"{base}.symbols.json"
    hasmap = out_dir / f"{base}.hasmap.json"

    env = os.environ.copy()
    pp = cfg.pythonpath_for_build()
    if pp:
        env["PYTHONPATH"] = pp + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")

    compile_cmd = [
        cfg.python,
        "-m",
        "hasc.cli",
        str(source),
        "--cpu",
        cpu,
        "--debug",
        "-o",
        str(asm),
    ]
    proc = subprocess.run(
        compile_cmd,
        capture_output=True,
        text=True,
        check=False,
        cwd=str(root),
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "hasc compile failed")

    flatten = root / "scripts" / "flatten_asm_for_musashi.py"
    proc = subprocess.run(
        [
            cfg.python,
            str(flatten),
            str(asm),
            "-o",
            str(flat),
            "--org",
            hex(load),
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "flatten failed")

    vasm = cfg.vasm or "vasmm68k_mot"
    proc = subprocess.run(
        [vasm, f"-m{cpu}", "-Fbin", "-L", str(listing), "-o", str(binary), str(flat)],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "vasm failed")

    emit = root / "scripts" / "emit_musashi_symbols.py"
    proc = subprocess.run(
        [
            cfg.python,
            str(emit),
            str(listing),
            "-o",
            str(symbols),
            "--load",
            hex(load),
            "--entry",
            hex(entry),
            "--cpu",
            cpu,
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "symbol emit failed")

    if not hasmap.is_file():
        hasmap = None

    return SandboxArtifacts(
        source=source,
        asm=asm,
        flat_asm=flat,
        binary=binary,
        listing=listing,
        symbols=symbols,
        cpu=cpu,
        hasmap=hasmap,
    )


class DebugSessionService(QObject):
    """Spawn ``has-musashi-runner --debug`` and exchange JSON-lines commands."""

    ready = Signal(dict)
    stopped = Signal(object)  # DebugStopped
    response = Signal(dict)
    event_received = Signal(dict)
    stdout_byte = Signal(int)
    session_ended = Signal(int)
    error = Signal(str)
    line_maps_changed = Signal()
    variables_updated = Signal(object)  # list[VarView]

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._buffer = ""
        self._next_id = 1
        self._pending: dict[int, Any] = {}
        self._artifacts: SandboxArtifacts | None = None
        self._last_regs: dict[str, int] = {}
        self._cpu = "68000"
        self._line_to_pc: dict[int, int] = {}
        self._pc_to_line: dict[int, int] = {}
        self._symbols: dict[str, int] = {}
        self._hasmap_globals: list[dict[str, Any]] = []
        self._hasmap_procs: list[dict[str, Any]] = []
        self._var_views: list[VarView] = []
        self._var_pending_addrs: set[int] = set()
        self._oneshot: set[int] = set()
        self._last_has_line: int | None = None

    @property
    def is_active(self) -> bool:
        return self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning

    @property
    def artifacts(self) -> SandboxArtifacts | None:
        return self._artifacts

    @property
    def last_regs(self) -> dict[str, int]:
        return dict(self._last_regs)

    @property
    def line_to_pc(self) -> dict[int, int]:
        return dict(self._line_to_pc)

    @property
    def pc_to_line(self) -> dict[int, int]:
        return dict(self._pc_to_line)

    @property
    def last_has_line(self) -> int | None:
        return self._last_has_line

    def source_path(self) -> Path | None:
        if self._artifacts is None:
            return None
        return self._artifacts.source

    def ensure_runner(self, cfg: ToolchainConfig, ide: IdeSettings | None = None) -> Path:
        if ide and ide.musashi_runner.strip():
            path = Path(ide.musashi_runner).expanduser()
            if path.is_file() and os.access(path, os.X_OK):
                return path
        path = default_runner_path(cfg)
        if path.is_file() and os.access(path, os.X_OK):
            return path
        root = repo_root_from_toolchain(cfg)
        script = root / "scripts" / "build_musashi_runner.sh"
        if script.is_file():
            subprocess.run([str(script)], check=False, cwd=str(root))
        if path.is_file() and os.access(path, os.X_OK):
            return path
        which = shutil.which("has-musashi-runner")
        if which:
            return Path(which)
        raise FileNotFoundError(
            f"Musashi runner not found at {path}. Run ./scripts/build_musashi_runner.sh"
        )

    def start(
        self,
        artifacts: SandboxArtifacts,
        *,
        cfg: ToolchainConfig | None = None,
        ide: IdeSettings | None = None,
        cycles: int | None = None,
    ) -> None:
        self.stop()
        cfg = cfg or load_app_toolchain()
        runner = self.ensure_runner(cfg, ide)
        cpu = (ide.musashi_cpu if ide else artifacts.cpu) or artifacts.cpu
        budget = cycles if cycles is not None else (ide.musashi_cycle_budget if ide else 4_000_000)
        self._cpu = cpu
        self._artifacts = artifacts
        self._oneshot.clear()
        self._line_to_pc, self._pc_to_line, self._symbols = load_line_maps(
            artifacts.hasmap,
            artifacts.symbols,
        )
        self._hasmap_globals, self._hasmap_procs = load_hasmap_vars(artifacts.hasmap)
        self._var_views = []
        self._var_pending_addrs.clear()
        self.line_maps_changed.emit()

        args = [
            str(artifacts.binary),
            "--debug",
            "--cpu",
            cpu,
            "--cycles",
            str(budget),
            "--symbols",
            str(artifacts.symbols),
        ]
        proc = QProcess(self)
        proc.setProgram(str(runner))
        proc.setArguments(args)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_proc_error)
        self._process = proc
        self._buffer = ""
        log.info("Starting Musashi debug: %s %s", runner, " ".join(args))
        proc.start()
        if not proc.waitForStarted(5000):
            self._process = None
            raise RuntimeError(f"Failed to start Musashi runner: {runner}")

    def stop(self) -> None:
        if self._process is None:
            self._clear_maps()
            return
        proc = self._process
        self._process = None
        if proc.state() != QProcess.ProcessState.NotRunning:
            try:
                self._write({"cmd": "quit", "id": self._alloc_id()})
            except Exception:  # noqa: BLE001
                pass
            proc.closeWriteChannel()
            if not proc.waitForFinished(500):
                proc.kill()
                proc.waitForFinished(1000)
        proc.deleteLater()
        self._clear_maps()

    def _clear_maps(self) -> None:
        self._artifacts = None
        self._line_to_pc.clear()
        self._pc_to_line.clear()
        self._symbols.clear()
        self._hasmap_globals.clear()
        self._hasmap_procs.clear()
        self._var_views = []
        self._var_pending_addrs.clear()
        self._oneshot.clear()
        self._last_has_line = None
        self.line_maps_changed.emit()
        self.variables_updated.emit([])

    def request(self, cmd: str, **fields: Any) -> int:
        req_id = self._alloc_id()
        payload = {"id": req_id, "cmd": cmd, **fields}
        self._write(payload)
        return req_id

    def step(self, count: int = 1) -> int:
        return self.request("step", count=count)

    def cont(self) -> int:
        return self.request("continue")

    def reset(self) -> int:
        return self.request("reset")

    def status(self) -> int:
        return self.request("status")

    def disasm(self, addr: int | None = None, count: int = 12) -> int:
        fields: dict[str, Any] = {"count": count}
        if addr is not None:
            fields["addr"] = addr
        return self.request("disasm", **fields)

    def mem_read(self, addr: int, length: int = 64) -> int:
        return self.request("mem_read", addr=addr, length=length)

    def break_add(self, *, addr: int | None = None, label: str | None = None) -> int:
        if label:
            return self.request("break_add", label=label)
        if addr is None:
            raise ValueError("addr or label required")
        return self.request("break_add", addr=addr)

    def break_remove(self, *, addr: int | None = None, label: str | None = None) -> int:
        if label:
            return self.request("break_remove", label=label)
        if addr is None:
            raise ValueError("addr or label required")
        return self.request("break_remove", addr=addr)

    def break_list(self) -> int:
        return self.request("break_list")

    def symbols_list(self) -> int:
        return self.request("symbols")

    def pc_for_line(self, line: int) -> int | None:
        return self._line_to_pc.get(int(line))

    def line_for_pc(self, pc: int) -> int | None:
        """Exact PC match, else nearest mapped PC at or below ``pc``."""
        pc = int(pc)
        if pc in self._pc_to_line:
            return self._pc_to_line[pc]
        best_line = None
        best_pc = -1
        for mapped_pc, line in self._pc_to_line.items():
            if mapped_pc <= pc and mapped_pc > best_pc:
                best_pc = mapped_pc
                best_line = line
        return best_line

    def set_breakpoint_line(self, line: int, enabled: bool = True) -> bool:
        """Add/remove a breakpoint for a HAS source line. Returns False if unmapped."""
        addr = self.pc_for_line(line)
        if addr is None:
            return False
        if enabled:
            self.break_add(addr=addr)
        else:
            self.break_remove(addr=addr)
        return True

    def sync_breakpoint_lines(self, lines: set[int]) -> None:
        """Replace active HAS-line breakpoints with ``lines`` (best-effort)."""
        if not self.is_active:
            return
        desired = {self.pc_for_line(ln) for ln in lines}
        desired.discard(None)
        # Clear previous HAS-mapped breaks we know about, then re-add.
        for addr in list(self._line_to_pc.values()):
            try:
                self.break_remove(addr=int(addr))
            except Exception:  # noqa: BLE001
                pass
        for addr in desired:
            try:
                self.break_add(addr=int(addr))
            except Exception:  # noqa: BLE001
                pass

    def step_over_has(self) -> str:
        """HAS statement Step Over: continue to next mapped line PC.

        Returns a short status string. Falls back to asm ``step`` when no hasmap.
        """
        if not self.is_active:
            raise RuntimeError("No active Musashi debug session")
        if not self._line_to_pc:
            self.step()
            return "No HAS line map; fell back to instruction step"

        pc = int(self._last_regs.get("pc", 0))
        ordered = sorted(self._line_to_pc.items(), key=lambda kv: kv[1])  # by PC
        next_addr: int | None = None
        for _line, addr in ordered:
            if addr > pc:
                next_addr = addr
                break
        if next_addr is None:
            # Past last statement: finish with continue (PASS/FAIL/budget).
            self.cont()
            return "No later HAS line; continuing"
        self._oneshot.add(next_addr)
        self.break_add(addr=next_addr)
        self.cont()
        return f"Step Over → 0x{next_addr:08X}"

    def plan_variables(
        self,
        pc: int | None = None,
        regs: dict[str, int] | None = None,
    ) -> list[VarView]:
        """Build variable rows for the current stop (memory still pending)."""
        regs = regs if regs is not None else self._last_regs
        if pc is None:
            pc = int(regs.get("pc", 0))
        return plan_variables(
            globals_list=self._hasmap_globals,
            procs=self._hasmap_procs,
            symbols=self._symbols,
            pc=int(pc),
            regs=regs or {},
        )

    def refresh_variables(
        self,
        pc: int | None = None,
        regs: dict[str, int] | None = None,
    ) -> list[VarView]:
        """Plan variables and issue ``mem_read`` for pending frame/global slots."""
        views = self.plan_variables(pc=pc, regs=regs)
        self._var_views = views
        self._var_pending_addrs = {
            int(v.addr) for v in views if v.addr is not None and v.value == "<pending>"
        }
        self.variables_updated.emit(list(views))
        if not self.is_active:
            return views
        # One read per address; length = max size among views at that address.
        sizes: dict[int, int] = {}
        for v in views:
            if v.addr is None or v.value != "<pending>":
                continue
            addr = int(v.addr)
            sizes[addr] = max(sizes.get(addr, 0), max(1, int(v.size)))
        for addr, length in sizes.items():
            try:
                self.mem_read(addr, min(length, 1024))
            except Exception:  # noqa: BLE001
                for v in views:
                    if v.addr is not None and int(v.addr) == addr:
                        v.value = "<unreadable>"
                self._var_pending_addrs.discard(addr)
        if not self._var_pending_addrs:
            self.variables_updated.emit(list(self._var_views))
        return views

    def _alloc_id(self) -> int:
        req_id = self._next_id
        self._next_id += 1
        return req_id

    def _write(self, payload: dict[str, Any]) -> None:
        if self._process is None or self._process.state() == QProcess.ProcessState.NotRunning:
            raise RuntimeError("No active Musashi debug session")
        line = json.dumps(payload, separators=(",", ":")) + "\n"
        self._process.write(line.encode("utf-8"))

    def _on_stdout(self) -> None:
        if self._process is None:
            return
        data = bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self._buffer += data
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                log.warning("Musashi non-JSON line: %s", line[:200])
                continue
            self._dispatch(msg)

    def _annotate_stopped(self, stopped: DebugStopped) -> DebugStopped:
        line = self.line_for_pc(stopped.pc)
        stopped.has_line = line
        self._last_has_line = line
        # Clear one-shot Step Over breakpoints after any stop.
        to_clear = list(self._oneshot)
        for addr in to_clear:
            self._oneshot.discard(addr)
            try:
                self.break_remove(addr=addr)
            except Exception:  # noqa: BLE001
                pass
        return stopped

    def _dispatch(self, msg: dict[str, Any]) -> None:
        if "event" in msg:
            self.event_received.emit(msg)
            ev = msg.get("event")
            if ev == "ready":
                self.ready.emit(msg)
            elif ev == "stopped":
                stopped = self._annotate_stopped(self._parse_stopped(msg))
                self._last_regs = stopped.regs
                self.stopped.emit(stopped)
                try:
                    self.refresh_variables(pc=stopped.pc, regs=stopped.regs)
                except Exception:  # noqa: BLE001
                    log.exception("variable refresh failed")
            elif ev == "stdout":
                self.stdout_byte.emit(int(msg.get("byte", 0)))
            return

        self.response.emit(msg)
        if msg.get("ok") and isinstance(msg.get("result"), dict):
            result = msg["result"]
            if "regs" in result and isinstance(result["regs"], dict):
                self._last_regs = {k: int(v) for k, v in result["regs"].items()}
            if "data" in result and "addr" in result and self._var_views:
                addr = int(result["addr"])
                if apply_mem_to_variables(self._var_views, addr, str(result["data"])):
                    self._var_pending_addrs.discard(addr)
                    self.variables_updated.emit(list(self._var_views))
            if "reason" in result and "pc" in result and "state" not in result:
                stopped = self._annotate_stopped(
                    DebugStopped(
                        reason=str(result.get("reason", "none")),
                        pc=int(result.get("pc", 0)),
                        pass_count=int(result.get("pass", 0)),
                        fail_count=int(result.get("fail", 0)),
                        cycles=int(result.get("cycles", 0)),
                        regs=dict(self._last_regs),
                    )
                )
                self.stopped.emit(stopped)
                try:
                    self.refresh_variables(pc=stopped.pc, regs=stopped.regs)
                except Exception:  # noqa: BLE001
                    log.exception("variable refresh failed")

    def _parse_stopped(self, msg: dict[str, Any]) -> DebugStopped:
        regs_raw = msg.get("regs") or {}
        regs = {k: int(v) for k, v in regs_raw.items()} if isinstance(regs_raw, dict) else {}
        return DebugStopped(
            reason=str(msg.get("reason", "none")),
            pc=int(msg.get("pc", 0)),
            pass_count=int(msg.get("pass", 0)),
            fail_count=int(msg.get("fail", 0)),
            cycles=int(msg.get("cycles", 0)),
            regs=regs,
        )

    def _on_finished(self, code: int, _status: QProcess.ExitStatus) -> None:
        self._process = None
        self.session_ended.emit(int(code))

    def _on_proc_error(self, _err: QProcess.ProcessError) -> None:
        if self._process is not None:
            self.error.emit(self._process.errorString())
