"""Pixel-level checks of the assembled lores clipped BOB entry points."""

import ctypes
import shutil
import struct
import subprocess

import pytest

from test_blit_copy_rect import CUSTOM, READ_DMA, ROOT, WRITE_CUSTOM, machine as dma_machine


SCREEN = 0xA0000
DATA = 0x20000
MASK = 0x30000
BACKGROUND = 0x40000
HANDLE = 0x18020
Y = 16
HEIGHT = 3


@pytest.fixture(scope="module")
def bob_machine(dma_machine, tmp_path_factory):
    runtime, raw_memory, _ = dma_machine
    build = tmp_path_factory.mktemp("bob-clipped")
    source = (ROOT / "lib" / "bob.s").read_text()
    source = "\n".join(
        line for line in source.splitlines()
        if not line.strip().startswith(("XREF ", "SECTION "))
    )
    flat = build / "bob.s"
    flat.write_text(
        "    org $10000\n    dc.w $4ef9\n    dc.l PasteBobClipped\n"
        "    dc.l PasteBobClipped,GetBobBackgroundClipped,PasteBackgroundClipped\n"
        "gfx_current_mode equ $18000\n"
        "gfx_current_screen_ptr equ $18004\n"
        "gfx_active_playfield equ $18008\n"
        + source
        + "\nHeapAlloc:\nHeapFree:\n    rts\n"
    )
    binary = build / "bob.bin"
    subprocess.run(
        [shutil.which("vasmm68k_mot"), "-m68000", "-Fbin", f"-I{ROOT / 'lib'}",
         "-o", str(binary), str(flat)],
        check=True, capture_output=True, text=True,
    )
    return runtime, raw_memory, binary.read_bytes()


def run_sequence(bob_machine, x, *, masked=True, restore=False, cpu=68000):
    runtime, raw_memory, code = bob_machine
    ctypes.memset(raw_memory, 0, len(raw_memory))
    memory = memoryview(raw_memory).cast("B")
    memory[0x10000:0x10000 + len(code)] = code
    entries = struct.unpack_from(">3I", memory, 0x10006)
    struct.pack_into(">I", memory, 0x18004, SCREEN)
    struct.pack_into(">4I4H", memory, HANDLE, DATA, MASK, BACKGROUND, 0, 1, 48, HEIGHT, 0)
    memory[SCREEN - 200:SCREEN + 51400] = b"\xA5" * 51600
    before = bytes(memory[SCREEN - 200:SCREEN + 51400])
    for row in range(HEIGHT * 5):
        # Two art words and one transparent shift/padding word, as in Jetpac.
        struct.pack_into(">3H", memory, DATA + 4 + row * 6,
                         (0xE193 + row * 197) & 65535, (0x572B + row * 59) & 65535, 0)
        struct.pack_into(">3H", memory, MASK + 4 + row * 6, 0xF3CF, 0xAD79, 0)
    transfers = []

    def word(address):
        return struct.unpack_from(">H", memory, address)[0]

    def put_word(address, value):
        struct.pack_into(">H", memory, address, value & 65535)

    @READ_DMA
    def read_dma():
        return 0x240

    @WRITE_CUSTOM
    def write_custom(offset, value):
        if offset != 0x58:
            return
        con0, con1 = word(CUSTOM + 0x40), word(CUSTOM + 0x42)
        width, rows = (value & 63) or 64, (value >> 6) or 1024
        descending = bool(con1 & 2)
        step = -2 if descending else 2
        pointers = {
            channel: struct.unpack_from(">I", memory, CUSTOM + register)[0]
            for channel, register in (("a", 0x50), ("b", 0x4C), ("c", 0x48), ("d", 0x54))
        }
        modulos = {
            channel: struct.unpack_from(">h", memory, CUSTOM + register)[0]
            for channel, register in (("a", 0x64), ("b", 0x62), ("c", 0x60), ("d", 0x66))
        }
        previous_a, previous_b = word(CUSTOM + 0x74), word(CUSTOM + 0x72)
        transfers.append((width, rows, descending))
        for _ in range(rows):
            for column in range(width):
                a = word(pointers["a"])
                if column == 0:
                    a &= word(CUSTOM + 0x44)
                if column == width - 1:
                    a &= word(CUSTOM + 0x46)
                b = word(pointers["b"]) if con0 & 0x400 else 0
                shift_a, shift_b = con0 >> 12, con1 >> 12
                if descending:
                    shifted_a = ((a << shift_a) | (previous_a >> (16 - shift_a))) & 65535
                    shifted_b = ((b << shift_b) | (previous_b >> (16 - shift_b))) & 65535
                else:
                    shifted_a = ((previous_a << 16 | a) >> shift_a) & 65535
                    shifted_b = ((previous_b << 16 | b) >> shift_b) & 65535
                previous_a, previous_b = a, b
                if con0 & 255 == 0xCA:
                    c = word(pointers["c"])
                    result = (shifted_a & shifted_b) | (~shifted_a & c)
                else:
                    assert con0 & 255 == 0xF0
                    result = shifted_a
                put_word(pointers["d"], result)
                for channel in pointers:
                    pointers[channel] += step
            for channel in pointers:
                pointers[channel] += -modulos[channel] if descending else modulos[channel]
        put_word(CUSTOM + 0x74, previous_a)
        put_word(CUSTOM + 0x72, previous_b)

    runtime.blit_test_callbacks(read_dma, write_custom)
    for entry in ((1, 0, 2) if restore else (0,)):
        struct.pack_into(">I", memory, 0x10002, entries[entry])
        struct.pack_into(">5I", memory, 0x8000, 0x9000, HANDLE, x & 0xFFFFFFFF, Y, int(masked))
        memory[0x9000:0x9004] = b"\x4e\x72\x27\x00"
        runtime.blit_test_run(cpu)
        assert runtime.blit_test_reg(16) == 0x9004
        assert runtime.blit_test_reg(15) == 0x8004
        for register in range(1, 15):
            if register == 13:
                continue
            assert runtime.blit_test_reg(register) == 0x11110000 + register * 0x102
        assert runtime.blit_test_reg(13) == CUSTOM
    return memory, before, transfers


