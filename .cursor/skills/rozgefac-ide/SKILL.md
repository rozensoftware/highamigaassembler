---
name: rozgefac-ide
description: >-
  RozGEfAC IDE shell under rozgefac/ (PySide6 plugin host for HAS). Use when
  editing RozGEfAC core, plugins, themes, asset/audio preview, HostAPI,
  toolchain, New Project wizard, rozgefac.mk, rozgefac_assets.has, asset
  add/remove, or running python -m rozgefac. Use when the user runs /rozgefac-ide.
---

# RozGEfAC IDE

## Boundaries

- **IDE** = Qt host in `rozgefac/`.
- **HAS** = `hasc/`, `lib/`, `tools/`.
- **Engine** (future) = do not bake into Qt core.
- Keep `guicreator/` standalone until rehosted as a plugin.

## Stack

- `pip install -e '.[ide]'` then `.venv/bin/python3 -m rozgefac`
- Details: [rozgefac/README.md](../../../rozgefac/README.md)

## Toolchain + build

- Never rewrite user `Makefile`. Regenerate only `rozgefac.mk`.
- New-project `VASM_FLAGS` include `-I$(BUILD_DIR)` and `-I$(BUILD_DIR)/gen` so atlas masters can `INCLUDE` sibling generated `.s` files.
- New Project locks one screen mode in `*.rozproj` (`320x256x32` or `640x256x16`). `rozgefac.mk` `VASM_FLAGS` then define the unused `graphics.s` buffers: lores uses `DISABLE_640x256`, `DISABLE_HAM`, and `DISABLE_DUALPF`; hires uses `DISABLE_320x256`, `DISABLE_HAM`, and `DISABLE_DUALPF`. The Screen editor and Add Screen keep that mode. A mixed older project keeps both playfield buffers. Stock library objects depend on `rozgefac.mk`; an older Makefile needs `make clean` once after those flags appear.
- **File → Project Properties** sets the open project's main HAS file and linked libraries, then writes `*.rozproj` and regenerates `rozgefac.mk`. Preferences do not change project libs.
- Primary build: `make` via `HasBuildService`. **Build Project** = `make all`; **Clean** = `make clean`. Extra `.PHONY` targets from the project `Makefile` appear under **Build → Targets** (`services/makefile_targets.py`); hidden when only `all`/`clean` exist.
- IDE UI prefs: `services/ide_settings.py` (`build_log/word_wrap`; default off = horizontal scroll). Edit → Preferences → General; Build Log toolbar checkbox.
- Project editor settings: opening a project writes `rozgefac-ide.json` (`services/project_ide_settings.py`) with Preferences (General / Musashi / Emulator); reopening restores them. Machine QSettings stay the no-project fallback.
- View windows: enabled/disabled docks are one global layout in QSettings `view/windows/<dock_id>`; restored after plugins load; saved on toggle and close.
- Recent projects: QSettings `recent/projects` (max 5 full roots); File menu after Open File; opening a project inserts that path if missing; pytest temp folders are dropped from the real IDE conf.

## Assets (build wiring)

