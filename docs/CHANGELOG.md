# Changelog

All notable changes to the HAS (High Assembler) project will be documented in this file.

## [Unreleased]

## [1.1] - 2027-01-01

### Added

- **RozGEfAC Grey White theme**: **Tools → Theme → grey-white** or
  `--theme grey-white` uses a light grey chrome with white editors. The
  default remains `rozgefac-dark`.
- **First screen**: each `.scr` and `.sscr` can set `FIRST yes`. The Screen
  editor and Scrolling screen editor show **First screen**. Checking it clears
  the tick on every other screen. The game starts that screen. When no screen
  is marked, the start screen stays the first sorted screen name.
- **RozGEfAC emulator memory**: **Edit → Preferences → Emulator** sets Chip,
  Slow, and Fast RAM. **Run in Emulator** passes those sizes to FS-UAE and
  WinUAE so the started machine matches the chosen memory. The A600 default
  is 2 MB Chip RAM.
- **Scrolling screens**: a `.sscr` map is 1 to 4 screens wide and high in
  `320x256x32` or `640x256x16`. `runtime/sscr_runtime.has` bakes the tiles,
  scrolls 1 to 8 pixels per frame, centers with `SscrCenterOn`, and clamps at
  the map edge. The map stays single-buffered; the visible screen stays
  double-buffered. `BlitTile` stamps mode 1 tiles as well as lores. RozGEfAC
  **Add Asset…** Kind **Scrolling screen** writes `assets/<name>.sscr`. See
  [SSCR_FILE.md](SSCR_FILE.md).
- **Screen Empty prefabs**: the **BOBs** dock always lists **Empty** first.
  Drag or click-place it on a `.scr` screen as a named rectangle. Move, scale,
  and edit Name / Active / X / Y / W / H. FORMAT 3 stores `EMPTY` records.
  Generated show registers them with `runtime/empty_manager.has`. Companion
  code can `EmptyFind`, `EmptyHit`, and `EmptySetActive` by integer id. The
  Amiga program never draws Empty rectangles. An Empty-only screen does not
  need `bob`.
- **Shared BOB and tile palette**: `#import bob`, `#import atlas`, and
  `#import tileset` accept `palette=<name>`. Imports with the same name wait
  until the translation unit is parsed, then build one Amiga palette and
  re-index every member. `#import tileset` also accepts a TexturePacker XML
  whose frames are uniform 16 or 32 pixel tiles in XML order. RozGEfAC writes
  `palette=game` on new bob, atlas, and tileset imports. A `.scr` `TILESET`
  may be that XML; the Screen editor paints cropped frames, and a tiled
  screen whose tileset joins `palette=game` loads `&game`.
- **RozGEfAC Find**: **Edit → Find…** (Ctrl+F) searches the open text editor
  or, when **Search in all text files in the project** is checked, project
  text files. A selected phrase is copied into the dialog. **Next** or **F3**
  continues and wraps. The bottom **Search Results** dock lists every match;
  click a row to open that file and select the phrase.

### Fixed

- **BOB edge clip**: a BOB or animation that crosses a screen edge stays
  partly visible. Screen and scrolling-screen paste use `PasteBobClipped`,
  which clips left, right, top, and bottom on `320x256x32` and `640x256x16`.
- **Scrolling screen palette preview**: the Scrolling screen editor fills the
  backdrop from the palette the generated show loads, and the color-register
  list shows those swatches. `COLOR 0` matches the Amiga background instead of
  a stand-in gray.
- **Atlas `add_word` in Properties**: checking `add_word` on a linked atlas
  writes the `#import` immediately. Selecting that atlas again keeps the
  checkbox set. Other atlas option controls in Properties save the same way.
- **Scrolling screen asset paths**: a `.sscr` under `assets/` can name a
  tileset or BOB with either a path beside the document or a project-relative
  path such as `assets/player.png`. The Scrolling screen editor saves BOB and
  ANIM sources relative to the document, so Build Project can export placed
  objects.
- **Centered BOB Spot**: `BobSpotX` uses the visible frame width, not the
  padded blit width. Animation frames of different sizes, including `add_word`
  imports, stay on the same Spot instead of shifting sideways.
- **RozGEfAC File recent projects**: opening a project inserts that directory
  into the File menu list. Pytest temp folders left by IDE tests are dropped,
  so the menu only shows real last-opened project paths.

### Changed

- **Screen editor packed tileset**: the tile picker draws the PNG/IFF grid or
  TexturePacker companion sheet with no gaps between tiles, matching the
  source image layout so connected tile art stays readable.
- **RozGEfAC project screen mode**: New Project locks one playfield,
  `320x256x32` or `640x256x16`. `rozgefac.mk` then defines the unused
  `graphics.s` buffers, including HAM6 and dual playfield. The Screen editor
  and Add Screen keep that mode; a different playfield needs a new project.
  Opening an older project infers the mode from its `.scr` files. A project
  that already mixes both playfields keeps both buffers. An older Makefile
  needs `make clean` once after the regenerated flags so `graphics.o` rebuilds.
- **BOB Spot origin**: a placed Screen editor BOB or animation has a Spot
  (`tl`, corners, `center`, or a mouse pixel). `X`,`Y` are that origin.
  Generated show and `BobPasteVisible` draw with `PasteBobSpot`, which
  offsets the existing `PasteBob` blit. Omitted `SPOT` stays top-left.
- **Screen editor selection**: only one tile, placed BOB or animation, or
  nothing is selected. The editor shows **Selected:**…, and a canvas click
  paints a tile only while a tile or erase is selected.
- **Screen editor plays placed animations**: a dropped `.anim` clip plays on the
  canvas at 50 Hz with the clip delay and Loop / One shot. Frame changes leave
  the `.scr` document clean.
- **Screen runtime fills and picture copies use the blitter**: `FillScreen` and
  `CopyScreen` in `lib/graphics.s` replace the CPU plane loops. Animated
  `.scr` screens capture the clean backdrop once, then each tick restores
  only the previous BOB rectangles and pastes the visible BOBs again, so a
  placed clip can advance at the game tick rate.
- **BOB properties dialog**: clicking a placed BOB or animation opens a dialog
  three times as wide as its content hint.
- **Screen editor BOB properties**: left-click selects or moves a placed BOB or
  animation. Right-click opens the properties dialog.
- **Screen editor Show Animation**: the Screen panel can stop placed-clip
  playback so the canvas stays still while editing.
- **`.scr` color backgrounds use a register index**: `BACKGROUND COLOR` is a
  palette register (`0..31` lores, `0..15` hires), not an RGB4 value. The
  Screen editor and **Add Asset…** Kind **Screen** pick `COLOR n`.
  `ScrShowColor` fills the bitplanes with that index so a tileset or BOB
  palette supplies the visible backdrop.

### Fixed

- **RozGEfAC import option aliases**: Properties and Add Asset load compiler
  aliases such as tileset `tile_width` / `tile_height`, image `mode=640x256x16`,
  tilemap `index_size=byte`, and atlas `sprites=` lists separated by `+`.
  Apply writes the canonical names and keeps the loaded values. Clearing an
  optional field removes that option again.
- **RozGEfAC atlas `shared_palette`**: Properties shows the HAS default when
  the option is omitted. Unchecking it writes `shared_palette=no`, and the
  atlas import uses a palette per frame.
- **RozGEfAC new animation**: **Add Asset…** Kind **Animation** creates the
  named `.anim` even when another animation is selected in the Project tree.
- **RozGEfAC atlas checklist**: unchecking a TexturePacker frame in
  **Properties** updates the import and leaves the editor running.
- **RozGEfAC atlas frame import**: checking or unchecking TexturePacker frames
  updates the atlas `#import` `sprites=` list, the **BOBs** paste list, and the
  Properties checklist after Refresh.

- **BOB manager prefab cap**: `runtime/bob_manager.has` now holds 256 prefab
  slots. A format 3 screen that catalogs more than 64 linked atlas frames no
  longer fails `BobCatalogRegister()` and returns to DOS during `ScreenStart()`.

- **RozGEfAC atlas builds**: new-project `rozgefac.mk` puts `build/` and
  `build/gen` on the vasm include path, so atlas masters can `INCLUDE` sibling
  generated fragments. A frame named `tile_palette` no longer collides with the
  convenience palette alias of a sibling frame named `tile`.

### Added

- **RozGEfAC project editor settings**: opening a project writes
  `rozgefac-ide.json` in the project folder with Preferences (Build Log wrap,
  Musashi, Emulator). Reopening the project restores those values. The
  machine-wide IDE conf stays the fallback when no project is open.
- **RozGEfAC View windows**: enabled/disabled docks are stored once in the
  IDE conf (`QSettings`) and restored on startup. Switching projects keeps
  the same window layout.

- **RozGEfAC animation editor**: **Add Asset…** Kind **Animation** writes
  `assets/<name>.anim`. The Animation editor builds a clip from linked
  `#import bob` PNGs and TexturePacker atlas frames, with delay, Loop / One
  shot, and a 50 Hz preview. Saved clips appear in the **BOBs** dock.
  Format 3 `.scr` files place them as `ANIM` instances. Show creates and
  plays each clip; after companion `action` stays, generated
  `scr_<name>_animate` ticks, redraws, and swaps. Release calls
  `BobMgrReset()`, which now `DestroyBobAnimation`s animation slots. See
  [Screen files](SCREEN_FILE.md).

- **HAS string literals in expressions**: `"player"` evaluates to a pointer to
  an interned NUL-terminated string, so calls such as `BobFind("player")`
  compile. Data-section strings are unchanged.

- **Named BOB manager**: `runtime/bob_manager.has` maps a unique instance name
  to a runtime id. `BobFind`, `BobMove`, `BobInstantiate`, `BobDestroy`, and
  `BobDrawVisible` sit above `CreateBob` / `PasteBob` / `DestroyBob`. Format 3
  show registers placed names; release calls `BobMgrReset()`. The stock
  Makefile generates `bob_catalog.has` from linked bob and atlas prefabs.
  Screen editor BOB properties make **Name** editable and unique.

- **RozGEfAC Project Properties**: File → Project Properties sets the open
  project's main HAS file and linked libraries after the project is created.
  Saving writes `*.rozproj` and regenerates `rozgefac.mk`. Preferences still
  leave the project library list unchanged.

- **`.scr` screen files**: format 1 documents a `320x256x32` or `640x256x16`
  screen with either a solid `BACKGROUND COLOR` or a full-screen PNG/IFF
  `BACKGROUND IMAGE`. Format 2 adds a `320x256x32` tileset maze (`TILE` 16 or
  32). Format 3 places BOB instances (`BOB` / `PREFAB` / `FROM`) and a
  `DOUBLEBUFFER yes|no` flag. `tools/scr_export.py` (`has-scr-export`) writes
  loopless HAS; `runtime/screen_runtime.has` sets the mode, paints both double
  buffers, and stamps occupied maze cells with `BlitTile`. Format 3 show HAS
  creates each BOB, pastes visible instances by priority, and exports
  `scr_<name>_release`. Each `.scr` has a user-owned companion `<name>.has`
  with `scr_<name>_init`, `scr_<name>_action`, and `scr_<name>_destroy`.
  `screen_main.has` owns the current screen; `main.has` owns `TakeSystem`,
  `HeapInit`, the frame loop, and `ReleaseSystem`. Preview:
  `examples/screens/` still calls `scr_<name>_show()` directly. RozGEfAC opens
  `.scr` in the Screen editor. Double-click a `.scr` in the Project tree to
  open it. **Add Asset…** Kind **Screen** configures a new `assets/<name>.scr`
  and writes the companion HAS if it is missing. The **BOBs** dock lists linked
  bob and atlas-frame prefabs for placement on the screen. See
  [Screen files](SCREEN_FILE.md).

- **`BlitCopyRect`** (`lib/blitter.s`): synchronous, opaque rectangular
  chip-RAM copy with independent row strides, word alignment, large-transfer
  splitting, and explicit validation/DMA error results. Auto-linked by the CLI
  and `build_example.sh`; no screen-mode or BOB dependency. See
  [Rectangular chip-memory copy](BLIT_COPY_RECT.md).

- **ZX0 v2 decompress + host packer**: `lib/zx0.s` (`Zx0Decompress`, a5-safe)
  wraps vendored `lib/unzx0_68000.s` (Emmanuel Marty; zlib). Auto-link via
  `amiga_toolchain` / `build_example.sh`. Host tool `tools/zx0_packer.py`
  (`has-zx0-packer`) shells out to `zx0` or `salvador`; optional `--asm` /
  `--embed` / `--chip`. Docs: [ZX0.md](ZX0.md). Smoke:
  `examples/tests/compiler/zx0_smoke.has`.

### Fixed

- **Picture backgrounds use the mode canvas:** `#import image` and the Screen
  editor convert a background to the screen mode on a canvas of that
  resolution. A smaller picture keeps its size and is centered. A larger
  picture is scaled down to fit. Transparent pixels use a black backdrop, so
  the editor preview and the Amiga picture match.

- **RozGEfAC Run in Emulator rejects ReCode Kickstarts:** a 256/512 KiB ROM
  whose reset vector lands at `$200000` is refused before launch. Those
  developer images boot to a green screen when loaded as a normal Kickstart.
  Use a retail ROM mapped at `$F80000`.

- **Unsupported indexing is a hard error:** 3D+ access, rank mismatches,
  scalar locals/globals, and multi-index through a pointer now fail in the
  validator. Codegen no longer emits a silent `move.l #0` for those cases
  (`--no-validate` included). Valid 1D/2D arrays and the BSS `name.l: 1`
  pointer-buffer idiom are unchanged.

- **Named-const dimensions on initialized `data` arrays:** `buf.w[MAX] = …`
  and `tile_id: u16[MAX] = …` now parse as arrays. A one-value typed scalar
  such as `name: i8 = 0xFB` is unchanged.

- **`break` / `continue` outside a loop** are rejected by the validator
  instead of failing late in codegen.

- **`--annotate` / `--debug` after `#include`:** source comments and hasmap
  entries use the original file and line. Format-2 `entries[].line` is kept;
  each entry also records `file`.

- **`--adf` / `create_bootable_adf`:** always `format <vol> ofs` (explicit DOS0)
  + `boot install` (Kick 2+/3.x); post-create verify of DD size, `DOS\x00`
  magic, and bootblock checksum so Workbench never sees NDOS. Optional
  `dos_type` / `boot_style` kwargs; TrackIo ADFs remain intentional NDOS/HAST.

- **Lores clipped BOB edges** (`lib/bob.s`): fractional off-left positions now
  shift the source correctly with descending DMA. Off-right clipping masks
  outgoing shifter carry so cropped pixels cannot wrap into the next plane row.
  Stack ABI and background allocation sizes are unchanged. Pixel-level Musashi
  regressions cover both edges and clipped background round trips.

