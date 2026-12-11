"""Execute the assembled routine with Musashi and a minimal A->D DMA model.

The model checks copy geometry and synchronization, not Amiga bus timing.
Requires the existing local Musashi checkout (scripts/setup_musashi.sh).
"""

import ctypes
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from hasc.amiga_toolchain import select_lib_sources


ROOT = Path(__file__).resolve().parents[1]
CUSTOM = 0xDFF000
SOURCE = 0x20000
DESTINATION = 0xA0000
READ_DMA = ctypes.CFUNCTYPE(ctypes.c_uint)
WRITE_CUSTOM = ctypes.CFUNCTYPE(None, ctypes.c_uint, ctypes.c_uint)
SOURCE_DATA = bytes(
    (i * 37 + (i >> 8) * 17 + (i >> 16) * 11) & 255 for i in range(0x50000)
)


@pytest.fixture(scope="module")
def machine(tmp_path_factory):
    vasm = shutil.which("vasmm68k_mot")
    cc = shutil.which("cc")
    musashi = ROOT / "build" / "musashi-src"
    sources = [
        musashi / "m68kcpu.c",
        musashi / "m68kops.c",
        musashi / "softfloat" / "softfloat.c",
    ]
    if not vasm or not cc or not all(path.is_file() for path in sources):
        pytest.skip("requires vasm, C compiler, and generated local Musashi sources")
    build = tmp_path_factory.mktemp("blit-copy")
    library = build / "musashi.so"
    subprocess.run(
        [cc, "-shared", "-fPIC", "-O2", f"-I{musashi}",
         str(ROOT / "tests" / "blitter_musashi.c"),
         *(str(path) for path in sources), "-lm", "-o", str(library)],
        check=True, capture_output=True, text=True,
    )
    runtime = ctypes.CDLL(str(library))
    runtime.blit_test_callbacks.argtypes = [READ_DMA, WRITE_CUSTOM]
    runtime.blit_test_run.argtypes = [ctypes.c_uint]
    runtime.blit_test_reg.argtypes = [ctypes.c_int]
    runtime.blit_test_reg.restype = ctypes.c_uint
    memory = (ctypes.c_ubyte * 0x1000000).in_dll(runtime, "blit_test_memory")
    source = (ROOT / "lib" / "blitter.s").read_text()
    flat = build / "blitter.s"
    flat.write_text("    org $10000\n" + source.replace("    SECTION blitter_code,CODE", ""))
    binaries = {}
    for cpu in (68000, 68020):
        binary = build / f"blitter-{cpu}.bin"
        subprocess.run(
            [vasm, f"-m{cpu}", "-Fbin", f"-I{ROOT / 'lib'}",
             "-o", str(binary), str(flat)],
            check=True, capture_output=True, text=True,
        )
        binaries[cpu] = binary.read_bytes()
    return runtime, memory, binaries


def execute(machine, cpu, args, *, dma=0x240, initially_busy=False):
    runtime, raw_memory, binaries = machine
    ctypes.memset(raw_memory, 0, len(raw_memory))
    memory = memoryview(raw_memory).cast("B")
    code = binaries[cpu]
    memory[0x10000:0x10000 + len(code)] = code
    struct.pack_into(">7I", memory, 0x8000, 0x9000, *(arg & 0xFFFFFFFF for arg in args))
    memory[0x9000:0x9004] = b"\x4e\x72\x27\x00"  # STOP after the routine's RTS
    memory[SOURCE:SOURCE + len(SOURCE_DATA)] = SOURCE_DATA
    memory[DESTINATION:DESTINATION + 0x50000] = b"\xA5" * 0x50000
    expected = bytes(memory[DESTINATION:DESTINATION + 0x50000])
    transfers = []
    errors = []
    busy_reads = 3 if initially_busy else 0
    pending = None
    reads = 0
    writes = 0

    def word(offset):
        return struct.unpack_from(">H", memory, CUSTOM + offset)[0]

    def pointer(offset):
        return struct.unpack_from(">I", memory, CUSTOM + offset)[0]

    @READ_DMA
    def read_dma():
        nonlocal busy_reads, pending, reads
        reads += 1
        if busy_reads:
            busy_reads -= 1
            if busy_reads:
                return dma | 0x4000
            if pending is not None:
                src, dst, width, height, src_mod, dst_mod = pending
                for row in range(height):
                    s = src + row * (width + src_mod)
                    d = dst + row * (width + dst_mod)
                    if not (SOURCE <= s <= SOURCE + 0x50000 - width
                            and DESTINATION <= d <= DESTINATION + 0x50000 - width):
                        errors.append("transfer outside test allocations")
                        break
                    memory[d:d + width] = memory[s:s + width]
                pending = None
        return dma

    @WRITE_CUSTOM
    def write_custom(offset, value):
        nonlocal busy_reads, pending, writes
        writes += 1
        if busy_reads:
            errors.append("programmed blitter while busy")
        if offset != 0x58:
            return
        if (word(0x40), word(0x42), word(0x44), word(0x46)) != (
                0x09F0, 0, 0xFFFF, 0xFFFF):
            errors.append("incorrect copy controls/masks")
        width = ((value & 63) or 64) * 2
        height = (value >> 6) or 1024
        src_mod, dst_mod = struct.unpack_from(">hh", memory, CUSTOM + 0x64)
        pending = (pointer(0x50), pointer(0x54), width, height, src_mod, dst_mod)
        transfers.append(pending)
        busy_reads = 3

    runtime.blit_test_callbacks(read_dma, write_custom)
    runtime.blit_test_run(cpu)
    assert runtime.blit_test_reg(16) == 0x9004, "routine did not return to STOP"
    assert runtime.blit_test_reg(15) == 0x8004, "unbalanced stack"
    for register in range(1, 15):
        assert runtime.blit_test_reg(register) == 0x11110000 + register * 0x102
    assert not errors, errors
    if transfers:
        assert not busy_reads and pending is None, "returned before final DMA completed"
    assert memory[SOURCE:SOURCE + len(SOURCE_DATA)] == SOURCE_DATA
    status = ctypes.c_int32(runtime.blit_test_reg(0)).value
    return status, memory, transfers, reads, writes, expected