@pytest.mark.parametrize("x", [*range(-49, 1), 1, 15, 16, 100, *range(271, 321)])
@pytest.mark.parametrize("cpu", [68000, 68020])
def test_masked_pixels_and_screen_guards(bob_machine, x, cpu):
    memory, before, _ = run_sequence(bob_machine, x, cpu=cpu)
    expected = bytearray(before)
    for y in range(HEIGHT):
        for plane in range(5):
            for sx in range(32):
                dx = x + sx
                if not 0 <= dx < 320:
                    continue
                source_offset = (y * 5 + plane) * 6 + 4 + sx // 8
                source_bit = 0x80 >> (sx & 7)
                if memory[MASK + source_offset] & source_bit:
                    offset = 200 + (Y + y) * 200 + plane * 40 + dx // 8
                    bit = 0x80 >> (dx & 7)
                    expected[offset] &= ~bit
                    if memory[DATA + source_offset] & source_bit:
                        expected[offset] |= bit
    assert memory[SCREEN - 200:SCREEN + 51400] == expected


@pytest.mark.parametrize("x", [-48, -47, -33, -17, -16, -2, -1, 0, 1, 272, 273, 303, 319, 320])
@pytest.mark.parametrize("cpu", [68000, 68020])
def test_background_roundtrip(bob_machine, x, cpu):
    memory, before, _ = run_sequence(bob_machine, x, restore=True, cpu=cpu)
    assert memory[SCREEN - 200:SCREEN + 51400] == before


@pytest.mark.parametrize("x", [-47, -33, -31, -17, -15, -2, -1, 289, 303, 319])
@pytest.mark.parametrize("cpu", [68000, 68020])
def test_opaque_edge_shifts(bob_machine, x, cpu):
    memory, before, _ = run_sequence(bob_machine, x, masked=False, cpu=cpu)
    expected = bytearray(before)
    start = max(x, 0) & ~15
    end = min(320, start + ((48 - max(-x, 0) + 15) // 16) * 16)
    for y in range(HEIGHT):
        for plane in range(5):
            for dx in range(start, end):
                sx = dx - x
                offset = 200 + (Y + y) * 200 + plane * 40 + dx // 8
                bit = 0x80 >> (dx & 7)
                expected[offset] &= ~bit
                if 0 <= sx < 48:
                    source_offset = (y * 5 + plane) * 6 + 4 + sx // 8
                    if memory[DATA + source_offset] & (0x80 >> (sx & 7)):
                        expected[offset] |= bit
    assert memory[SCREEN - 200:SCREEN + 51400] == expected
