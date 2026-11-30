"""Codegen tests for soft `inline proc` expansion.

Covers:
- Successful expansion (no jsr at call site)
- Out-of-line body omitted when fully inlined; kept for public / fallback / asm
- Early return inside inlined body
- CallStmt and expression calls
- Soft fallback with warning (oversized / recursion / unsafe asm)
- Both 68000 and 68020 targets
"""

import re
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from hasc import parser as has_parser
from hasc import codegen as has_codegen
from hasc import validator as has_validator
from hasc.target import TargetSpec


TARGETS = [
    pytest.param(TargetSpec.for_cpu("68000"), id="68000"),
    pytest.param(TargetSpec.for_cpu("68020"), id="68020"),
]


def compile_src(src: str, target=None):
    """Parse, validate, generate. Returns (asm, validator_warnings, codegen_warnings)."""
    mod = has_parser.parse(src)
    validator = has_validator.Validator(mod)
    vwarns = validator.validate()
    validator.apply_resolutions()
    cg = has_codegen.CodeGen(mod, target) if target else has_codegen.CodeGen(mod)
    asm = cg.gen()
    return asm, list(vwarns), list(cg.warnings)


def proc_body(asm: str, proc_name: str) -> str:
    lines = asm.splitlines()
    start = next((i for i, l in enumerate(lines) if l.strip() == f"{proc_name}:"), None)
    if start is None:
        raise ValueError(f"Procedure '{proc_name}' not found")
    end = len(lines)
    for i in range(start + 1, len(lines)):
        stripped = lines[i].strip()
        if re.match(r'^\w+:$', stripped) and i > 0 and lines[i - 1].strip() == "":
            end = i - 1
            break
    return "\n".join(lines[start:end])


@pytest.mark.parametrize("target", TARGETS)
def test_inline_expr_call_no_jsr(target):
    src = """
code c:
    inline proc add(a: int, b: int) -> int {
        return a + b;
    }
    proc main() -> void {
        var x: int = add(2, 3);
    }
"""
    asm, vwarns, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr add" not in main
    assert "; inline add" in main
    assert not re.search(r'^add:\s*$', asm, re.MULTILINE), "fully inlined outline should be omitted"
    assert "omitted out-of-line body for inline proc add" in asm
    assert not vwarns
    assert not cwarns


@pytest.mark.parametrize("target", TARGETS)
def test_inline_call_stmt_no_jsr(target):
    src = """
data d:
    counter = 0

code c:
    inline proc bump(n: int) -> void {
        counter = counter + n;
    }
    proc main() -> void {
        call bump(9);
    }
"""
    asm, vwarns, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr bump" not in main
    assert "; inline bump" in main
    assert not re.search(r'^bump:\s*$', asm, re.MULTILINE)
    assert not cwarns


@pytest.mark.parametrize("target", TARGETS)
def test_inline_early_return_bra_exit(target):
    src = """
code c:
    inline proc clamp(x: int) -> int {
        if (x < 0) {
            return 0;
        }
        return x;
    }
    proc main() -> void {
        var a: int = clamp(-5);
    }
"""
    asm, _, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr clamp" not in main
    assert re.search(r'bra(?:\.[swl])?\s+inl_clamp_exit', main)
    assert "unlk a6" not in main.split("; inline clamp")[1].split("move.l d0")[0]
    assert not cwarns


@pytest.mark.parametrize("target", TARGETS)
def test_inline_uses_slots_and_omits_outline(target):
    src = """
code c:
    inline proc twice(n: int) -> int {
        var t: int = n + n;
        return t;
    }
    proc main() -> void {
        var r: int = twice(4);
    }
"""
    asm, _, _ = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "__inl0_n" in main or "-8(" in main or "-12(" in main
    assert "jsr twice" not in main
    assert not re.search(r'^twice:\s*$', asm, re.MULTILINE)


@pytest.mark.parametrize("target", TARGETS)
def test_inline_public_keeps_outline(target):
    src = """
code c:
    public add;
    inline proc add(a: int, b: int) -> int {
        return a + b;
    }
    proc main() -> void {
        var x: int = add(2, 3);
    }
"""
    asm, _, _ = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr add" not in main
    assert "; inline add" in main
    assert re.search(r'^add:\s*$', asm, re.MULTILINE)
    assert "link a6" in proc_body(asm, "add")


