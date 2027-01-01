# RozGEfAC

**Rozen's Game Environment for Amiga Computers** — the integrated desktop
environment for [HAS](../README.md) developers. It brings source and assembly
editing, project and asset management, builds, and CPU debugging into one
plugin-hosted workspace, with Linux emulator launching as an additional
workflow. HAS remains usable independently from the command line. Linux is the
current development platform; the same PySide6 codebase is intended to run on
Windows later.

![RozGEfAC Screen editor with the tilemap canvas, BOBs dock, and asset properties](editorscreenshot.png)

## Features (through step 4)

- Themed dock host + plugins (Welcome, Project, Properties, HAS editor, **Screen** editor, **Scrolling screen** editor, **Animation** editor, **BOBs**, **68000 Assembly** editor, Build Log, **Terminal**, **Search Results**, CPU Debug). **Tools → Theme** switches `rozgefac-dark` (default) and `grey-white`. Launch with `--theme grey-white` for the light pack
- **Find** — **Edit → Find…** (Ctrl+F) in a text editor. A selected phrase is copied into the dialog. Unchecked **Search in all text files in the project** searches only the open editor; checked searches `.has`, `.s`, `.md`, `.txt`, `.json`, `.toml`, `.mk`, and `Makefile` (open dirty buffers are searched in memory). **Find** starts at the beginning; **Next** or **F3** continues and wraps. Matches are selected in the editor. The bottom **Search Results** dock lists every hit; click a row to open that file and select the phrase. F3 is left to the Terminal when the terminal has focus
- **Terminal** — interactive host shell beside Build Log (Linux: `bash`; Windows `cmd.exe` later). Starts in the project folder; opening or switching a project restarts the shell there. Ctrl+Shift+C / Ctrl+Shift+V copy and paste; **Restart** relaunches the session
- **Project filter** — All (includes `build/` / `.s`) / Sources (`.has`, `.scr`, `.sscr`, and `.anim`) / Assembly (`.s` only) / Assets
- **Screen editor** — double-click a `.scr` in the Project tree to edit the background of the locked project screen mode, load a 16 or 32 pixel PNG/IFF or TexturePacker XML tileset shown as a packed sheet with no gaps between tiles, paint a lores maze, and place BOBs, animations, and Empty rectangles. When that tileset is imported with `palette=game`, the preview uses the merged BOB and tile palette. The editor selects one tile, one placed BOB, animation, or Empty, or nothing, and shows **Selected:**…. A canvas click paints only while a tile or erase is selected. Placed animations play on the canvas at 50 Hz. Uncheck **Show Animation** in the Screen panel to stop that playback while editing. A color background selects a color-register index (`COLOR 0`..`COLOR 31` lores, `COLOR 0`..`COLOR 15` hires). A background picture is converted to the screen mode on a canvas of that resolution: a smaller picture keeps its size and is centered, and a larger picture is scaled down to fit. **Add Asset…** Kind **Screen** configures a new `assets/<name>.scr` (project mode, background, optional tileset) and writes `assets/<name>.has` with `init` / `action` / `destroy` if that companion is missing. Double-click the companion `.has` to edit screen logic. Hires screens keep mode and background only, and can still hold BOBs and Empty rectangles. **Double buffered** chooses whether init paints the placed objects into both chip buffers. **First screen** marks the screen shown when the game starts. Only one `.scr` or `.sscr` can have that tick; checking it clears the other screens. Saving Empty placement writes FORMAT 3 even when the screen has no BOB.
- **Scrolling screen editor** — double-click a `.sscr` to paint a 1 to 4 by 1 to 4 screen tile map, set scroll speed 1 to 8, and place BOBs, animations, and Empty rectangles in map coordinates. The canvas is the full map, with a one-screen camera rectangle. **First screen** uses the same exclusive start tick as the Screen editor. The color-register list and backdrop use the palette the generated show loads, so `COLOR 0` matches the Amiga background. **Add Asset…** Kind **Scrolling screen** writes `assets/<name>.sscr` and a missing companion `.has`. See [docs/SSCR_FILE.md](../docs/SSCR_FILE.md).
- **Animation editor** — **Add Asset…** Kind **Animation** writes `assets/<name>.anim` and opens it. Drag linked BOBs or atlas frames onto the strip, or click a prefab in the **BOBs** dock and then **Add frame**. Set delay and Loop / One shot, then Play to preview at 50 Hz. Animations are not `#import` entries.
- **BOBs** dock — always lists **Empty** first, then linked `#import bob` assets, atlas frames, and saved `.anim` clips. Drag a prefab onto the Screen editor, or click the prefab and then click the canvas. Left-click a placed object to select and move it. A selected Empty shows resize handles. Right-click a placed BOB or animation to edit Name, Visible, Priority, Opaque, and Spot. Right-click an Empty to edit Name, Active, X, Y, W, and H. Spot is the rendering origin: corners, center, or a pixel on the preview. `X`,`Y` are that origin. Name must stay a unique HAS identifier on that screen. Delete removes the selected object. Checking or unchecking atlas frames in **Properties** updates the atlas `#import` and this list. The Animation editor rejects Empty as a clip frame. The Amiga program never draws Empty rectangles.
- Asset preview: PNG/JPEG/GIF/BMP/IFF; audio: WAV/MP3/8SVX (MOD stub)
- **HAS toolchain** preferences (source tree vs wheel + lib root)
- **Project editor settings** — opening a project writes `rozgefac-ide.json` in the project folder with Preferences (General / Musashi / Emulator); reopening the project restores them
- **View windows** — enabled/disabled docks are one global layout in the IDE conf (`QSettings`); hiding Terminal or Welcome is remembered for the IDE, not per project
- **New Project** wizard → `Makefile` + `rozgefac.mk` + `rozgefac_assets.has` + `assets/` + `main.has` + `screen_main.has`. The wizard locks one screen mode, `320x256x32` or `640x256x16`. A different playfield needs a new project.
- **Add / remove assets** → `#import` in managed `rozgefac_assets.has` (no Makefile media rules)
- **Import options UI** — kind-specific controls in Add Asset and the **Properties** dock (Play / Stop / Apply)
- **Build Project** via `make all` (Ctrl+B); **Clean** stays `make clean`. If the Makefile declares extra `.PHONY` targets (`compile`, `assemble`, `link`, `adf`, `help`, `run`, …), **Build → Targets** lists them so one can be built. Compile Current HAS (Ctrl+Shift+B) remains the single-file fallback
- **CPU Debug (Musashi)** — Run → Run in Musashi… (Ctrl+F5): HAS line gutter breakpoints (red bullet), Step Over (F10) / Step Instruction (Shift+F10), continue, regs / **Variables** (locals+globals) / memory / disasm on a virtual 68000/68020 (no Amiga chipset; uses `hasc --debug` hasmap format 2)
- **Run in Emulator** (Linux) — Run → Run in Emulator (Ctrl+Shift+F5): `make` → bootable ADF → kill-and-relaunch IDE-owned **FS-UAE** or **WinUAE** (prefs); Stop Emulator kills that process
- Save / Save As / New HAS File
- **Assembly (`.s`)** — Mot/vasm syntax colors (mnemonics vs directives, `;` comments, registers); edit and save; open from Project → Assembly filter
- **File → recent projects** — last 5 project directories (full paths) in the IDE conf (`QSettings`). Opening a project inserts that path at the front if it is not already listed. Missing dirs are dropped; oldest falls off when full. Test temp folders are not kept in the menu