- **`ReleaseSystem` copper/DMA before INTENA** (`lib/takeover.s`): restore OS
  `COP1LC`/`COPJMP1` and DMA (`$8200` MASTER) before re-enabling INTENA, then
  `Permit`/`Enable`, then `LoadView`+`WaitTOF`×2. Avoids a VERTB window against
  leftover game copper on CLI exit (AGE ordering). `WaitTOF` stays after
  `Enable` so graphics.library VERTB still works — same Abyssal lesson as not
  calling `Disable()` before `WaitTOF` in `TakeSystem`.
- **Keyboard handshake timing** (`lib/keyboard.s`): replace byte-`VHPOSR`
  (HPOS) busy-wait with CIA-A Timer B ~90 µs one-shot. Leaves CIAB Timer B for
  ptplayer (Abyssal audio path).
- **`ScrollHorizontalScreen` docs**: document HRM requirement for
  `DDFSTRT=$0030` + matching modulo when delay ≠ 0; stock `SetGraphicsMode`
  DDF is not enough (`docs/SCROLL_FUNCTION.md`, `lib/graphics.s` notes).

## [1.0] - 2026-11-30

### Added

- **`inline proc` / `inline native proc`**: soft opt-in call-site expansion (no
  `jsr`, args bound into caller frame slots). When every HAS site expands, the
  out-of-line body is omitted; it is kept for `public`, any `jsr` fallback, or
  top-level `asm`. Bodies that are too large (>32 stmts; `MAX_INLINE_STMTS` in
  `hasc/inline_planner.py`), directly recursive, or contain unsafe asm
  (`rts`/`rte`/`unlk`/`jmp`/`jsr`/`bsr`) fall back to a normal call with a
  compile warning. Nested inlining and calls from `native` callers also fall
  back in v1 (inner/`native` site uses `jsr`). Tests: `tests/test_inline_proc.py`,
  Musashi `examples/runtime_musashi/inline_*.has`. See
  [Inline Procedures](DEVELOPERS_GUIDE.md#inline-procedures).

### Fixed

- **`MirrorBobHorizontally` mask + add_word layout** in `lib/bob.s`:
  - `MirrorBobLine` clobbered `d7` (height), so the mask copy was skipped and
    masked `PasteBob` drew heap garbage (Abyssal right-facing fish: blinking
    white lines). Height is reloaded from the dest handle; `MirrorBobLine`
    now preserves `d5-d7`.
  - Full-row reverse moved importer `add_word` trailing zero pad to the
    leading word; `PasteBob` blits from row start, so content vanished. Trailing
    all-zero data+mask chunks are now stripped from the mirror span and cleared
    on the dest (content stays left-aligned).
  - MirrorBob* save/restore `a5` (HeapAlloc scratches CUSTOM).
  - Tests: `bob_mirror_format_test.has` (add_word case),
    `bob_mirror_addword_dualpf_test.has`, static guards in
    `tests/test_bob_scroll_dualpf_api.py`.
- **`--adf` boot block:** generated disks now install the standard 2.x/3.x boot
  block; previously they were formatted without boot code. The image does not
  include Workbench or DOS command files.
- **Legacy `.b`/`.w` array element loads sign-extend:** BSS/data arrays such as
  `brick_vy.w[8]` now emit `ext.l` (or `ext.w`+`ext.l` for bytes) so negative
  velocities reload as negative `int` values, not `65534`/`254`. Typed
  `u8`/`u16`/`UWORD` arrays still zero-extend; legacy **scalar** `.b`/`.w`
  globals are unchanged (still zero-extend). BSS typed arrays
  (`name: i16[8]`, etc.) are supported. Regression:
  `examples/tests/compiler/signed_array_element_load_test.has`. See
  [Arrays](DEVELOPERS_GUIDE.md#arrays) in the developer's guide.
- **`lib/graphics.s` SetColor + `lib/palette_fade.s` HAM6 copper:** both now
  write indices 0..15 into `gfx_copperlist_ham6` (gated with
  `ifnd DISABLE_HAM`), matching `LoadPalette` and the hires address math.
  `gfx_copperlist_ham6` is `XDEF`'d for the fade helper XREF.
- **`lib/palette_fade.s` copper + HAS ABI:** `PaletteFadeInit` /
  `PaletteFadeStep` now use the stack ABI (`link a6`) like `SetColor`.
  Init requires a memory palette pointer (NULL is a no-op / `-1`; never
  reads write-only `COLOR` registers). Each step updates copper palette
  words (SetColor pattern: lores + hires/HAM6/dualpf 0..15 with `DISABLE_*`
  guards) and pokes `COLOR00..31` for immediate visual. Exports
  `gfx_copperlist_lores` / `_hires` / `_ham6` / `_dualpf` from `graphics.s`
  for the XREFs.
- **`lib/input.s` ReadJoystick comments/docs:** clarify the Coppi idiom —
  `move.l JOY0DAT(a5),d0` loads port 1 in the high word and port 2
  (`JOY1DAT`) in the low word; existing low-word masks and fire (`CIAA PRA`
  bit 7) already match port 2. No register change (switching the long read
  to `JOY1DAT` would break callers).
- **`lib/graphics.s` SetColor + DISABLE_*:** palette writes to hires /
  HAM6 / dual-playfield / lores copper lists are gated with `ifnd DISABLE_*`,
  so 2-byte placeholders are not treated as full copper lists.
- **`lib/graphics.s` screen exports:** `gfx_screen1` / `gfx_screen2` are
  `XDEF`'d for external panel/COP2 use.
- **`lib/trackio.s` MFM buffer:** `trackio_encoded` (and decoded companion)
  live in `BSS_C` so disk DMA targets chip RAM.
- **Docs:** `HeapInit` takes no arguments (heap size is assemble-time
  `HEAP_MEMORY`); joystick docs document the JOY0DAT long-read idiom.

### Added

- **Pixel collision library (`lib/collision.s`):** `BuildCollisionPlane`,
  `BobExtractMask1bpp`, `MaskCollidePlane`, `BobCollidePlane` and `BobCollideBob`.
  Build a 1bpp CHIP world plane from solid tilemap tiles, then test BOB masks
  against it with the blitter (A AND B, `BLTZERO`; only channel A is shifted, never B)
  or test two BOBs on the CPU. Returns `1` hit / `0` miss / `-1` error. BOB-based
  calls need graphics mode 0, 1 or 3 and CHIP masks/planes; `a5` is preserved
  (must remain CUSTOM after `TakeSystem()`). Auto-linked (with `bob.s` / `graphics.s`)
  when declared `extern`. Plain 68000-safe code. See
  [collision.s](LIBRARY_REFERENCE.md#collisions--pixel-collision); compile
  regression: `examples/tests/compiler/collision_lib_test.has`.
- **Dual-playfield depth wash helpers:** `CopperGradient(list, color_idx, y0, y1, rgb0, rgb1)`
  in `lib/copper.s` (per-line WAIT+COLOR RGB4 nibble lerp; no END/attach) and
  `FillPlayfield(playfield, color_code)` in `lib/graphics.s` (mode-3 blitter fill of one
  playfield's 3 owned planes). Example: `examples/dualpf_gradient.has`.
- **Storage volume helpers:** `FileGetHardDriveVolume(buffer, capacity)` and
  `FileGetLaunchVolume(buffer, capacity)` copy an actual `Volume:` root, with
  distinct unavailable, error, too-small and unsupported statuses. HDD lookup
  requires DOS/Exec V36+, prefers the current `SYS:` volume only when confirmed
  as fixed, nonremovable direct-access storage, then falls back to DOS device
  enumeration order. This does not identify every physical HDD or guarantee
  the physical boot device or writable save storage. Launch lookup uses
  `GetProgramDir()` on V36+, then a borrowed lock registered with
  `FileSetLaunchDirectory(lock)` (returns `0`). `WBGetLaunchDirectory()` in
  `lib/wbstartup.s` supplies the first Workbench argument's borrowed directory
  lock, including on OS 1.3; keep it alive and clear registration before
  `WBExit()`. There is no current-directory fallback for CLI 1.3. Query while
  the OS is running; copied strings can be used during takeover.
  See [File I/O Library](FILE_IO_LIBRARY.md#volume-query-results) and
  [storage_media_demo.has](../examples/storage_media_demo.has).
- **File I/O example builds:** the generic example builder now discovers and
  links `lib/fileio.s`. Storage definitions are provided by the local
  `lib/fileio.i`; no external NDK installation is required.

## [0.9.12] - 2026-11-11

### Fixed

- **Takeover / interrupt VBR safety:** `lib/takeover.s` now saves and restores
  level-2/3/4 vectors relative to `VBRBase` (`GetVBR` via Supervisor on
  68010+). `lib/keyboard.s` and the `interrupt` keyword runtime
  (`hasc/codegen.py` `_has_int_ensure_installed`) install through the same
  base instead of absolute `$68`/`$6c`. Prevents dangling/wrong vectors on
  machines with a relocated VBR.
- **Takeover OS View handoff:** `TakeSystem` blanks with `LoadView(NULL)` +
  `WaitTOF`×2 before OwnBlitter; `ReleaseSystem` restores the saved ActiView
  the same way (plus double INTREQ clear / optional `CacheClearU`). Adapted
  from ELMGames/AmigaGameEngine (MIT) while keeping HAS `a5 = CUSTOM`.
- **Keyboard make/break:** ISR no longer stores break codes into
  `current_key`. Adds `Keys[]`, `KeyDown()`, and `ClearKey()`.

### Added

- **User copper lists (`lib/copper.s`):** builder helpers (`CopperReset` /
  `CopperWait` / `CopperMove` / `CopperEnd` / `CopperColor`) plus
  `AttachCopperTail` / `DetachCopperTail` for COP2 effect tails after the
  active mode copper list. Existing `SetGraphicsMode` / `Show` /
  `UpdateCopperList` / `SetColor` paths stay unchanged when no tail is
  attached. Example: `examples/demos/raster_bars.has`.
- **`lib/palette_fade.s`:** `PaletteFadeInit` / `PaletteFadeStep` for RGB4
  fades into `COLOR00..31` (optional; linked when referenced).
- **Joystick fire edges:** `UpdateJoystickFire` /
  `GetJoystickFirePressed` / `GetJoystickFireReleased` in `lib/input.s`.
- [Compiler diagnostic reference](COMPILER_DIAGNOSTICS.md) covering warnings,
  errors, asset-helper and toolchain failures, with causes, remedies and source
  links. Clarifies the pointer-parameter warning's naming heuristic and why
  integer-held heap addresses must not blindly be changed to address-of arguments.
  Documentation only; compiler behavior is unchanged.

## [0.9.11] - 2026-10-27

### Added

- **`#import image`:** compile-time full-screen picture import (PNG/JPEG/GIF/BMP/IFF)
  via `tools/image_importer.py`. Emits chip `DATA_C` bitmap + `label_palette` for
  `SetGraphicsMode` + `LoadPalette` + `ShowPicture` (not `CreateBob`). Modes:
  `lores` / `320x256x32` (mode 0, 5 planes, line-interleaved), `hires` /
  `640x256x16` (mode 1, 4 planes, line-interleaved), `ham6` (mode 2, planar).
  Default dither is Floyd–Steinberg (`dither=fs`; also `none`/`ordered`). Example:
  `#import image "title.png" as title_pic mode=lores;`. Regression:
  [import_image_load_test.has](../examples/tests/compiler/import_image_load_test.has).

## [0.9.10] - 2026-10-21

### Fixed

- **Tileset `match_palette=` transparent index 0:**
  `tools/tile_importer._build_palette_index_remap` no longer nearest-matches
  non-zero source colours onto destination index 0. Source index 0 stays 0;
  opaque indices search dest slots `1..n-1` only (same as atlas BOB
  quantize). Stops near-black object pixels becoming cookie-cut holes when
  remapping onto a shared palette.

- **`amiga_gfx` / `amiga_gfx_demo` system crash:** two issues in
  `lib/amiga_gfx.s`: (1) `GfxInit`/`GfxOpenScreen`/etc. did `link a6` then
  overwrote `a6` with a library base and `unlk`’d it (stack corruption on
  return); (2) `GfxFill`→`Flood()` needed a chip `TmpRas` on the draw
  RastPort. Also draw via `Window->RPort`; demo opens LORES without
  `MODE_SPRITES`.

### Added

- **`#import music` / `#import sound` + `lib/audio.s`:** compile-time ProTracker
  `.mod` and sample (`.raw` / uncompressed IFF 8SVX) imports. Labels become
  integer table IDs (not `&` pointers). Codegen emits CHIP `DATA_C` fragments
  plus aggregated `music_table` / `sfx_table` (`build/gen/audio_tables.s`).
  `lib/audio.s` provides HAS-ABI wrappers (`InitAudio`, `PlayMusic`,
  `PlaySound`, …) over ptplayer; auto-links `ptplayer.s`. Sound options:
  `period=` / `vol=` / `pri=` / `channel=` (defaults 443 / 32 / 64 / -1).
  Generated `INCBIN` paths are absolute, so assembly works when vasm runs from
  a different working directory. Tool: `tools/extract_8svx.py`. Example:
  `#import music "tune.mod" as mus_title;` /
  `#import sound "laser.raw" as sfx_laser;`. Regression:
  [import_audio_load_test.has](../examples/tests/compiler/import_audio_load_test.has);
  decls: [audio_defs.has](../examples/includes/audio_defs.has).

- **`#import font`:** compile-time C64 charset import (`.bin` chargen or
  `.s`/`.asm` with `dc.b`/`.byte`) via `tools/c64_font_converter.py`. Emits a
  5-plane Amiga font table under `build/gen`, registers `&label` for
  `SetFont`, and `INCLUDE`s like other asset kinds. No import options; Pillow
  not required. Example:
  `#import font "assets/charset.bin" as c64_font;`. Regression:
  [import_font_load_test.has](../examples/tests/compiler/import_font_load_test.has).

- **`PrintToBob` text-as-BOB (`lib/textbob.s`):** bake a single-line 8×8
  font string into a chip planar BOB (modes 0/1/3) and blit with `PasteBob`.
  Flags: mask, add_word, opaque cell. Returns a normal `CreateBob` handle;
  `DestroyBob` frees owned data/mask (same bit15 as mirror BOBs).
  `CreateTextBob` / `DestroyTextBob` alias `CreateBob` / `DestroyBob` for
  static `DATA_C` labels. Example rebake: [snake.has](../examples/snake.has);
  regression: [print_to_bob_test.has](../examples/tests/compiler/print_to_bob_test.has).

- **Tilemap colour-index-0 cookie-cut (`lib/tilemap.s`):** `BlitTileTrans` and
  `DrawTilemapLayerTrans` blit with mask = OR of all planes and minterm `$0FCA`
  (A=mask, B=src, C=D=dest). Chip scratch holds one interleaved mask (max
  32×32×5 = 640 bytes). Existing opaque APIs unchanged; `DrawTilemap` /
  `DrawTilemapMulti` stay opaque — mix `DrawTilemapLayer` +
  `DrawTilemapLayerTrans` for ground/objects. Docs:
  [LIBRARY_REFERENCE.md](LIBRARY_REFERENCE.md#tilemaps--tiled-map-blit).
  Example: [import_tilemap_layers_test.has](../examples/tests/compiler/import_tilemap_layers_test.has).

- **Multi-layer Tiled `#import tilemap` + `lib/tilemap.s`:** `layers=all` or
  `layers=Name1,Name2` (mutually exclusive with `layer=`) emits a bottom→top
  directory and `__lN` layers with 1-based indices (0 = empty). Single-layer
  import ABI unchanged (0-based). Tileset `tile_w`/`tile_h` allow **8|16|32**.
  Runtime (mode 0 only): `BlitTile`, `BlitTileTrans`, `DrawTilemapGrid`,
  `DrawTilemapLayer`, `DrawTilemapLayerTrans`, `DrawTilemap`, `DrawTilemapMulti`.
  Mode 1 remains BOB-only for map art.
  Guide: [DEVELOPERS_GUIDE.md](DEVELOPERS_GUIDE.md#guide-multi-layer-tiled-maps);
  API: [LIBRARY_REFERENCE.md](LIBRARY_REFERENCE.md#tilemaps--tiled-map-blit).
  Example: [import_tilemap_layers_test.has](../examples/tests/compiler/import_tilemap_layers_test.has).

- **68020 emitted-code efficiency:** under `--cpu 68020`, arbitrary struct/
  array strides use `mulu.l` (no 16-bit truncation), PC-relative branches
  that exceed the word range lower to `BRA.L`/`Bcc.L`, and `long`/`ptr` data
  labels prefer 4-byte alignment via `cnop 0,4`. Both CPUs now select `.s`
  branches when the displacement fits. Bitfield ISA lowering and CACR /
  loop I-cache padding remain out of scope (see
  [CPU_68020_IMPLEMENTATION_PLAN.md](CPU_68020_IMPLEMENTATION_PLAN.md)
  Phase 6).
- **Live-induction `for` + `dbra`:** constant-bound `for i = start to end [by step]`
  loops that **read** `i` (but do not assign to it, take `&i`, call out, or name `i`
  in asm) now emit `dbra` on `d7` with the induction value kept in a high Dn,
  instead of the general compare/add/`bra` path. Unused-induction `for` and
  `repeat` behavior is unchanged.
- **`countdown N until (cond) { ... }`:** DBcc loop that runs the body at most `N`
  times and exits early when `cond` is true after a body iteration (`dbeq` /
  `dbne` / `dblt` / …). `cond` must be a relational/equality comparison.
  Shares `d7` nesting/`repeat` zero-wrap semantics. Example:
  [examples/countdown_until_test.has](../examples/countdown_until_test.has).

## [0.9.9] - 2026-10-13

### Added

- **One-shot Amiga build from `hasc`:** `--exe PATH` runs vasm (`-Fhunk`,
  CPU-matched `-m68000`/`-m68020`) then `vlink -bamigahunk` after a successful
  compile; `--adf PATH` builds a bootable DD ADF with `S/startup-sequence`
  (implies `--exe`; default exe is the ADF path with `.exe`). Auto-selects
  `lib/*.s` for known `extern` symbols. Env overrides: `VASM`, `VLINK`,
  `XDFTOOL`. Requires separately installed vasm/vlink; ADF needs amitools.

- **`#import bob|palette|sprite|atlas|tileset|tilemap` preprocessor directive:**
  compile-time PNG / TexturePacker XML / Tiled map import that runs
  `tools/bob_importer`, `tools/amiga_palette`, `tools/sprite_importer`,
  `tools/texturepacker_atlas_importer`, `tools/tile_importer`, and
  `tools/tiled_map_importer`, caches generated `.s` under `build/gen`
  (CLI: `--asset-outdir`, `--force-assets`), registers labels for `&…`, and
  appends vasm `INCLUDE` lines. Hardware sprites require an exactly 16-pixel-wide
  PNG. BOB / atlas imports support `add_word`. Atlas imports default to a shared
  palette and register `prefix_palette` plus every frame label. Tileset and
  tilemap are separate: tileset emits chip planar tiles (optional
  `match_palette=` remaps onto a prior palette/atlas label and omits a private
  palette); tilemap emits a fast-RAM index grid from Tiled `.tmx`/`.json`.
  Examples: `#import atlas "walk.xml" as walk planes=5 add_word shared_palette;`,
  `#import tileset "tiles.png" as tiles tile_w=16 match_palette=walk_palette;`,
  `#import tilemap "level.tmx" as map layer=Ground;`.
  Packaged CLI entry: `has-tiled-map-importer`.
  Worked examples:
  [import_bob_load_test.has](../examples/tests/compiler/import_bob_load_test.has),
  [import_sprite_load_test.has](../examples/tests/compiler/import_sprite_load_test.has),
  [import_tiles_load_test.has](../examples/tests/compiler/import_tiles_load_test.has).

- **PNG → Amiga 16/32-colour palette tool:** `tools/png_to_amiga_palette.py`
  (helpers in `tools/amiga_palette.py`) converts many-colour PNGs to OCS/ECS
  RGB4 palettes (`DC.W $0RGB`) for `LoadPalette` / `SetColor`, with optional
  mode-P preview PNG, Floyd–Steinberg or ordered dither, and index-0
  backdrop vs transparent policies. Prefer `--colors 32` for mode 0 and
  `--colors 16` for hires.

- **OS custom-screen graphics library (`lib/amiga_gfx.s`):** Intuition
  `OpenScreen` / RastPort draw / AllocRaster blit / SimpleSprites — separate
  from bare-metal `graphics.s` and Workbench `gui_intuition.s`. Contract:
  [AMIGA_OS_GFX_API.md](AMIGA_OS_GFX_API.md). Example:
  [examples/amiga_gfx_demo.has](../examples/amiga_gfx_demo.has).

- **Guicreator Progress control + live status APIs:** `PROGRESS` gadget
  (`GuiAddProgress` / `GuiSetProgress`, pythonami `add_progress` / `set_progress`)
  and documented use of `set_label_text` / `enable_widget` / `redraw` for
  installer-style forms. See [GUI_PYTHONAMI_API.md](GUI_PYTHONAMI_API.md),
  [GUI_GADGETS_GUIDE.md](GUI_GADGETS_GUIDE.md).

- **Guicreator gadgets developer guide:** practical HAS + pythonami usage for all
  six widget types (Label, Button, EditBox, CheckBox, List, Bitmap), including
  short read/write examples and the pythonami `gui_dialog` modal pattern.
  [GUI_GADGETS_GUIDE.md](GUI_GADGETS_GUIDE.md).

- **guicreator pythonami export:** `--export-python` / File menu emit regenerable
  Python68K skeletons that call the Layer 1 `gui_intuition` plugin API. Contract:
  [GUI_PYTHONAMI_API.md](GUI_PYTHONAMI_API.md). Example:
  [examples/gui_login_form.py](../examples/gui_login_form.py).

- **New `loop { ... }` statement**: an endless loop, exited only via `break;`. Functionally
  equivalent to `while(1){}`, but generates leaner code - no condition is ever evaluated or
  branched on, just the loop body followed by an unconditional `bra` back to the top (`while(1){}`
  by contrast still emits/evaluates the `1` condition on every iteration). `break`/`continue` work
  exactly as in other loops (`continue` jumps straight back to the top, since there is no condition
  check to jump to). New grammar rule `loop_stmt` (`hasc/parser.py`), new `ast.Loop` node, and
  matching support in the validator, macro expander, reachability analysis, and codegen (including
  both `--cpu 68000` and `--cpu 68020`). Example: [examples/loop_keyword_test.has](../examples/loop_keyword_test.has).

### Fixed

- **`dbra` / `d7` corruption across calls inside counter loops.** Call forms
  (`CallStmt` / `Call`) now block the for-`dbra` fast path the same way `MacroCall`
  already did. While `dbra_depth > 0`, call emission also saves/restores `d7`
  around `jsr`, so a callee that runs its own `dbra` loop no longer hangs or
  miscounts the outer loop.

- **Data-section `.w` / `.l` arrays reserved wrong storage.** Uninitialized
  word/long arrays now emit `ds.w` / `ds.l` with the declared element count
  (element-sized reservation). Singleton, short braced, and string array
  initializers emit `dc.*` and zero-pad remaining declared elements with
  `dcb.*`; underfill is allowed, overflow remains a validation error.
  Coverage: `tests/test_data_array_emission.py`.

- **Struct pointer field access no longer guesses layouts.** Unknown pointee
  type or unknown field is a hard codegen error. Access requires a typed
  `T*` whose pointee is a known struct (no fallback x/y/active/dir offsets).

- **`__reg(aN)` parameters now get prologue stack slots** like `__reg(dN)`.
  `(*p).field` / `p->field` reload the pointer from the saved frame slot, so
  stores remain correct after caller-saved `aN` is clobbered.

- **Validator no longer mutates the AST during `validate()`.** Const-resolved
  array dimensions and BSS sizes stay in side tables; `apply_resolutions()`
  (invoked by the CLI after a successful validate) writes them onto the AST
  for codegen. See `tests/test_validator_no_ast_mutation.py`.

- **Musashi runtime coverage for the Critical/High codegen fixes.** Added
  `dbra_call_d7_pass`, `areg_param_store_pass`, and `data_array_layout_pass`
  under `examples/runtime_musashi/`, plus `scripts/flatten_asm_for_musashi.py`
  so DATA/BSS programs assemble to a single flat `-Fbin` image (CODE first).
  Verified on the virtual 68000 via `./scripts/test_runtime_musashi.sh`.

- **Peephole optimizer could silently drop a real function call.** `_fold_immediate_to_memory`'s
  (and `_fold_clr_to_memory`'s) "one-gap" variant folds `move #N,dX` / `<gap>` / `move dX,MEM` into
  a single `move #N,MEM`, but `_is_branch` did not recognize `jsr`/`bsr` as a control-transfer
  instruction, so a `jsr` sitting in the gap looked like a harmless no-op. For a call whose only
  register argument is a literal and whose result is stored straight to memory (e.g.
  `result = SetGraphicsMode(0);`), this folded the argument load and the return-value store
  together and deleted the `jsr` in between - the callee was never actually invoked. Fixed by
  making `_is_branch` (`hasc/peepholeopt.py`) also recognize `jsr`/`bsr`, which are rejected as an
  unsafe "gap" instruction at all of its call sites (both one-gap folds, plus the redundant-compare
  eliminator's control-flow reset check). Affected real examples:
  [examples/scroll_test.has](../examples/scroll_test.has),
  [examples/scroll_comprehensive_test.has](../examples/scroll_comprehensive_test.has).

### Changed

- **Smaller, faster 68000-compatible instruction selection.** Immediate additions now use
  `addq.l` for the complete encodable range `1..8`; positive address-register additions from
  `9..32767` use `lea d16(An),An`; and the peephole optimizer replaces sized `cmp #0,Dn` tests
  with matching `tst Dn` instructions. The same conservative rules apply to both CPU targets.
  Devpac-mode build scripts also pass vasm's `-opt-allbra` after `-devpac`, allowing the assembler
  to select short encodings for unsized branches while retaining final-displacement ownership.

- **Leaner code generation for calls to `__reg(...)`-parameterized procs/funcs.** Calling a
  function with register-passed parameters no longer unconditionally pushes each computed
  argument to the stack and immediately pops it back before `jsr`. The stash is now only emitted
  for a register argument when a *later* register argument (in declaration order) isn't provably
  side-effect-free (e.g. a nested call) - the previous universal round-trip was only ever needed
  to protect against that specific case. Applies identically to `--cpu 68000` and `--cpu 68020`,
  and to `proc`, forward `func`, and `extern func` call sites alike (e.g. native library calls).
  No behavior change - fewer instructions only.
  - Follow-up: the "provably side-effect-free" check now also recognizes any compile-time-constant
    expression (e.g. a negative literal like `-1`, which parses as a unary-minus node rather than
    a plain literal, or arithmetic of `const`s), not just bare literals/variables. Negative-literal
    direction/step arguments are common in real `Scroll(...)` calls (e.g.
    [examples/scroll_test.has](../examples/scroll_test.has),
    [examples/dual_playfield_demo.has](../examples/dual_playfield_demo.has)), where the stash was
    previously still forced on every earlier register argument in the same call.



### Added

- **Installable Python package and `hasc` command:** HAS can now be distributed as a standard
  wheel (`high-amiga-assembler`) and installed from a GitHub Release with `pipx`, placing `hasc`
  on the user's PATH. `python -m hasc` is also supported. The compiler package contains the HAS
  compiler only: users must still download and configure `vasm` and `vlink` separately before
  assembling or linking Amiga executables.
  - All packaged Python asset tools are also available as `has-*` commands, and the GUI creator
    is available as `has-gui-creator`. The `examples`, `guicreator`, `lib`, `scripts`, and `tools`
    resource folders are included in release artifacts; shell scripts are not registered as commands
    and Musashi runtime files are excluded.

- **New function `ScrollHorizontalScreen(px: int) -> int` in `lib/graphics.s`:** sets the OCS/ECS
  hardware fine horizontal scroll register (`BPLCON1`) directly for the active playfield, instead
  of moving pixel data like `Scroll()`. `px` is a signed offset in `-15..15` (`px>=0`=right,
  `px<0`=left); out-of-range values and HAM6 (mode 2) return `-1`. In dual-playfield mode (mode 3),
  only the nibble owned by whichever playfield `SetActivePlayfield` last selected is updated - the
  sibling playfield's fine-scroll value is preserved via a new software shadow (`gfx_bplcon1_shadow`)
  since `BPLCON1` is a write-only custom chip register. Modes 0/1 write the same delay into both
  nibbles so odd/even bitplanes stay aligned. Does not move bitplane pointers - callers still handle
  whole-word stepping for scroll distances beyond one 16-pixel cell.
  - New example: [examples/scroll_horizontal_screen_test.has](../examples/scroll_horizontal_screen_test.has).
  - New tests: [tests/test_scroll_horizontal_screen_api.py](../tests/test_scroll_horizontal_screen_api.py)
    (9 tests) cover range validation, HAM6 rejection, dual-playfield nibble independence, and the
    per-mode `BPLCON1`/shadow reset sites at the source level.

- **Dual playfield mode 3 (`lib/graphics.s`/`lib/bob.s`) gains working `Scroll()`, BOB support,
  and a new `ClearPlayfield`:** building on the mode 3 (dual playfield) support below, `Scroll()`
  and `CreateBob`/`PasteBob`/`MirrorBobHorizontally`/`MirrorBobVertically` no longer reject mode
  3 - they now target whichever playfield `SetActivePlayfield` last selected, scrolling or
  drawing into only that playfield's 3 owned bitplanes while leaving the sibling playfield
  untouched. `BLITLINE` remains the only drawing function that still rejects mode 3 (its
  line-mode geometry table has no dual-playfield entry); HAM6 remains unsupported for `Scroll`.
  - **New function `ClearPlayfield(playfield: int) -> int`:** blitter-clears only the 3
    bitplanes owned by one dual-playfield layer (`playfield` is `1` or `2`, same mapping as
    `SetActivePlayfield`), leaving the sibling playfield's bytes untouched. Valid only in mode 3;
    returns `-1` for any other mode or an invalid `playfield` argument. Unlike `ClearScreen`, it
    does not reset the text cursor.
  - Updated example: [examples/dual_playfield_demo.has](../examples/dual_playfield_demo.has)
    now demonstrates a real BOB (`CreateBob`/`PasteBob`) bouncing on Playfield 2, a
    `Scroll()`-ing stripe on Playfield 1 that is entirely independent of PF2, and
    `ClearPlayfield(2)` wiping only Playfield 2 on a debug key press.
  - New tests: [tests/test_bob_scroll_dualpf_api.py](../tests/test_bob_scroll_dualpf_api.py)
    (11 tests) cover `ClearPlayfield`, `Scroll`, and the BOB mode-3 dispatch at the source level.

### Fixed

- **BOB functions silently mistreated HAM6 (mode 2) as hires in `lib/bob.s`:** `CreateBob`,
  `MirrorBobHorizontally`, `MirrorBobVertically`, and the `PasteBob` draw dispatch previously
  enumerated only lores and hires, so any other mode (including HAM6) fell through to the hires
  (4-plane, 80-byte/row) code path instead of being rejected. Adding the mode 3 (dual playfield)
  case above turned this into an explicit lores/hires/dual-playfield allow-list, so HAM6 now
  fails cleanly instead: `CreateBob`/`MirrorBobHorizontally`/`MirrorBobVertically` return `-1`,
  and `PasteBob` no-ops, rather than silently using the wrong plane count. BOBs were never
  actually safe to use in HAM6; this closes that gap rather than papering over it.

### Added

- **Graphics mode 3 (dual playfield) in `lib/graphics.s`:** `SetGraphicsMode(3)` selects a
  classic OCS/ECS 320x256 dual-playfield mode - 6 line-interleaved bitplanes (40 bytes/plane/row,
  same convention as mode 0) split by hardware into Playfield 1 (bitplanes 1, 3, 5) and
  Playfield 2 (bitplanes 2, 4, 6). Each playfield shows 7 visible colors (color code 1-7) plus
  transparent (color code 0); this is not a 320x256x32 mode.
  - **New function `SetActivePlayfield(playfield: int) -> int`:** selects which playfield (`1`
    or `2`) subsequent drawing calls target. Defaults to playfield 1 after `SetGraphicsMode(3)`;
    returns `-1` in any other graphics mode or for an invalid playfield argument.
  - **Palette mapping:** `COLOR0` is the shared backdrop. `COLOR1`-`COLOR7` are Playfield 1
    colors (color code *N* maps to `COLOR`*N*). `COLOR8` is not a meaningful Playfield 2 color -
    Playfield 2's color code 0 always means transparent regardless of what is written there.
    `COLOR9`-`COLOR15` are Playfield 2 colors (color code *N* maps to `COLOR(8+N)`).
  - `SetPixel`/`POINT`/`PLOT`, `LINE`, `RECTANGLE`, `CIRCLE`, and `Text`/`Print` route drawing
    through the active-playfield selector. `ClearScreen` also works in mode 3 but always clears
    both playfields (all 6 bitplanes) at once rather than respecting the selector. `SwapScreen`
    and `Show`/`UpdateCopperList` correctly handle the dual-playfield double buffers and copper
    list.
  - At the point described by this entry, these functions did not support mode 3 (they returned
    `-1` without corrupting state): `BLITLINE` (the blitter
    line-mode geometry table has no dual-playfield entry), `Scroll` (same restriction as
    HAM6/mode 2), and `CreateBob`/`MirrorBobHorizontally`/`MirrorBobVertically` in `lib/bob.s`
    (BOB storage's plane-count logic does not support dual playfield yet). `lib/gui.s` widgets
    were not adapted or verified for mode 3 and should be treated as unsupported there.
  - **New opt-in memory flag `DISABLE_DUALPF`:** following the same pattern as
    `DISABLE_320x256`/`DISABLE_640x256`/`DISABLE_HAM`, shrinks the dual-playfield chip-RAM screen
    buffers (`gfx_screen1_dualpf`, `gfx_screen2_dualpf`) to 2-byte placeholders and omits the
    dual-playfield copper list when defined at assembly time. `SetGraphicsMode(3)` returns `-1`
    if the buffer was disabled this way.
  - New example: [examples/dual_playfield_demo.has](../examples/dual_playfield_demo.has) - a
    static Playfield 1 background (nested picture-frame rectangles and circles) composited under
    an animated Playfield 2 HUD and bouncing box, demonstrating real hardware transparency
    compositing. Sprites (own copper list `gfx_sprcop_dualpf`) also work in mode 3.

### Added

- **`BLITLINE(x0, y0, x1, y1, color)` in `lib/graphics.s`:** a hardware line drawn with the
  blitter's line mode, as an alternative to the CPU Bresenham `LINE`. Blitter line mode has no
  hardware clipping, so the segment is clipped with Cohen-Sutherland before any blit; a fully
  offscreen line draws nothing and returns 0. One blit per bitplane sets or clears that plane's
  bit, so it supports the same mode 0 and mode 1 screens and colors as `LINE`.
  It requires blitter DMA and system takeover, is not blitter-reentrant, and returns `-1` for
  coordinates outside +/-4096 (where `LINE` would still clip and draw). `lib/hardware.i` gained
  the `BLTBDAT` and `BLTADAT` register definitions this needs.

- **`Scroll(x0, y0, x1, y1, hor, vert, pixels)` in `lib/graphics.s` (initial implementation):**
  scrolls vertically by copying scanlines and filling newly exposed rows with black (color 0).
  At that release it supported mode 0 (320×256×32 lores) and mode 1 (640×256×16 hires); it returned
  `-1` for HAM6 mode or invalid coordinates. Parameters were register-based (`d0`–`d6`) for minimal
  function-call overhead. Input validation ensured `x0 < x1`, `y0 < y1`, `pixels > 0`, and
  `hor`/`vert` ∈ {-1, 0, 1}. **Vertical scrolling** used CPU-based forward/backward copies.
  **Horizontal scrolling was stubbed** (returned 0 but performed no operation); future versions
  were expected to accelerate with the Blitter. Fill color was always black; no option to customize.
  New docs: [SCROLL_FUNCTION.md](../docs/SCROLL_FUNCTION.md),
  [SCROLL_EXAMPLES.md](../docs/SCROLL_EXAMPLES.md), [examples/scroll_demo.has](../examples/scroll_demo.has),
  [examples/scroll_comprehensive_test.has](../examples/scroll_comprehensive_test.has).

### Added

- **GUI Creator bitmap colour-depth setting:** Bitmap widgets now store a `COLORS` value in
  `.hasmeta` and the designer exposes 2, 8, 16, and 32 colour choices. Export uses Pillow
  Floyd-Steinberg dithering and emits 1, 3, 4, or 5 bitplane Intuition `Image` data in chip RAM.
  The generated image renders on Workbench using the current screen pens; it does not install a
  private bitmap palette.

- **Bounds-safe planar drawing primitives in `lib/graphics.s`:** `POINT` and `PLOT` alias
  `SetPixel(x, y, color)`; `LINE(x0, y0, x1, y1, color)` draws Bresenham lines;
  `RECTANGLE(x, y, width, height, color)` draws outline rectangles; and
  `CIRCLE(cx, cy, radius, color)` draws midpoint circles. They support mode 0
  (320x256x32) and mode 1 (640x256x16), clipping composite-shape pixels at the screen edge.
  Pixel plotting now also rejects negative colors, HAM6 mode, and calls before a screen buffer
  is initialized instead of writing invalid memory.

## [0.9.7] - 2026-09-02

### Added

- **GUI Creator and `lib/gui_intuition` now support CheckBox, List, and Bitmap widgets.**
  CheckBoxes are toggle-select Intuition gadgets and generated handlers read their state with
  `GuiGetCheckBox()`. Lists are fixed Topaz-8 row, single-select controls; a selected row emits
  `GUI_EVT_LIST` and is available through `GuiGetListSelected()`. They intentionally provide no
  scrolling or multiselect behavior. Bitmap widgets accept PNG or BMP assets in the designer;
  export requires Pillow, resizes them to the placed dimensions, and embeds a monochrome one-bit
  `graphics/Image`. Bitmap clicks are ignored because generated forms create no bitmap handler.
  The new runtime entry points are
  `GuiAddCheckBox`, `GuiAddList`, `GuiAddBitmap`, `GuiGetCheckBox`, and `GuiGetListSelected`.
  First hardware/emulator bring-up (AROS 68k) drove a set of runtime fixes (see below); List,
  CheckBox and Button now use `GFLG_GADGHNONE` and render their own visuals (list rows with an
  inverse-video selection, checkbox `x` mark, and a raised/recessed button press animation).

### Fixed

- **`lib/gui_intuition.s` - first-run (AROS 68k) correctness fixes:**
  - **`GuiAddButton` illegal-address crash**: `gui_strlen` leaves the caption pointer in `a0`,
    and the following `gui_link_gadget` linked that data address as the gadget, so Intuition
    executed string data. `a0` is now reloaded with the gadget pointer before linking.
  - **`RefreshGList` LVO corrected** from an erroneous `-450` (that is `ActivateWindow`) back to
    the correct `-432`.
  - **Border coordinate stride**: `GUI_BORDXY_SIZEOF` was 20 but each gadget uses 24 bytes, so
    multi-gadget forms overlapped their border coordinates (diagonal-line garbage). Now 24.
  - **List rendering/selection**: the label-pointer table was clobbered by `PrintIText`
    (garbage on rows 2+), and the click handler wrote the selection to the wrong slot. Both
    fixed; the list is now selectable.
  - **Bitmap rendering**: `struct Image.Depth` was emitted as a byte pair (`Depth = 256`); it is
    now a word (`dc.w 1`). Bitmap pixel data is now emitted in a **chip-RAM** (`data_chip`)
    section because `DrawImage` renders through the blitter, which cannot read fast RAM.
  - **Text "dots"**: gadget text was drawn twice (by `RefreshGList` and a redundant manual
    pass); the manual pass was removed so gadget imagery is drawn once.
  - Windows are now explicitly brought to front and activated on open (`WindowToFront` /
    `ActivateWindow`).

- **`lib/gui_intuition.s` - Fixed Close Gadget (`IDCMP_CLOSEWINDOW`), window background fill, and 3D widget rendering**:
  - **Close Button Fix**: In `GuiWaitEvent`, `IM_CLASS` was stored in scratch register `d1` before calling `_LVOReplyMsg(a6)`. Since Exec library routines clobber scratch registers `d0`/`d1`, `_LVOReplyMsg` corrupted `d1`, causing `btst #IDCMPB_CLOSEWINDOW, d1` to check garbage and miss Close Gadget clicks. `IM_CLASS` is now safely snapshotted into preserved register `d4`.
  - **Window and Gadget Initial Rendering Fix**: Corrected the `Window` border offsets used by the client-area fill (`54..57`), fixed the per-widget two-border/coordinate pool strides, then installs and refreshes the built gadget list after clearing the opened window. Boolean gadget Borders are explicitly repainted and static text uses `graphics.library` after that refresh. The renderer now preserves text coordinates and redraw-loop state across graphics-library calls, so GUI Creator forms no longer depend on a later Workbench redraw or corrupt their event loop before it starts.
  - **Window Client Area Background**: Added `gui_clear_client_area` helper that uses `_LVOSetAPen(rp, 0)` and `_LVORectFill` to clear the client-relative rectangle `(0, 0)` to `(client width - 1, client height - 1)` with Pen 0 (Grey). Called automatically during `GuiShow`, `GuiRedraw`, and `IDCMP_REFRESHWINDOW`, eliminating un-cleared screen background / blue canvas bleed.
  - **Button Event Delivery**: Buttons use `GACT_RELVERIFY|GACT_IMMEDIATE`: the completed click reports `IDCMP_GADGETUP` and is delivered to the generated `on_button()` handler, while `GACT_IMMEDIATE` exposes the press state for rendering. This matches the GUI Creator event-loop contract.
  - **3D Widget Styling**: Upgraded `GuiAddButton` to generate two chained `Border` polylines (Pen 2 White highlight for top/left, Pen 1 Black shadow for bottom/right) for classic Amiga 2.0+ 3D raised buttons with centered text. Upgraded `GuiAddEditBox` to recessed 3D borders (Pen 1 Black top/left shadow, Pen 2 White bottom/right highlight).
  - **Screen Pens**: Updated `GuiBeginWindow` to set `nw_DetailPen = $FF` and `nw_BlockPen = $FF` in `NewWindow`, allowing Intuition to use native screen pens across all Workbench screen color schemes.

### Added

- **GUI Creator (`guicreator/`) - WYSIWYG form designer for Amiga GUIs.** A Tkinter
  editor that produces structured metadata for the HAS/68000 pipeline rather than a
  standalone application. Place Buttons, EditBoxes and Labels on a retro Workbench-style
  canvas, set the window caption/size/`WFLG_*` flags, and export:

  - `.hasmeta` - layout pseudo-code (`DEFINE_WINDOW` / `ADD_CONTROL` / `HANDLE_ACTION` /
    `SECTION DATA CONSTANTS`). Also the project format; reads back exactly.
  - `.has` - a compilable, system-friendly `intuition.library` program skeleton with
    empty `on_button` / `on_string` / `on_key` / `on_close` handlers. Re-exporting
    preserves anything written between `// USER CODE BEGIN <key>` and `// USER CODE END`.

  Headless use: `python -m guicreator --validate LAYOUT` and
  `python -m guicreator --export-has LAYOUT -o OUT.has` do not import Tkinter.
  Layout validation covers ActionID uniqueness, gadget-pool limits, client-area bounds,
  overlap (Intuition hit-testing takes the first list match) and string-gadget sizing.

  Documentation: [GUI_CREATOR.md](GUI_CREATOR.md) (tool + metadata-to-assembler mapping) and
  [GUI_INTUITION_RUNTIME_SPEC.md](GUI_INTUITION_RUNTIME_SPEC.md) (the `lib/gui_intuition.s`
  runtime contract the generated code targets). Sample output:
  [examples/gui_login_form.has](../examples/gui_login_form.has).

- **`lib/gui_intuition.s` + `lib/gui_intuition.i` - system-friendly `intuition.library`
  widget runtime.** 19 `XDEF`'d entry points backing the GUI Creator's generated code:
  `GuiInit`/`GuiShutdown`, `GuiBeginWindow`/`GuiAdd{Label,Button,EditBox}`/`GuiShow`/
  `GuiCloseWindow`, `GuiWaitEvent` + `GuiGetEvent{ID,Code,X,Y}`, and
  `GuiGet/SetEditText`, `GuiSetLabelText`, `GuiEnableWidget`, `GuiActivateEdit`, `GuiRedraw`.

  Real Intuition windows and gadgets; no `TakeSystem`, no `$DFF0xx`, no `AllocMem` (static
  pools of 32 gadgets + 32 labels, ~5 KB fast RAM). Gadgets are linked through
  `nw_FirstGadget` before `OpenWindow`, so there is no `AddGList`/`RefreshGList` window.
  `GuiWaitEvent` snapshots `im_Class`/`im_Code`/`im_IAddress`/`im_MouseX/Y` before
  `ReplyMsg`; `IDCMP_REFRESHWINDOW` is answered internally with
  `BeginRefresh`/`EndRefresh`; teardown follows the RKM `CloseWindowSafely()` order
  (drain *before* `ModifyIDCMP`, which deletes the UserPort).

  Assembles clean for `-m68000` and `-m68020` and links to a working Amiga hunk executable
  (`examples/gui_login_form.has` → 5984 bytes). **Not yet run on real hardware or an
  emulator, and the struct offsets have not been diffed against the NDK 3.2 include tree** -
  `lib/gui_intuition.i` carries an explicit cross-check header listing what to verify.

### Changed

- **Inert `ext.l` sign-normalization removed from 68000 `*`, `/` and `%`.**
  `muls.w`/`mulu.w` read only the low word of both operands and then overwrite
  all 32 bits of the destination, and `divs.w`/`divu.w` read only the low word
  of the divisor - so the `ext.l` instructions emitted ahead of them could
  never affect the result. Two instructions per multiply and one per
  divide/modulo are now gone. The `ext.l` *after* `divs.w` (which isolates the
  quotient from the remainder in the high word) and the one after `swap` in the
  modulo path are load-bearing and are retained.

  Program behavior is unchanged; this is a pure instruction-count reduction on
  the default target. It does change generated `--cpu 68000` assembly text (26
  of the 114 examples that compile for that target), so any test or tooling
  that pins exact 68000 output must be refreshed. `--cpu 68020` output is
  unchanged apart from the generated timestamp header, since that target uses
  the native `muls.l`/`divsl.l`/`mulu.l`/`divul.l` paths.

  Note this removal does **not** change the long-standing 16-bit restriction of
  68000 `*`/`/`/`%` - the `ext.l` never widened anything, so operands wider
  than 16 bits were, and still are, truncated. See `#pragma strict16arith(on)`
  below to turn that truncation into a compile-time error.

- **`#pragma strict16arith(on)` proves more operands and reports far better
  errors.** The width prover now additionally recognises named constants,
  global and extern scalars, byte-sized struct fields (`s.f`, `arr[i].f`,
  `p->f`), and `x & C` masks with a constant `C` inside the target range. The
  diagnostic now names the operand, its declared type, the operator, and the
  source line, and states all three remedies (narrow the operand to a 16-bit
  type, compile with `--cpu 68020`, or switch the pragma to `(off)`).

  The default remains **`off` (permissive)** - this pragma is still opt-in, and
  no existing program changes behavior. Turning it on by default is blocked on
  two latent codegen bugs; see "Higher-value work" in
  [CPU_68020_IMPLEMENTATION_PLAN.md](CPU_68020_IMPLEMENTATION_PLAN.md).

### Breaking Changes

- **Unsigned `*`, `/` and `%` now use unsigned instruction lowering**
  (Phase 5.1 of [CPU_68020_IMPLEMENTATION_PLAN.md](CPU_68020_IMPLEMENTATION_PLAN.md)).
  The unsigned path is selected only when every non-literal operand of `*`, `/`
  or `%` is a local or parameter whose declared type is one of
  `u8`/`u16`/`u32`/`UBYTE`/`UWORD`/`ULONG`, and at least one operand is such a
  value. A non-negative integer literal is signedness-neutral: it is
  representable in both domains, so it neither forces nor blocks the unsigned
  path (`a * 10` with `a: u32` is unsigned; `a * -3` stays signed). Every other
  type - including `q16`, `float`, `ptr`/`APTR`, `bool`, pointer types such as
  `int*`, struct types, and globals, which carry no signedness metadata - is
  treated as signed. HAS then emits:
  - `--cpu 68020`: `divul.l` instead of `divsl.l`, so `u32` dividends above
    `$7FFFFFFF` now compute correctly, and `mulu.l` instead of `muls.l`. Note
    that the 32x32 -> 32 single-destination forms `MULS.L <ea>,Dn` and
    `MULU.L <ea>,Dn` produce bit-identical products and differ only in the V
    flag (which HAS does not consume), so the multiply change is a
    documentation-of-intent change rather than a numeric fix on this target.
  - `--cpu 68000`: `mulu.w` / `divu.w` instead of `muls.w` / `divs.w`, with the
    `ext.l` sign-normalization removed (zero-extension semantics apply) and the
    quotient/remainder masked with `andi.l #$FFFF` instead of sign-extended.
    This *is* a numeric fix on this target: `muls.w` sign-extends a word
    operand such as `50000` to `-15536`, while `mulu.w` treats it as `50000`.
    The compile-time operand-range restriction for that case is now the
    unsigned `0..65535` range instead of the signed `-32768..32767` range, so a
    constant such as `40000` is accepted where it was previously rejected.

  This is a **behavior change without opt-in**: programs that relied on the
  previous (incorrect) signed lowering of unsigned operands will produce
  different - now correct - results on both CPU targets. There is no source
  change required; review any code that intentionally exploited the old
  wrap-around behavior.

  Mixed signed/unsigned operands deliberately keep the signed lowering so a
  negative value is never reinterpreted as a large unsigned number. Signed-only
  code is unaffected: `--cpu 68000` and `--cpu 68020` output for all existing
  examples is byte-identical to before this change.
  See `examples/cpu68020_unsigned_muldiv.has`.

### Added

- **`interrupt`/`starti`/`endi` keywords**: 16 software VBlank dispatch slots
  (0-15) multiplexed off the Amiga's single real VERTB hardware interrupt,
  modeled on AMOS Professional's AMAL/`EVERY` channel system. `interrupt
  NAME(INDEX) -> void { ... }` declares a slot (no params, always void, full
  `movem.l d0-d7/a0-a6` save/restore, ends in `rts`); `starti(X)`/`endi(X)`
  enable/disable a declared slot (validated against declared indices, 0-15
  range enforced). One auto-generated master VBlank ISR (ends in `rte`) is
  lazily installed into the CPU's level-3 autovector on first `starti()`.
  CPU-target-neutral codegen (plain `movem.l`/`bset`/`bclr`/`dbra`, verified
  identical in structure on both `--cpu 68000` and `--cpu 68020`).
  `lib/takeover.s`'s `TakeSystem()`/`ReleaseSystem()` now also save/restore
  the level-3 autovector (alongside the pre-existing level-2/level-4), so
  `ReleaseSystem()` always disables VERTB and restores the original vector
  before returning to DOS, even if a program forgets to `endi()` a slot.
  See [INTERRUPT_KEYWORD.md](INTERRUPT_KEYWORD.md) and
  `examples/interrupt_vbl_demo.has`.

### Added

- **Typed struct fields (`name: type`) make field signedness expressible.**
  Struct fields could previously only be declared with a size suffix
  (`x.w`, `flag.b`), which carries no signedness - so every narrow field was
  read zero-extended and a field holding `-1` read back as `65535`. A guard
  such as `if (entity.x <= 0)` could never fire for a negative coordinate.

  Fields may now be declared with a type instead, mirroring the existing typed
  global form:

  ```has
  struct entity[16] { x: i16, y: i16, vx: i8, flags: u8, sprite.l }
  ```

  Typed fields are read with the correct extension at all three access sites
  (`s.field`, `p->field`, `arr[i].field`): signed 8-bit uses `ext.w`+`ext.l`
  (a single `extb.l` on `--cpu 68020`), signed 16-bit uses `ext.l`, and
  unsigned 8/16-bit zero-extends with `clr.l`. An unknown type name is rejected
  at validation with the field name and line number.

  **Legacy `.b`/`.w`/`.l` fields are unchanged and still zero-extend**, so this
  is purely additive: no existing program changes by a single instruction. Use
  the typed form when a field must hold negative values; the suffix form
  remains correct for flags, indices, and other non-negative data. See
  [STRUCT_POINTERS.md](STRUCT_POINTERS.md).

### Fixed

- **Silent memory corruption: procedures with parameters but no locals
  addressed their frame through an uninitialised `a4`.** The frame register was
  selected independently of the prologue that initialises it: `a4` was chosen
  for every non-native procedure, but the `move.l a6,a4` setup (and the
  matching epilogue restore) was only emitted when the procedure had at least
  one local variable. A procedure of the shape "has parameters, has no locals"
  therefore emitted frame references such as `move.l 8(a4),a0` against a
  register that was never loaded, so a store through a pointer parameter
  (`p->x = 7;`, `p[i] = v;`, `move.l d3,@x` in an `asm` block) wrote to an
  arbitrary address determined by whatever the caller happened to leave in
  `a4`. There was no diagnostic and no crash at compile or assemble time - the
  generated code assembled cleanly and corrupted memory at run time.

  The bug was masked in two ways, which is why it survived this long. When a
  procedure *does* have locals, `a4` is correctly set to `a6`, so `8(a4)` and
  `8(a6)` denote the same address and both spellings are correct. And the
  struct-pointer *read* path happened to hardcode `a6`, so reads through a
  pointer parameter were always correct - only stores were wrong, and only in
  the no-locals shape, which made the symptom look like data corruption from
  unrelated code.

  The frame register is now derived from the same condition that governs the
  prologue: `a4` is used only for a non-native procedure with a non-empty body
  and at least one local, and `a6` is used otherwise. As part of the same fix,
  the fallback candidates `a3`/`a5` (selected when `a4` is locked) are no
  longer used as frame registers at all: the prologue had no save/restore for
  them, so they would have been clobbered without being preserved.

  Affects `--cpu 68000` and `--cpu 68020` identically. **Generated assembly
  changes** for the affected shape (`8(a4)` becomes `8(a6)`); of the shipped
  examples only `examples/asm_user_example.has` was hitting it, where four
  lines change per target. No other example output changes.


  the upper register bits undefined.** `arr[i]`, `matrix[r][c]` and `ptr[i]`
  reads of byte- or word-sized elements emitted a bare `move.b`/`move.w` with
  no extension, so bits 8-31 (or 16-31) of the destination register kept
  whatever the previous computation had left there. Any 32-bit use of such an
  element - assignment to an `int` local, `add.l`, comparisons, argument
  passing - could therefore read garbage. This was wrong for both signed and
  unsigned element types and affected `--cpu 68000` and `--cpu 68020`
  identically.

  Narrow reads are now fully defined per element/pointee type: signed 8-bit
  sign-extends with `ext.w`+`ext.l` (a single `extb.l` on `--cpu 68020`),
  signed 16-bit with `ext.l`, and unsigned 8/16-bit zero-extends via a `clr.l`
  ahead of the load - falling back to a post-load `andi.l #$FF`/`#$FFFF` when
  the destination register is also the still-live index register. 32-bit and
  pointer elements are unchanged.

  Signedness for global arrays comes from the opt-in typed declaration form
  (`name: i8[4] = {...}`); the legacy `name.b[4]` suffix form remains unsigned,
  as it already did for scalar globals. Typed pointer reads classify the
  pointee type with `ast.is_signed()`, which treats `byte`, `word`, `char`,
  `BYTE` and `WORD` as signed.
  *(Superseded for arrays: Unreleased now sign-extends legacy `.b[N]`/`.w[N]`
  element loads; scalars stay zero-extended. Use `u8`/`u16` for unsigned arrays.)*

  **Generated output changes.** Four of the shipped examples gained extension
  instructions (`games/robots/level.has`, `tests/compiler/array_comprehensive_test.has`,
  `tests/compiler/byte_array_index_copy_test.has`, `trackio_print_asset_demo.has`);
  no example changed compile status on either target. Any tooling that pins
  exact generated assembly must be refreshed.


  `value` is `0`, and `0` for every nonzero value. This fixes `if (!value)`,
  which previously used a bitwise complement and could take the true branch
  for nonzero values. The behavior and generated instruction set are the same
  for `--cpu 68000` and `--cpu 68020`.

- **`starti(X)` now always explicitly re-enables the master `INTENA` bit
  (bit 14/INTEN)**, instead of relying on some other, unrelated library call
  (e.g. `InitKeyboard()`, which happens to also set it) having already turned
  interrupts back on after `lib/takeover.s`'s `TakeSystem()` blanket-disables
  `INTENA`. A program that called `TakeSystem()` then `starti()` with no
  other library call touching `INTENA` in between (e.g.
  `examples/interrupt_vbl_demo.has`) would leave the master interrupt switch
  off forever - the declared slot would never (reliably) run, and could
  produce a Guru Meditation depending on when/how `ReleaseSystem()` later
  unmasked a stale pending interrupt request.

### Added

- **AmigaDOS CLI output library (`lib/dos.s`)** for non-bare-metal AmigaDOS
  CLI tools written in HAS:
  - `InitDOS() -> int` - opens `dos.library` and caches its base plus the
    current CLI/Workbench stdout handle (via DOS `Output()`); idempotent.
  - `CloseDOS() -> int` - closes the cached `dos.library` base; idempotent.
  - `PrintOut(msg: ptr) -> int` - writes a NUL-terminated string to stdout.
  - `PrintOutLen(msg: ptr, length: int) -> int` - writes exactly `length`
    bytes without scanning for a NUL.
  - `PrintNum(value: int) -> int` - formats a signed 32-bit decimal (no
    trailing newline) and writes it to stdout.
  - Independent of `lib/fileio.s` and `lib/debug.s` (each caches its own
    `dos.library` base separately, per existing convention); same
    takeover/`TakeSystem()` safety rule as `lib/fileio.s` applies.
  - Registered in `scripts/build_example.sh` (`LIB_SOURCES`/`ORDERED_LIBS`).
  - New runtime example: `examples/dos_hello.has`, with declarations in
    `examples/includes/dos_defs.has`.
  - See [DOS_LIBRARY.md](DOS_LIBRARY.md).

- **`SetTextMode(mode: int) -> int`** graphics library function (`lib/graphics.s`)
  to toggle opaque (`1`) vs transparent (`0`, default) text background
  rendering for `Print`/`Text`, backed by new `gfx_text_mode` state read by
  `_DrawChar`. See [GRAPHICS_LIBRARY_INTERFACE.md](GRAPHICS_LIBRARY_INTERFACE.md#settextmodemode-int---int).

- **`#if IDENT OP EXPR` preprocessor directive**, usable alongside
  `#ifdef`/`#ifndef`/`#else`/`#endif`:
  - `IDENT` must be a previously-defined `const`; `EXPR` is evaluated with the
    same constant-expression evaluator used for `const` declarations
    (arithmetic and parentheses supported), e.g. `#if VAL >= (2+3)`.
  - Supported operators: `==` (alias `=`), `!=` (alias `<>`), `>`, `<`, `>=`, `<=`.
  - Referencing an undefined `IDENT` is a compile error unless the `#if` is
    itself inside an already-inactive/dead branch, matching the existing
    dead-branch behavior of `#ifdef`/`#ifndef`/`#include`.
  - `#if` frames nest and interoperate freely with `#ifdef`/`#ifndef`.
  - See [docs/DEVELOPERS_GUIDE.md](DEVELOPERS_GUIDE.md#directives).

### Fixed

- **`#ifdef NAME` no longer requires the constant's value to equal `1`**:
  - Previously `#ifdef NAME` incorrectly returned false for any defined
    `const NAME` whose folded value was not exactly `1` (e.g. `const NAME = 0;`
    was treated as "not defined"). It now correctly returns true whenever
    `NAME` is a defined constant, regardless of its value.
  - `#ifndef NAME` is unaffected in intent (true when not defined) but now
    correctly mirrors the fixed `#ifdef` check.

- **Assembly output metadata preamble and configurable build statistics**:
  - Generated assembly now starts with a HAS preamble comment containing
    compiler version and build timestamp metadata.
  - A `HAS Build Statistics` comment block is now enabled by default and is
    emitted near the top of the output, immediately after the preamble.
  - Added boolean optional CLI switch `--asm-stats` / `--no-asm-stats`
    (`--no-asm-stats` disables the statistics block).

- **`--annotate` CLI flag** for `hasc.cli`, a debug/readability aid for reading
  generated assembly:
  - Fully opt-in and off by default; passing it emits comment-only lines
    interleaved into the output: `; L{n}: <original HAS source line text>`
    before most statements (best-effort - not every statement kind is
    guaranteed to have a line recorded, in which case it is silently
    skipped), plus `; end for` / `; end while` / `; end repeat` markers
    right after the corresponding loop's end label.
  - Zero effect on generated instructions/labels when the flag is not
    passed - verified across the full `examples/*.has` suite on both
    `--cpu 68000` and `--cpu 68020`. Composes with
    `--strip-unused-procs` and `--cpu 68020`.
  - Known limitation: for sources using `#include`, the printed line number
    and quoted text are read from the original, un-expanded file while the
    line bookkeeping is keyed against the pre-processed/expanded text, so
    past an `#include` point the two may not line up. This is cosmetic only
    and does not affect compiled program behavior.
  - See [README.md](../README.md#annotate-generated-assembly-debug-aid).

- **Configurable heap buffer size** in `lib/heap.s` and `scripts/build_game.sh`:
  - The heap now defaults to `10*1024` bytes instead of the previous roughly 138 KiB
    reservation. Pass `-D HEAP_MEMORY=<bytes>` to vasm for a direct heap assembly, or set
    `HEAP_MEMORY=<bytes>` when using `scripts/build_game.sh`; the build helper applies the
    define only to `lib/heap.s`.
  - The heap remains in `bss_c` and therefore consumes CHIP RAM. Keep overrides at or below
    roughly 128 KiB because block lengths are stored as 16-bit word counts. A `141312`-byte
    (138 KiB) override is not allocator-safe until the heap metadata is redesigned, so Jetpac
    should not enable that size yet.

- **Opt-in memory savings for unused graphics modes** in `lib/graphics.s`:
  - Three new assembly-time defines - `DISABLE_320x256`, `DISABLE_640x256`,
    `DISABLE_HAM` - let apps that only use a subset of the three supported
    graphics modes (lores 320x256x32, hires 640x256x16, HAM6 320x256) skip
    reserving the corresponding chip-RAM screen buffer(s), e.g.:
    `vasmm68k_mot -Fhunk -D DISABLE_640x256=1 -D DISABLE_HAM=1 -o graphics.o lib/graphics.s`
    saves ~225,280 of the baseline 327,680 bytes reserved by the `screen`
    section when only lores mode is used. Any combination of the three may be
    defined.
  - The same flags also omit the corresponding mode-specific copper list,
    including its palette and pointer entries, while retaining all copper-list
    labels for assembly and linking compatibility.
  - The buffer labels always stay defined regardless of which defines are
    set, so unrelated code in `graphics.s` still assembles/links; a disabled
    buffer shrinks to a 2-byte placeholder rather than 0 bytes, since an
    entirely empty `bss_c` `screen` section previously crashed `vlink`
    (V0.17a) with an access violation.
  - `SetGraphicsMode()` now refuses to activate a mode whose buffer was
    disabled at assembly time, returning its existing `d0 = -1` error code
    instead of running against the shrunk placeholder buffer. Callers must
    still check the return value (or avoid calling a disabled mode).
  - See [docs/GRAPHICS_LIBRARY_INTERFACE.md](GRAPHICS_LIBRARY_INTERFACE.md#opt-in-memory-savings-disabling-unused-screen-buffers-and-copper-lists).

## [0.9.5] - 2026-08-19

### Fixed

- **Signed byte/word global and extern variables are now sign-extended on load**:
  - Previously, loading a `data`/`bss` section global or an `extern var` byte
    or word into a register always zero-extended it (`andi.l #$FF`/`#$FFFF`),
    regardless of its declared signedness - so a negative value like `-3`
    (`0xFD`) would read back as `253`, silently breaking comparisons/arithmetic
    that depended on the sign (e.g. `if (dx < 0)`).
  - `extern var name: i8;` / `word`/`i16`-typed extern declarations now
    correctly emit `extb.l` (on `--cpu 68020`) or `ext.w`+`ext.l` (on
    `--cpu 68000`) instead of zero-extending.
  - Added an opt-in typed global declaration syntax for `data`/`bss` sections,
    `name: i8 = value;` (also `byte`/`i16`/`word`/etc.), which sign-extends on
    load. The legacy `name.b = value;` / `name.w = value;` suffix syntax is
    unchanged and still zero-extends (existing examples compile to identical
    assembly).
  - See `examples/global_signed_byte_test.has`, `examples/extern_signed_byte_test.has`,
    and `examples/games/signed_global_velocity_demo.has`.

- **`MirrorBobHorizontally` no longer requires `--add-word`** in `lib/bob.s`:
  - Previously always subtracted 16px from the source data-header width,
    assuming every BOB was built with the `--add-word` blitter-scroll padding
    option. For BOBs built without `--add-word` (the common case), this
    underflowed the visible-span calculation and made the call fail
    (return `-1`) for any handle whose stored width was `<= 16`, and produced
    a horizontally-truncated mirror for wider ones.
  - Fixed to bit-reverse the entire stored row (all chunks) instead of
    assuming a trailing 16px scroll chunk, so the function now works
    regardless of whether the source BOB used `--add-word`.
  - `examples/tests/compiler/bob_mirror_format_test.has` rewritten with a
    plain (non-`--add-word`) fixture and hand-verified expected mirrored
    values; `examples/tests/compiler/bob_mirror_api_test.has` now exercises
    the previously-broken 16px-wide case successfully.

### Changed

- **RNG bounded-value generation fixed** in `lib/helpers.s`:
  - Corrected rejection-mask construction so `RndMaxAMOS()` remains efficient
    and uniform for ordinary bounds such as `2`, `3`, `100`, and `256`.
  - Invalid bounds now return `0`, including values outside the 24-bit source
    domain; `max == 0x1000000` remains valid.
  - `SeedRnd()` now explicitly returns `0` in `d0`, matching its documented
    `void` contract.
- **RNG runtime contract documented** in `docs/LIBRARY_REFERENCE.md`:
  - `RndMaxAMOS(max)` uses half-open bounds `[0, max)` and returns `0` for
    `max <= 1` or `max > 0x1000000`; `max == 0x1000000` is valid.
  - `Rnd()` and `RndAMOS()` return raw 24-bit LCG output (`0..0xFFFFFF`).
  - `SeedRnd()` is deterministic for repeatable sequences, and the RNG is not
    suitable for security or cryptographic use.

### Added


- **Opt-in Motorola 68020 target completed**:
  - Added `--cpu {68000,68020}`, with `68000` remaining the default. The default
    output and explicit `--cpu 68000` output remain byte-for-byte identical.
  - Centralized indexed-address lowering now serves primitive 1D reads/stores,
    typed-pointer reads/stores, struct-array member reads/stores, two-dimensional
    reads/stores, and address-of operations.
  - Under `--cpu 68020`, legal `.l` scaled operands use `*2`, `*4`, or `*8` for
    supported element/struct strides. Legal struct field displacements can be
    folded into the same operand; larger or unsupported displacements retain
    explicit arithmetic.
  - Arbitrary strides retain `mulu.w` when representable; strides above the
    16-bit multiply range use full-width shift/add lowering. Constant indexes
    remain direct offsets, and byte indexing remains unscaled.
  - Matching assembler selection is required: use `-m68000` for baseline output
    and `-m68020` for scaled output. Memory-indirect, `.w` index, and unrelated
    68020 instruction optimizations remain deferred.

- **Full-extension indexed addressing for `--cpu 68020`** (Phase 1 of
  `docs/CPU_68020_IMPLEMENTATION_PLAN.md`):
  - `lower_indexed_address()` now emits scaled indexed operands with
    displacements outside the previous -128..127 "brief" range (e.g.
    `1000(a0,d1.l*4)`) when the target CPU supports full-extension addressing,
    instead of raising an error or falling back to explicit shift/add
    arithmetic. `TargetSpec.for_cpu(M68020)` sets
    `supports_full_index_extension=True`; `--cpu 68000` is unaffected and
    continues to reject out-of-range displacements the same way as before.
  - Applies to dynamic array/pointer indexing and struct-array field access
    in `hasc/codegen_indexed_address.py`. The `--cpu 68000` default output
    path is unchanged (verified byte-identical against prior committed output).
  - Reachable today for dynamic array/pointer indexing with large per-element
    strides; see `examples/cpu68020_dynamic_large_index.has`. Struct-array
    field access also folds into this path, but scaled struct addressing is
    only enabled when a struct's total size is exactly 2, 4, or 8 bytes, so no
    real HAS struct layout can currently exceed the brief-range displacement
    for that case (see `examples/cpu68020_struct_array_indexing.has`); the
    out-of-range struct-field path is covered only by direct unit tests of the
    lowering helper.

- **`.w` index selection via conservative range analysis for `--cpu 68020`**
  (Phase 2 of `docs/CPU_68020_IMPLEMENTATION_PLAN.md`):
  - Added `index_fits_word_range()` in `hasc/indexed_address.py`, which
    returns `True` only when an index expression is a compile-time constant
    within the signed 16-bit range (-32768..32767).
  - When true and the target supports scaled indexing (68020 only),
    `lower_indexed_address()` emits a `.w`-sized index register (e.g.
    `4(a0,d1.w*8)`) instead of the previous always-`.l` operand (e.g.
    `4(a0,d1.l*8)`), producing a smaller/faster operand on 68020.
  - Applied at four call sites in `hasc/codegen_indexed_address.py`: struct-array
    member read and store, array store, and typed-pointer store, wherever a raw
    constant index reaches the indexed-address lowering helper. Typed-pointer
    reads and address-of paths are intentionally excluded (scope decision;
    those paths already constant-fold differently).
  - `--cpu 68000` output is completely unaffected: the `.w` gate requires
    `TargetSpec.supports_scaled_index`, which is only set for 68020.

- **Struct field displacement folding for arbitrary strides on `--cpu 68020`**:
  - `emit_struct_array_read()` and `emit_struct_array_store()` in
    `hasc/codegen_indexed_address.py` now fold a struct field's
    `field_offset` directly into the indexed-addressing operand's
    displacement (e.g. `8(a0,d1.l)`) instead of emitting a separate
    `add.l #8,d1`-style instruction, for struct sizes outside the `{2, 4, 8}`
    scaled-addressing set. This closes part of the gap noted in Phase 1
    above, where struct-array addressing only benefited structs of exactly
    2, 4, or 8 bytes: real-world structs such as the 10-, 11-, and 29-byte
    `explosions`, `Enemy`, and `bullet` structs in
    `examples/games/launchers/launchers.has` now save one instruction per
    struct-field access on 68020.
  - Gated on `codegen.target.supports_scaled_index` (68020 only) and either
    the field offset fitting the signed 8-bit brief-displacement range
    (-128..127) or `target.supports_full_index_extension` for larger
    offsets. `--cpu 68000` output is completely unaffected and continues to
    use the explicit `add.l`-style instruction.
  - Hardened the displacement-range validation in `lower_indexed_address()`
    (`hasc/indexed_address.py`) to apply the brief-range check to any
    non-zero displacement, not only scaled ones, whenever the target lacks
    full-extension support. This is a correctness guard and does not change
    behavior for existing callers.

- **Native 32-bit `muls.l`/`divsl.l` for `*`, `/`, `%` on `--cpu 68020`** (Phase 4
  of `docs/CPU_68020_IMPLEMENTATION_PLAN.md`):
  - `TargetSpec.supports_32bit_muldiv` (`hasc/target.py`) is `True` only for
    `--cpu 68020`. When set, `*`/`/`/`%` on `int`/`long` operands in
    `hasc/codegen.py` now emit a single `muls.l` (multiply) or `divsl.l`
    (divide/modulo, with the remainder captured directly from the paired
    64-bit result register pair) instead of the 68000-only 16-bit-operand
    sequences (`ext.l`+`ext.l`+`muls.w` for multiply; `ext.l`+`divs.w`+`ext.l`
    for divide; `ext.l`+`divs.w`+`swap`+`ext.l` for modulo).
  - **Behavior change on `--cpu 68020` only**: HAS has always required
    multiply/divide/modulo constant operands to fit the signed 16-bit range
    (`-32768..32767`) because the underlying 68000 instructions are
    16-bit-operand only; this restriction is unchanged on `--cpu 68000` (the
    default). Under `--cpu 68020`, this compile-time restriction is now
    **lifted** for `*`, `/`, `%`: full 32-bit constant and runtime operands
    are supported natively, matching what users would expect from a 32-bit
    `int`/`long` type. This is a genuine capability upgrade for 68020 users,
    not just a speed optimization.
  - Division/modulo by a constant `0` remains a compile-time error on both
    targets. See `tests/test_codegen_68020_arithmetic.py`.

- **Native `extb.l` for signed byte-to-long sign extension on `--cpu 68020`**
  (Phase 4 of `docs/CPU_68020_IMPLEMENTATION_PLAN.md`):
  - `TargetSpec.supports_extb_l` (`hasc/target.py`) is `True` only for
    `--cpu 68020`. When set, the two codegen call sites in `hasc/codegen.py`
    that sign-extend a signed `byte` local variable load and a signed
    `byte` stack-parameter load now emit a single `extb.l` instead of the
    68000 two-instruction `ext.w`+`ext.l` sequence.
  - This is a pure optimization: unlike the `muls.l`/`divsl.l` change above,
    there is no compile-time-restriction difference between targets. The
    same signed-byte-arithmetic source compiles successfully under both
    `--cpu 68000` and `--cpu 68020`; only the emitted instruction count
    differs. See `examples/cpu68020_extb_sign_extend.has`.

- **Bare-metal millisecond delay via CIA-A hardware timer**:
  - Added `lib/timer.s` with `WaitMs(ms: int) -> void`, a busy-wait driven by
    CIA-A Timer A one-shot loads on the PAL E-clock (709379 Hz), chained in
    `<=90ms` chunks to work around the CIA's 16-bit timer width.
  - Uses CIA-A only (never CIA-B, which `lib/ptplayer.s` owns for music), so
    `WaitMs` can be used safely alongside music playback.
  - Added `examples/wait_ms_demo.has`, and `scripts/build_example.sh` now
    auto-detects and links `lib/timer.s` when `WaitMs` is used.

- **Exec `AttnFlags` CPU detection support**:
  - Added `lib/cpu.s` with `GetCPUType()`, returning the highest recognized
    68000-through-68060 CPU type reported by Exec.
  - Added HAS constants and the external declaration in
    `examples/includes/cpu_defs.has`, plus the focused
    `examples/cpu_detection.has` usage example.


- **Dependent constant expressions**:
  - `const` initializers may reference constants declared earlier, such as `const B = A + 1;`.
  - Numeric arithmetic, unary signs, parentheses, and existing Q16 conversion remain supported.

- **Mouse button edge API** in `lib/input.s`:
  - Added `GetMouseLBtnPressed`, `GetMouseLBtnReleased`, `GetMouseRBtnPressed`, and `GetMouseRBtnReleased`.
  - Each accessor reports a transition from the latest `ReadMouse` poll and remains valid until the next poll.
- **BOB frame-sequence animation runtime** in `lib/bob_animation.s`:
  - Added create, append, play-once, loop, stop, tick, and destroy operations.
  - `AnimateBob` returns the current BOB handle for direct use with `PasteBob`.
  - Build scripts automatically include the animation, BOB, and heap libraries from `extern` usage.
- **TexturePacker repeated-frame deduplication**:
  - Added opt-in `--deduplicate-frames` to store identical quantized BOB data once.
  - Repeated frames retain descriptor, data, mask, and palette labels as aliases.
  - Default importer behavior remains one complete output file per XML frame.
- **TexturePacker shared descriptor palettes**:
  - Added `--shared-palette`, used with `--shared-palette-file`, to make all atlas BOB descriptors reference one palette block.
  - Avoids duplicate palette words per frame while retaining the existing `CreateBob` descriptor ABI.

## [0.9.0] - 2026-08-11

### Added

- **Conditional compilation directives** `#ifdef`, `#ifndef`, `#else`, `#endif`:
  - Added compile-time branch gating based on `const` declarations.
  - `#ifdef NAME` is true only when `const NAME` is defined and equals `1`.
  - `#ifndef NAME` is true when `NAME` is not defined.
  - Supports nested conditional blocks with optional `#else` branches.

- **DOS-free custom track loader stack** for takeover-mode games:
  - Added runtime library `lib/trackio.s` with direct floppy hardware reads and MFM decode path (no `dos.library` calls):
    - `TrackIoInit`, `TrackIoDone`, `TrackIoGetLastError`, `TrackIoGetFileSize`, `TrackIoReadSector`, `TrackIoReadFile`.
    - Added pre-read size query API so game code can validate destination buffers before `TrackIoReadFile`.
  - Added HAS declarations/constants include: `examples/includes/trackio_defs.has`.
  - Added focused usage example: `examples/trackio_demo.has`.
  - Added ADF container builder: `tools/create_trackio_adf.py` for generating custom data disks compatible with `TrackIoReadFile`.
  - Added dedicated documentation: `docs/TRACKIO_LIBRARY.md` and linked it from `docs/LIBRARY_REFERENCE.md`.

- **Musashi runtime user guide** for Linux-only virtual CPU execution testing:
  - Added `docs/MUSASHI_USER_GUIDE.md` with quickstart, prerequisites,
    expected outputs, troubleshooting, and MMIO PASS/FAIL runtime test authoring.
  - Updated Musashi documentation discoverability links in `README.md` and
    `docs/MUSASHI_RUNTIME_TESTING.md`.

- **Debug logging library documentation** `docs/DEBUG_LIBRARY.md`:
  - Full API reference for `lib/debug.s`: `DebugSetEnabled`, `DebugClear`, `DebugLogStr`, `DebugLogStrRaw`, `DebugLogHex`, `DebugLogInt`, `DebugFlushToDos`.
  - Explains the buffered design and why OS calls cannot be made during OS takeover.
  - Documents buffer limits, overflow policy, and release-build zero-cost pattern.
  - Added `debug.s` row to `docs/LIBRARY_REFERENCE.md`.

### Fixed

- **Codegen register-clobber fix for complex indexed array stores**:
  - Fixed expression normalization so nested parser `Tree` nodes inside `ast.BinOp` are recursively converted before code generation.
  - This prevents losing the left index operand in patterns like `buf[pos + (3 - digit_idx)] = value`, which could previously emit incorrect address computation.
  - Added regression coverage:
    - `tests/test_codegen_basic.py` (`test_complex_index_store_preserves_left_index_operand`)
    - `examples/tests/compiler/index_expr_store_regression.has`

- **Loop `continue` control-flow hardening in optimized assembly**:
  - Prevented a peephole branch-inversion rewrite from collapsing explicit loop-continue jumps in patterns like `if (guard) { continue; }`.
  - This keeps a direct unconditional branch on continue paths to the loop continuation/check label, avoiding rare fallthrough-style regressions in frame-critical update loops.
  - Added dedicated regression tests in `tests/test_codegen_continue_regression.py` covering:
    - single-level `for` continue guard
    - nested `if/else` with continue
    - continue before inline `asm`
    - continue with subsequent array writes
    - continue behavior in `while`, `do-while`, and `repeat` loops

- **Parser optional-slot normalization for declarations and macros**:
  - Fixed transformer handling of Lark optional placeholders so omitted optional grammar parts no longer leak `None` into AST construction.
  - This resolves parse/codegen failures seen in array declarations without explicit size suffixes and in included macro bodies.
  - Affected examples now compile cleanly again:
    - `examples/tests/compiler/array_access_test.has`
    - `examples/tests/compiler/array_comprehensive_test.has`
    - `examples/tests/compiler/arrays_test.has`
    - `examples/tests/compiler/include_test.has`

## [0.8] - 2026-07-31

### Added

- **AmigaDOS file I/O library** in `lib/fileio.s` with HAS interop-friendly wrappers:
  - Added `FileIoInit`, `FileIoDone`, `FileIoErr`, `FileOpen`, `FileClose`, `FileRead`, `FileWrite`, `FileSeek`, `FileDelete`, `FileRename`, `FileLock`, `FileUnLock`, and `FileExamine`.
  - Added HAS declaration/constants include: `examples/includes/fileio_defs.has`.
  - Added takeover-safe usage example: `examples/fileio_demo.has`.
  - Added compiler regression example for missing-file `IoErr` flow: `examples/tests/compiler/fileio_missing_file_ioerr_test.has`.
  - Corrected seek constants to canonical DOS values (`OFFSET_BEGINNING=-1`, `OFFSET_CURRENT=0`, `OFFSET_END=1`).
  - Added helper build script: `scripts/build_fileio_demo.sh`.
  - Added loading-UI hook pattern in `examples/fileio_demo.has` (example-level, not library-level) and documented the flow in `docs/FILE_IO_LIBRARY.md`.
  - Added dedicated API guide: `docs/FILE_IO_LIBRARY.md` and linked it from `docs/LIBRARY_REFERENCE.md`.
  - Intended runtime pattern is explicit: `ReleaseSystem()` before DOS I/O, `TakeSystem()` after DOS I/O.

- **Linux-only Musashi runtime-test scaffolding** for selected execution tests:
  - Added pinned Musashi lock file: `tools/musashi.lock`.
  - Added Linux scripts:
    - `scripts/setup_musashi.sh` (clone + checkout pinned Musashi ref)
    - `scripts/build_musashi_runner.sh` (build local host runner)
    - `scripts/test_runtime_musashi.sh` (compile/assemble/execute selected runtime tests)
    - `scripts/update_musashi_pin.sh` (refresh lock to an exact new commit)
  - Added host runner source: `tools/musashi_runner/has_musashi_runner.c`.
  - Added selected runtime smoke examples and manifest:
    - `examples/runtime_musashi/smoke_mmio_pass.has`
    - `examples/runtime_musashi/proc_math_branch_pass.has`
    - `tests/runtime_musashi_manifest.txt`
  - Added optional pytest wrapper: `tests/test_runtime_musashi.py`.
  - Added documentation: `docs/MUSASHI_RUNTIME_TESTING.md`.
  - This tier is explicitly Linux-only for now and intended for on-demand runtime
    emulation checks, while existing parser/codegen/link tests remain unchanged.

- **VBCC interop test wrappers**:
  - Added `scripts/tests/test_vbcc_interop.sh` and `scripts/tests/test_vbcc_interop.ps1` as direct entrypoints for the vbcc interop test suite.
  - This provides a consistent cross-platform command surface for contributor and CI-style interop checks.

- **Branchless Scc boolean assignment** and **DBcc counter-loop** codegen fast paths
  (see `docs/CODEGEN_SCC_DBCC_TIPS.md`):
  - `if <comparison> { v = 1 } else { v = 0 }` (and the 0/1-swapped form) now compiles
    to a branchless `cmp`+`Scc`+`andi`+`neg` sequence instead of a branchy if/else with
    labels. Applies to `==`, `!=`, `<`, `<=`, `>`, `>=`, including unsigned comparisons;
    falls back to the normal branchy path for any other pattern (different assignment
    targets per branch, non-0/1 literals, multi-statement branches, etc.).
  - `for i = start to end [by step] { body }` compiles to a single `dbra` instruction
    when `start`/`end`/`step` are compile-time constants and the loop variable `i` is
    never read or written in the body (including via macro expansion or an inline-asm
    `@i` substitution) - eliminating the per-iteration load/compare/increment/store
    entirely. Loops nested inside another active `dbra`-based loop (`for` or `repeat`)
    automatically save/restore the shared `d7` counter register around the inner loop.
  - New example `examples/tests/compiler/scc_dbcc_optimization_test.has` demonstrates both fast paths
    and their general-path fallback cases.
  - New tests in `tests/test_scc_dbcc_codegen.py` cover both optimizations end-to-end
    and unit-test the loop-variable-usage analysis directly.

- **BOB mirror APIs** in `lib/bob.s`:
  - Added `MirrorBobHorizontally(handle) -> int`.
  - Added `MirrorBobVertically(handle) -> int`.
  - Both APIs create a new BOB handle with mirrored data+mask, preserve the source palette pointer, preserve save-background policy (including background allocation when enabled), return the new handle on success, and `-1` on failure.

- **Dead-procedure elimination pass** (`--strip-unused-procs` / `--strip-unused-report`):
  - New module `hasc/reachability.py` performs conservative call-graph analysis after validation and before code generation.
  - Roots are discovered from `public` declarations that point to internal `proc` definitions.
  - Unreachable internal procedures are removed from the AST before assembly is emitted.
  - Three conservative keep-all safeguards prevent incorrect stripping:
    - **Feature off by default** — requires an explicit opt-in flag.
    - **Top-level asm block** — raw `jsr`/`jmp` may reference any label; all procs kept.
    - **No roots found** — keeps everything rather than silently discarding all code.
  - `--strip-unused-report` prints roots, kept, and removed procedure lists to stderr.
  - Three new example files demonstrate all scenarios: `strip_unused_procs_demo.has`, `strip_unused_procs_asm_safe.has`, `strip_unused_procs_no_roots.has`.

- **Example suite split gate** for deterministic regression checks:
  - Added `examples/tests/compiler/negative_examples.txt` manifest for expected-fail examples.
  - Added `scripts/tests/test_examples_split.sh` to enforce:
    - positive examples must compile
    - negative examples must fail
    - non-zero exit code on any mismatch (CI-friendly)
- **GUI ComboBox widget** (`lib/gui.s` / `lib/gui.i`):
  - Added `DrawComboBox(gadget_ptr)` — renders a selectable list from a semicolon-separated, NUL-terminated item string.
  - Normal and selected rows use independent background/text palette pairs (`COMBOBOX_BG`/`COMBOBOX_TCOLOR` vs `COMBOBOX_SELBG`/`COMBOBOX_SELTEXT`).
  - Added `GADGET_TYPE_COMBOBOX = 3`; `DrawGadget` now dispatches combo boxes transparently.
  - Added `COMBOBOX` struct (26 bytes, `gui.i`): offsets `0..19` are layout-compatible with `GADGET`.
  - Added end-to-end example `examples/combobox_demo.has`.

- **`DrawMsgBoxCaption` function** (`lib/gui.s` / `lib/gui.i`):
  - Added `DrawMsgBoxCaption(x, y, w, h, bg, border, caption, str, tc)` — bordered window with an optional title caption rendered in the top border row.
  - Caption is clipped to the available text width (`w/8 - 2` chars) automatically.
  - `DrawMsgBox` is now a thin wrapper calling `DrawMsgBoxCaption` with `caption = 0`; existing code is unaffected.
  - Added end-to-end example `examples/msgbox_caption_demo.has`.

- **GUI library documentation** updated in `docs/GUI_LIBRARY.md`:
  - Added `DrawMsgBoxCaption` and `DrawComboBox` API references.
  - Added `COMBOBOX` struct field table.
  - Updated `DrawGadget` dispatch table and `extern func` declaration snippet.


  - Added `DrawEditBox(x,y,w,h,bg,border,text_ptr,tc,cursor_pos,cursor_vis)` single-line editable text field renderer.
  - Added `EditBoxProcessKey(text_ptr,max_len,cursor_pos_ptr,scancode)` for scan-code-driven insert/delete/cursor movement.
  - Added `EditBoxPollKey(text_ptr,max_len,cursor_pos_ptr)` convenience wrapper consuming `keyboard.s` `current_key`.
  - Added `GADGET_TYPE_EDITBOX=2` and `EDITBOX_*` struct layout (28 bytes, `0..19` layout-compatible with `GADGET`).
  - `DrawGadget(gadget_ptr)` now dispatches edit boxes (type 2), including focused border and cursor visibility via `EDITBOX_FLAGS`.
  - Added end-to-end example `examples/editbox_demo.has`.

### Changed

- Documentation clarification: README and compiler developer guidance now explicitly define HAS as C-like surface syntax with assembly-first semantics and maintainer guardrails against feature drift. This is documentation-only; compiler behavior is unchanged.
- Changelog note style guidance: future entries that affect emitted code should include a short "Assembly impact" note (for example: "Assembly impact: no emitted-instruction change" or "Assembly impact: fewer branches in boolean lowering") so codegen cost implications are easy to scan.

- **Longword alignment for every emitted section**:
  - Code generation now emits `cnop 0,4` immediately after every `SECTION` directive
    (`data`/`data_c`, `bss`/`bss_c`, `code`/`code_c`), guaranteeing the first label in
    each section starts on a 4-byte boundary regardless of linking order.
  - This is in addition to the existing per-variable `even` alignment already emitted
    for word/long data and bss variables.
  - Extended the same convention to the standalone asset-generator tools
    (`tools/bob_importer.py`, `tools/c64_font_converter.py`, `tools/frame_merger.py`,
    `tools/iff_importer.py`, `tools/sprite_importer.py`,
    `tools/texturepacker_atlas_importer.py`, `tools/tile_importer.py`): every
    `SECTION` directive they emit is now immediately followed by `CNOP 0,4`.
  - Fixed `tools/frame_merger.py` to strip the redundant per-file `CNOP` line from
    each input frame file when consolidating multiple frame files under one merged
    `SECTION` (it already stripped the per-file `SECTION`/`XDEF` lines the same way).

- **Parameter increment/decrement codegen semantics**:
  - Pre/post `++` and `--` on procedure parameters now preserve parameter storage semantics for both stack and `__reg(...)`-annotated extern-style register parameters.
  - This aligns generated code with expected mutation behavior when parameter-backed lvalues are used in update expressions.

- **Statement-form increment/decrement codegen tightening**:
  - Standalone `++`/`--` statements now emit direct storage/register updates without loading an unused temporary result register.
  - Expression semantics are unchanged: post-increment/post-decrement in value contexts still preserve old-value behavior.

- **Documentation drift cleanup** across README and docs:
  - Updated README project structure to match current `hasc/` and `tools/` layout.
  - Replaced stale/missing documentation links with existing targets.
  - Corrected outdated example references and sprite-tool cross-links.
  - Aligned contributor/developer docs with current version and example-driven testing workflow.

- **BOB lifecycle update** in `lib/bob.s`:
  - `DestroyBob(handle)` now frees mirrored owned data/mask buffers for handles created by mirror APIs, in addition to freeing background buffer (if present) and runtime struct.

- `extern func` call emission now honors `__reg(...)` parameter annotations during code generation.
  - Register-annotated extern args are loaded into declared registers before `jsr`.
  - Non-annotated extern args continue to use right-to-left stack passing.
  - Stack cleanup now reflects only stack-passed extern args for mixed signatures.
- Updated example startup style in `examples/execution_order_demo.has` and `examples/tests/compiler/push_pop_test.has` to use explicit startup `asm` bootstrap (`jsr ...` + `rts`) instead of top-level `call` statements.
- Updated `examples/return_values.has` manual return-register demonstration to valid explicit assembly (`move.l d0,result`) instead of pseudo-variable usage.
- Updated `examples/tests/compiler/heap_test.has` to valid HAS section syntax for heap buffer declaration (`bss` + array declaration) and parser-compatible comment style.
- Added extern ABI behavior examples:
  - `examples/extern_reg_params.has` (all-register extern params)
  - `examples/extern_mixed_params.has` (mixed register + stack extern params)
  - `examples/extern_stack_only.has` (stack-only extern params)
- GUI keyboard split for EditBox polling:
  - Moved `EditBoxPollKey` implementation from `lib/gui.s` to new `lib/gui_keyboard.s`.
  - Updated build integration/dependency closure to include `gui_keyboard.s` when GUI/editbox symbols are used.

### Fixed

- Resolved all previously identified stale positive-example failures in split-gate checks:
  - `examples/execution_order_demo.has`
  - `examples/tests/compiler/push_pop_test.has`
  - `examples/tests/compiler/heap_test.has`
  - `examples/return_values.has`
- Example split gate now passes with:
  - Positive suite: 79/79
  - Negative suite: 5/5 expected failures
- Added validator diagnostics for invalid extern register signatures:
  - duplicate register assignments in a single `extern func` signature
  - reserved register usage (`a6`, `a7`) in `extern func` params
- **68000 even-address alignment in the BSS section emitter**: a byte-sized reservation
  (`ds.b`) immediately followed by a word/long reservation could previously place the
  word/long variable on an odd address, which triggers a 68000 address error at runtime.
  The BSS emitter now tracks the running byte offset per section and inserts an `even`
  directive only when a word/long variable (or a struct containing any word/long field)
  would otherwise start at an odd address.
- **Removed redundant `even` directives in the DATA section emitter**: it previously
  emitted `even` unconditionally before every single variable regardless of whether it
  was needed. It now uses the same offset-tracking logic as the BSS fix above, so
  byte-only data and already-aligned word/long data no longer get a pointless `even`.
  Generated assembly is unaffected in correctness, only smaller/cleaner. No HAS syntax
  changes.

#### GUI Widget Library (`lib/gui.s` / `lib/gui.i`)
- **`DrawButton(x, y, w, h, bg, border, label, tc)`**: Clickable button gadget with centred label.
  - Renders a **3D raised effect**: flat `bg` fill, `border`-coloured highlight on top and left edges, colour-0 (black) shadow on bottom and right edges.
  - Horizontal centering: `cx = (x + (w − label_px) / 2) / 8` (pixel-exact, snapped to char grid).
  - Vertical centering: `cy = (y + h/2) / 8` (rounds to nearest char row; use `h ≥ 24` for perfect 7 px inner gap).
- **`GuiPollMouse()`**: Per-frame mouse event accumulator.
  - Reads `GetMouseDX/DY` and accumulates into internal `gui_abs_mouse_x/y` (clamped to screen bounds; mode-aware).
  - Leading-edge detection on left button → `gui_lbtn_edge` flag.
  - Must be called once per frame after `ReadMouse()`.
- **`GuiHitTestRect(x, y, w, h)`**: Returns 1 if the left button was just pressed inside the given pixel rect. Suitable for inline buttons in HAS without a GADGET struct.
- **`GuiHitTest(gadget_ptr)`**: Same click detection driven by a GADGET struct.
- **`GetGuiMouseX()` / `GetGuiMouseY()`**: Zero-frame accessors returning the current accumulated absolute mouse pixel position as a signed long. Use these to feed a hardware sprite cursor.
  - **`DrawGadget(gadget_ptr)`**: Struct-based widget dispatcher. Type 0 → `DrawMsgBox`, type 1 → `DrawButton`.
- **GADGET struct** (20 bytes, defined in `lib/gui.i`): `X, Y, W, H, BG, BORDER, TEXT (long), TCOLOR, TYPE`.
- **Hardware sprite mouse cursor** in `examples/msgbox_demo.has`:
  - 11-line classic arrow shape defined in a `data cursor_data:` section (fast RAM; `CreateSprite` copies to chip RAM).
  - Palette: color1 = white (`$FFF`), color2 = light-grey (`$CCC`), color3 = mid-grey (`$888`).
  - Initialised with `CreateSprite(0, &cursor)` + `ApplySpritePalette(0)` + `ShowSprite(0)`.
  - Updated every VBlank: `SetSpritePosition(0, GetGuiMouseX(), GetGuiMouseY())`.
- **`scripts/build_msgbox_demo.sh`**: End-to-end build script compiling, assembling, and linking all eight objects for the GUI demo.
- **New documentation**: [`docs/GUI_LIBRARY.md`](GUI_LIBRARY.md) — full API reference for the GUI widget library.

### Changed
- **`DrawButton` rendering** changed from a uniform `DrawBox` border to a **3D raised gadget** style (bright top/left highlight, black bottom/right shadow). Visual appearance now clearly distinguishes buttons from message-box windows.
- **`DrawButton` vertical centering** formula changed from `(y/8) + (h/8−1)/2` to `(y + h/2) / 8`, which rounds to the nearest character row rather than the topmost. For `h = 16`, text is now placed in the lower half of the button face instead of starting at the top border pixel.
- **`examples/msgbox_demo.has`** button dimensions updated from `(120, 240, 80, 16)` to `(100, 232, 120, 24)` to achieve perfect 7 px inner gap centering and give the button a standard Amiga gadget proportion. Window 4 height reduced from 48 to 40 px to accommodate the taller button within the 256-line screen.
- **`lib/gui.i`** updated with `XREF` declarations and HAS `extern func` comment templates for `DrawButton`, `GuiPollMouse`, `GuiHitTest`, `GuiHitTestRect`, `GetGuiMouseX`, and `GetGuiMouseY`.

### Added
- **`#pragma strict16arith(on|off)`**: New compile-time control for 68000 word arithmetic safety checks.
  - `off` (default): preserves permissive behavior for dynamic arithmetic.
  - `on`: requires arithmetic operands used by `muls.w` / `divs.w` paths to be provably safe signed 16-bit values.

### Changed
- Optimized comparison branch emission now selects unsigned branch opcodes (`blo`, `bls`, `bhi`, `bcc`) when operand types are unsigned.
- Stack-based signed narrow parameters (`byte`, `word`) are now sign-extended correctly during loads.

### Fixed
- Removed incorrect signed division-by-power-of-two rewrite to `asr`, preserving `divs.w` semantics for negative values.
- Fixed duplicate RHS evaluation in non-constant division code paths.
- Added codegen diagnostics for constant `*`, `/`, `%` operands outside signed 16-bit range where 68000 word arithmetic is required.
- Added diagnostics for constant divide/modulo by zero.

## [0.4] - 2026-02-05

### New Features

#### Language Enhancements
- **Automatic Q16.16 Floating-Point Conversion**: Natural decimal syntax
  - Write floating-point literals directly: `2.5`, `0.98`, `43.55`
  - Compiler automatically converts to Q16.16 fixed-point format at compile-time
  - Formula: `Q16.16 = int(float_value × 65536)`
  - Works in constants, data sections, and inline literals
  - Zero runtime overhead - all conversion happens during compilation
  - See [docs/Q16_AUTOMATIC_CONVERSION.md](Q16_AUTOMATIC_CONVERSION.md) for details
  - Examples: [q16_float_test.has](../examples/tests/compiler/q16_float_test.has), [q16_comprehensive_test.has](../examples/tests/compiler/q16_comprehensive_test.has)

### Documentation
- Added comprehensive Q16 automatic conversion documentation
- Updated README with Q16.16 fixed-point feature
- Added example files demonstrating float to Q16 conversion

### Fixed
- Documented that `extern func` calls are currently emitted with stack-based argument passing even when `__reg(...)` annotations are present, matching the existing hand-written routines in `lib/`

## [0.3] - 2026-01-29

### New Features

#### Language Enhancements
- **Native Keyword**: Zero-overhead assembly functions with `native` keyword
  - Eliminates stack frame setup/teardown (`link`/`unlk` instructions)
  - Requires all parameters to be register-based (`__reg`)
  - No local variable allocation allowed
  - Ideal for performance-critical assembly-only functions
  - See [docs/NATIVE_KEYWORD.md](NATIVE_KEYWORD.md) for details

- **Struct Pointer Arrow Operator**: C-style arrow syntax for cleaner code
  - `p->field` as syntactic sugar for `(*p).field`
  - Significantly improves code readability
  - Same performance as explicit dereference
  - Both syntaxes supported and produce identical assembly
  - See [docs/STRUCT_POINTERS.md](STRUCT_POINTERS.md) for details

#### Tools
- **Tile Graphics Importer**: New `tile_importer.py` tool for converting tile-based graphics

#### Documentation
- Comprehensive documentation for native keyword feature
- Updated struct pointer documentation with arrow operator examples
- Removed deprecated DBRA loop syntax documentation
- Added native keyword to VS Code extension syntax highlighting
- Updated README with new features

### Improvements
- VS Code extension now recognizes `native` keyword
- "Go to Definition" and hover support for native functions
- Better organization of asset conversion tools in documentation

## [0.2] - 2025-12-31

### Major Features

#### Core Language
- Complete Motorola 68000 code generation pipeline
- Strong type system with automatic type promotion
- Procedures with forward declarations (`func` keyword)
- External function imports (`extern func` keyword)
- Multiple memory sections (code, data, bss) with proper alignment
- Constants with compile-time evaluation
- Structs with field access
- Comprehensive operator support:
  - Arithmetic: +, -, *, /, %
  - Bitwise: &, |, ^, ~
  - Shift: <<, >>
  - Logical: &&, ||, !
  - Comparison: ==, !=, <, >, <=, >=
  - Pointer: &, *
  - Assignment: =, +=, -=, *=, /=, etc.
  - Increment/Decrement: ++, --

#### Advanced Features
- External Python code generation via `--generate` flag
- Macro system with parameter substitution
- Inline Python execution with `@python` directive
- Include system with cyclic dependency detection
- Inline assembly support with `asm { }` blocks
- Register manipulation with `getreg()` and `setreg()` intrinsics

#### Arrays and Pointers
- Single and multi-dimensional array support
- Array initialization with literal values
- Pointer arithmetic and dereferencing
- Address-of operator (`&`)
- Dynamic array access with computed indices

#### Control Flow
- if/else statements
- for loops (C-style)
- while loops
- do-while loops
- break and continue statements
- 68000-specific `dbra` loop optimization

#### Register Allocation
- Smart register allocator with data (d0-d7) and address (a0-a6) registers
- Calling convention compliance (caller-save/callee-save)
- Spill-to-stack when registers exhausted
- Frame pointer management with `link`/`unlk` instructions
- Register parameter passing via `__reg()` annotation

#### Amiga-Specific Features
- Hardware register access (CUSTOM, CIA, etc.)
- Graphics library interface (copper lists, sprites, blitter)
- HAM6 (Hold-And-Modify) graphics mode support
- Heap management primitives
- System library integration (Exec, Graphics, etc.)

#### Validation and Error Handling
- Two-pass semantic validation
- Symbol resolution (constants, variables, functions)
- Type checking with promotion rules
- Array bounds validation
- Circular dependency detection
- Informative error messages with line numbers
- `#warning` and `#error` preprocessor directives

#### Code Generation
- Optimized instruction selection for 68000
- Efficient address mode usage
- Expression evaluation with register reuse
- Stack frame optimization
- PC-relative addressing where appropriate
- Proper instruction sizing (.b, .w, .l suffixes)

### Tools and Scripts
- `build.sh` - Automated vasm/vlink build script
- `create_disk.sh` - Amiga ADF disk creation utility

### Documentation
- Comprehensive README with quick start guide
- Language feature tutorials and examples
- Compiler architecture documentation
- Implementation details for all subsystems
- Step-by-step Python integration guide

### Examples
- 60+ example programs covering all features
- Basic examples (variables, types, operators)
- Control flow demonstrations
- Array and pointer usage
- Advanced features (macros, Python)
- Amiga-specific examples (graphics, hardware)
- Code generation examples

### Known Issues
- No floating-point support (68000 has no FPU)
- Limited struct support (no nested structs)
- No cross-procedure optimization

### Technical Details
- Parser: Lark-based EBNF grammar
- AST: Dataclass-based strongly-typed tree
- Validator: Two-pass symbol resolution
- Code Generator: ~2500 lines with full 68000 instruction support
- Target: Motorola 68000 (Amiga 500/1000/2000)
- Output: vasm-compatible assembly

---

## [0.1] - 2025-12-01 (Initial Prototype)

### Initial Features
- Basic parser with Lark
- Simple procedure definitions
- Variable declarations
- Data and code sections
- Inline assembly support
- Basic code generation

---

## Future Plans

### Planned for 0.3
- Floating-point library integration
- Enhanced optimization passes
- Improved error messages with suggestions
- Nested struct support
- Cross-procedure inlining
- Dead code elimination

### Long-term Goals
- Debugger integration
- IDE language server support
- Standard library expansion
- Profile-guided optimization
- Additional target platforms (68030 and later)
- Built-in unit testing framework

---

**Note**: This project is in constant development. Features and APIs may change between versions.
