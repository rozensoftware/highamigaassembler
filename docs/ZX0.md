# ZX0 compression (HAS)

HAS ships a **ZX0 format v2** decompressor for packing assets (bitplanes, maps,
samples, etc.) and expanding them at runtime. Compression runs on the host;
decompression runs on the Amiga.

Credits: ZX0 format by [Einar Saukas](https://github.com/einar-saukas/ZX0);
68000 depacker by [Emmanuel Marty](https://github.com/emmanuel-marty/unzx0_68000)
(zlib license; see `lib/unzx0_68000.s`).

## Runtime API

```has
extern func Zx0Decompress(src: u8*, dst: u8*) -> void;
```

| Symbol | Library | Role |
|--------|---------|------|
| `Zx0Decompress` | `lib/zx0.s` | HAS ABI wrapper (`link a6`); preserves `a5` |
| `zx0_decompress` | `lib/unzx0_68000.s` | Core: `a0`=src, `a1`=dst |

Declaring `extern func Zx0Decompress` is enough for `hasc --exe` /
`scripts/build_example.sh` to auto-link both libraries.

**Requirements**

- Destination must be large enough for the **full uncompressed** size.
- Stream must be ZX0 **v2** (default from current `zx0` / `salvador`). Do not
  use compressor `-c` (classic v1).
- Overlapping src/dst is only safe when the compressor reports a sufficient
  delta/margin; prefer separate buffers unless you have measured that margin.

## Host packer

```bash
# After pip install -e .
has-zx0-packer asset.bin
has-zx0-packer asset.bin -o asset.bin.zx0 --asm asset_zx0.s --label asset_zx0
has-zx0-packer asset.bin --asm asset_zx0.s --embed          # DC.B instead of INCBIN
has-zx0-packer asset.bin --chip --asm asset_zx0.s           # DATA_C section
```

Or: `python3 tools/zx0_packer.py …`

The script shells out to an external compressor:

1. `--tool PATH`
2. `ZX0` or `SALVADOR` environment variable
3. `zx0` on `PATH` (preferred)
4. `salvador` on `PATH`

Install:

- [einar-saukas/ZX0](https://github.com/einar-saukas/ZX0) — build `src/` with gcc
  (`gcc -O2 -o zx0 zx0.c optimize.c compress.c memory.c`)
- [emmanuel-marty/salvador](https://github.com/emmanuel-marty/salvador) — faster
  ZX0-compatible encoder

## Typical game flow

1. Pack raw assets on the host → `.zx0` (+ optional `.s` with `INCBIN`/`DC.B`).
2. Link or `INCLUDE` the compressed blob (often Fast RAM `DATA`).
3. After `TakeSystem` (and any Chip buffers are ready), call
   `Zx0Decompress(&packed, &dest)`.
4. Point copper/bitplanes/BOBs at the **uncompressed** dest (Chip if DMA).

Smoke example: [`examples/tests/compiler/zx0_smoke.has`](../examples/tests/compiler/zx0_smoke.has).
