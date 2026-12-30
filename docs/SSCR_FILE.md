# Scrolling screens (`.sscr`)

A `.sscr` file is a scrolling tile map for an Amiga 600 with 2 MB Chip RAM.
Width and height are independent, each 1 to 4 screens. The locked project
modes are `320x256x32` and `640x256x16`. A 4×4 map is 1280×1024 in lores and
2560×1024 in hires.

`hasc` compiles HAS text. A `.sscr` document is exported first:

```bash
.venv/bin/python3 tools/sscr_export.py path/to/level1.sscr
.venv/bin/python3 tools/sscr_export.py path/to/level1.sscr --validate
.venv/bin/python3 tools/sscr_export.py path/to/level1.sscr --codebehind-only
```

The default output is `<sscr-dir>/build/screens/<name>.has`. The console
script is `has-sscr-export`. Screen names and file stems stay unique across
`.scr` and `.sscr` in the project root and `assets/`.

```
SSCR level1
FORMAT 1
MODE 320x256x32
SCREENS 3 2
SCROLL 2
BACKGROUND COLOR 0
TILESET "assets/tiles.png"
TILE 16
DOUBLEBUFFER yes
BOB player PREFAB player FROM "assets/player.png" X 40 Y 80 SPOT center VISIBLE yes PRIORITY 10 OPAQUE no
MAP
...
```

- `SSCR` is a HAS identifier. The exporter emits `scr_<name>_show`.
- `FORMAT` is `1`.
- `MODE` must match the locked project mode.
- Optional `FIRST` is `yes` or `no`. The default is `no`. `FIRST yes` marks the
  screen shown at startup. Only one `.scr` or `.sscr` may be `FIRST yes`.
- `SCREENS w h` is `1..4` on each axis. Map pixels are `w * view_w` by `h * 256`.
- `SCROLL` is `1..8` pixels per frame. Direction calls use that speed.
- `BACKGROUND` is a color-register index. Full-map picture backgrounds are out of scope.
- `TILESET` is a PNG/IFF grid or a TexturePacker XML, with the same tile rules as a `.scr` maze. Lores imports 5 planes. Hires imports 4 planes.
- `TILE` is `16` or `32`. `MAP` is exactly `map_width/TILE` by `map_height/TILE`. Cell `0` stays the background. Cell `1` is tileset tile 0.
- `DOUBLEBUFFER yes` keeps two wide display buffers. The baked map stays single-buffered.
- `BOB`, `ANIM`, and `EMPTY` reuse the format 3 `.scr` fields. `X`,`Y` and Empty boxes are map coordinates and must lie on the map.
- `TILESET` and `FROM` resolve beside the `.sscr` file. A document under `assets/` also accepts the project-relative form, such as `assets/player.png`. The Scrolling screen editor saves those paths relative to the document.

The companion `<name>.has` uses the same `scr_<name>_init` / `action` / `destroy` contract as a `.scr`. Default `action` returns 0. The game calls the scroll functions from companion code.

## Runtime

[`runtime/sscr_runtime.has`](../runtime/sscr_runtime.has) bakes the map once into a padded Chip world buffer. Each present copies a word-aligned camera window into the hidden wide display buffer, pastes visible objects in view space, and sets the fine-scroll copper. `Scroll()` is not used.

While a scrolling screen is shown, lores fetch starts at `DDFSTRT=$0030` and hires fetch starts at `DDFSTRT=$0034`. Leaving the screen restores the stock fetch and modulo.

| Call | Result |
|------|--------|
| `SscrShow(...)` | Set the mode, bake the world, camera `(0,0)` |
| `SscrScrollLeft()` / `Right` / `Up` / `Down` | Move by the document speed and clamp |
| `SscrCenterOn(x, y)` | Center the view on a map pixel and clamp |
| `SscrCameraX()` / `SscrCameraY()` / `SscrSpeed()` | Read the camera and speed |
| `SscrPresent()` | Copy the window, paste objects, set fine scroll. Swaps first when double-buffered |
| `SscrRelease()` | Leave the wide buffers and restore stock fetch |

A 1×1 map leaves the camera at `(0,0)`, so the direction calls do nothing. The camera stops at the map edge. Generated show presents once, or twice when double-buffered, so both display buffers are filled. After companion `action` returns 0, generated `scr_<name>_animate` calls `SscrPresent()`. Scroll calls only move the camera; the frame present redraws.

`BobPasteView` draws each visible object with `PasteBobClipped`. An object that crosses the wide display buffer, including the top and bottom of the view, stays visible on the part that is still inside the buffer.

The runtime reserves one world buffer and two display buffers sized for the largest 4×4 hires map. Export rejects a map whose baked world, display buffers, and stock screens plus 256 KB headroom would exceed 2 MB Chip RAM. Tiles, BOBs, and audio still need to fit in what remains.

## RozGEfAC

**Add Asset…** Kind **Scrolling screen** writes `assets/<name>.sscr` and a missing companion `.has`. It is not a `#import`. The Scrolling screen editor opens `.sscr` files. The canvas is the full map inside a scroll area, with a one-screen camera rectangle. The panel sets screens wide and high, scroll speed, color register, tileset, tile size, double buffer, First screen, and Show Animation. Checking **First screen** clears that tick on every other `.scr` and `.sscr`. The color register list shows the palette the generated show loads: the shared `palette=` words when that tileset `#import` joins a named palette, otherwise the private tileset palette. Empty map cells use that register, so `COLOR 0` matches the Amiga backdrop. The canvas draws tiles and placed objects in those RGB4 colors. Tile painting, the packed tileset picker, BOB/ANIM/Empty placement, Spot, and one-item selection match the Screen editor.

The stock Makefile exports `*.sscr` and `assets/*.sscr`, compiles `sscr_runtime.has`, and links `tilemap`, `blitter`, and the BOB stack when a `.sscr` exists. The IDE does not rewrite an existing user Makefile. An older project adds those rules by hand.

Preview: `make -C examples/screens scroll` shows `examples/screens/scroll_lores.sscr`. Cursor keys scroll. ESC leaves.

HAM6, dual playfield, maps larger than 4×4, wrap-around worlds, and parallax layers are out of scope.

See also [SCREEN_FILE.md](SCREEN_FILE.md) and [LIBRARY_REFERENCE.md](LIBRARY_REFERENCE.md).
