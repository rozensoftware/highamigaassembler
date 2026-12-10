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
