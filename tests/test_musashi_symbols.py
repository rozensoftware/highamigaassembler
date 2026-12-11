"""Unit tests for Musashi symbol map emission."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "emit_musashi_symbols.py"


def _load_emit():
    spec = importlib.util.spec_from_file_location("emit_musashi_symbols", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SAMPLE_LISTING = """\
Symbols by name:
run_test                        00:00000006
else2                           00:00000042

Symbols by value:
00000006 run_test
00000042 else2
"""


def test_parse_listing_by_value():
    mod = _load_emit()
    syms = mod.parse_listing(SAMPLE_LISTING)
    assert syms["run_test"] == 0x06
    assert syms["else2"] == 0x42


def test_build_map_relocates_and_adds_start():
    mod = _load_emit()
    payload = mod.build_map(
        listing=SAMPLE_LISTING,
        load=0x10000,
        entry=0x10000,
        cpu="68000",
    )
    assert payload["format"] == 1
    assert payload["load"] == 0x10000
    names = {s["name"]: s["addr"] for s in payload["symbols"]}
    assert names["_start"] == 0x10000
    assert names["run_test"] == 0x10006
    assert names["else2"] == 0x10042


SAMPLE_LISTING_ABS = """\
Symbols by value:
00010006 run_test
00010042 else2
"""


def test_build_map_keeps_absolute_org_listing():
    """When flat asm used org $LOAD, listing addrs are already runtime PCs."""
    mod = _load_emit()
    payload = mod.build_map(
        listing=SAMPLE_LISTING_ABS,
        load=0x10000,
        entry=0x10000,
        cpu="68000",
    )
    names = {s["name"]: s["addr"] for s in payload["symbols"]}
    assert names["run_test"] == 0x10006
    assert names["else2"] == 0x10042


def test_flatten_inserts_org():
    flat_script = ROOT / "scripts" / "flatten_asm_for_musashi.py"
    spec = importlib.util.spec_from_file_location("flatten_asm_for_musashi", flat_script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    src = (
        "    SECTION main,code\n"
        "main:\n"
        "    rts\n"
        "    SECTION data,data\n"
        "x:\n"
        "    dc.l 1\n"
    )
    out = mod.flatten(src, org=0x10000)
    assert "org $10000" in out
    assert "SECTION main,code" in out
    assert "dc.l 1" in out

