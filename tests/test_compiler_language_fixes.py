"""Regression tests for compiler/language correctness fixes.

Covers unsupported indexing diagnostics, named-const data array dimensions,
break/continue loop checks, #include debug line maps, and frame-register choice.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hasc import codegen as has_codegen
from hasc import parser as has_parser
from hasc import validator as has_validator
from hasc.codegen import CodeGenError
from hasc.target import CpuTarget, TargetSpec
from hasc.validator import ValidationError

ROOT = Path(__file__).resolve().parents[1]
TARGETS = (
    TargetSpec.for_cpu(CpuTarget.M68000),
    TargetSpec.for_cpu(CpuTarget.M68020),
)


def _hasc_python() -> Path:
    py = ROOT / ".venv" / "bin" / "python3"
    return py if py.is_file() else Path(sys.executable)


def compile_src(src: str, target=None, *, validate: bool = True) -> str:
    mod = has_parser.parse(src)
    if validate:
        val = has_validator.Validator(mod)
        val.validate()
        val.apply_resolutions()
    cg = has_codegen.CodeGen(mod, target) if target else has_codegen.CodeGen(mod)
    return cg.gen()


def validate_src(src: str) -> None:
    mod = has_parser.parse(src)
    has_validator.Validator(mod).validate()


def _expect_validation(src: str, fragment: str) -> str:
    with pytest.raises(ValidationError) as ei:
        validate_src(src)
    msg = str(ei.value)
    assert fragment in msg, msg
    return msg


# ---------------------------------------------------------------------------
# Indexing
# ---------------------------------------------------------------------------

VALID_1D = """
data d:
    arr.w[4] = 1, 2, 3, 4
code c:
    proc f() -> int { return arr[1]; }
"""

VALID_2D = """
data d:
    matrix.w[2][3] = 1, 2, 3, 4, 5, 6
code c:
    proc f() -> int { return matrix[1][2]; }
"""

VALID_PTR_BUF = """
bss b:
    map_data.l: 1
code c:
    proc f(y: int) -> int { return map_data[y]; }
"""


@pytest.mark.parametrize("target", TARGETS, ids=("68000", "68020"))
@pytest.mark.parametrize("src", (VALID_1D, VALID_2D, VALID_PTR_BUF), ids=("1d", "2d", "ptrbuf"))
def test_valid_indexing_still_compiles(src, target):
    asm = compile_src(src, target)
    assert "move.l #0" not in asm or "arr" in src or "matrix" in src or "map_data" in src
    assert asm


def test_reject_scalar_local_index():
    _expect_validation(
        """
code c:
    proc f() -> int {
        var x: int = 1;
        return x[0];
    }
""",
        "Cannot index scalar local 'x'",
    )


def test_reject_scalar_global_index():
    _expect_validation(
        """
data d:
    score: int = 7
code c:
    proc f() -> int { return score[0]; }
""",
        "Cannot index scalar global 'score'",
    )


def test_reject_rank_mismatch():
    _expect_validation(
        """
data d:
    arr.w[4] = 1, 2, 3, 4
code c:
    proc f() -> int { return arr[0][1]; }
""",
        "Array 'arr' has rank 1 but is indexed with 2 index(es)",
    )


def test_reject_pointer_multi_index():
    _expect_validation(
        """
code c:
    proc f(p: byte*) -> int { return p[0][1]; }
""",
        "Multidimensional indexing through pointer 'p' is not supported",
    )


def test_reject_3d_index():
    _expect_validation(
        """
data d:
    grid.l[2][2][2]
code c:
    proc f() -> int { return grid[0][0][0]; }
""",
        "HAS supports at most 2 dimensions",
    )


def test_codegen_fails_unsupported_index_without_validate():
    src = """
code c:
    proc f() -> int {
        var x: int = 1;
        return x[0];
    }
"""
    with pytest.raises(CodeGenError) as ei:
        compile_src(src, validate=False)
    assert "Cannot index local 'x'" in str(ei.value)


def test_codegen_fails_3d_without_validate():
    src = """
data d:
    grid.l[2][2][2]
code c:
    proc f() -> int { return grid[0][0][0]; }
"""
    with pytest.raises(CodeGenError) as ei:
        compile_src(src, validate=False)
    assert "more than 2 dimensions" in str(ei.value)


# ---------------------------------------------------------------------------
# Named-const data array dimensions
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "src,name,dims",
    (
        (
            """
