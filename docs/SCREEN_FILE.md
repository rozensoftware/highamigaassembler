# Screen files (`.scr`)

A `.scr` file describes one Amiga screen for a HAS game. Format 1 covers the
display mode and a background. Format 2 adds a lores tileset and a maze map.
Format 3 places BOB and animation instances, named Empty rectangles, and
records whether init paints both chip buffers.

`hasc` compiles HAS text. A `.scr` document is exported to HAS first:

```bash
.venv/bin/python3 tools/scr_export.py path/to/screen.scr
.venv/bin/python3 tools/scr_export.py path/to/screen.scr --validate
.venv/bin/python3 tools/scr_export.py path/to/screen.scr --codebehind-only
.venv/bin/python3 tools/scr_export.py --dispatch --project-root .
.venv/bin/python3 tools/scr_export.py --catalog --project-root .
```

The default output is `<scr-dir>/build/screens/<name>.has`. Pass `-o` to choose
another path. The installed console script is `has-scr-export`. `--codebehind-only`
writes the companion `<name>.has` only when that file is missing. `--dispatch`
writes `build/screens/screen_dispatch.has` and `build/screens/screen_ids.has`.
`--catalog` writes `build/screens/bob_catalog.has` from linked bob and atlas
prefabs.

RozGEfAC opens `.scr` files in the Screen editor. The project screen mode is
locked. The editor sets the background, loads a 16 or 32 pixel PNG/IFF grid or
TexturePacker XML tileset, paints the maze, and places BOBs and animations
from the **BOBs** dock. The tile picker draws that tileset as a packed sheet
in the source PNG layout, with no gaps between tiles, so connected art stays
readable. A TexturePacker tileset uses the companion sheet PNG. Click a tile
to select it. When the tileset `#import` uses `palette=game`, the
preview quantizes BOB and tile pixels to that shared palette. Placed animations play on the canvas at 50 Hz while
**Show Animation** is checked. Uncheck it to stop the clips and keep the
current frame still while editing.
**First screen** marks the screen shown when the game starts. Only one
`.scr` or `.sscr` can have that tick; checking it clears the tick on every
other screen.
The editor selects one tile, one placed BOB, animation, or Empty, or nothing,
and shows that choice as **Selected:**…. A canvas click paints a tile only while a
tile or erase is selected. Left-clicking a placed object selects it and clears
the tile. Escape clears the selection.
Double-click a `.scr` in the Project tree to open it.
Double-click the companion `.has` to open the HAS editor. **Add Asset…** with
Kind **Screen** configures a new `assets/<name>.scr`: the project screen mode,
background color register or PNG/IFF, and an optional lores PNG/IFF or TexturePacker XML tileset. A tileset writes a format 2 maze with
every cell empty. Creating a screen also writes `assets/<name>.has` when that
companion does not already exist. Kind **Animation** writes
`assets/<name>.anim`. The **BOBs** dock always lists **Empty** first, then
linked `#import bob` assets, imported atlas frames, and saved `.anim` clips.
Atlas **Properties** check frames to add or remove those BOBs from the `#import`
and the paste list. Drag a prefab onto the screen, or click
the prefab and then click the canvas. Left-click a placed object to select and
move it. A selected Empty shows resize handles. Right-click a placed BOB or animation to edit Name, Visible, Priority,
Opaque, and Spot. That properties dialog is three times as wide as its content hint.
The Spot preview offers the four corners, center, or a pixel chosen with the mouse.
Right-click an Empty to edit Name, Active, X, Y, W, and H. The Amiga program
never draws Empty rectangles.

## Animation clips (`.anim`)

An `.anim` file is a project document, like `.scr`. It is not a `#import`
kind and does not appear in `rozgefac_assets.has`.

```
ANIM walk
DELAY 4
TYPE loop
FRAME PREFAB walk_walk_0 FROM "walk.xml" FRAME walk_0
FRAME PREFAB walk_walk_1 FROM "walk.xml" FRAME walk_1
```

```bash
.venv/bin/python3 tools/anim_export.py path/to/walk.anim --validate
```

- `ANIM` is a HAS identifier. Names stay unique among clips and among bob or
  atlas prefab labels.
- `DELAY` is one value for every frame, in `AnimateBob` ticks (`1..65535`).
- `TYPE` is `loop` (`PlayBobAnimation(..., 1)`) or `once`
  (`PlayBobAnimation(..., 0)`).
