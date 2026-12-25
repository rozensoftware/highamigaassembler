# RozGEfAC

**Rozen's Game Environment for Amiga Computers** — the integrated desktop
environment for [HAS](../README.md) developers. It brings source and assembly
editing, project and asset management, builds, and CPU debugging into one
plugin-hosted workspace, with Linux emulator launching as an additional
workflow. HAS remains usable independently from the command line. Linux is the
current development platform; the same PySide6 codebase is intended to run on
Windows later.

## Features (through step 4)

- Themed dock host + plugins (Welcome, Project, Properties, HAS editor, **68000 Assembly** editor, Build Log, **Terminal**, CPU Debug)
- **Terminal** — interactive host shell beside Build Log (Linux: `bash`; Windows `cmd.exe` later). Starts in the project folder; opening or switching a project restarts the shell there. Ctrl+Shift+C / Ctrl+Shift+V copy and paste; **Restart** relaunches the session
- **Project filter** — All (includes `build/` / `.s`) / Sources (`.has`) / Assembly (`.s` only) / Assets
- Asset preview: PNG/JPEG/GIF/BMP/IFF; audio: WAV/MP3/8SVX (MOD stub)
- **HAS toolchain** preferences (source tree vs wheel + lib root)
- **New Project** wizard → `Makefile` + `rozgefac.mk` + `rozgefac_assets.has` + `assets/` + stub `.has`
- **Add / remove assets** → `#import` in managed `rozgefac_assets.has` (no Makefile media rules)
- **Import options UI** — kind-specific controls in Add Asset and the **Properties** dock (Play / Stop / Apply)
- **Build Project** via `make all` (Ctrl+B); **Clean** stays `make clean`. If the Makefile declares extra `.PHONY` targets (`compile`, `assemble`, `link`, `adf`, `help`, `run`, …), **Build → Targets** lists them so one can be built. Compile Current HAS (Ctrl+Shift+B) remains the single-file fallback
- **CPU Debug (Musashi)** — Run → Run in Musashi… (Ctrl+F5): HAS line gutter breakpoints (red bullet), Step Over (F10) / Step Instruction (Shift+F10), continue, regs / **Variables** (locals+globals) / memory / disasm on a virtual 68000/68020 (no Amiga chipset; uses `hasc --debug` hasmap format 2)
- **Run in Emulator** (Linux) — Run → Run in Emulator (Ctrl+Shift+F5): `make` → bootable ADF → kill-and-relaunch IDE-owned **FS-UAE** or **WinUAE** (prefs); Stop Emulator kills that process
- Save / Save As / New HAS File
- **Assembly (`.s`)** — Mot/vasm syntax colors (mnemonics vs directives, `;` comments, registers); edit and save; open from Project → Assembly filter
- **File → recent projects** — last 5 project directories (full paths) in the IDE conf (`QSettings`); missing dirs are dropped; oldest falls off when full

Not yet: scene/WYSIWYG canvas, Windows packaging, UAE source debugger.

## Quick launch (Linux source checkout)

For the complete setup steps, including optional build, debugger, and emulator tools, see the
[RozGEfAC installation guide](../docs/ROZGEFAC_INSTALLATION.md). From the repository root, after
installing the IDE dependencies:

```bash
.venv/bin/python -m pip install -e '.[ide]'
.venv/bin/python -m rozgefac
.venv/bin/python -m rozgefac /path/to/project-dir
```

## Preferences

**Edit → Preferences…**

- **General** — Build Log line wrap (off by default → horizontal scroll; toggle also on the Build Log toolbar)
- **Musashi** — runner path (empty → `<has_root>/build/has-musashi-runner`), CPU (`68000`/`68020`), cycle budget
- **Emulator** — backend (FS-UAE or WinUAE); Path switches with the backend (empty → discover `fs-uae` / `winuae` on `PATH`); Kickstart ROM (required), Amiga model (default A600), keyboard joystick (cursors + Right Ctrl/Alt fire, on by default), optional extra CLI args
- **HAS Toolchain** — compiler mode and paths:

