#!/usr/bin/env python3
"""Emit a JSON symbol map for the Musashi sandbox from a vasm listing.

Parses ``Symbols by value:`` (preferred) or ``Symbols by name:`` from a
``vasmm68k_mot -L`` listing and relocates offsets by ``--load``.

Output format (format 1)::

    {
      "format": 1,
      "load": 65536,
      "entry": 65536,
      "cpu": "68000",
      "symbols": [{"name": "run_test", "addr": 65542}, ...]
    }
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

BY_VALUE_RE = re.compile(
    r"^\s*([0-9A-Fa-f]{6,8})\s+([A-Za-z_.][\w.]*)\s*$"
)
BY_NAME_RE = re.compile(
    r"^\s*([A-Za-z_.][\w.]*)\s+[0-9A-Fa-f]{2}:([0-9A-Fa-f]{6,8})\s*$"
)


def parse_listing(text: str) -> dict[str, int]:
    """Return label -> section-relative offset."""
    lines = text.splitlines()
    mode: str | None = None
    symbols: dict[str, int] = {}

    for raw in lines:
        line = raw.rstrip()
        if line.startswith("Symbols by value:"):
            mode = "value"
            continue
        if line.startswith("Symbols by name:"):
            mode = "name"
            continue
        if not line.strip():
            if mode is not None:
                # blank line after a symbols block ends it
                mode = None
            continue
        if mode == "value":
            m = BY_VALUE_RE.match(line)
            if m:
                symbols[m.group(2)] = int(m.group(1), 16)
            continue
        if mode == "name":
            m = BY_NAME_RE.match(line)
            if m:
                symbols[m.group(1)] = int(m.group(2), 16)
            continue
    return symbols


def build_map(
    *,
    listing: str,
    load: int,
    entry: int | None,
    cpu: str,
) -> dict:
    rel = parse_listing(listing)
    entry_addr = entry if entry is not None else load
    # Flat asm assembled with ``org $LOAD`` already has absolute listing
    # addresses; do not add ``load`` again. Relative listings (no org) stay
    # section offsets and need ``load + off``.
    listing_absolute = bool(rel) and load > 0 and min(rel.values()) >= load
    symbols = [
        {
            "name": name,
            "addr": (off if listing_absolute else load + off),
        }
        for name, off in sorted(rel.items(), key=lambda kv: (kv[1], kv[0]))
    ]
    # Always expose a synthetic entry label for the load/entry PC.
    names = {s["name"] for s in symbols}
    if "_start" not in names:
        symbols.insert(0, {"name": "_start", "addr": entry_addr})
    return {
        "format": 1,
        "load": load,
        "entry": entry_addr,
        "cpu": cpu,
        "symbols": symbols,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("listing", help="vasm -L listing file")
    ap.add_argument("-o", "--output", required=True, help="JSON symbol map path")
    ap.add_argument(
        "--load",
        type=lambda s: int(s, 0),
        default=0x00010000,
        help="Musashi load address (default 0x10000)",
    )
    ap.add_argument(
        "--entry",
        type=lambda s: int(s, 0),
        default=None,
        help="Entry PC (default = load)",
    )
    ap.add_argument("--cpu", default="68000", help="CPU tag stored in the map")
    args = ap.parse_args()

    listing = Path(args.listing).read_text(encoding="utf-8", errors="replace")
    payload = build_map(
        listing=listing,
        load=args.load,
        entry=args.entry,
        cpu=args.cpu,
    )
    out = Path(args.output)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(payload['symbols'])} symbols → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