Not yet: hardware sprite placement, Windows packaging, UAE source debugger.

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
- **Emulator** — backend (FS-UAE or WinUAE); Path switches with the backend (empty → discover `fs-uae` / `winuae` on `PATH`); retail Kickstart ROM mapped at `$F80000` (required), Amiga model (default A600), Chip / Slow / Fast RAM (A600 default 2 MB Chip), keyboard joystick (cursors + Right Ctrl/Alt fire, on by default), optional extra CLI args
- **HAS Toolchain** — compiler mode and paths:

With a project open, Preferences (General / Musashi / Emulator) are saved to `rozgefac-ide.json` in that project folder and restored the next time the project opens. The machine-wide IDE conf remains the fallback when no project is open. **View** window on/off flags stay in that IDE conf as one layout for every project.

| Mode | Compiler | Libs / tools |
|------|----------|----------------|
| Source tree | `PYTHONPATH=<HAS_ROOT>` + `python -m hasc.cli` | `<HAS_ROOT>/lib`, `<HAS_ROOT>/tools` |
| Wheel | `hasc` from the selected Python env | HAS root (or overrides) must still provide `lib/` on disk |

## Makefile + assets policy

- User **`Makefile`**: yours to edit; template `include`s `rozgefac.mk` and depends on `rozgefac_assets.has` + `assets/*`. A new-project Makefile also exports `*.scr`, `*.sscr`, `assets/*.scr`, and `assets/*.sscr`, writes a missing companion `<name>.has`, generates `screen_dispatch.has`, compiles `screen_main.has` and `screen_runtime.has`, and links those objects. The stock Makefile links `tilemap` whenever the project has a `.scr` or `.sscr`. A `.sscr` also compiles `sscr_runtime.has` and links `blitter` and the BOB stack. It links `bob` and `bob_animation`, compiles `runtime/bob_manager.has`, and generates `bob_catalog.has` when a `.scr` places a BOB or ANIM. It compiles `runtime/empty_manager.has` and links `str.s` when a `.scr` places an `EMPTY`. An Empty-only screen does not need `bob`. Generated screen HAS rebuilds when a `.anim` clip changes. New-project `main.has` calls `HeapInit()` after `TakeSystem()`. Check `tilemap` in the New Project library list when you plan a format 2 maze, and check `bob` when you place BOBs or animations if that Makefile does not add `bob.o` itself. Existing projects keep their own Makefile; add `HeapInit()` after `TakeSystem()` if `main.has` predates format 3, add the same `ANIM` / `bob_animation.s` rules if that Makefile only treats `BOB` lines, and add `empty_manager` / `str` compile and link rules when a `.scr` places an `EMPTY`.
- **`rozgefac.mk`**: IDE-owned toolchain/libs fragment, plus `SCR_EXPORT`, `SSCR_EXPORT`, `SCREEN_RUNTIME`, `SSCR_RUNTIME`, `BOB_MANAGER`, and `EMPTY_MANAGER`. `VASM_FLAGS` includes `-I$(BUILD_DIR)` and `-I$(BUILD_DIR)/gen` so generated `#import` fragments assemble. It also defines the unused `graphics.s` modes: a `320x256x32` project gets `-D DISABLE_640x256=1 -D DISABLE_HAM=1 -D DISABLE_DUALPF=1`, and a `640x256x16` project gets `-D DISABLE_320x256=1 -D DISABLE_HAM=1 -D DISABLE_DUALPF=1`.
- **Project Properties**: File → Project Properties sets the main HAS file and which libraries the open project links. The screen mode is shown read-only. Saving writes `*.rozproj` and regenerates `rozgefac.mk`. Check `bob` and `heap` when screens place BOBs. Preferences do not change the project library list. Opening an older project whose Makefile does not rebuild library objects when `rozgefac.mk` changes needs `make clean` once so `graphics.o` picks up the new flags.
- **`rozgefac_assets.has`**: IDE-owned `#import` list. Main source must `#include "rozgefac_assets.has";`.
- **Add Asset…**: copy into `assets/` if needed, then `#import` (already under `assets/` → link only). Kind **Screen** writes `assets/<name>.scr` from mode/background/tileset fields, writes `assets/<name>.has` if missing, and does not add a `#import`. Kind **Scrolling screen** writes `assets/<name>.sscr` with map size, scroll speed, and a required tileset, plus a missing companion `.has`. A screen tileset may be a PNG/IFF grid or a TexturePacker XML; the companion sheet PNG is copied with the XML. Kind **Animation** writes `assets/<name>.anim` and does not add a `#import`. Other kinds use the kind-specific options form; atlas lists TexturePacker frame names to check for import (`sprites=` when a subset is selected). A TexturePacker `.xml` guesses Kind **atlas**; choose Kind **tileset** for a tile sheet. New bob, atlas, and tileset imports default to `palette=game`.
- **Remove Asset…**: **Unlink only** (drop `#import`) or **Unlink and delete file**.
- **Properties** dock: preview, Play / Stop / Apply for ★-linked import options. The form loads compiler aliases (`tile_width`, `mode=640x256x16`, `index_size=byte`, atlas `sprites=` with `+`) and Apply writes the canonical option names. Clearing a checkbox or optional field removes that option, except atlas `shared_palette`, which writes `shared_palette=no` when unchecked. Atlas frames are a checklist of imported BOBs; unchecking a frame rewrites `sprites=` and refreshes the **BOBs** dock. Atlas option changes in **Properties**, including `add_word`, also write the `#import` when the control changes, so selecting the atlas again shows the saved tick. Project **Refresh** reloads that checklist from `rozgefac_assets.has`. Bob, atlas, and tileset forms include `palette=`; a tileset form also accepts a TexturePacker XML and `atlas_png=`. `palette=` cannot be combined with tileset `match_palette=`, and atlas `palette=` needs `shared_palette`.