| Mode | Compiler | Libs / tools |
|------|----------|----------------|
| Source tree | `PYTHONPATH=<HAS_ROOT>` + `python -m hasc.cli` | `<HAS_ROOT>/lib`, `<HAS_ROOT>/tools` |
| Wheel | `hasc` from the selected Python env | HAS root (or overrides) must still provide `lib/` on disk |

## Makefile + assets policy

- User **`Makefile`**: yours to edit; template `include`s `rozgefac.mk` and depends on `rozgefac_assets.has` + `assets/*`.
- **`rozgefac.mk`**: IDE-owned toolchain/libs fragment.
- **`rozgefac_assets.has`**: IDE-owned `#import` list. Main source must `#include "rozgefac_assets.has";`.
- **Add Asset…**: copy into `assets/` if needed, then `#import` (already under `assets/` → link only). Kind-specific options form; atlas lists TexturePacker frame names to multi-select (`sprites=`).
- **Remove Asset…**: **Unlink only** (drop `#import`) or **Unlink and delete file**.
- **Properties** dock: preview, Play / Stop / Apply for ★-linked import options.

Linked files show a ★ in the **Project** tree.

## New Project

```text
mygame/
  mygame.rozproj
  Makefile
  rozgefac.mk
  rozgefac_assets.has
  assets/
  main.has          # includes rozgefac_assets.has
```

## Layout

```text
rozgefac/
  core/
  ui/             # toolchain, new-project, add/remove asset dialogs
  services/       # assets, audio, has_build, toolchain, rozgefac_mk, makefile_targets, asset_registry, musashi_debug, terminal_session
  plugins/
  themes/
  templates/
```

## CPU Debug (Musashi sandbox)

Linux-only host CPU emulator (pinned Musashi). Build the runner once:

```bash
./scripts/build_musashi_runner.sh
```

In the IDE: open a `.has` file → click the gutter for red-bullet breakpoints →
**Run → Run in Musashi…**. The **CPU Debug** dock drives HAS Step Over (F10),
instruction step (Shift+F10), continue, registers, **Variables**, memory, and disassembly.
Sandbox builds use `hasc --debug` (format-2 `.hasmap.json` with line labels + frame maps).
Variables refresh on each stop (frame/stack/reg locals and labeled globals via `mem_read`).
This validates codegen/ABI on a virtual CPU; it does **not** emulate copper/blitter/Paula.

## Terminal

The **Terminal** dock sits to the right of **Build Log**. It runs the host
interactive shell (`bash` on Linux; `cmd.exe` is reserved for a later Windows
port). The session starts in the open project folder, or in the IDE process
directory when no project is open. Opening or switching a project restarts
the shell in the new project root. Use **Restart** if the shell exits.
Copy and paste with Ctrl+Shift+C and Ctrl+Shift+V so Ctrl+C still interrupts
the running command.

## Run in Emulator (Linux)

1. Edit → Preferences → **Emulator**: choose **FS-UAE** or **WinUAE** (Path updates to the saved or system binary), set Kickstart ROM, and override Path only if needed.
2. Open a project (or a `.has` tab) → **Run → Run in Emulator** (Ctrl+Shift+F5).
3. Project path: `make all` → `create_bootable_adf` → `build/<stem>.adf` → launch.
4. Re-run **kills** the previous IDE-owned emulator process and starts a new one (no floppy hot-swap).
5. **Run → Stop Emulator** terminates that process only.

WinUAE uses a generated `*.rozgefac.uae` beside the ADF (`use_gui=no`, Kickstart, DF0, model preset). With **Keyboard joystick** enabled (default): FS-UAE `joystick_port_1=keyboard`, WinUAE `joyport1=kbd2` (cursors; Right Ctrl/Alt = fire). Musashi remains the HAS line debugger.

