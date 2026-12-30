# HAS Standard Library Reference

Complete API reference for all libraries shipped with the HAS compiler in the `lib/` directory.

Libraries with dedicated documentation are listed first; libraries documented here have no standalone doc file.

---

## Library Overview

| Library file      | Purpose                                   | Documentation                                        |
|-------------------|-------------------------------------------|------------------------------------------------------|
| `graphics.s`      | Bare-metal screen modes, drawing, colour  | [GRAPHICS_LIBRARY_INTERFACE.md](GRAPHICS_LIBRARY_INTERFACE.md) |
| `copper.s`        | User copper builder + COP2 effect tails   | [GRAPHICS_LIBRARY_INTERFACE.md](GRAPHICS_LIBRARY_INTERFACE.md#custom-copper-tails-libcoppers) |
| `amiga_gfx.s`     | OS Intuition custom screens (OpenScreen)  | [AMIGA_OS_GFX_API.md](AMIGA_OS_GFX_API.md)           |
| `gui_intuition.s` | Workbench Intuition dialogs               | [GUI_INTUITION_RUNTIME_SPEC.md](GUI_INTUITION_RUNTIME_SPEC.md) |
| `gui.s`           | Rectangles, boxes, buttons, gadgets       | [GUI_LIBRARY.md](GUI_LIBRARY.md)                     |
| `debug.s`         | Buffered debug logging for takeover games | [DEBUG_LIBRARY.md](DEBUG_LIBRARY.md)                 |
| `heap.s`          | Dynamic memory allocator                  | `lib/HEAP_README.md` + `lib/HEAP_QUICKSTART.md`      |
| `math.s`          | Q16.16 fixed-point arithmetic             | [Q16_AUTOMATIC_CONVERSION.md](Q16_AUTOMATIC_CONVERSION.md) + this file |
| `sprite.s`        | Hardware DMA sprites (8 slots)            | [SPRITE_TOOLS_OVERVIEW.md](SPRITE_TOOLS_OVERVIEW.md) + this file |
| `bob.s`           | Blitter Objects (software sprites)        | this file                                            |
| `runtime/bob_manager.has` | Named BOB ids, find/move/spawn/draw, animation slots | this file                                            |
| `runtime/sscr_runtime.has` | Scrolling `.sscr` map, camera, and fine-scroll present | this file + [SSCR_FILE.md](SSCR_FILE.md) |
| `runtime/empty_manager.has` | Named Empty rectangles, find/active/hit by id | this file                                            |
| `textbob.s`       | Bake font text into BOB handles           | this file (Text BOBs)                                |
| `tilemap.s`       | Opaque + colour-0 cookie-cut tile blit for `#import` tilesets/maps | this file + [DEVELOPERS_GUIDE.md](DEVELOPERS_GUIDE.md#guide-multi-layer-tiled-maps) |
| `collision.s`     | Pixel-accurate BOB↔tile and BOB↔BOB collision (blitter A&B + `BLTZERO`) | this file + [DEVELOPERS_GUIDE.md](DEVELOPERS_GUIDE.md#guide-pixel-collision) |
| `helpers.s`       | VBlank sync, AMOS-compatible RNG          | this file                                            |
| `timer.s`         | Millisecond delay (CIA-A hardware timer)  | this file                                            |
| `cpu.s`           | Exec `AttnFlags` CPU detection            | this file                                            |
| `str.s`           | String utilities                          | this file                                            |
| `input.s`         | Joystick and mouse input                  | this file                                            |
| `keyboard.s`      | Keyboard interrupt driver                 | this file                                            |
| `takeover.s`      | Amiga OS takeover/release                 | this file                                            |
| `fileio.s`        | AmigaDOS file I/O wrappers                | [FILE_IO_LIBRARY.md](FILE_IO_LIBRARY.md)             |
| `dos.s`           | AmigaDOS CLI stdout output (text/numbers) | [DOS_LIBRARY.md](DOS_LIBRARY.md)                     |
| `trackio.s`       | DOS-free raw floppy loader                | [TRACKIO_LIBRARY.md](TRACKIO_LIBRARY.md)             |
| `ptplayer.s`      | ProTracker 2.3B music player              | this file                                            |
| `audio.s`         | HAS-ABI music/SFX wrappers over ptplayer  | this file (`#import music` / `#import sound`)        |
| `zx0.s`           | HAS-ABI ZX0 v2 decompress wrapper         | [ZX0.md](ZX0.md)                                     |
| `unzx0_68000.s`   | ZX0 v2 68000 depacker (Marty)             | [ZX0.md](ZX0.md)                                     |
| `font8x8.s`       | 8×8 pixel bitmap font data               | used via `SetFont` in `graphics.s`                   |
| `font8x8_2.s`     | Alternative 8×8 font data                | used via `SetFont` in `graphics.s`                   |

---

## How to include libraries

Use `extern` declarations to call library functions from HAS source:

```has
extern func TakeSystem() -> void;
extern func ReleaseSystem() -> void;
extern func WaitVBlank() -> void;
extern func HeapInit() -> void;   // size is assemble-time HEAP_MEMORY, not an argument
```

The linker resolves these to the compiled `.o` objects from `lib/`. See [EXTERNAL_MODULES.md](EXTERNAL_MODULES.md) for full include mechanics. Heap size is set when assembling `lib/heap.s` (`-D HEAP_MEMORY=...`, default 10 KB); see [`lib/HEAP_README.md`](../lib/HEAP_README.md).

---

## cpu.s — CPU Detection

[`GetCPUType() -> int`](../lib/cpu.s) reads ExecBase `AttnFlags` and returns the
highest recognized processor feature. If several recognized flags are set, the
68060 flag takes precedence, followed by 68040, 68030, 68020, and 68010; if none
is set, the result is 68000.

| Constant         | Value |
|------------------|------:|
| `CPU_TYPE_68000` | `0`   |
| `CPU_TYPE_68010` | `1`   |
| `CPU_TYPE_68020` | `2`   |
| `CPU_TYPE_68030` | `3`   |
| `CPU_TYPE_68040` | `4`   |
| `CPU_TYPE_68060` | `5`   |

This routine requires a normal AmigaOS/Exec environment with a valid ExecBase
pointer at address `$4`; it is not a bare-metal CPU probe. On 68060 systems,
the installed 68060 support software must correctly advertise the 68060 flag
in `AttnFlags`. Otherwise, the routine returns the highest lower recognized
flag that Exec reports.

Use the shipped [declarations and constants include](../examples/includes/cpu_defs.has):

```has
#include "includes/cpu_defs.has";

var cpu_type: int = GetCPUType();
if (cpu_type == CPU_TYPE_68060) {
    ; 68060-specific path
}
```

See the complete [CPU detection example](../examples/cpu_detection.has).

Build the example from the repository root by compiling the HAS source,
assembling both generated and library assembly for a base 68000, then linking
the two objects:

```powershell
python -m hasc.cli examples/cpu_detection.has -o tmp/cpu_detection.s
vasmm68k_mot -m68000 -Fhunk -o tmp/cpu_detection.o tmp/cpu_detection.s
vasmm68k_mot -m68000 -Fhunk -o tmp/cpu.o lib/cpu.s
vlink -bamigahunk -o tmp/cpu_detection.exe tmp/cpu_detection.o tmp/cpu.o
```

---

## takeover.s — OS Takeover

Takes exclusive control of Amiga hardware and releases it cleanly.  
**Always call `TakeSystem` before accessing hardware registers directly.**

### `TakeSystem() -> void`

Disables OS multitasking, opens `graphics.library`, blanks the OS View (`LoadView(NULL)` + `WaitTOF`×2), saves DMA/interrupt state, installs clean DMA/interrupt setup, and sets `a5 = $DFF000` (CUSTOM chip base) for use in subsequent hardware access.

**ABI rule:** after `TakeSystem()`, `a5` remains the CUSTOM base until `ReleaseSystem()`. Hand-written `lib/*.s` and hardware game code **must not clobber `a5`** — address chip registers as `FOO(a5)` and use other address registers for scratch.

**Saves and restores**: DMACON, INTENA, INTREQ, ADKCON, CIAAICR, copper list pointer, ActiView, level-2/3/4 interrupt vectors **relative to `VBRBase`** (0 on 68000; relocated on 68010+ via `GetVBR`).

Also exports `VBRBase` (long) and `GetVBR()` / `ClearCPUCache()` for other libraries and the `interrupt` keyword runtime.

```has
extern func TakeSystem() -> void;
extern func ReleaseSystem() -> void;

code main:
    call TakeSystem();
    ; ... hardware access ...
    call ReleaseSystem();
    asm "rts";
```

### `ReleaseSystem() -> void`

Restores all saved hardware state, closes `graphics.library`, and returns control to the OS.  
Must be called before exiting to avoid crashing the system.

---

## fileio.s — AmigaDOS File I/O

Thin wrappers around `dos.library` operations for HAS interop.

Typical takeover-safe flow:

```has
#include "includes/fileio_defs.has";

extern func TakeSystem() -> void;
extern func ReleaseSystem() -> void;

call ReleaseSystem();
if (FileIoInit() == 0) {
    ; FileOpen / FileRead / FileWrite / FileSeek / FileClose
    call FileIoDone();
}
call TakeSystem();
```

See [FILE_IO_LIBRARY.md](FILE_IO_LIBRARY.md) for full API details and constants.

Volume helpers `FileGetHardDriveVolume(buffer, capacity)` and
`FileGetLaunchVolume(buffer, capacity)` copy actual `Volume:` roots while the OS
is running. HDD lookup requires DOS/Exec V36+ and confirmed fixed-device
geometry. Launch lookup uses `GetProgramDir()` on V36+, then a borrowed lock
registered with `FileSetLaunchDirectory(lock)`; there is no current-directory
fallback. `WBGetLaunchDirectory()` from `lib/wbstartup.s` can supply that lock
after `WBStartup()`; clear registration before `WBExit()`.
See [volume query results](FILE_IO_LIBRARY.md#volume-query-results) for statuses
and lifetime rules. Storage constants are supplied by the local `lib/fileio.i`;
no external NDK installation is required. See
[build linkage](FILE_IO_LIBRARY.md#build-linkage).

---

## trackio.s — DOS-Free Track Loader

Reads custom asset data directly from floppy tracks while takeover is active.
No `dos.library` calls are used at runtime.

Typical flow:

```has
#include "includes/trackio_defs.has";

if (TrackIoInit() == 0) {
    var size: int = TrackIoGetFileSize(1);
    if (size >= 0 && size <= BUF_SIZE) {
        var n: int = TrackIoReadFile(1, &buf, BUF_SIZE);
    }
    call TrackIoDone();
}
```

Use `TrackIoGetFileSize` for bounds checks before full-file reads.

See [TRACKIO_LIBRARY.md](TRACKIO_LIBRARY.md) for container format, API, and ADF build workflow.

---

## helpers.s — VBlank and RNG

### `WaitVBlank() -> void`

Busy-waits until the electron beam reaches line 303 (PAL vertical blank). Use once per frame for 50 Hz synchronisation.

```has
extern func WaitVBlank() -> void;

; Inside main loop:
call WaitVBlank();
```

**Note**: `a5` must point to `$DFF000` (set by `TakeSystem`).

### `SeedRnd(seed: int) -> void`

Seeds the AMOS-compatible 32-bit LCG random number generator. The seed is
stored in the runtime's module-local RNG state. Seeding with the same value
reproduces the same subsequent sequence, so this is useful for deterministic
effects and tests.

```has
extern func SeedRnd(seed: int) -> void;
call SeedRnd(12345);
```

### `Rnd() -> int`

Advances the LCG and returns the next raw 24-bit value: the 32-bit LCG state
shifted right by 8 bits. The inclusive value range is `0..0xFFFFFF`
(`0..16777215`). This is a deterministic pseudorandom generator, not a
security or cryptographic RNG; do not use it for secrets, tokens, or other
security-sensitive decisions.

```has
extern func Rnd() -> int;
var r: int = Rnd();
```

### `RndAMOS() -> int`

Same as `Rnd()` — AMOS-compatible alias.

### `RndMaxAMOS(max: int) -> int`

Returns a uniform random value in the half-open interval `[0, max)` using
rejection sampling (avoids modulo bias). Because it draws from a 24-bit raw
source, valid bounds are `2 <= max <= 0x1000000`; `max == 0x1000000` produces
the full range `0..0xFFFFFF`.

For `max <= 1` or `max > 0x1000000`, the function returns `0`. The function
uses the same deterministic, non-security LCG as `Rnd()`; call `SeedRnd()` to
reproduce a bounded sequence.

```has
extern func RndMaxAMOS(max: int) -> int;
var die: int = RndMaxAMOS(6);   // 0..5
```

---

## timer.s — Millisecond Delay

### `WaitMs(ms: int) -> void`

Busy-waits for the requested number of milliseconds using CIA-A Timer A in
one-shot mode, driven by the E-clock rather than VBlank counting, so the
delay is accurate regardless of the current display/DMA state. Because the
CIA timer is only 16-bit, waits longer than 90 ms are chained internally as
successive <=90ms one-shot loads. Values of `ms <= 0` return immediately.

This routine assumes a PAL (50 Hz) target and hardcodes the PAL E-clock rate
(709379 Hz), matching the same PAL assumption made by `WaitVBlank` in
`helpers.s`. It only touches CIA-A, never CIA-B, which `ptplayer.s` owns for
music playback, so `WaitMs` can be safely used alongside music. Interrupts
are left enabled throughout.

```has
extern func WaitMs(ms: int) -> void;
extern func WaitVBlank() -> void;

code main:
    asm {
        jmp main
    }

    proc main() -> int {
        var i: int;
        for i = 0 to 4 {
            call WaitMs(200);
            call WaitVBlank();
        }
        return 0;
    }
```

See the complete [WaitMs example](../examples/wait_ms_demo.has).

---

## str.s — String Utilities

All functions follow the `link a6,#0` calling convention. Pointer arguments are passed on the stack as 32-bit addresses.  
Functions that allocate memory return `0` on failure and require the caller to free with `HeapFree`.

### `StrLen(ptr: int*) -> int`

Returns the number of bytes before the NUL terminator.

```has
extern func StrLen(ptr: int*) -> int;
var len: int = StrLen(my_string);
```

### `StrCmp(s1: int*, s2: int*) -> int`

Compares two NUL-terminated strings byte by byte.  
Returns `0` if equal, negative if `s1 < s2`, positive if `s1 > s2`.

```has
extern func StrCmp(s1: int*, s2: int*) -> int;
if StrCmp(a, b) == 0 { ... }
```

### `StrFind(haystack: int*, needle: int*) -> int*`

Searches for the first occurrence of `needle` inside `haystack`.  
Returns a pointer to the match, or `0` if not found.

```has
extern func StrFind(haystack: int*, needle: int*) -> int*;
var pos: int* = StrFind(text, search_word);
```

### `StrConcatAlloc(s1: int*, s2: int*) -> int*`

Allocates a new string containing `s1` followed by `s2`.  
Returns a heap pointer (must be freed with `HeapFree`), or `0` on allocation failure.

```has
extern func StrConcatAlloc(s1: int*, s2: int*) -> int*;
extern func HeapFree(ptr: int*) -> void;

var result: int* = StrConcatAlloc(hello, world);
; ... use result ...
call HeapFree(result);
```

### `Atoi(str: int*) -> int`

Parses a decimal integer string (optional leading `+` or `-`). Returns the integer value.

```has
extern func Atoi(str: int*) -> int;
var n: int = Atoi(number_string);
```

### `ItoaAlloc(value: int) -> int*`

Converts an integer to a decimal string, allocating memory from the heap.  
Returns a heap pointer (must be freed), or `0` on failure.

```has
extern func ItoaAlloc(value: int) -> int*;
extern func HeapFree(ptr: int*) -> void;

var s: int* = ItoaAlloc(42);
; ... display s ...
call HeapFree(s);
```

---

## input.s — Joystick and Mouse

**Requires `a5 = $DFF000`** (set by `TakeSystem`).

### `ReadJoystick() -> int`

Reads both controller ports with one longword from `JOY0DAT` (high word = port 1 / `JOY0DAT`, low word = port 2 / `JOY1DAT` — adjacent custom registers). After the Coppi decode, in-tree direction masks (`JOY_RIGHT=2`, `JOY_DOWN=4`, `JOY_LEFT=512`, `JOY_UP=1024`) test the **low word** (port 2), matching `ReadJoystickFire`. Do not change the long read to `JOY1DAT` without remasking — that would put `CLXDAT` in the low word.

```has
extern func ReadJoystick() -> int;
var joy: int = ReadJoystick();
```

### `ReadJoystickFire() -> int`

Returns `1` if the port-2 joystick fire button is pressed (`CIAA PRA` bit 7), `0` otherwise.

```has
extern func ReadJoystickFire() -> int;
if ReadJoystickFire() == 1 { ... }
```

### `ReadMouse() -> void`

Updates internal mouse state (position and deltas). Must be called once per frame before reading the individual mouse accessors below.

```has
extern func ReadMouse() -> void;
call ReadMouse();
```

### `GetMouseX() -> int`

Returns the current mouse X position (word, sign-extended to long).

### `GetMouseY() -> int`

Returns the current mouse Y position.

### `GetMouseDX() -> int`

Returns the horizontal delta (movement since last `ReadMouse` call).

### `GetMouseDY() -> int`

Returns the vertical delta.

### `GetMouseLBtn() -> int`

Returns `1` if the left mouse button is pressed, `0` otherwise.

### `GetMouseRBtn() -> int`

Returns `1` if the right mouse button is pressed, `0` otherwise.

### `GetMouseLBtnPressed() -> int`

Returns `1` only when the left button changed from released to pressed during the latest `ReadMouse()` call, `0` otherwise.

### `GetMouseLBtnReleased() -> int`

Returns `1` only when the left button changed from pressed to released during the latest `ReadMouse()` call, `0` otherwise.

### `GetMouseRBtnPressed() -> int`

Returns `1` only when the right button changed from released to pressed during the latest `ReadMouse()` call, `0` otherwise.

### `GetMouseRBtnReleased() -> int`

Returns `1` only when the right button changed from pressed to released during the latest `ReadMouse()` call, `0` otherwise.

The edge values remain available until the next `ReadMouse()` call, so call it once per frame before polling these accessors.

**Typical mouse loop:**

```has
extern func ReadMouse() -> void;
extern func GetMouseX() -> int;
extern func GetMouseY() -> int;
extern func GetMouseLBtn() -> int;
extern func GetMouseLBtnPressed() -> int;
extern func GetMouseLBtnReleased() -> int;

call ReadMouse();
var mx: int = GetMouseX();
var my: int = GetMouseY();
if GetMouseLBtn() == 1 { ... }
if GetMouseLBtnPressed() == 1 { ... }
if GetMouseLBtnReleased() == 1 { ... }
```

### Joystick fire edges

Call `UpdateJoystickFire()` once per frame, then read edges (mirrors the mouse edge helpers):

```has
extern func UpdateJoystickFire() -> int;
extern func GetJoystickFirePressed() -> int;
extern func GetJoystickFireReleased() -> int;

call UpdateJoystickFire();
if (GetJoystickFirePressed() != 0) { /* just pressed */ }
```

---

## copper.s — User Copper Lists / COP2 Tails

Opt-in helpers for building chip-RAM copper lists and attaching them as a COP2
effect tail after the active `graphics.s` mode list. See
[Custom Copper Tails](GRAPHICS_LIBRARY_INTERFACE.md#custom-copper-tails-libcoppers).

```has
extern func CopperReset(list: int) -> void;
extern func CopperWait(list: int, vpos: int, hpos: int) -> int;
extern func CopperMove(list: int, reg: int, value: int) -> int;
extern func CopperEnd(list: int) -> int;
extern func CopperColor(list: int, index: int, rgb12: int) -> int;
extern func CopperGradient(list: int, color_idx: int, y0: int, y1: int,
                           rgb0: int, rgb1: int) -> int;
extern func AttachCopperTail(list: int) -> int;
extern func DetachCopperTail() -> int;
extern func GetCopperTail() -> int;
extern func SetCopperList(list: int) -> int;
```

Requires `a5 = CUSTOM` (after `TakeSystem`). Buffer must be chip RAM
(`bss_chip` / `data_chip`). `SetGraphicsMode` auto-detaches any previous tail.
`SetCopperList` detaches any tail and disables `AttachCopperTail` until the
next successful `SetGraphicsMode`. Rebuild tails in VBlank after the previous
list has ended (or double-buffer).

`CopperMove(list, reg, value)` accepts any custom-chip offset from
[`lib/hardware.i`](../lib/hardware.i) (`BPLCON1`, `BPLxMOD`, `COLOR0`, …).
`CopperColor` is only a palette helper. `CopperGradient` appends WAIT+COLOR
pairs with per-nibble RGB4 lerp over `y0..y1` (no END/attach); full-screen
PAL OCS wash uses `y0=$2C`, `y1=$FF`.

```has
const BPLCON1 = $102;
const COLOR0  = $180;

call CopperReset(&bars);
call CopperWait(&bars, $60, $07);
call CopperMove(&bars, BPLCON1, $0011);   // scroll
call CopperMove(&bars, COLOR0, $00F);     // same as CopperColor(&bars, 0, $00F)
call CopperEnd(&bars);
call AttachCopperTail(&bars);
```

Also see `FillPlayfield(playfield, color_code)` in
[GRAPHICS_LIBRARY_INTERFACE.md](GRAPHICS_LIBRARY_INTERFACE.md#fillplayfieldplayfield-int-color_code-int---int)
for solid dual-PF fills that pair with a COLOR1 gradient wash.

## palette_fade.s — RGB4 Palette Fade

Optional helper (linked when referenced). Uses the HAS stack ABI (`link a6`) like
`SetColor` / `LoadPalette`. Each step updates the same copper palette words as
`SetColor` (lores always when present; hires / HAM6 / dual-playfield for
indices 0–15 when those lists are assembled) and also pokes `COLOR00..31` for
an immediate visual before the next copper pass.

```has
extern func PaletteFadeInit(src: *int) -> int;
// Seed work palette from a 32-word RGB4 memory buffer. Required — NULL is a
// no-op and returns -1 (COLOR registers are write-only; never used as source).
// Returns 0 on success.

extern func PaletteFadeStep(target: *int, step: int) -> int;
// Advance each RGB4 channel by at most `step` toward `target` (32 words).
// `step` of 0 is treated as 1. NULL `target` is a no-op returning 0.
// Returns 1 while still fading, 0 when already at target.
```

---

## keyboard.s — Keyboard Input

### `InitKeyboard() -> void`

Installs a level-2 CIA-A interrupt handler (via `VBRBase+$68`) that maintains a make/break table and the last MAKE scancode. Call once at startup after `TakeSystem()` before reading keys.

```has
extern func InitKeyboard() -> void;
call InitKeyboard();
```

### `GetKey() -> int`

Returns the last **MAKE** scancode (zero-extended) from `current_key`. Key-up (break) events do not overwrite it. It is **not** cleared automatically — use `ClearKey()` or assign through game logic for one-shot detection.

```has
extern func GetKey() -> int;
var key: int = GetKey();
```

### `KeyDown(code: int) -> int`

Returns 1 if the given raw Amiga scancode (0..127) is currently held, else 0. Uses the `Keys[256]` make/break table (`$FF` held / `$00` up).

```has
extern func KeyDown(code: int) -> int;
if (KeyDown($40) != 0) { /* Space held */ }
```

### `ClearKey() -> void`

Clears `current_key` to 0 (consume helper for one-shot `GetKey` loops).

Key scancodes are defined in `lib/keyboardcodes.i`. Common values:

| Key        | Scancode (hex) |
|------------|----------------|
| Cursor Up  | `$4C`          |
| Cursor Down| `$4D`          |
| Cursor Left| `$4F`          |
| Cursor Right| `$4E`         |
| Space      | `$40`          |
| Return     | `$44`          |
| Escape     | `$45`          |

---

## math.s — Q16.16 Fixed-Point Arithmetic

All Q16.16 values are signed 32-bit longs: upper 16 bits = integer part, lower 16 bits = fractional part.  
The HAS compiler automatically converts float literals (`2.5`) to Q16.16 constants. See [Q16_AUTOMATIC_CONVERSION.md](Q16_AUTOMATIC_CONVERSION.md) for the conversion rules.

### `Q16FromInt(val: int) -> int`

Converts an integer to Q16.16 format (`val << 16`).

```has
extern func Q16FromInt(val: int) -> int;
var speed: int = Q16FromInt(3);   // 3.0 in Q16.16
```

### `Q16Add(a: int, b: int) -> int`

Adds two Q16.16 values.

### `Q16Sub(a: int, b: int) -> int`

Subtracts `b` from `a`.

### `Q16Mul(a: int, b: int) -> int`

Multiplies two Q16.16 values using 16-bit partial products (68000 compatible, handles signs).

### `Q16Div(a: int, b: int) -> int`

Divides `a` by `b` in Q16.16 format using unsigned 64/32 division with sign handling.

### `Q16Eq(a: int, b: int) -> int`

Returns `1` if `a == b`, `0` otherwise.

### `Q16Gt(a: int, b: int) -> int`

Returns `1` if `a > b`.

### `Q16Lt(a: int, b: int) -> int`

Returns `1` if `a < b`.

### `Q16Ge(a: int, b: int) -> int`

Returns `1` if `a >= b`.

### `Q16Le(a: int, b: int) -> int`

Returns `1` if `a <= b`.

### `Q16ToStringAlloc(val: int) -> int*`

Converts a Q16.16 value to a human-readable decimal string (`"3.50"`). Allocates from the heap — caller must free with `HeapFree`.

```has
extern func Q16ToStringAlloc(val: int) -> int*;
extern func HeapFree(ptr: int*) -> void;

var s: int* = Q16ToStringAlloc(speed);
; ... display s ...
call HeapFree(s);
```

**Example: game physics with Q16.16**

```has
const GRAVITY = 64225;       // 0.98 in Q16.16
const PLAYER_SPEED = 163840; // 2.50 in Q16.16

extern func Q16Add(a: int, b: int) -> int;
extern func Q16Mul(a: int, b: int) -> int;

var vy: int = 0;
var y:  int = 0;

vy = Q16Add(vy, GRAVITY);
y  = Q16Add(y, vy);
```

---

## sprite.s — Hardware DMA Sprites

Manages all 8 Amiga hardware sprite slots. Sprite data is generated by `tools/sprite_importer.py` or `tools/sprite_strip_importer.py`. See [SPRITE_TOOLS_OVERVIEW.md](SPRITE_TOOLS_OVERVIEW.md) for the import workflow.

### Initialisation

### `InitSpriteSlots() -> void`

Initialises the sprite metadata table and pre-allocates chip RAM slots. Call once before using any other sprite function.

```has
extern func InitSpriteSlots() -> void;
call InitSpriteSlots();
```

### Loading

### `CreateSprite(index: int, source_data: int*) -> int`

Copies sprite data from fast RAM (`source_data`, generated by the importer) into the pre-allocated chip RAM slot at `index` (0–7). Reads the 3-colour palette from the data. Returns `index`.

```has
extern func CreateSprite(index: int, source_data: int*) -> int;
call CreateSprite(0, sprite_player_data);
```

### `SetSpriteShape(index: int, source_data: int*) -> void`

Replaces the pixel data of an existing sprite without reallocating. Useful for animation frame changes.

### Positioning

### `SetSpritePosition(index: int, x: int, y: int) -> void`

Updates the sprite control words for hardware position. Equivalent to the older name `PositionSprite`.

```has
extern func SetSpritePosition(index: int, x: int, y: int) -> void;
call SetSpritePosition(0, px, py);
```

### Visibility

### `ShowSprite(index: int) -> void`

Marks a single sprite slot as visible.

### `HideSprite(index: int) -> void`

Marks a single sprite slot as invisible (null sprite data).

### `ShowSprites() -> void`

Enables hardware sprite DMA globally (DMACON SPRITE bit).

### `HideSprites() -> void`

Disables hardware sprite DMA globally.

### Copper list update

### `UpdateSpritePointers() -> void`

Writes the current chip RAM addresses of all active sprites into the copper list sprite pointer words. Must be called each frame after changing positions, or after `SetGraphicsMode`.

```has
extern func UpdateSpritePointers() -> void;
call UpdateSpritePointers();
```

### Palette

### `GetSpritePalette(index: int) -> int*`

Returns a pointer to the 3-word colour palette (colours 1–3; colour 0 is transparent) for the given sprite slot.

### `SetSpritePalette(index: int, palette_ptr: int*) -> void`

Copies a new 3-word palette to the sprite's palette slot.

### `ApplySpritePalette(index: int) -> void`

Writes the sprite palette into the copper list colour registers. Call after `SetSpritePalette` to make it visible.

---

## bob.s — Blitter Objects (BOBs)

BOBs are software sprites drawn with the Amiga blitter. They support arbitrary widths (multiples of 16 pixels), up to 32 colours, and optional transparency masks. BOB data is generated by `tools/bob_importer.py` (see [BOB_STRIP_IMPORTER.md](BOB_STRIP_IMPORTER.md)).

### Descriptor layout (generated by importer)

```asm
bob_player_desc:
    DC.L data_ptr       ; pointer to pixel data
    DC.L mask_ptr       ; pointer to mask data (or 0 for opaque)
    DC.L palette_ptr    ; pointer to colour palette
    DC.W width          ; pixel width (must be multiple of 16)
    DC.W height         ; pixel height
    DC.W color_count    ; number of colours
```

### `CreateBob(descriptor_ptr: int*, save_background: int) -> int`

Allocates a BOB runtime handle (24-byte struct on the heap).  
- `descriptor_ptr` — pointer to the importer-generated descriptor above.  
- `save_background` — `1` to allocate a background save buffer (needed for `GetBobBackground`/`PasteBackground`), `0` otherwise.  
Returns a handle (pointer) on success, `-1` on allocation failure.

```has
extern func CreateBob(descriptor_ptr: int*, save_background: int) -> int;
var bob: int = CreateBob(enemy_desc, 1);
```

### `DestroyBob(handle: int) -> void`

Frees the background buffer (if any) and the runtime struct. Pass the handle returned by `CreateBob`.

If the handle was created by a mirror API or by `PrintToBob`, `DestroyBob` also frees the owned chip data/mask buffers (handle flags bit15).

```has
extern func DestroyBob(handle: int) -> void;
call DestroyBob(bob);
```

### Text BOBs (`lib/textbob.s`)

Bake 8×8 font strings into chip planar BOBs and blit with `PasteBob` instead of CPU `Text`/`Print` every frame.

#### `PrintToBob(str: int, color: int, flags: int) -> int`

Renders a single-line NUL-terminated string into a heap-allocated chip BOB matching the current graphics mode (0/1/3). Requires `SetGraphicsMode` and `SetFont` first. Returns a normal BOB handle, or `-1` on failure.

Flags:
- bit0 (`1`): build cookie-cut mask (use `PasteBob(..., mode=1)`)
- bit1 (`2`): add-word (+16 px) for non-aligned `PasteBob` X
- bit2 (`4`): opaque cell mask (full 8×8 per glyph)

Recommended HUD flags: `3` (mask | add_word). Width is `((strlen*8+15)&~15)` then +16 if add_word; height is 8. Rebake when the string changes: `DestroyBob(old)` then `PrintToBob(new, ...)`.

```has
extern func PrintToBob(str: int, color: int, flags: int) -> int;
var hud: int = PrintToBob(&msg, 1, 3);
call PasteBob(hud, 32, 16, 1);
call DestroyBob(hud);
```

#### `CreateTextBob(descriptor_ptr: int, save_background: int) -> int`

Alias for `CreateBob` — use for static `DATA_C` text assets with a normal importer-style descriptor (no pixel heap).

#### `DestroyTextBob(handle: int) -> void`

Alias for `DestroyBob` (same ownership rules).

### Disk-loaded ABOB binary BOBs

The ABOB binary format (`.bob` files) allows BOB art to be loaded at runtime from disk
(via `TrackIoReadFile`, `FileRead`, or any other loader) instead of being compiled into
the executable. The format is a compact big-endian binary containing header, palette,
pixel data, and mask — all word-aligned and ready for direct use in Chip RAM.

#### ABOB format layout (big-endian)

| Offset | Type | Field |
|--------|------|-------|
| 0 | u32 | Magic `'ABOB'` (`$41424F42`) |
| 4 | u16 | Version (must be `1`) |
| 6 | u16 | Width (conv_w: round-up-16 + optional add_word) |
| 8 | u16 | Height |
| 10 | u16 | Planes |
| 12 | u16 | Max colours (`2^planes`) |
| 14 | u16 | Flags (bit 0 = add_word) |
| 16 | u16[] | Palette (`max_colors × u16` RGB4) |
| — | — | **Data block**: `u16 visible_w, u16 h`, then row-interleaved planar words |
| — | — | **Mask block**: same layout as data block |

Generate `.bob` files with `tools/bob_importer.py --binary`:

```bash
python3 tools/bob_importer.py player.png 5 --binary -o player.bob
python3 tools/bob_importer.py player.png 5 --binary --add-word -o player.bob
```

#### `BobBindFromBuffer(buf: int, buf_size: int, desc_out: int) -> int`

Parses an ABOB binary blob (which must already reside in Chip RAM) and fills an
18-byte `CreateBob`-compatible descriptor at `desc_out` with pointers into the
buffer. **No heap allocation** — data/mask/palette pointers aim directly into `buf`.

Returns `0` on success, negative error code on failure:

| Code | Constant | Meaning |
|------|----------|---------|
| `-1` | `BOB_ERR_BAD_MAGIC` | Buffer does not start with `'ABOB'` |
| `-2` | `BOB_ERR_BAD_VER` | Unsupported version (not 1) |
| `-3` | `BOB_ERR_TRUNCATED` | `buf_size` too small for declared geometry |
| `-4` | `BOB_ERR_BAD_GEOM` | Zero or invalid width/height/planes (or planes > 5) |

```has
#include "includes/bob_defs.has";

var desc.b[18];   // 18-byte CreateBob descriptor
var rc: int = BobBindFromBuffer(&chip_buf, file_size, &desc);
if (rc == BOB_OK) {
    var bob: int = CreateBob(&desc, 1);
}
```

#### `CreateBobFromBuffer(buf: int, buf_size: int, save_background: int) -> int`

Convenience wrapper: calls `BobBindFromBuffer` into a stack-local descriptor,
then `CreateBob`. Returns a BOB handle on success, or the negative
`BobBindFromBuffer` error code, or `-1` from `CreateBob` allocation failure.

```has
#include "includes/bob_defs.has";

var bob: int = CreateBobFromBuffer(&chip_buf, file_size, 1);
if (bob < 0) { /* error */ }
```

**Important**: the buffer must stay valid (and in Chip RAM) for the lifetime
of the BOB handle — the handle's data/mask/palette pointers aim into it.

Declarations and error constants: [`includes/bob_defs.has`](../examples/includes/bob_defs.has).

Compile/link regression: [`bob_buffer_load_test.has`](../examples/tests/compiler/bob_buffer_load_test.has).

### `MirrorBobHorizontally(handle: int) -> int`

Creates a new BOB handle with horizontally mirrored data and mask copied from `handle`. Preserves the source palette pointer and save-background policy (allocates background when the source handle has it). Bit-reverses the visible span and keeps a trailing importer `add_word` scroll pad (all-zero last chunk) on the right so `PasteBob` still blits content from the row start. Returns the new handle on success, `-1` on failure.

```has
extern func MirrorBobHorizontally(handle: int) -> int;
var bob_mirror_x: int = MirrorBobHorizontally(bob);
```

### `MirrorBobVertically(handle: int) -> int`

Creates a new BOB handle with vertically mirrored data and mask copied from `handle`. Preserves the source palette pointer and save-background policy (allocates background when the source handle has it). Returns the new handle on success, `-1` on failure.

```has
extern func MirrorBobVertically(handle: int) -> int;
var bob_mirror_y: int = MirrorBobVertically(bob);
```

### `PasteBob(handle: int, x: int, y: int, mode: int) -> void`

Draws the BOB onto the current screen.  
- `mode = 0` — opaque copy (no transparency).  
- `mode = 1` — masked blit (transparent pixels from mask data).

```has
extern func PasteBob(handle: int, x: int, y: int, mode: int) -> void;
call PasteBob(bob, px, py, 1);   // transparent paste
```

`PasteBob` treats `(x, y)` as the graphic's top-left. To paste so a Spot
pixel lands on `(x, y)`, use `PasteBobSpot` from `runtime/bob_manager.has`.

### `GetBobBackground(handle: int, x: int, y: int) -> void`

Saves the screen area behind the BOB into the background buffer. Call this *before* `PasteBob` to enable flicker-free movement.

```has
extern func GetBobBackground(handle: int, x: int, y: int) -> void;
call GetBobBackground(bob, px, py);
call PasteBob(bob, px, py, 1);
```

### `PasteBackground(handle: int, x: int, y: int) -> void`

Restores the saved background area at `(x, y)`. Call this *before* moving the BOB to erase the previous frame.

```has
extern func PasteBackground(handle: int, x: int, y: int) -> void;
call PasteBackground(bob, old_x, old_y);
```

### Clipped paste / background (`PasteBobClipped`, `GetBobBackgroundClipped`, `PasteBackgroundClipped`)

Clipped BOB helpers for **mode 0** and **mode 1**. Same stack ABI as the unclipped trio. Silent no-op when the mode is not 0 or 1 (never fall through to unclipped `DrawBob`). The clip width is the current playfield row: 320 or 640, or the wide scrolling-screen buffer after `SscrBegin`. Height is 256. `CreateBob` background buffer size is unchanged.

| Rule | Detail |
|------|--------|
| Screen W | `gfx_pf_bpr * 8`; `bob_w` from handle `+18` |
| Fully off | `x+bob_w <= 0` or `x >= width`, or `y+height <= 0` or `y >= 256` → no-op |
| Visible X | `draw_x = max(x,0)`; `src_px = draw_x - x`; visible ends at `min(x+bob_w, width)` |
| Visible Y | `draw_y = max(y,0)`; skip source rows above the top; stop at row 256 |
| `PasteBobClipped` | Word-chunk source window; `AMOD`/`BMOD` skip clipped source words. Fractional left crops use descending DMA with a left shift, not just a first-word mask. Right crops clear outgoing A-shifter carry to prevent stray pixels in the next plane row. `mode` 0 opaque / 1 masked |
| Clipped background | Only if handle has bg (flag bit0). Word-aligned window at `align_x = draw_x&~15` covering visible words (+ one shift spill word if `draw_x&15` and still on-screen). Dense-packed at `bg_ptr+4`. A Y clip packs only the visible rows. Identical `(x,y)` for get/paste |

Save and restore backgrounds even during partial edge entry and exit, using
separate BOB instances and previous coordinates per screen buffer. For smooth
shifted art, retain the importer's trailing zero data/mask word; the paste
width remains the descriptor's word count.

```has
extern func PasteBobClipped(handle: int, x: int, y: int, mode: int) -> void;
extern func GetBobBackgroundClipped(handle: int, x: int, y: int) -> void;
extern func PasteBackgroundClipped(handle: int, x: int, y: int) -> void;
```

**Double-buffer style movement (clipped):**

```has
call WaitVBlank();
call PasteBackgroundClipped(bob, px, py);   // erase old
px = px - 3;                                // may cross left/right edge
call GetBobBackgroundClipped(bob, px, py);  // save under new pos
call PasteBobClipped(bob, px, py, 1);       // draw clipped
```

### `GetBobPalette(handle: int) -> int*`

Returns a pointer to the BOB's colour palette (from the original descriptor).

### `SetBobPalette(handle: int, palette_ptr: int*) -> void`

Replaces the palette pointer stored in the BOB runtime struct.

### `GetBobWidth(handle: int) -> int`

Returns the BOB blit width in pixels (word, zero-extended). This is the
descriptor width: the frame rounded up to 16-pixel chunks, plus 16 when the
import used `add_word`.

### `GetBobVisibleWidth(handle: int) -> int`

Returns the visible frame width stored in the BOB data header. Spot origins
use this width, which matches the source image. Falls back to `GetBobWidth`
when the header is missing. Returns 0 for a null handle.

### `GetBobHeight(handle: int) -> int`

Returns the BOB height in pixels (word, zero-extended).

**Complete BOB movement loop example:**

```has
extern func WaitVBlank() -> void;
extern func GetBobBackground(handle: int, x: int, y: int) -> void;
extern func PasteBackground(handle: int, x: int, y: int) -> void;
extern func PasteBob(handle: int, x: int, y: int, mode: int) -> void;

var bob: int = CreateBob(player_desc, 1);
var px: int = 100;
var py: int = 100;

while (1) {
    call WaitVBlank();
    call PasteBackground(bob, px, py);   // erase
    px = px + 2;
    call GetBobBackground(bob, px, py);  // save new background
    call PasteBob(bob, px, py, 1);       // draw
}
```

---

## bob_manager.has — Named BOB manager

[`runtime/bob_manager.has`](../runtime/bob_manager.has) sits above `CreateBob`,
`PasteBob`, and `DestroyBob`. It maps a unique instance name to a runtime id.
Ids are small integers; `0` and `-1` mean none. Live slots are capped at 32.
Prefab slots are capped at 256, which covers a linked atlas with that many frames.
Call `HeapInit()` once after `TakeSystem()` before creating BOBs. String names
are NUL-terminated pointers; HAS string literals such as `"player"` work as
those pointers.

| Call | Result |
|------|--------|
| `BobMgrReset()` | Destroy every managed BOB and animation, then clear names, prefabs, and ids |
| `BobRegisterPrefab(name, descriptor)` | Bind a prefab name to an imported descriptor |
| `BobRegister(name, handle, x, y, visible, priority, opaque)` | Adopt a BOB already created by screen show; returns id or `-1` |
| `BobRegisterAnim(name, animation, x, y, visible, priority, opaque)` | Adopt a `CreateBobAnimation` handle; ticks once to capture the first frame |
| `BobFind(name)` | Return the id, or `-1` |
| `BobHandle(id)` | Raw `CreateBob` handle, or the current `AnimateBob` frame for an animation slot |
| `BobMove(id, x, y)` | Store the Spot position only |
| `BobGetX(id)` / `BobGetY(id)` / `BobSetVisible(id, visible)` | Read the Spot position or change visibility |
| `BobSetSpot(id, kind, custom_x, custom_y)` | Set Spot kind `0` tl, `1` tr, `2` bl, `3` br, `4` center, `5` custom |
| `BobSpotX(handle, kind, custom_x, custom_y)` / `BobSpotY(...)` | Resolve a Spot to pixels from the current visible frame size |
| `PasteBobSpot(handle, x, y, mode, spot_x, spot_y)` | Paste so `(spot_x, spot_y)` lands on `(x, y)`. Clips the part that crosses the current buffer edge |
| `BobInstantiate(prefab_name, x, y)` | Spawn from a prefab name with a unique instance name |
| `BobInstantiateAs(prefab_name, instance_name, x, y)` | Spawn with the caller's instance name |
| `BobDestroy(id)` | Destroy a spawned BOB or a registered animation and free the slot |
| `BobDrawVisible()` | Advance every animation slot with `AnimateBob`, then paste visible managed BOBs with `PasteBobSpot`, lowest priority first |
| `BobPasteView(origin_x, origin_y, view_w)` | Paste visible managed BOBs as if the view origin is `(origin_x, origin_y)`. Clips a blit that crosses the `view_w` by 256 buffer |

Generated `bob_catalog.has` exports `BobCatalogRegister()`, which calls
`BobRegisterPrefab` for each linked `#import bob` label and atlas frame.
Manual projects can call `BobRegisterPrefab("player", &player)` themselves.
Format 3 screen show registers placed names; `scr_<name>_release` calls
`BobMgrReset()`. Do not `DestroyBob` a frame returned by `AnimateBob`; the
animation owns those handles. See [SCREEN_FILE.md](SCREEN_FILE.md).

---

## empty_manager.has — Named Empty rectangles

[`runtime/empty_manager.has`](../runtime/empty_manager.has) stores FORMAT 3
`EMPTY` rectangles. It does not draw, allocate heap, or paste. Live slots are
capped at 32. Ids start at 1; `0` and `-1` mean none. String names are
NUL-terminated pointers; HAS string literals such as `"door"` work as those
pointers. `EmptyFind` uses `StrCmp`, so the stock Makefile links `str.s` when
a `.scr` places an `EMPTY`. After `TakeSystem()`, `a5` stays CUSTOM.

| Call | Result |
|------|--------|
| `EmptyMgrReset()` | Clear every registered rectangle |
| `EmptyRegister(name, x, y, w, h, active)` | Register one placed instance; returns id or `-1` |
| `EmptyFind(name)` | Return the id, or `-1` |
| `EmptyName(id)` | Name pointer, or `0` |
| `EmptySetActive(id, active)` | Set the active flag from code |
| `EmptyGetActive(id)` | `1` or `0` |
| `EmptyHit(x, y, w, h)` | Id of the first active rectangle that overlaps the probe, or `-1` |

Overlap uses half-open boxes: rectangles overlap when `x < hx+hw`, `x+w > hx`,
`y < hy+hh`, and `y+h > hy`. A probe with `w < 1` or `h < 1` misses. Inactive
rectangles stay registered; `EmptyHit` skips them. If several active rectangles
overlap the probe, `EmptyHit` returns the first placed instance (`.scr` /
registration order). Format 3 screen show calls `EmptyMgrReset()` after the
backdrop, then `EmptyRegister` for each `EMPTY` in file order.
`scr_<name>_release` calls `EmptyMgrReset()`. See [SCREEN_FILE.md](SCREEN_FILE.md).

---

## sscr_runtime.has — Scrolling screens

[`runtime/sscr_runtime.has`](../runtime/sscr_runtime.has) shows one `.sscr` map.
It bakes tiles into a Chip world buffer, copies the camera window into a wide
display buffer, and fine-scrolls with an early data fetch. Direction calls move
by the document speed and clamp at the map edge. `SscrPresent()` redraws the
hidden display buffer. After `TakeSystem()`, `a5` stays CUSTOM. See
[SSCR_FILE.md](SSCR_FILE.md).

| Call | Result |
|------|--------|
| `SscrShow(...)` | Set mode, bake the world, camera `(0,0)` |
| `SscrScrollLeft()` / `SscrScrollRight()` / `SscrScrollUp()` / `SscrScrollDown()` | Move by `SCROLL` pixels and clamp |
| `SscrCenterOn(x, y)` | Center the view on a map pixel and clamp |
| `SscrCameraX()` / `SscrCameraY()` / `SscrSpeed()` | Current camera and speed |
| `SscrPresent()` | Copy the window, paste objects in view space, set fine scroll |
| `SscrRelease()` | Restore stock screen buffers and fetch |

---

## tilemap.s — Tiled map blit

Blitter copy of `#import tileset` planar tiles into a mode **0** (320×256) or
mode **1** (640×256) interleaved playfield. Opaque (`$09F0`) and colour-index-0
cookie-cut (`$0FCA`) paths are provided. HAM6 and dual playfield return `-1`.
`dest_bpr` is the caller's bytes per plane row. Requires `a5 = CUSTOM` (after
`TakeSystem()`). Auto-linked when any of the symbols below are declared `extern`.

Import / layout guide: [DEVELOPERS_GUIDE.md](DEVELOPERS_GUIDE.md#guide-multi-layer-tiled-maps).

### Constraints

| Rule | Detail |
|------|--------|
| Screen mode | Mode 0 or mode 1 (`SetGraphicsMode(0)` or `SetGraphicsMode(1)`) |
| Tile width for blit | **16 or 32** (`tile_w=8` imports but cannot use these blitters) |
| X origin | Multiple of **16** |
| Index size | Word indices (`index_size=w`, default). Byte maps are not read by this lib |
| Dest stride | `dest_bpr` = bytes per plane row (stock lores **40**, stock hires **80**) |
| Planes | Match the tileset import (`1..5` lores, `1..4` hires) |
| Trans scratch | Cookie-cut builds a chip mask ≤ **640** bytes (`tile_h × planes × tile_w/8`; max 32×32×5) |

### Map layouts

**Single-layer** (`layer=` / default): `DC.W w,h` + **0-based** indices → `DrawTilemapGrid`.

**Multi-layer** (`layers=all` / `layers=A,B`): directory + `__lN` layers with
`DC.W firstgid` + **1-based** indices (0 = skip) → `DrawTilemap` / `DrawTilemapLayer` /
`DrawTilemapMulti` (opaque) or `DrawTilemapLayerTrans` (cookie-cut overlay).

### `BlitTile(tileset, index0, tile_w, tile_h, planes, dest, dest_bpr, x, y) -> int`

Opaque copy of one 0-based tile. Returns `0` or `-1`.

### `BlitTileTrans(tileset, index0, tile_w, tile_h, planes, dest, dest_bpr, x, y) -> int`

Same args as `BlitTile`, but colour **index 0** (all planes clear) is transparent.
Mask = OR of all bitplanes for each pixel row, replicated per plane (row-interleaved),
then blitted with A=mask, B=src, C=D=dest, minterm `$0FCA`.

### `DrawTilemapGrid(grid, tileset, tile_w, tile_h, planes, dest, dest_bpr, origin_x, origin_y) -> int`

Draw a single-layer 0-based grid. Index **0 is a real tile** (not empty). Opaque only.

### `DrawTilemapLayer(layer, tileset, tile_w, tile_h, planes, dest, dest_bpr, origin_x, origin_y, map_w, map_h) -> int`

Opaque draw of one multi-layer layer pointer (`label__lN`). Index **0 skips** (no overwrite).

### `DrawTilemapLayerTrans(layer, tileset, tile_w, tile_h, planes, dest, dest_bpr, origin_x, origin_y, map_w, map_h) -> int`

Same args as `DrawTilemapLayer`, but each drawn tile uses colour-0 cookie-cut.
Use for overlay layers (objects/props) after an opaque ground layer.

### `DrawTilemap(map, tileset, planes, dest, dest_bpr, origin_x, origin_y) -> int`

Walk the multi-layer directory bottom→top with **one** shared tileset (**opaque**).
Prefer `DrawTilemapMulti` when layers use different sheets. For mixed opaque/transparent
layers, call `DrawTilemapLayer` / `DrawTilemapLayerTrans` per layer instead.

### `DrawTilemapMulti(map, tileset_table, planes, dest, dest_bpr, origin_x, origin_y) -> int`

Same as `DrawTilemap`, but `tileset_table` is an array of long pointers
(`DC.L` / `long[]`), one tileset per layer in bottom→top order. **Opaque** only.

```has
extern func DrawTilemapLayer(layer: int, tileset: int, tile_w: int, tile_h: int,
                             planes: int, dest: int, dest_bpr: int,
                             origin_x: int, origin_y: int,
                             map_w: int, map_h: int) -> int;
extern func DrawTilemapLayerTrans(layer: int, tileset: int, tile_w: int, tile_h: int,
                                  planes: int, dest: int, dest_bpr: int,
                                  origin_x: int, origin_y: int,
                                  map_w: int, map_h: int) -> int;
extern var gfx_current_screen_ptr: int;

// Ground opaque, objects colour-0 transparent (typical 2-layer map):
call DrawTilemapLayer(&level_map__l0, &ground_tiles, 32, 32, 5,
                      gfx_current_screen_ptr, 40, 0, 0, map_w, map_h);
call DrawTilemapLayerTrans(&level_map__l1, &object_tiles, 32, 32, 5,
                           gfx_current_screen_ptr, 40, 0, 0, map_w, map_h);
```

---

## collision.s — Pixel collision

Pixel-accurate collision for BOBs against solid tiles and against other BOBs.
Auto-linked (with `bob.s` and `graphics.s`) when any symbol below is declared
`extern`. CPU target: the library is plain 68000-safe assembly (not 68020-specific),
so it is usable from programs built with either `--cpu` target.

**Recipe (proven in Abyssal600):**

1. Once per level: `BuildCollisionPlane` ORs every bitplane of each solid tile
   into a **1bpp CHIP "world plane"** (opaque texels only; colour index 0 stays empty).
2. Per actor per frame: `BobCollidePlane` blits the BOB's mask plane 0 (**A**) against
   the world plane (**B**) with minterm **A AND B** and no D channel, then reads
   `BLTZERO` (`DMACONR` bit 13): set = no overlapping pixel, clear = hit.
3. Actor-vs-actor: `BobCollideBob` (CPU only, no blitter).

> **Warning — shift channel A only.** The blitter shifts the cookie (**A**, `ASH = x & 15`).
> `BLTCON1` (the **B** shift) is always `0`. Shifting B snaps the world plane to
> 16-pixel columns, so hits would be reported at the wrong X. Do not copy this
> test into your own blitter code with a B shift.

> **Register ABI:** the library never modifies `a5`. After `TakeSystem()`, `a5` must
> remain `$DFF000` (CUSTOM); the collision routines load their own `CUSTOM` base
> into `a4` for blitter access. Your own hardware code around these calls must not
> clobber `a5` either.

### Requirements

| Rule | Detail |
|------|--------|
| Graphics mode | `BobExtractMask1bpp`, `BobCollidePlane`, `BobCollideBob` need a BOB layout: mode **0** (5 planes), **1** (4), **3** (3). HAM6 (mode 2) returns `-1`. `BuildCollisionPlane` / `MaskCollidePlane` do not read the mode |
| BOB mask | The BOB must have a mask (`mask_ptr != 0`); an opaque BOB with no mask returns `-1` |
| CHIP RAM | **World plane** (all blitter calls), **cookie** (`MaskCollidePlane`), and the BOB **mask** (`BobCollidePlane`) must be below 2 MB; higher addresses return `-1` (blitter DMA only reaches Chip). Declare buffers in `bss_chip` / `data_chip`. `BobCollideBob` is CPU-only, so masks may be in any RAM; the tileset for `BuildCollisionPlane` is read by the CPU and may be in any RAM |
| Coordinates | `x`, `y` are pixels relative to the **plane origin** and must be `>= 0` for plane tests (negative returns `-1`; clip in the caller). Pixels right of the plane edge count as empty. The plane **height is not known** to the test: keep `y + height` inside the plane |
| Limits | Cookie/BOB height `1..1023`, cookie width up to 62 words (~992 px); `plane_bpr` even and `< 65536`; `y <= 65535` |
| Blitter | Calls wait for an idle blitter first and wait for completion before reading `BLTZERO`; they use the blitter synchronously (do not call while another routine expects the blitter to still be running) |

### Return codes

| Function | `0` | `1` | `-1` |
|----------|-----|-----|------|
| `BuildCollisionPlane` | success | – | invalid argument, plane/tileset NULL or plane above Chip limit, plane too small for map |
| `BobExtractMask1bpp` | – | – | invalid handle/dest/mode/size; otherwise returns cookie bytes per row (`> 0`) |
| `MaskCollidePlane` | miss | hit | invalid argument (incl. negative `x`/`y`, non-Chip pointer) |
| `BobCollidePlane` | miss | hit | invalid handle/mask/mode, non-Chip mask or plane, negative `x`/`y` |
| `BobCollideBob` | miss | hit | NULL handle, no mask, or HAM6 / unsupported mode |

### `BuildCollisionPlane(plane, plane_bpr, plane_h, layer, tileset, tile_w, tile_h, planes, map_w, map_h, empty_id) -> int`

Clears the 1bpp `plane` (`plane_bpr * plane_h` bytes), then ORs every bitplane of
each tileset cell with tile id `!= 0` and `!= empty_id` into it at
`(tx * tile_w, ty * tile_h)`. Pass `empty_id = 0` for "none".

- `plane` — CHIP buffer; `plane_bpr` even bytes per row (`>= map_w * tile_w / 8`),
  `plane_h >= map_h * tile_h`.
- `layer` — multi-layer map layer pointer (`label__lN`): `DC.W firstgid` followed by
  **1-based** `DC.W` indices (`0` = no tile). Same layout as `DrawTilemapLayer`.
- `tileset` — `#import tileset` data (row-interleaved: all planes per row).
- `tile_w` — **multiple of 16** (16, 32, … up to 256); `tile_h` `1..256`; `planes` `1..6`
  (must match the tileset import); tile size must stay `< 64 KB`.
- Returns `0` or `-1`. CPU fill; it waits for an idle blitter only.
- Collision "solid" means any non-zero colour index in the tile. Use
  `match_palette=` on the tileset import so transparent texels really are index 0.

### `BobExtractMask1bpp(handle, dest) -> int`

Copies the plane-0 words of the BOB mask into the contiguous 1bpp CHIP buffer
`dest` (even address, `cookie_bpr * height` bytes). Returns the cookie bytes per row
(`(width + 15) / 16 * 2`) for use as `cookie_bpr` in `MaskCollidePlane`
(`cookie_h` = BOB height). Use this only when you want a packed cookie;
`BobCollidePlane` needs no extraction.

### `MaskCollidePlane(cookie, cookie_bpr, cookie_h, plane, plane_bpr, x, y) -> int`

Blitter overlap test of a 1bpp cookie placed at pixel `(x, y)` of the world plane.
Returns `1` hit, `0` miss, `-1` error. Use for hand-made hit masks (feet-only,
bullets, etc.) in addition to `BobExtractMask1bpp`. The routine adds one extra
A word (masked by `BLTALWM`) to carry bits shifted out, whenever it still fits in
the plane row.

### `BobCollidePlane(handle, plane, plane_bpr, x, y) -> int`

Same test using the BOB mask plane 0 directly: `BLTAMOD` skips the other
interleaved mask planes, so no extraction or scratch buffer is needed. Mask must
be in CHIP. Returns `1` hit, `0` miss, `-1` error.

### `BobCollideBob(handle_a, ax, ay, handle_b, bx, by) -> int`

Rejects with an AABB test on the stored BOB widths/heights, then ANDs the two mask
plane-0 bitmaps over the overlap rectangle on the CPU, 16 pixels at a time (any
relative X alignment). No blitter use, so it is safe to call while the blitter is
busy with other work; masks may live in any RAM. Coordinates are signed screen/world
pixels (no clipping restriction). Returns `1` hit, `0` miss, `-1` error.

### Broadphase for many actors (A600 / 68000 at 7 MHz)

Each `*CollidePlane` call is a full blitter setup + synchronous wait, and
`BobCollideBob` is O(overlap area) on a plain 68000. Do not call them for every
actor every frame. Reject first with cheap integer rectangle tests in HAS code:

1. **AABB / grid broadphase:** compare actor boxes (`x < bx + bw && bx < x + w && ...`)
   before any pixel test. For actor-vs-actor, bucket actors into a coarse grid
   (e.g. 32×32 cells) or sort by X and only test neighbours; avoid the O(n²) pair loop.
2. **Tiles:** only call `BobCollidePlane` if the actor box overlaps a cell where the map
   has a solid tile (look up `layer` indices on the CPU), or skip actors that are
   off-screen / asleep.
3. **Clip before you call:** negative `x`/`y` returns `-1`; treat actors outside the
   map as a wall/miss in your own code.
4. **Prefer a smaller cookie:** `MaskCollidePlane` with a hand-made feet/hit box is
   cheaper than a full-sprite mask for the same actor.
5. Do the pixel test once per actor per frame (after movement), not per axis, unless
   you need axis-separated resolution.

### Example

```has
#import palette "assets/mini_tiles.png" as level_pal colors=16 dither=none;
#import tileset "assets/mini_tiles.png" as level_tiles tile_w=16 tile_h=16 planes=4 match_palette=level_pal;
#import tilemap "assets/mini_map_layers.tmx" as level_map layers=all;

bss_chip col_chip:
    solid_plane.b[10240]          // 320/8 = 40 bytes/row * 256 rows, CHIP

code main:
    extern func BuildCollisionPlane(plane: int, plane_bpr: int, plane_h: int,
                                    layer: int, tileset: int, tile_w: int,
                                    tile_h: int, planes: int, map_w: int,
                                    map_h: int, empty_id: int) -> int;
    extern func BobCollidePlane(handle: int, plane: int, plane_bpr: int,
                                x: int, y: int) -> int;
    extern func BobCollideBob(handle_a: int, ax: int, ay: int,
                              handle_b: int, bx: int, by: int) -> int;

    // Level load (after TakeSystem; a5 stays CUSTOM):
    //   rc = BuildCollisionPlane(&solid_plane, 40, 256, &level_map__l0,
    //                            &level_tiles, 16, 16, 4, 20, 16, 0);

    proc actor_hits_wall(bob: int, x: int, y: int, w: int, h: int) -> int {
        if (x < 0 || y < 0 || x + w > 320 || y + h > 256) {
            return 1;                 // outside the plane: treat as solid
        }
        if (BobCollidePlane(bob, &solid_plane, 40, x, y) == 1) {
            return 1;
        }
        return 0;
    }
```

Compile/link regression: [collision_lib_test.has](../examples/tests/compiler/collision_lib_test.has).
Tilemap import and map layouts: [tilemap.s](#tilemaps--tiled-map-blit);
BOB handles: [bob.s](#bobs--blitter-objects-bobs).

---

## bob_animation.s — BOB frame-sequence animation

This library creates a timed sequence from importer-generated BOB descriptor labels. It owns one
BOB handle per logical frame. Call `HeapInit` before creating animations; the build scripts select
`bob.s` and `heap.s` automatically when an animation function is declared as `extern`.

```has
extern func CreateBobAnimation(descriptor: int, delay: int, save_background: int) -> int;
extern func AddBobAnimationFrame(animation: int, descriptor: int, delay: int) -> int;
extern func PlayBobAnimation(animation: int, mode: int) -> int;
extern func StopBobAnimation(animation: int) -> void;
extern func IsBobAnimationPlaying(animation: int) -> int;
extern func AnimateBob(animation: int) -> int;
extern func DestroyBobAnimation(animation: int) -> void;
```

- `CreateBobAnimation` creates the list and its first frame. It returns an animation handle or `-1`.
- `AddBobAnimationFrame` appends a descriptor and delay. It returns `0` or `-1`.
- `PlayBobAnimation(animation, 0)` rewinds and plays once, stopping on the last frame.
- `PlayBobAnimation(animation, 1)` rewinds and loops until `StopBobAnimation` is called.
- `IsBobAnimationPlaying` returns `1` while playing, `0` once stopped or after a play-once sequence freezes on its final frame.
- `AnimateBob` advances one game tick and returns the BOB handle to pass to `PasteBob`.
- `DestroyBobAnimation` destroys all owned BOB handles and animation allocations.

Delays are measured in calls to `AnimateBob` and clamped to `1..65535`. A frame with delay `2` is
returned twice before the following call returns the next frame. A stopped or completed animation
continues to return its current frame.

```has
var walk: int = CreateBobAnimation(&walk_0, 4, 0);
call AddBobAnimationFrame(walk, &walk_1, 4);
call AddBobAnimationFrame(walk, &walk_2, 6);
call PlayBobAnimation(walk, 1); // 0 = once, 1 = loop

var frame: int = AnimateBob(walk); // call once per game tick
call PasteBob(frame, 100, 80, 1);

call StopBobAnimation(walk);
call DestroyBobAnimation(walk);
```

Do not destroy individual frame BOBs returned by `AnimateBob`; the animation owns them.

---

## audio.s — HAS music / SFX (ptplayer wrappers)

Prefer this over raw `_mt_*` calls when using `#import music` / `#import sound`.
Import labels are **integer table indices** (not addressable `&` pointers).

```has
#import music "assets/title.mod" as mus_title;
#import sound "assets/laser.raw" as sfx_laser;           // defaults: period=443 vol=32 pri=64 channel=-1
#import sound "assets/boom.iff" as sfx_boom vol=40 pri=120;

#include "../includes/audio_defs.has";

call InitAudio();
call PlayMusic(mus_title);
call PlaySound(sfx_laser);
call PauseMusic();
call ResumeMusic();
call ChangeMusic(mus_title);
call StopMusic();
call SetMusicVolume(16);
call QuitAudio();
```

| Function | Description |
|----------|-------------|
| `InitAudio()` | `_mt_install_cia` (PAL) + `_mt_musicmask` (channel 0 for music) |
| `QuitAudio()` | `_mt_end` + `_mt_remove_cia` |
| `PlayMusic(track_id)` | Index `music_table`, `_mt_init`, enable, master vol 16 |
| `ChangeMusic(track_id)` | `_mt_end` then same as `PlayMusic` |
| `StopMusic()` | `_mt_end` |
| `PauseMusic()` / `ResumeMusic()` | `_mt_Enable` 0 / 1 (SFX still play while paused) |
| `PlaySound(sfx_id)` | `play_sfx` one-shot (no loop) |
| `SetMusicVolume(vol)` | `_mt_mastervol` (0–64) |

Codegen emits CHIP sample/MOD fragments plus `music_table` / `sfx_table` whenever any music or sound import exists (empty table still `XDEF`'d for linking). Auto-link pulls in `ptplayer.s`. See [DEVELOPERS_GUIDE.md](DEVELOPERS_GUIDE.md) Asset `#import` and [import_audio_load_test.has](../examples/tests/compiler/import_audio_load_test.has).

---

## zx0.s / unzx0_68000.s — ZX0 v2 decompress

`Zx0Decompress(src, dst)` expands a ZX0 **format v2** stream. Auto-links
`unzx0_68000.s` (Emmanuel Marty; zlib). Does not clobber `a5`. Host packing:
`has-zx0-packer` / `tools/zx0_packer.py` (requires `zx0` or `salvador` on PATH).

```has
extern func Zx0Decompress(src: u8*, dst: u8*) -> void;
call Zx0Decompress(&packed, &dest);
```

Full usage, overlap caveats, and compressor install: [ZX0.md](ZX0.md).
Smoke: [`zx0_smoke.has`](../examples/tests/compiler/zx0_smoke.has).

---

## ptplayer.s — ProTracker Music Player

`ptplayer.s` is ProTracker 2.3B playroutine version 6.0 by Frank Wille (public domain).  
It drives CIA-B timers for accurate tempo and supports 4-channel MOD playback plus sound effects.

**All functions take `a6 = $DFF000` (CUSTOM base), not the stack frame convention used by HAS libs.**  
Prefer [`audio.s`](#audios--has-music--sfx-ptplayer-wrappers) for new code; call these with inline assembly only when you need the low-level API.

### Playback lifecycle

#### `_mt_install_cia(a6=CUSTOM, a0=VectorBase, d0=PALflag.b)`

Installs the CIA-B interrupt handler. Call once at startup.  
- `a0` — VBR register (0 for 68000).  
- `d0.b` — non-zero selects PAL clock; zero selects NTSC.

#### `_mt_init(a6=CUSTOM, a0=TrackerModule, a1=Samples|NULL, d0=InitialSongPos.b)`

Initialises a MOD module for playback. Sets speed=6, tempo=125, master volume=64.  
- `a0` — pointer to the MOD data in chip RAM.  
- `a1` — pointer to sample data, or NULL if samples are stored after the patterns.  
- `d0.b` — starting song position.

#### `_mt_end(a6=CUSTOM)`

Stops playback of the current module.

#### `_mt_remove_cia(a6=CUSTOM)`

Removes the CIA-B interrupt, restores the previous handler and CIA timer registers.  
Call before `ReleaseSystem`.

### Enable/disable playback

#### `_mt_Enable` (word variable)

Write non-zero to enable music playback; write zero to silence music (sound effects still play).

### Sound effects

#### `_mt_playfx(a6=CUSTOM, a0=SfxStructurePointer) -> channelStatus`

Plays a prioritised sound effect. `SfxStructure` layout:

```asm
sfx_ptr:    DC.L sample_chip_addr  ; chip RAM pointer, word-aligned
sfx_len:    DC.W length_in_words
sfx_period: DC.W period            ; Paula period value
sfx_volume: DC.W volume            ; 0–64
sfx_ownper: DC.W 0                 ; 0 = use sfx_period, 1 = use channel period
sfx_channel:DC.W $FF               ; $FF = auto-assign, 0-3 = fixed channel
sfx_priority DC.W 1                ; priority (higher wins)
```

#### `_mt_soundfx(a6=CUSTOM, a0=SamplePointer, d0=SampleLength.w, d1=SamplePeriod.w, d2=SampleVolume.w)`

Simplified sound effect (no priority). Legacy API — prefer `_mt_playfx`.

#### `_mt_loopfx(a6=CUSTOM, a0=SfxStructurePointer) -> channelStatus`

Like `_mt_playfx` but loops the sample continuously.

#### `_mt_stopfx(a6=CUSTOM, d0=channel.w)`

Stops a looping sound effect on the given channel.

### Volume and channel control

#### `_mt_mastervol(a6=CUSTOM, d0=MasterVolume.w)`

Sets master volume (0–64).

#### `_mt_samplevol(a6=CUSTOM, d0=SampleNumber.w, d1=Volume.w)`

Sets per-sample volume override for sample number `d0` (1-based). `d1 = -1` removes the override.

#### `_mt_musicmask(a6=CUSTOM, d0=ChannelMask.b)`

Sets which channels are reserved for music vs. sound effects. Bit 0 = channel 0. Set bit = music channel.

### Status variables

| Symbol              | Type  | Description                                    |
|---------------------|-------|------------------------------------------------|
| `_mt_Enable`        | byte  | Non-zero = music enabled                       |
| `_mt_E8Trigger`     | byte  | Set to non-zero by the player on `E8xx` effect |
| `_mt_MusicChannels` | byte  | Current music channel mask                     |
| `_mt_SongEnd`       | byte  | Set non-zero when song loops back to position 0 |

### Minimal HAS integration example

```has
; Load mod data into chip RAM, then:
asm "lea    CUSTOM,a6";
asm "lea    mod_data,a0";
asm "moveq  #0,a1";
asm "moveq  #0,d0";
asm "jsr    _mt_init";

asm "lea    CUSTOM,a6";
asm "moveq  #0,a0";
asm "moveq  #1,d0";
asm "jsr    _mt_install_cia";

; Enable playback
asm "move.b #1,_mt_Enable";

; On exit:
asm "lea    CUSTOM,a6";
asm "jsr    _mt_remove_cia";
asm "jsr    _mt_end";
```

---

## font8x8.s / font8x8_2.s — Bitmap Font Data

These files export a single symbol:

| Symbol  | Source file   | Description                  |
|---------|---------------|------------------------------|
| `fonts` | `font8x8.s`   | Default 8×8 Amiga-style font |
| `fonts` | `font8x8_2.s` | Alternative 8×8 font variant |

The font is referenced via `SetFont` in `graphics.s`:

```has
extern func SetFont(font_ptr: int*) -> void;
extern var fonts: int*;          // from font8x8.s

call SetFont(fonts);
```

Each character is stored as 8 consecutive bytes (one byte per row, 8 pixels wide). The table covers ASCII 32–127. Character index is `(char_code * 8)` bytes from the start of the `fonts` label.

`graphics.s` also exports `SetTextMode(mode: int) -> int`, which controls how `Print`/`Text` render each 8×8 glyph cell:

- **mode 0** (default): transparent text - only glyph foreground pixels are drawn; background pixels are left untouched.
- **mode 1**: opaque text - the glyph's 8×8 cell background is cleared to color 0 (all bitplanes) before the foreground is drawn.

State is kept in the word variable `gfx_text_mode` (default `0`) and read by `_DrawChar`, so the setting applies to both `Print` and `Text` without changing their signatures. See [GRAPHICS_LIBRARY_INTERFACE.md](GRAPHICS_LIBRARY_INTERFACE.md#settextmodemode-int---int) for the full API entry.

---

## See also

- [GRAPHICS_LIBRARY_INTERFACE.md](GRAPHICS_LIBRARY_INTERFACE.md) — full graphics API
- [GUI_LIBRARY.md](GUI_LIBRARY.md) — GUI widgets API
- `lib/HEAP_README.md` — heap allocator design and API
- [Q16_AUTOMATIC_CONVERSION.md](Q16_AUTOMATIC_CONVERSION.md) — compiler float→Q16.16 conversion
- [SPRITE_TOOLS_OVERVIEW.md](SPRITE_TOOLS_OVERVIEW.md) — sprite/BOB import tools
- [EXTERNAL_MODULES.md](EXTERNAL_MODULES.md) — how to include library modules