- Each `FRAME` names a linked bob prefab or atlas frame with the same
  `PREFAB` / `FROM` / optional `FRAME` rules as a format 3 `BOB`. Animations
  cannot nest other animations.

The Animation editor builds the frame strip, sets delay and Loop / One shot,
and previews the clip at 50 Hz. Drop a bob or atlas frame onto the strip, or
click a prefab in the **BOBs** dock and then **Add frame**.

## Format 1

```
SCREEN color_lores
FORMAT 1
MODE 320x256x32
BACKGROUND COLOR 4
```

```
SCREEN picture_hires
FORMAT 1
MODE 640x256x16
BACKGROUND IMAGE "assets/title.png"
DITHER none
```

Rules:

- `SCREEN` is a HAS identifier. The exporter emits `scr_<name>_show`.
- `FORMAT` is `1`, `2`, or `3`.
- `MODE` is `320x256x32` (`SetGraphicsMode(0)`) or `640x256x16` (`SetGraphicsMode(1)`).
- Optional `FIRST` is `yes` or `no`. The default is `no`. `FIRST yes` marks the
  screen that `ScreenStart()` shows. Only one `.scr` or `.sscr` in the project
  may be `FIRST yes`. When no screen is marked, the start screen is the first
  sorted screen name.
- `BACKGROUND` is `COLOR` with a color-register index, or `IMAGE`
  with a PNG/IFF path relative to the `.scr` file. The index is `0..31` for
  `320x256x32` and `0..15` for `640x256x16`. Empty maze cells and a solid
  backdrop fill the bitplanes with that register. The visible color comes from
  the active palette: the default `SetGraphicsMode` copper palette, the tileset
  palette, or the first placed BOB/ANIM palette.
- Optional `DITHER` is `none`, `fs`, or `ordered`. The default is `fs`, matching
  `#import image`. `DITHER` is valid only with `BACKGROUND IMAGE`.
- Blank lines and `//` comments are ignored.
- Unknown keys, duplicate keys, a missing background, or an unsupported mode fail
  validation.

HAM6 and dual playfield are outside these formats. Picture import converts the
source to the screen mode and places it on a canvas of that mode resolution.
A picture that already fits keeps its size and is centered. A picture larger
than the canvas is scaled down until it fits. Transparent pixels use a black
backdrop. The Screen editor preview shows that converted canvas. Chip data is
stored at compile time. The Amiga program does not decode PNG or IFF at runtime.

## Format 2

```
SCREEN maze_lores
FORMAT 2
MODE 320x256x32
BACKGROUND COLOR 0
TILESET "assets/maze_tiles.png"
TILE 16
MAP
1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1
...
```

A TexturePacker tile atlas uses the same keys:

```
TILESET "assets/tiles.xml"
TILE 16
```

Format 2 requires `TILESET`, `TILE`, and `MAP` together.

- `MODE` must be `320x256x32`. A one-screen `.scr` maze stays lores. `BlitTile` itself also stamps mode 1 tiles; scrolling maps use [SSCR_FILE.md](SSCR_FILE.md).
- `BACKGROUND` must be `COLOR`. Combining a full-screen picture palette with a
  tileset palette is later work.
- `TILE` is `16` or `32`. The map is exactly `320/TILE` by `256/TILE`
  (20×16 or 10×8).
- Map cell `0` is empty and leaves the backdrop visible. Cell `1` is tileset
  tile 0, cell `2` is tile 1, and so on. An XML tileset keeps TexturePacker
  sprite order: cell `1` is the first sprite.
- `TILESET` is a PNG/IFF path or a TexturePacker `.xml` path relative to the
  `.scr`. A PNG/IFF width and height must be multiples of `TILE`. An XML
  tileset needs its companion sheet PNG, uniform `TILE`×`TILE` frames, and no
  rotation. Add Asset Kind **Screen** copies that companion PNG with the XML.
- Format 2 rejects hires mode, tile sizes 8 or 64, a missing map, and a map
  whose row or column count does not match the tile size.

A PNG/IFF maze export still emits `#import palette` plus `#import tileset`
with `match_palette=`, a word map in `data`, and a call to `ScrShowTiles`.
An unregistered XML tileset is imported locally and `ScrShowTiles` loads
`<tileset>_palette`. When `rozgefac_assets.has` imports that tileset with
`palette=<name>`, the generated screen HAS declares `extern` for `<name>` and
the tileset label, skips a private palette import, and `ScrShowTiles` loads
`<name>`. Those `palette=` imports must live in the same HAS unit as the BOB
atlas, normally `rozgefac_assets.has`, because the screen object is compiled
alone.