@pytest.mark.parametrize("target", TARGETS)
def test_inline_nested_callee_keeps_outline_for_jsr(target):
    """When outer inline is omitted, inner call becomes nested jsr → keep inner outline."""
    src = """
code c:
    inline proc inner(n: int) -> int {
        return n + 1;
    }
    inline proc outer(n: int) -> int {
        return inner(n);
    }
    proc main() -> void {
        var y: int = outer(3);
    }
"""
    asm, _, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr outer" not in main
    assert "; inline outer" in main
    assert not re.search(r'^outer:\s*$', asm, re.MULTILINE)
    assert re.search(r'^inner:\s*$', asm, re.MULTILINE)
    assert "jsr inner" in main
    assert any("nested inline" in w for w in cwarns)


@pytest.mark.parametrize("target", TARGETS)
def test_oversized_inline_falls_back_with_warning(target):
    decls = "\n".join(f"        var v{i}: int = {i};" for i in range(40))
    src = f"""
code c:
    inline proc big() -> void {{
{decls}
    }}
    proc main() -> void {{
        call big();
    }}
"""
    asm, vwarns, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr big" in main
    assert any("too large" in w for w in vwarns)
    assert any("too large" in w for w in cwarns)


@pytest.mark.parametrize("target", TARGETS)
def test_recursive_inline_falls_back(target):
    src = """
code c:
    inline proc boom(n: int) -> int {
        if (n <= 0) {
            return 0;
        }
        return boom(n - 1);
    }
    proc main() -> void {
        var x: int = boom(3);
    }
"""
    asm, vwarns, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr boom" in main
    assert any("recursion" in w for w in vwarns)
    assert any("recursion" in w for w in cwarns)


@pytest.mark.parametrize("target", TARGETS)
def test_unsafe_asm_inline_falls_back(target):
    src = """
code c:
    inline proc bad() -> void {
        asm {
            rts
        }
    }
    proc main() -> void {
        call bad();
    }
"""
    asm, vwarns, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr bad" in main
    assert any("unsafe" in w for w in vwarns)
    assert any("unsafe" in w for w in cwarns)


@pytest.mark.parametrize("target", TARGETS)
def test_non_inline_proc_unchanged(target):
    src = """
code c:
    proc add(a: int, b: int) -> int {
        return a + b;
    }
    proc main() -> void {
        var x: int = add(1, 2);
    }
"""
    asm, _, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr add" in main
    assert "; inline add" not in main
    assert not cwarns


@pytest.mark.parametrize("target", TARGETS)
def test_inline_native_proc(target):
    src = """
code c:
    inline native proc neg(__reg(d0) x: int) -> int {
        return 0 - x;
    }
    proc main() -> void {
        var y: int = neg(5);
    }
"""
    asm, _, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr neg" not in main
    assert "; inline neg" in main
    assert not re.search(r'^neg:\s*$', asm, re.MULTILINE)
    assert not cwarns


@pytest.mark.parametrize("target", TARGETS)
def test_inline_does_not_shadow_global_with_caller_local(target):
    """Callee global must not bind a same-named caller local during expansion."""
    src = """
data d:
    x = 7

code c:
    inline proc setx() -> void {
        x = 1;
    }
    proc main() -> int {
        var x: int = 0;
        call setx();
        return x;
    }
"""
    asm, _, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr setx" not in main
    assert "; inline setx" in main
    # Global store uses the label `x`, not the caller local frame slot.
    assert re.search(r'move\.l\s+#1,x\b', main)
    assert not cwarns


@pytest.mark.parametrize("target", TARGETS)
def test_inline_nested_call_expr_both_inline(target):
    """f(g()) must inline the outer call even when analyze walks args-first."""
    src = """
code c:
    inline proc g(n: int) -> int {
        return n + 1;
    }
    inline proc f(n: int) -> int {
        return n * 2;
    }
    proc main() -> void {
        var y: int = f(g(3));
    }
"""
    asm, _, cwarns = compile_src(src, target)
    main = proc_body(asm, "main")
    assert "jsr f" not in main
    assert "; inline f" in main
    # Inner may be inlined during arg eval (depth still 0) or fall back; either OK
    # as long as outer expands.
    assert not any("no reserved inline site" in w for w in cwarns)