- Managed file: `rozgefac_assets.has` (`services/asset_registry.py`).
- Files live under `assets/`; `#import` lines only — no Makefile media rules.
- Add/Remove: `ui/add_asset_dialog.py`, `ui/remove_asset_dialog.py`; Project dock + Edit menu. Single Add copies into `assets/` if needed then `#import`. Kind **Screen** configures and writes `assets/<name>.scr` plus a missing companion `assets/<name>.has` (`ui/new_screen_dialog.py`); screens are not `#import` entries. Kind **Scrolling screen** writes `assets/<name>.sscr` plus a missing companion `.has` (`ui/new_sscr_dialog.py`); scrolling screens are not `#import` entries. Kind **Animation** writes `assets/<name>.anim` (`ui/new_anim_dialog.py`); animations are not `#import` entries.
- Kind options UI: `ui/import_options_form.py` (Add dialog + Properties dock Apply). The form loads compiler aliases and Apply writes canonical names (`tile_w`, `mode=hires`, `index_size=b`). Clearing an optional field drops that option; unchecking atlas `shared_palette` writes `shared_palette=no`. Bob, atlas, and tileset forms include `palette=`; new imports default to `palette=game`. Tileset accepts a PNG grid or TexturePacker XML plus `atlas_png=`. Atlas: checklist of XML frame names (`sprites=` when a subset is imported) via `services/atlas_xml.py`; checking or unchecking frames in Properties rewrites the `#import` and refreshes the **BOBs** dock. Atlas Properties option changes, including `add_word`, also rewrite the `#import` when the control changes, so selecting the atlas again restores the saved tick. Project **Refresh** reloads the checklist from `rozgefac_assets.has`. Add Asset copies companion PNG (`imagePath`) with an atlas or tileset XML. A `.xml` guesses Kind atlas; choose Kind tileset for a tile sheet.
- Docks: `project` (tree Add/Remove + All/Sources/Assembly/Assets filter; Sources lists `.has`, `.scr`, `.sscr`, and `.anim`; All and Assembly include `build/*.s`), `properties` (preview + Play/Stop/Apply); selection via `services/selection.py`. Bottom row: `build_log` left, `terminal` right (`MainWindow.arrange_bottom_row`); `search_results` is tabbed with Build Log.
- Find: **Edit → Find…** (Ctrl+F) copies a text-editor selection into `ui/find_dialog.py`. Unchecked project-wide box searches the open editor; checked searches `.has` `.s` `.md` `.txt` `.json` `.toml` `.mk` and `Makefile` via `services/find.py` (dirty open buffers in memory). **Find** starts at the beginning; **Next**/F3 continues and wraps. **Search Results** (`search_results`) lists every match; click opens the file and selects the phrase. F3 stays with Terminal while the terminal is focused. Plugin: `builtin_search`.
- `.scr` documents open in `builtin_scr_editor`. `.sscr` documents open in `builtin_sscr_editor`. `.anim` documents open in `builtin_anim_editor`. Double-click a `.scr` or `.sscr` in the Project tree to open it. A `.sscr` map is 1 to 4 screens wide and high, with scroll speed 1 to 8. The canvas is the full map and shows a one-screen camera rectangle. **Add Asset…** Kind **Scrolling screen** writes `assets/<name>.sscr`. The stock Makefile exports `*.sscr` and `assets/*.sscr`, compiles `sscr_runtime.has`, and links `tilemap`, `blitter`, and the BOB stack when a `.sscr` exists. Companion `action` calls `SscrScrollLeft` / `Right` / `Up` / `Down` or `SscrCenterOn`; those calls only move the camera, and `scr_<name>_animate` presents. See `docs/SSCR_FILE.md`. A background picture is converted to the screen mode on a canvas of that resolution: a smaller picture keeps its size and is centered, and a larger picture is scaled down to fit. Double-click the companion `<name>.has` to edit `init` / `action` / `destroy`. Create screens with **Add Asset…** Kind **Screen**. Create clips with Kind **Animation**. The Animation editor builds a frame strip from linked `#import bob` PNGs and atlas frames, with delay, Loop / One shot, and a 50 Hz preview. The **BOBs** dock (`bob_browser`) always lists **Empty** first, then linked bob assets, imported atlas frames, and saved `.anim` clips; drag or click-place them on the Screen editor, then left-click to select and move, delete, or right-click a BOB or animation to edit Name / Visible / Priority / Opaque / Spot, or an Empty to edit Name / Active / X / Y / W / H. Empty defaults to 32x32. A selected Empty shows resize handles. Spot is the rendering origin (`tl`, corners, `center`, or a mouse pixel); `X`,`Y` are that origin. The Screen editor tile picker draws the tileset as a packed sheet with no gaps between tiles. The Screen editor selects one tile, one placed object, or nothing, and paints a tile only while a tile or erase is selected. Placed animations play on the Screen editor canvas at 50 Hz. Uncheck **Show Animation** in the Screen panel to stop that playback while editing. Format 3 stores `BOB` / `ANIM` / `EMPTY` instances and `DOUBLEBUFFER`. Saving Empty placement writes FORMAT 3 even when the screen has no BOB. Linking `screen_runtime.has` needs `tilemap`, because the runtime stamps maze cells with `BlitTile`. New-project Makefiles export `*.scr`, `*.sscr`, `assets/*.scr`, and `assets/*.sscr`, write a missing companion HAS, generate `screen_dispatch.has` and `bob_catalog.has`, compile `screen_main.has`, `screen_runtime.has`, and `bob_manager.has`, add `tilemap.o` when any of those files exist, add `bob.o`, `bob_animation.o`, and `bob_manager` when a `.scr` places a BOB or ANIM, and compile `empty_manager.has` and link `str.s` when a `.scr` places an `EMPTY`. An Empty-only screen does not need `bob`. Format 3 show registers placed names with the BOB manager and `EmptyRegister` after `EmptyMgrReset`; placed animations auto-play through generated `scr_<name>_animate` after companion `action` stays; each tick restores the previous BOB rectangles from a captured backdrop instead of repainting the whole playfield. Companion `action` can `BobFind("player")`, `BobMove`, `EmptyFind("door")`, `EmptyHit`, and `EmptySetActive`. `main.has` keeps TakeSystem, HeapInit, the VBlank loop, and ReleaseSystem. See `docs/SCREEN_FILE.md`.
- Delete modes: unlink only, or unlink + delete from disk.
- Main `.has` must `#include "rozgefac_assets.has";` (wizard template does).

## Extension rules

1. New UI → plugins under `rozgefac/plugins/`.
2. HostAPI `register_panel` / `register_editor` / `register_action`.
3. Decode via `services/assets.py` / `audio.py`; registry via `asset_registry.py`.
4. Themes: `themes/<name>/` tokens + QSS. Packs: `rozgefac-dark` (default) and `grey-white`. Switch with **Tools → Theme** or `--theme grey-white`.
5. Build only through `HasBuildService`.