## Format 3

```
SCREEN mine_room
FORMAT 3
MODE 320x256x32
BACKGROUND COLOR 0
DOUBLEBUFFER yes
BOB player PREFAB player FROM "assets/player.png" X 40 Y 80 SPOT center VISIBLE yes PRIORITY 10 OPAQUE no
BOB walk0 PREFAB walk_frame_0 FROM "assets/walk.xml" FRAME walk_0 X 120 Y 90 VISIBLE yes PRIORITY 5 OPAQUE no
ANIM walker PREFAB walk FROM "walk.anim" X 40 Y 80 SPOT tl VISIBLE yes PRIORITY 10 OPAQUE no
EMPTY door X 200 Y 120 W 32 H 16 ACTIVE yes
```

Format 3 keeps the format 1 background rules. Tileset keys are optional; when
present they follow the format 2 lores maze rules. `BOB`, `ANIM`, and `EMPTY`
records come before `MAP`.

- `DOUBLEBUFFER` is `yes` or `no`. The default is `yes`. Mode 0 and mode 1 still
  allocate both chip buffers. `yes` pastes visible BOBs into both buffers at
  init. `no` paints the current buffer only.
- Each `BOB` line names one instance. The instance name is a HAS identifier and
  must be unique on that screen. The Screen editor properties dialog can rename
  that instance.
- `PREFAB` is the `#import bob` label, or the atlas frame label
  (`<atlas>_<frame>`).
- `FROM` is a PNG/IFF path for a bob, or a TexturePacker XML path when `FRAME`
  is present. Paths are relative to the `.scr` file.
- `X` and `Y` are the Spot playfield origin. The origin must lie on the
  screen. The graphic is drawn so that Spot pixel lands on `X`,`Y`.
- Optional `SPOT` is `tl`, `tr`, `bl`, `br`, `center`, or two pixels `x y`
  inside the current frame. Named presets follow the current visible BOB or
  animation frame size, the same size the Screen editor draws. Blit padding
  and `add_word` do not move the origin. Omitted `SPOT` defaults to `tl`, so
  older screens keep the top-left origin.
- `VISIBLE no` still creates the BOB at init and skips the paste.
- Higher `PRIORITY` draws on top. Init pastes lowest priority first.
- `OPAQUE yes` uses paste mode `0`. `OPAQUE no` cookie-cuts with the mask.
- Show resolves the Spot with `BobSpotX` / `BobSpotY` and draws with
  `PasteBobSpot(handle, x, y, mode, spot_x, spot_y)`. `PasteBob` itself still
  takes a top-left corner. `PasteBobSpot` clips a graphic that crosses the
  screen edge, so the on-screen part stays visible.
- Omitted `VISIBLE`, `PRIORITY`, `OPAQUE`, and `SPOT` default to `yes`, `0`,
  `no`, and `tl`.
- Each `ANIM` line places one clip copy. The instance name is a HAS identifier
  and must be unique among `BOB` and `ANIM` names on that screen. `PREFAB`
  must match the clip name inside the `.anim` file. `FROM` is a `.anim` path
  relative to the `.scr`. While the Screen editor is visible, each placed clip
  plays on the canvas at 50 Hz, using that clip's delay and Loop / One shot,
  while **Show Animation** is checked. Unchecking **Show Animation** stops
  playback and holds the current frame. A one-shot clip holds its last frame.
- Format 1 and format 2 reject `ANIM`.
- Each `EMPTY` line names one rectangle. The name is a HAS identifier and must
  be unique among `EMPTY` names on that screen. It may match a `BOB` or `ANIM`
  name because the lookup tables are separate. `X` and `Y` are the top-left.
  `W` and `H` are at least 1, and the whole box must stay on the screen.
  Omitted `ACTIVE` defaults to `yes`. Inactive rectangles stay registered;
  `EmptyHit` skips them. A screen may place at most 32 `EMPTY` records.
- Format 1 and format 2 reject `EMPTY`.

Saving a format 1 or 2 screen after placing a BOB, animation, or Empty, or after
turning double buffering off, writes format 3.

