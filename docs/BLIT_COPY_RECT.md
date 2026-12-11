# Rectangular chip-memory copy

`BlitCopyRect` in [lib/blitter.s](../lib/blitter.s) copies an opaque rectangle
between chip-RAM buffers. It is independent of screen modes and BOB handles:
there is no clipping, transparency, masking, shifting, or allocation.

```has
extern func BlitCopyRect(src: byte*, dst: byte*, widthBytes: int, heightRows: int, srcStrideBytes: int, dstStrideBytes: int) -> int;
```

Declare the function to auto-link it with `hasc --exe` or
`scripts/build_example.sh`. For manual builds, assemble `lib/blitter.s` with
`-Ilib` and link its object. The implementation uses only 68000 instructions,
works with both HAS CPU targets, and preserves every register except `d0`
(including `a5`).

## Rectangle contract

- `src` and `dst` point to the top-left word of the respective rectangles.
- `widthBytes` is the number of bytes copied per row, not pixels.
- `heightRows` is the number of rows.
- Each stride is the byte distance from one row start to the next.
- Nonempty rectangles require non-null, even pointers, an even width, and
  positive, even strides at least as large as the width.
- Both complete rectangles must lie in valid chip-RAM allocations. The caller
  guarantees allocation bounds and chip accessibility; the routine checks
  arithmetic overflow, not physical memory type or installed RAM.
- Source and destination must not overlap. Overlap is not detected or supported;
  this is not a scrolling or `memmove` operation.
- The caller must own the blitter exclusively for the entire call and have
  master and blitter DMA enabled. Normally this means inside the
  `TakeSystem()` / `ReleaseSystem()` window, with no competing interrupt blits.
  The routine never acquires ownership or changes DMA settings.
- A nonempty copy is synchronous: the blitter is idle and the result ready on
  success.

Zero width or zero height succeeds without accessing hardware or validating
pointers/strides. Negative dimensions are always rejected, even if the other
dimension is zero.

| Return | Meaning |
|--------|---------|
| `0` | Copy completed, or empty rectangle |
| `-1` | Invalid arguments or 32-bit exclusive-end address overflow |
| `-2` | Master or blitter DMA is disabled |

Errors are returned before any transfer starts. Check the returned status.
Do not call from an interrupt while another caller owns/uses the blitter.
Graphics modes that disable blitter DMA (currently the library's HAM6 mode)
return `-2` for nonempty copies; there is no CPU fallback or implicit DMA enable.

## Bitmap coordinates and layouts

For one bitplane, calculate:

```text
src = sourcePlane      + srcY * srcStrideBytes + srcX / 8
dst = destinationPlane + dstY * dstStrideBytes + dstX / 8
widthBytes = widthPixels / 8
heightRows = heightPixels
```

Both X coordinates and the pixel width must be multiples of 16. For example,
copying a 64x32-pixel rectangle takes `widthBytes=8`, `heightRows=32`.
The function does not preserve partial first/last words.

For separate bitplanes, call once per plane. For row-interleaved bitplanes,
either copy one plane at a time using the full interleaved scanline stride,
or flatten all plane rows into `heightPixels * planeCount` rows when both
buffers have the same plane count/order and a constant plane-row stride.
No plane count or layout is inferred.

Transfers are split at the OCS limits of 64 words by 1024 rows. Strides whose
modulos cannot fit a signed 16-bit hardware register use single-row blits.
Padding outside the requested rectangle is never copied. This is a hardware
primitive, not a promise that every rectangle is faster than a CPU copy.

Compile/link example:
[blit_copy_rect_test.has](../examples/tests/compiler/blit_copy_rect_test.has).
