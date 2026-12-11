#!/usr/bin/env bash
# Compile a .has file to Musashi flat .bin + .symbols.json
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <source.has> [out_dir]" >&2
    exit 2
fi

SRC="$1"
OUT_DIR="${2:-}"

if [[ -x "$ROOT/.venv/bin/python" ]]; then
    PYTHON_BIN="${HASC_PYTHON:-$ROOT/.venv/bin/python}"
elif [[ -x "$ROOT/venv/bin/python" ]]; then
    PYTHON_BIN="${HASC_PYTHON:-$ROOT/venv/bin/python}"
else
    PYTHON_BIN="${HASC_PYTHON:-python3}"
fi

VASM_BIN="${VASM:-vasmm68k_mot}"
HASC_CPU="${HASC_CPU:-68000}"
LOAD_ADDR="${MUSASHI_LOAD_ADDR:-0x10000}"
ENTRY_ADDR="${MUSASHI_ENTRY_ADDR:-$LOAD_ADDR}"

if [[ ! -f "$SRC" ]]; then
    echo "ERROR: source not found: $SRC" >&2
    exit 1
fi

if ! command -v "$VASM_BIN" >/dev/null 2>&1; then
    echo "ERROR: assembler not found: $VASM_BIN" >&2
    exit 1
fi

SRC_ABS="$(cd "$(dirname "$SRC")" && pwd)/$(basename "$SRC")"
BASE="$(basename "${SRC_ABS%.has}")"

if [[ -z "$OUT_DIR" ]]; then
    OUT_DIR="$(dirname "$SRC_ABS")/build/musashi"
fi
mkdir -p "$OUT_DIR"

ASM="$OUT_DIR/$BASE.s"
FLAT="$OUT_DIR/$BASE.flat.s"
BIN="$OUT_DIR/$BASE.bin"
LST="$OUT_DIR/$BASE.lst"
MAP="$OUT_DIR/$BASE.symbols.json"

MAP_HAS="$OUT_DIR/$BASE.hasmap.json"

echo "[sandbox] compile $SRC_ABS (--debug for line map)"
(cd "$ROOT" && "$PYTHON_BIN" -m hasc.cli "$SRC_ABS" --cpu "$HASC_CPU" --debug -o "$ASM")

echo "[sandbox] flatten (org $LOAD_ADDR)"
"$PYTHON_BIN" "$ROOT/scripts/flatten_asm_for_musashi.py" "$ASM" -o "$FLAT" --org "$LOAD_ADDR"

echo "[sandbox] assemble + listing"
"$VASM_BIN" "-m$HASC_CPU" -Fbin -L "$LST" -o "$BIN" "$FLAT"

echo "[sandbox] symbols"
"$PYTHON_BIN" "$ROOT/scripts/emit_musashi_symbols.py" "$LST" \
    -o "$MAP" --load "$LOAD_ADDR" --entry "$ENTRY_ADDR" --cpu "$HASC_CPU"

echo "BIN=$BIN"
echo "MAP=$MAP"
echo "HASMAP=$MAP_HAS"
echo "LST=$LST"