The generated show HAS declares `extern` prefab and palette labels already
imported by `main.has` through `rozgefac_assets.has`. It publishes handles such
as `scr_mine_room_bob_player` and `scr_mine_room_anim_walker`.
`scr_<name>_show` paints the backdrop, registers linked prefabs with
`BobCatalogRegister` when the screen places a `BOB` (up to 256 prefab slots),
creates every static instance with `CreateBob`, creates each animation with
`CreateBobAnimation`,
`AddBobAnimationFrame`, and `PlayBobAnimation`, registers placed names with
`BobRegister` or `BobRegisterAnim`, sets each Spot with `BobSetSpot`, and
pastes the visible ones with `PasteBobSpot`.
`scr_<name>_show` also calls `EmptyMgrReset()` and `EmptyRegister` for each
`EMPTY` when the screen places one. `scr_<name>_release` calls `BobMgrReset()`
so spawned BOBs and placed animations leave with the screen, then zeros the
published handles, and calls `EmptyMgrReset()` when the screen placed an Empty. The
dispatcher calls companion `destroy` first, then `release`. Companion `init`
still returns `scr_<name>_show()`. Call `HeapInit()` once after `TakeSystem()`
and before `ScreenStart()`. A new-project `main.has` already does that. Each
placed animation copy owns one `CreateBob` per clip frame. The default chip
heap is 10 KiB; large clips or many copies may need a bigger `HEAP_MEMORY`.
The stock Makefile links `bob.s`, `bob_animation.s`, `runtime/bob_manager.has`,
and generated `bob_catalog.has` when any `.scr` contains a `BOB` or `ANIM`
line, and rebuilds generated screen HAS when a referenced `.anim` clip
changes.

Companion `action` can test a named Empty rectangle and turn it off:

```has
extern func EmptyFind(name: ptr) -> int;
extern func EmptyHit(x: int, y: int, w: int, h: int) -> int;
extern func EmptySetActive(id: int, active: int) -> int;

proc scr_mine_room_action() -> int
{
    var id: int;

    id = EmptyHit(player_x, player_y, player_w, player_h);
    if (id == EmptyFind("door")) {
        call EmptySetActive(id, 0);
    }
    return 0;
}
```