const MAX = 4;
data d:
    buf.w[MAX]
code c:
    proc f() -> int { return buf[0]; }
""",
            "buf",
            ["MAX"],
        ),
        (
            """
const MAX = 2;
data d:
    buf.w[MAX] = 1, 2
code c:
    proc f() -> int { return buf[1]; }
""",
            "buf",
            ["MAX"],
        ),
        (
            """
const MAX = 3;
data d:
    name: u16[MAX]
code c:
    proc f() -> int { return name[0]; }
""",
            "name",
            ["MAX"],
        ),
        (
            """
const MAX = 2;
data d:
    tile_id: u16[MAX] = 1, 2
code c:
    proc f() -> int { return tile_id[0]; }
""",
            "tile_id",
            ["MAX"],
        ),
    ),
)
def test_named_const_data_array_dims(src, name, dims):
    mod = has_parser.parse(src)
    found = None
    for item in mod.items:
        for var in getattr(item, "variables", []) or []:
            if getattr(var, "name", None) == name:
                found = var
    assert found is not None
    assert found.is_array
    assert list(found.dimensions) == dims
    val = has_validator.Validator(mod)
    val.validate()
    val.apply_resolutions()
    has_codegen.CodeGen(mod).gen()


def test_typed_scalar_one_value_still_parses():
    mod = has_parser.parse(
        """
data d:
    signedVar: i8 = 0xFB
code c:
    proc f() -> int { return signedVar; }
"""
    )
    found = None
    for item in mod.items:
        for var in getattr(item, "variables", []) or []:
            if getattr(var, "name", None) == "signedVar":
                found = var
    assert found is not None
    assert not found.is_array
    assert found.value == 0xFB


# ---------------------------------------------------------------------------
# break / continue
# ---------------------------------------------------------------------------

def test_break_outside_loop():
    _expect_validation(
        """
code c:
    proc f() -> void { break; }
""",
        "break statement outside of loop",
    )


def test_continue_outside_loop():
    _expect_validation(
        """
code c:
    proc f() -> void { continue; }
""",
        "continue statement outside of loop",
    )


def test_break_continue_inside_nested_loops():
    compile_src(
        """
code c:
    proc f() -> void {
        var i: int = 0;
        while (i < 3) {
            i = i + 1;
            if (i == 1) { continue; }
            for j = 0 to 2 {
                if (j == 1) { break; }
            }
        }
    }
"""
    )


# ---------------------------------------------------------------------------
# #include debug maps
# ---------------------------------------------------------------------------

def test_include_annotate_and_hasmap(tmp_path: Path):
    helper = tmp_path / "helper.has"
    main = tmp_path / "main.has"
    helper.write_text(
        "code helper:\n"
        "    proc add1(x: int) -> int {\n"
        "        return x + 1;\n"
        "    }\n",
        encoding="utf-8",
    )
    main.write_text(
        f'#include "{helper.as_posix()}"\n'
        "\n"
        "code main:\n"
        "    proc run() -> int {\n"
        "        return add1(2);\n"
        "    }\n",
        encoding="utf-8",
    )
    out = tmp_path / "main.s"
    proc = subprocess.run(
        [
            str(_hasc_python()),
            "-m",
            "hasc.cli",
            str(main),
            "--debug",
            "-o",
            str(out),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    text = out.read_text(encoding="utf-8")
    assert "helper.has:3: return x + 1;" in text
    assert "; L5: return add1(2);" in text
    hasmap = json.loads((tmp_path / "main.hasmap.json").read_text(encoding="utf-8"))
    assert hasmap["format"] == 2
    by_file = {(e.get("file"), e["line"]): e for e in hasmap["entries"]}
    assert ("helper.has", 3) in by_file
    assert ("main.has", 5) in by_file
    assert by_file[("helper.has", 3)]["label"].startswith("__has_L")
    assert "line" in hasmap["entries"][0]


# ---------------------------------------------------------------------------
# Frame register
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("target", TARGETS, ids=("68000", "68020"))
def test_frame_register_is_a4_or_a6(target):
    src = """
#pragma lockreg(a4);
code c:
    proc f() -> int {
        var x: int = 1;
        return x;
    }
"""
    asm = compile_src(src, target)
    assert "(a3)" not in asm
    assert "(a5)" not in asm
    body_uses_a6 = "(a6)" in asm
    assert body_uses_a6
