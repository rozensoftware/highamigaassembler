"""Tests for hasc --debug hasmap and Musashi line map merge."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _hasc_python() -> Path:
    py = ROOT / ".venv" / "bin" / "python3"
    return py if py.is_file() else Path("python3")


def test_hasc_debug_emits_labels_and_hasmap(tmp_path: Path):
    src = ROOT / "examples" / "runtime_musashi" / "proc_math_branch_pass.has"
    out = tmp_path / "out.s"
    proc = subprocess.run(
        [str(_hasc_python()), "-m", "hasc.cli", str(src), "--debug", "-o", str(out)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    text = out.read_text(encoding="utf-8")
    assert "__has_L11:" in text
    hasmap = tmp_path / "out.hasmap.json"
    assert hasmap.is_file()
    data = json.loads(hasmap.read_text(encoding="utf-8"))
    assert data["format"] == 2
    lines = {e["line"] for e in data["entries"]}
    assert 11 in lines
    assert 15 in lines
    procs = {p["name"]: p for p in data["procs"]}
    assert "run_test" in procs
    locals_by_name = {v["name"]: v for v in procs["run_test"]["locals"]}
    assert locals_by_name["a"]["offset"] == -4
    assert locals_by_name["a"]["kind"] == "frame"
    assert locals_by_name["c"]["offset"] == -12
    assert procs["run_test"]["frame_reg"] in ("a4", "a6")


def test_hasc_debug_hasmap_globals_and_params(tmp_path: Path):
    src = tmp_path / "vars.has"
    src.write_text(
        """
data d:
    score: int = 7
    flags.b = 1

code c:
    proc bump(n: int, __reg(d0) x: int) -> int {
        var t: int = n + x;
        score = t;
        return t;
    }
""",
        encoding="utf-8",
    )
    out = tmp_path / "vars.s"
    proc = subprocess.run(
        [str(_hasc_python()), "-m", "hasc.cli", str(src), "--debug", "-o", str(out)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    data = json.loads((tmp_path / "vars.hasmap.json").read_text(encoding="utf-8"))
    assert data["format"] == 2
    g = {e["name"]: e for e in data["globals"]}
    assert g["score"]["type"] == "int"
    assert g["score"]["size"] == 4
    assert g["score"]["label"] == "score"
    assert g["flags"]["size"] == 1
    procs = {p["name"]: p for p in data["procs"]}
    bump = procs["bump"]
    params = {p["name"]: p for p in bump["params"]}
    assert params["n"]["kind"] == "stack"
    assert params["n"]["offset"] == 8
    assert params["x"]["kind"] == "frame"
    assert params["x"]["offset"] < 0
    locals_by_name = {v["name"]: v for v in bump["locals"]}
    assert "t" in locals_by_name
    assert "x" not in locals_by_name  # spilled param is under params, not locals


def test_load_line_maps_merges_hasmap_and_symbols(tmp_path: Path):
    from rozgefac.services.musashi_debug import load_line_maps

    hasmap = tmp_path / "t.hasmap.json"
    symbols = tmp_path / "t.symbols.json"
    hasmap.write_text(
        json.dumps(
            {
                "format": 2,
                "file": "t.has",
                "entries": [
                    {"line": 10, "label": "__has_L10"},
                    {"line": 20, "label": "__has_L20"},
                ],
                "globals": [],
                "procs": [],
            }
        ),
        encoding="utf-8",
    )
    symbols.write_text(
        json.dumps(
            {
                "format": 1,
                "symbols": [
                    {"name": "__has_L10", "addr": 0x10010},
                    {"name": "__has_L20", "addr": 0x10040},
                ],
            }
        ),
        encoding="utf-8",
    )
    line_to_pc, pc_to_line, syms = load_line_maps(hasmap, symbols)
    assert line_to_pc[10] == 0x10010
    assert line_to_pc[20] == 0x10040
    assert pc_to_line[0x10010] == 10
    assert syms["__has_L10"] == 0x10010


def test_line_for_pc_nearest_below():
    from PySide6.QtCore import QCoreApplication
    import sys

    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    from rozgefac.services.musashi_debug import DebugSessionService

    dbg = DebugSessionService()
    dbg._line_to_pc = {10: 0x10010, 20: 0x10040}
    dbg._pc_to_line = {0x10010: 10, 0x10040: 20}
    assert dbg.line_for_pc(0x10010) == 10
    assert dbg.line_for_pc(0x10018) == 10
    assert dbg.line_for_pc(0x10040) == 20
    assert dbg.line_for_pc(0x10000) is None
    del app


def test_decode_be_and_plan_variables():
    from rozgefac.services.musashi_debug import (
        apply_mem_to_variables,
        decode_be_value,
        plan_variables,
    )

    val, hx = decode_be_value(bytes.fromhex("0000002a"), "int", 4)
    assert "42" in val
    assert hx == "0000002a"
    val, _ = decode_be_value(bytes.fromhex("00ff0000"), "int*", 4)
    assert val.startswith("0x")

    globals_list = [{"name": "score", "type": "int", "size": 4, "label": "score"}]
    procs = [
        {
            "name": "bump",
            "frame_reg": "a6",
            "locals": [
                {"name": "t", "type": "int", "size": 4, "kind": "frame", "offset": -4},
            ],
            "params": [
                {"name": "n", "type": "int", "size": 4, "kind": "stack", "offset": 8},
                {"name": "x", "type": "int", "size": 4, "kind": "reg", "reg": "d0"},
            ],
        }
    ]
    symbols = {"score": 0x20000, "bump": 0x10000}
    regs = {"pc": 0x10020, "a6": 0x3000, "d0": 7}
    views = plan_variables(
        globals_list=globals_list,
        procs=procs,
        symbols=symbols,
        pc=0x10020,
        regs=regs,
    )
    by_name = {v.name: v for v in views}
    assert by_name["score"].addr == 0x20000
    assert by_name["t"].addr == 0x3000 - 4
    assert by_name["n"].addr == 0x3000 + 8
    assert by_name["x"].value.startswith("7")
    assert apply_mem_to_variables(views, 0x2FFC, "00000063")
    assert "99" in by_name["t"].value