`EmptyHit` returns the first active rectangle, in placement order, whose
half-open box overlaps the probe, or `-1`. Overlap matches the editor: a
probe overlaps when `x < hx+hw`, `x+w > hx`, `y < hy+hh`, and `y+h > hy`.
A probe with width or height below 1 misses. `EmptyName(id)` returns the
name pointer, or `0`. Inactive rectangles stay registered; `EmptyHit` skips
them. See [LIBRARY_REFERENCE.md](LIBRARY_REFERENCE.md#empty_managerhas--named-empty-rectangles).

Placed animations auto-play. After companion `action` returns `0` (stay), the
dispatcher calls generated `scr_<name>_animate`. Show paints the backdrop
once, captures that clean buffer with `ScrCaptureBackdrop`, pastes the
placed BOBs, and records their rectangles with `BobRememberVisible`.
The animate proc swaps when `DOUBLEBUFFER yes`, ticks animation slots,
restores rectangles whose BOB moved or changed frame from the captured
backdrop with `BobEraseVisible`, then pastes the visible instances by
priority. Unchanged rectangles stay on that buffer. Each double buffer keeps its own previous
rectangles. Screen switches and quit skip the tick. Companion
`action` may still `BobFind` / `BobMove`; leave redraw and swap to the
generated tick on animated screens.

Companion `action` can move a named BOB without keeping the raw handle:

```has
extern func BobFind(name: ptr) -> int;
extern func BobMove(id: int, x: int, y: int) -> int;
extern func BobDrawVisible() -> int;
extern func BobInstantiate(prefab_name: ptr, x: int, y: int) -> int;
extern func SwapScreen() -> int;

proc scr_mine_room_action() -> int
{
    var id: int;

    id = BobFind("player");
    if (id >= 0) {
        call BobMove(id, 48, 80);
    }
    // Redraw the backdrop here, then paste managed BOBs.
    call BobDrawVisible();
    call SwapScreen();
    return 0;
}
```

`BobMove` stores the Spot x/y only. `BobSetSpot(id, kind, custom_x, custom_y)`
sets the origin (`0` tl, `1` tr, `2` bl, `3` br, `4` center, `5` custom).
On a screen with only static BOBs, stock
`main.has` still does not swap; moving BOBs stay an `action` job. Placed BOBs
keep the init stamp so a screen with no movement code still shows them.
`BobInstantiate("enemy", x, y)` spawns from a prefab name and assigns a unique
instance name such as `enemy` or `enemy_2`. Animated screens already redraw
and swap in `scr_<name>_animate` after `action` returns `0`.

## Code-behind

Generated paint HAS stays machine-owned. User logic lives in a companion `.has`
next to the `.scr`. Export rewrites `build/screens/<name>.has` and never rewrites
the companion.

For `assets/mine_room.scr` the companion is `assets/mine_room.has`:

```
// Code behind mine_room.scr. Safe to edit.
// init paints the .scr screen; add your own setup after that.
// action runs once per frame while this screen is current.
// destroy releases anything init created.

#pragma lockreg(a5);

#include "../build/screens/screen_ids.has";

extern func scr_mine_room_show() -> int;

public scr_mine_room_init;
public scr_mine_room_action;
public scr_mine_room_destroy;

code scr_mine_room_code:

    proc scr_mine_room_init() -> int
    {
        return scr_mine_room_show();
    }

    proc scr_mine_room_action() -> int
    {
        // TODO: keyboard, mouse, and other events for this screen.
        // Return 0 to stay. Return SCR_ID_mine_room to switch screens.
        return 0;
    }

    proc scr_mine_room_destroy() -> int
    {
        return 0;
    }
```

`init` starts by applying the values from the `.scr` file, including format 3
BOB create and paste inside `scr_<name>_show()`. Add extra sprites, map state,
or other setup after that call. Companion `destroy` starts empty; generated
`scr_<name>_release` resets the BOB manager. The three companion procs
stay in the file even when the bodies are still stubs.

A root `.scr` companion includes `build/screens/screen_ids.has`. HAS constants
are file-local, so every companion and the generated dispatcher include that
file. Screen ids start at 1 and follow sorted `SCREEN` names. `0` means no
screen.

`action` returns `0` to stay on the current screen, `SCR_ID_<name>` to switch,
or a negative value to leave the game loop.

## Loop ownership

The generated screen HAS, companion HAS, `screen_main.has`, generated
`screen_dispatch.has`, and [`runtime/screen_runtime.has`](../runtime/screen_runtime.has)
contain no frame loop and do not call `TakeSystem()`.

The game `main` module owns:

1. `TakeSystem()` / `ReleaseSystem()`
2. `HeapInit()` once, before any format 3 BOB is created
3. the VBlank loop
4. `ScreenStart()`, `ScreenFrame()`, and `ScreenStop()`

`screen_main.has` owns the current screen:

- `ScreenStart()` calls `init` of the screen marked `FIRST yes`, or of the
  first sorted screen name when no screen is marked
- `ScreenFrame()` calls `action` of the current screen; a positive return
  destroys the current screen and inits the requested one
- `ScreenStop()` calls `destroy` of the current screen

Generated `screen_dispatch.has` maps those calls onto
`scr_<name>_init/action/destroy`. Adding a `.scr` regenerates the dispatcher.
`screen_main.has` stays editable. A project with no `.scr` files still builds:
`ScreenStart` / `ScreenFrame` / `ScreenStop` return 0 and do nothing.

HAS starts at the first instruction of the first code section, and `TakeSystem()`
sets `a5` to CUSTOM for the whole process. One game loop can show a title screen,
then a mine room, then another screen. A per-screen loop would duplicate takeover
and make those transitions fight each other.

`screen_runtime.has` exports:

- `ScrSetMode(mode)` — accepts only 0 or 1
- `ScrShowColor(index)` — fills both double buffers with color-register `index`
  through `FillScreen`
- `ScrShowPicture(pic, palette, color_count)` — loads the palette and
  `CopyScreen`s the chip picture into both double buffers
- `ScrDrawMap(...)` / `ScrShowTiles(...)` — load the tileset palette and stamp
  occupied maze cells into both double buffers with `BlitTile`
- `ScrShowColorOnce` / `ScrShowPictureOnce` / `ScrShowTilesOnce` — same paint
  into the current buffer only, used when format 3 sets `DOUBLEBUFFER no`
- `ScrCaptureBackdrop()` — copies the current buffer into a chip snapshot
  used to restore BOB rectangles on animated screens
- `ScrBackdrop()` — returns that snapshot pointer

`FillScreen` and `CopyScreen` write only the current buffer, so the runtime
paints both buffers and leaves the original current buffer selected. The caller
then runs `WaitVBlank` and `Show`. After `TakeSystem()`, keep `a5` as CUSTOM and
use `#pragma lockreg(a5)`. Maze drawing also needs `lib/tilemap.s`.
`CopyScreen` needs a chip-RAM picture, which `#import image` already emits.

## Preview

[`examples/screens/`](../examples/screens/) builds three previews:

```bash
make -C examples/screens
make -C examples/screens picture
make -C examples/screens maze
```

`preview.has` shows the solid lores color. `preview_picture.has` shows the hires
picture. `preview_maze.has` shows the format 2 maze. Each preview calls
`TakeSystem`, shows one screen with `scr_<name>_show()`, waits with `WaitVBlank`
+ `Show` until ESC or the left mouse button, then returns so the entry stub can
call `ReleaseSystem()`. Preview Makefiles do not write companion HAS files.

Compile the generated HAS and the runtime on both `--cpu 68000` and `--cpu 68020`.
The preview Makefile links `takeover`, `graphics`, `sprite`, `helpers`,
`keyboard`, `input`, `copper`, and `tilemap`. `screen_runtime.has` calls
`BlitTile`, so every preview target links `tilemap`.

## RozGEfAC projects

A new RozGEfAC project writes `screen_main.has` and a `main.has` that calls
`TakeSystem`, `ScreenStart`, the VBlank loop, `ScreenStop`, and `ReleaseSystem`.
The New Project wizard asks for one screen mode, `320x256x32` or `640x256x16`,
and stores it in `*.rozproj`. That mode is locked: the Screen editor and
**Add Asset…** Kind **Screen** keep it, and a different playfield needs a new
project. `rozgefac.mk` passes the matching `graphics.s` flags so unused chip
buffers are not reserved. A lores project defines `DISABLE_640x256`,
`DISABLE_HAM`, and `DISABLE_DUALPF`. A hires project defines `DISABLE_320x256`,
`DISABLE_HAM`, and `DISABLE_DUALPF`. Both modes still keep the two buffers of
the active playfield. Opening an older project infers the mode from its `.scr`
files. A project that already mixes both playfields keeps both buffers and
still drops HAM6 and dual playfield.
The stock Makefile exports every `*.scr`, `*.sscr`, `assets/*.scr`, and
`assets/*.sscr`, writes a missing companion `<name>.has`, generates
`screen_dispatch.has`, compiles the generated HAS, companions, `screen_main.has`,
the dispatcher, and `screen_runtime.has` from the HAS root, and links those
objects with `main`. A `.sscr` also compiles `sscr_runtime.has` and links
`tilemap`, `blitter`, and the BOB stack. Library objects depend
on `rozgefac.mk`, so a regenerated flag set rebuilds `graphics.o`. An older
project Makefile needs `make clean` after that first regenerate, unless its
library rule already depends on `rozgefac.mk`. `rozgefac.mk` supplies
`SCR_EXPORT`, `SCREEN_RUNTIME`, `BOB_MANAGER`, and `EMPTY_MANAGER`. The stock Makefile also links
`tilemap` whenever the project has a `.scr`, because `screen_runtime.has` stamps
maze cells with `BlitTile`. The stock Makefile also links `bob` and
`bob_animation`, compiles `bob_manager.has`, and generates `bob_catalog.has`
when a `.scr` places a BOB or ANIM. It compiles `empty_manager.has` and links
`str.s` when a `.scr` places an `EMPTY`. An Empty-only screen does not need
`bob`. Check `tilemap` in the New Project library
list when you plan to paint a format 2 maze, and check `bob` when you place
BOBs or animations if that Makefile does not add `bob.o` itself. Existing
projects keep their own Makefile; add the same export, companion, dispatch,
catalog, compile, and link rules if that Makefile still builds only `MAIN_HAS`
or only generated screen HAS. An older Makefile also needs the Empty compile
and `str.s` link rules when a `.scr` places an `EMPTY`. Existing `main.has` files need one `HeapInit()`
after `TakeSystem()`. Keep screen file stems and screen names unique across
`.scr` and `.sscr` in the project root and `assets/`. The Makefile compiles the
companion HAS that sits next to each `.scr` or `.sscr`; the generated dispatcher
uses the `SCREEN` or `SSCR` name for `scr_<name>_init/action/destroy` and
`SCR_ID_<name>`, then `scr_<name>_release`. Animated screens and every scrolling
screen also export `scr_<name>_animate`. See [SSCR_FILE.md](SSCR_FILE.md).