## CPU Debug (Musashi)

- Service: `services/musashi_debug.py` (`DebugSessionService`, id `debug`) — builds flat `.bin`+symbols+hasmap (`hasc --debug`), spawns `has-musashi-runner --debug`; `plan_variables` / `refresh_variables` decode locals/globals on stop.
- Plugin: `plugins/builtin_cpu_debug/` — **CPU Debug** dock (Registers / **Variables** / Memory / Disasm / Breakpoints) + **Run** menu (Ctrl+F5 / F5 / F10 Step Over / Shift+F10 insn).
- HAS editor gutter: red-bullet line breakpoints; syncs to session via `line_to_pc` from `.hasmap.json` + `.symbols.json`.
- Prefs: Edit → Preferences → Musashi (runner path, CPU, cycle budget).
- Toolchain: `scripts/build_musashi_runner.sh`, `scripts/build_musashi_sandbox.sh`, `scripts/emit_musashi_symbols.py`; compiler `hasc --debug` → `__has_Ln` + format-2 `.hasmap.json` (`entries` + `globals` + `procs` frame map).
- Variables v1: read-only scalars/pointers; structs/arrays as hex; no watches/writes.
- Sandbox only (no chipset). See `docs/MUSASHI_USER_GUIDE.md`.

## Emulator (Linux launcher: FS-UAE / WinUAE)

- Service: `services/emulator_launch.py` (`EmulatorLaunchService`, id `emulator`).
- Prefs → Emulator: `backend` (`fs-uae`|`winuae`); one Path field switches with backend (empty → `PATH` discover); Kickstart (required, retail `$F80000` ROM), model (default A600), Chip / Slow / Fast RAM (A600 default 2 MB Chip), extra args. Changing the model sets Chip RAM to that model's default size. Launch passes the RAM to FS-UAE (`--chip_memory` / `--slow_memory` / `--fast_memory`, KiB) and WinUAE (`chipmem_size` / `bogomem_size` / `fastmem_size`). ReCode ROMs that reset at `$200000` are rejected. With a project open these values live in `rozgefac-ide.json`.
- Plugin: `builtin_emulator` — Run → Run in Emulator (Ctrl+Shift+F5) / Stop Emulator.
- Flow: project `make all` → `create_bootable_adf` → kill prior IDE emulator → launch; no project → `hasc --adf` on current `.has`.
- Re-run = kill-and-relaunch (no floppy hot-swap). WinUAE: write `*.rozgefac.uae` beside ADF, `winuae -f …`.

## Terminal

- Service: `services/terminal_session.py` (`default_shell`, `terminal_cwd`, Linux PTY `TerminalSession`).
- Plugin: `builtin_terminal` — **Terminal** dock (`terminal`, bottom) split to the right of Build Log.
- Linux shell: `/bin/bash -i` on a PTY, `TERM=xterm-256color`. Start cwd is the project root; `project_changed` restarts only when the root path changes.
- Windows ConPTY is not implemented yet (`cmd.exe` is selected for later).

## Builtin plugins

| Id | Role |
|----|------|
| `builtin_welcome` | Welcome dock |
| `builtin_asset_browser` | Project tree + Properties docks (add/remove, Play/Stop/Apply) |
| `builtin_has_editor` | `.has` editor + compile-current |
| `builtin_scr_editor` | `.scr` Screen editor: locked project mode, color-register background or image, lores PNG or TexturePacker XML tileset maze shown as a packed sheet, shared `palette=game` preview, BOB, ANIM, and Empty placement with Spot origin for BOBs, Empty rectangles that move and scale, one selected tile or object or nothing, placed clips play on the canvas, **Show Animation** stops that playback, **First screen** marks the startup screen and clears that tick on every other `.scr` and `.sscr` |
| `builtin_sscr_editor` | `.sscr` Scrolling screen editor: map size 1 to 4 by 1 to 4, scroll speed 1 to 8, packed tileset, inferred show palette for the backdrop and color-register swatches, BOB/ANIM/Empty placement in map coordinates, full-map canvas with a one-screen camera rectangle, **First screen** uses the same exclusive startup tick |
| `builtin_bob_browser` | **BOBs** dock: Empty first, then linked bob, atlas-frame, and `.anim` prefabs for the Screen editor |
| `builtin_anim_editor` | `.anim` Animation editor: frame strip, delay, loop/once, 50 Hz preview |
| `builtin_asm_editor` | `.s` Mot/vasm editor (no BP gutter); colors from VS Code asm rules |
| `builtin_build_log` | Make/hasc output |
| `builtin_terminal` | Interactive host shell beside Build Log (Linux bash PTY; project cwd) |
| `builtin_search` | Find (Ctrl+F / F3) and **Search Results** dock |
| `builtin_cpu_debug` | Musashi CPU Debug dock + Run menu |
| `builtin_emulator` | FS-UAE / WinUAE Run / Stop |