@pytest.mark.parametrize("cpu", [68000, 68020])
@pytest.mark.parametrize("width,height,src_stride,dst_stride,transfer_count", [
    (2, 1, 2, 2, 1),
    (8, 32, 40, 48, 1),
    (128, 1024, 128, 128, 1),
    (130, 1025, 132, 134, 4),
    (2, 3, 65536, 65538, 3),
    (128, 2, 32894, 32894, 1),  # largest representable even modulos
    (128, 2, 32896, 32894, 2),  # only source modulo exceeds signed word
    (128, 2, 32894, 32896, 2),  # only destination modulo exceeds signed word
])
def test_rectangles_copy_only_requested_bytes(
        machine, cpu, width, height, src_stride, dst_stride, transfer_count):
    args = (SOURCE + 2, DESTINATION + 4, width, height, src_stride, dst_stride)
    status, memory, transfers, _, _, before = execute(
        machine, cpu, args, initially_busy=True)
    assert status == 0
    assert len(transfers) == transfer_count
    expected = bytearray(before)
    for row in range(height):
        s = SOURCE + 2 + row * src_stride
        d = 4 + row * dst_stride
        expected[d:d + width] = memory[s:s + width]
    assert memory[DESTINATION:DESTINATION + len(expected)] == expected


@pytest.mark.parametrize("cpu", [68000, 68020])
@pytest.mark.parametrize("args", [
    (SOURCE, DESTINATION, -2, 0, 40, 40),
    (SOURCE, DESTINATION, 0, -1, 40, 40),
    (0, DESTINATION, 2, 1, 2, 2),
    (SOURCE + 1, DESTINATION, 2, 1, 2, 2),
    (SOURCE, DESTINATION + 1, 2, 1, 2, 2),
    (SOURCE, DESTINATION, 3, 1, 4, 4),
    (SOURCE, DESTINATION, 4, 1, 3, 4),
    (SOURCE, DESTINATION, 4, 1, 4, 2),
    (SOURCE, DESTINATION, 2, 1, -2, 2),
    (SOURCE, DESTINATION, 2, 1, 2, -2),
    (SOURCE, DESTINATION, 2, 4, 0x7FFFFFFE, 2),
    (SOURCE, DESTINATION, 2, 4, 2, 0x7FFFFFFE),
    (0xFFFFFFFE, DESTINATION, 2, 1, 2, 2),
    (SOURCE, 0xFFFFFFFE, 2, 1, 2, 2),
])
def test_invalid_arguments_never_touch_hardware(machine, cpu, args):
    status, memory, transfers, reads, writes, before = execute(machine, cpu, args)
    assert status == -1
    assert (transfers, reads, writes) == ([], 0, 0)
    assert memory[DESTINATION:DESTINATION + len(before)] == before


@pytest.mark.parametrize("cpu", [68000, 68020])
@pytest.mark.parametrize("width,height", [(0, 4), (4, 0)])
def test_empty_rectangle_never_touches_hardware(machine, cpu, width, height):
    status, _, transfers, reads, writes, _ = execute(
        machine, cpu, (0, 1, width, height, -1, -1), dma=0, initially_busy=True)
    assert (status, transfers, reads, writes) == (0, [], 0, 0)


@pytest.mark.parametrize("cpu", [68000, 68020])
@pytest.mark.parametrize("dma", [0, 0x40, 0x200])
def test_missing_dma_returns_explicit_error(machine, cpu, dma):
    status, memory, transfers, _, writes, before = execute(
        machine, cpu, (SOURCE, DESTINATION, 8, 2, 40, 48), dma=dma)
    assert (status, transfers, writes) == (-2, [], 0)
    assert memory[DESTINATION:DESTINATION + len(before)] == before


@pytest.mark.parametrize("cpu", ["68000", "68020"])
def test_has_caller_compiles_and_auto_links(tmp_path, cpu):
    if not shutil.which("vasmm68k_mot") or not shutil.which("vlink"):
        pytest.skip("requires vasm and vlink")
    from hasc.cli import main

    assert select_lib_sources(["BlitCopyRect"], ROOT / "lib") == [ROOT / "lib" / "blitter.s"]
    exe = tmp_path / "blit.exe"
    main([
        str(ROOT / "examples" / "tests" / "compiler" / "blit_copy_rect_test.has"),
        "--cpu", cpu, "-o", str(tmp_path / "blit.s"), "--exe", str(exe),
    ])
    assert exe.read_bytes()[:4] == b"\x00\x00\x03\xf3"
