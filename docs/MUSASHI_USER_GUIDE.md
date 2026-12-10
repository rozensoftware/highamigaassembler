# Musashi Runtime User Guide (Linux Only)

This guide answers a practical question:

Can I test HAS compiler-generated code on a virtual CPU?

Yes. On Linux (or WSL), HAS provides an optional Musashi-based runtime test
tier that compiles your `.has` program, assembles it, and executes it on a
virtual Motorola 68000 CPU.

Use this when you want execution-level confidence in generated code behavior
(branches, arithmetic, call/return flow), not just parse/codegen success.

## Linux-only status

This workflow is intentionally Linux-only right now.

- Supported: native Linux and WSL
- Not supported: Windows shells (PowerShell/CMD) for this runtime flow

## Quickstart

Run these commands from the repository root:

```bash
./scripts/setup_musashi.sh
./scripts/build_musashi_runner.sh
./scripts/test_runtime_musashi.sh
```

Optional pytest entrypoints:

```bash
python3 -m pytest tests/test_runtime_musashi.py -v
python3 -m pytest -m "runtime and musashi" -v
```

## Prerequisites

- Linux or WSL terminal
- `git`
- `python3`
- `gcc`
- `vasmm68k_mot` in `PATH`
- Python dependencies installed:

```bash
python3 -m pip install -r requirements.txt
```

Quick tool check:

```bash
command -v git
command -v python3
command -v gcc
command -v vasmm68k_mot
```

## Expected output and success signals

After setup:

- Musashi sources are prepared in `build/musashi-src`
- Pinned commit is read from `tools/musashi.lock`

After build:

- Runner binary exists at `build/has-musashi-runner`

After runtime test script:

- Tests listed in `tests/runtime_musashi_manifest.txt` are compiled and executed
- Summary should end with `fail=0`

For pytest runs:

- Runtime Musashi tests should report `PASSED`

## Troubleshooting

### Linux-only message from script

Cause:
- Running from a non-Linux shell.

Fix:
- Use a Linux or WSL terminal.

### Runner build fails

Cause:
- Missing C toolchain (`gcc`) or build dependencies.

Fix:
- Install/verify `gcc`, then rerun:

```bash
./scripts/build_musashi_runner.sh
```

### Runtime script exits with status 77

Cause:
- Missing Linux prerequisite (commonly assembler/toolchain).

Fix:
- Install missing tool(s), verify `vasmm68k_mot` is in `PATH`, rerun runtime test.

### Runtime test never reports PASS/FAIL

Cause:
- Test did not emit required MMIO signal.

Fix:
- Ensure test writes PASS or FAIL using the MMIO protocol described below.

## Add a new runtime test (MMIO PASS/FAIL protocol)

The Musashi runner treats MMIO writes as test signals:

- `0x00100004` -> PASS event
- `0x00100000` -> FAIL event
- `0x00100014` -> write one debug byte to stdout (optional)

### 1. Create a new test program

Add a `.has` file under `examples/runtime_musashi/`.

Minimal shape:

```has
code main:
    ; Optional test logic here
    asm "move.l #1,$00100004";  ; PASS
    asm "stop #$2700";
```

Use FAIL instead when asserting a failure path:

```has
asm "move.l #1,$00100000";  ; FAIL
```

### 2. Register it in the runtime manifest

Add the new file path to `tests/runtime_musashi_manifest.txt`.

### 3. Run runtime tests

```bash
./scripts/test_runtime_musashi.sh
```

### 4. Optional pytest verification

```bash
python3 -m pytest tests/test_runtime_musashi.py -v
```

Reference examples:

- `examples/runtime_musashi/smoke_mmio_pass.has`
- `examples/runtime_musashi/proc_math_branch_pass.has`

## HAS line breakpoints (hasc --debug)

Compile with `--debug` to emit stable `__has_Ln:` labels and a sidecar
`<out>.hasmap.json` (**format 2**: line → label, plus `globals` / `procs` frame maps).
After Musashi assemble/symbol emit, the IDE maps lines to absolute PCs for gutter
breakpoints and **Step Over (HAS)**, and resolves locals/globals when stopped.

```bash
.venv/bin/python3 -m hasc.cli myprog.has --debug -o build/myprog.s
# also writes build/myprog.hasmap.json
```

RozGEfAC Musashi Run always passes `--debug`. Click the editor gutter for a red
bullet; **F10** steps to the next mapped HAS statement (Shift+F10 = one CPU insn).

### Variables (locals / globals)

When the Musashi session stops, the CPU Debug **Variables** tab shows:

- **Globals** — labeled data/bss symbols (address from `.symbols.json`, value via `mem_read`)
- **Params / locals** — for the current procedure (largest proc symbol ≤ PC): frame slots
  at `frame_reg + offset` (`a4`/`a6`), stack params at `a6 + offset`, native register params from regs

v1 limits: read-only scalars/pointers; structs/arrays as raw hex; no watches/writes;
soft-inline `__inl*` slots are omitted. No runner protocol change — decode uses existing
`regs` + `mem_read`.

## Interactive debug daemon

The same runner binary supports a JSON-lines debug session (Linux):

```bash
./scripts/build_musashi_sandbox.sh examples/runtime_musashi/proc_math_branch_pass.has /tmp/ms
./build/has-musashi-runner /tmp/ms/proc_math_branch_pass.bin \
  --debug --symbols /tmp/ms/proc_math_branch_pass.symbols.json
```

Then send one JSON object per stdin line, for example:

```json
{"id":1,"cmd":"status"}
{"id":2,"cmd":"break_add","label":"run_test"}
{"id":3,"cmd":"continue"}
{"id":4,"cmd":"step"}
{"id":5,"cmd":"disasm","count":8}
{"id":6,"cmd":"mem_read","addr":65536,"length":32}
{"id":7,"cmd":"quit"}
```

Commands: `status` / `regs_get`, `step`, `continue`, `break_add` / `break_remove` / `break_list`,
`mem_read` / `mem_write`, `disasm`, `symbols` / `symbols_load`, `regs_set`, `reset`, `quit`.

RozGEfAC: **Run → Run in Musashi…** (Ctrl+F5) opens the **CPU Debug** dock over the current `.has` tab.

## Symbol maps

`scripts/emit_musashi_symbols.py` reads a `vasm -L` listing and writes
`<name>.symbols.json` with absolute addresses (`load` + section offset).
`scripts/build_musashi_sandbox.sh` and `scripts/test_runtime_musashi.sh` emit these maps
next to the flat `.bin`.

## Related documents

- Technical overview: `docs/MUSASHI_RUNTIME_TESTING.md`