Linked files show a ★ in the **Project** tree.

## New Project

```text
mygame/
  mygame.rozproj
  Makefile
  rozgefac.mk
  rozgefac_assets.has
  rozgefac-ide.json  # Preferences (written when the project opens)
  assets/
  main.has          # TakeSystem, HeapInit, VBlank loop, ReleaseSystem
  screen_main.has   # current screen init / action / destroy
```

## Layout

```text
rozgefac/
  core/
  ui/             # toolchain, new-project, project properties, add/remove asset, Find dialogs
  services/       # assets, audio, has_build, find, toolchain, rozgefac_mk, makefile_targets, asset_registry, bob_prefabs, screen_edit, musashi_debug, terminal_session, project_ide_settings, project_screen_mode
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

1. Edit → Preferences → **Emulator**: choose **FS-UAE** or **WinUAE** (Path updates to the saved or system binary), set a retail Kickstart ROM mapped at `$F80000`, pick the Amiga model, and set Chip, Slow, and Fast RAM. Override Path only if needed. A developer ReCode ROM that resets at `$200000` is rejected, because it boots to a green screen.
2. Open a project (or a `.has` tab) → **Run → Run in Emulator** (Ctrl+Shift+F5).
3. Project path: `make all` → `create_bootable_adf` → `build/<stem>.adf` → launch.
4. Re-run **kills** the previous IDE-owned emulator process and starts a new one (no floppy hot-swap).
5. **Run → Stop Emulator** terminates that process only.

WinUAE uses a generated `*.rozgefac.uae` beside the ADF (`use_gui=no`, Kickstart, DF0, model preset, and the chosen Chip / Slow / Fast RAM). FS-UAE receives the same RAM as `--chip_memory`, `--slow_memory`, and `--fast_memory` (sizes in KiB). With **Keyboard joystick** enabled (default): FS-UAE `joystick_port_1=keyboard`, WinUAE `joyport1=kbd2` (cursors; Right Ctrl/Alt = fire). Musashi remains the HAS line debugger.

