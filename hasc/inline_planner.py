"""Pure helpers for soft `inline proc` eligibility (validator + codegen).

Codegen performs expansion; this module never mutates the AST.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from . import ast

MAX_INLINE_STMTS = 32

# Standalone control-transfer / frame mnemonics that make inlining unsafe.
_ASM_ESCAPE_RE = re.compile(r"\b(rts|rte|unlk|jmp|jsr|bsr)\b", re.IGNORECASE)


def count_stmts(body) -> int:
    """Recursive statement count including nested block bodies."""
    if not body:
        return 0
    n = 0
    for stmt in body:
        n += 1
        if isinstance(stmt, ast.If):
            n += count_stmts(stmt.then_body)
            n += count_stmts(stmt.else_body or [])
        elif isinstance(stmt, (ast.While, ast.DoWhile, ast.ForLoop, ast.RepeatLoop,
                               ast.CountdownLoop, ast.Loop)):
            n += count_stmts(stmt.body)
    return n


def asm_has_control_escape(content: str) -> bool:
    """True if asm contains rts/rte/unlk/jmp/jsr/bsr as standalone mnemonics.

    Comments after ``;`` are ignored. Matching is word-boundary and case-insensitive.
    """
    if not content:
        return False
    for line in content.splitlines():
        code = line.split(";", 1)[0]
        if _ASM_ESCAPE_RE.search(code):
            return True
    return False


def proc_has_unsafe_asm(proc) -> bool:
    """True if any AsmBlock in the proc body has a control-escape mnemonic."""
    return _body_has_unsafe_asm(getattr(proc, "body", None) or [])


def _body_has_unsafe_asm(stmts) -> bool:
    for stmt in stmts or []:
        if isinstance(stmt, ast.AsmBlock):
            if asm_has_control_escape(stmt.content or ""):
                return True
        elif isinstance(stmt, ast.If):
            if _body_has_unsafe_asm(stmt.then_body) or _body_has_unsafe_asm(stmt.else_body or []):
                return True
        elif isinstance(stmt, (ast.While, ast.DoWhile, ast.ForLoop, ast.RepeatLoop,
                               ast.CountdownLoop, ast.Loop)):
            if _body_has_unsafe_asm(stmt.body):
                return True
    return False


def _calls_name(stmts, name: str) -> bool:
    """True if body contains Call / CallStmt / MacroCall targeting ``name``."""
    for stmt in stmts or []:
        if isinstance(stmt, (ast.CallStmt, ast.MacroCall)) and stmt.name == name:
            return True
        if isinstance(stmt, ast.VarDecl) and _expr_calls_name(stmt.init_expr, name):
            return True
        if isinstance(stmt, ast.Assign):
            if _expr_calls_name(stmt.expr, name) or _expr_calls_name(stmt.target, name):
                return True
        if isinstance(stmt, ast.CompoundAssign) and _expr_calls_name(stmt.expr, name):
            return True
        if isinstance(stmt, ast.Return) and _expr_calls_name(stmt.expr, name):
            return True
        if isinstance(stmt, ast.ExprStmt) and _expr_calls_name(stmt.expr, name):
            return True
        if isinstance(stmt, ast.If):
            if _expr_calls_name(stmt.cond, name):
                return True
            if _calls_name(stmt.then_body, name) or _calls_name(stmt.else_body or [], name):
                return True
        elif isinstance(stmt, ast.While):
            if _expr_calls_name(stmt.cond, name) or _calls_name(stmt.body, name):
                return True
        elif isinstance(stmt, ast.DoWhile):
            if _calls_name(stmt.body, name) or _expr_calls_name(stmt.cond, name):
                return True
        elif isinstance(stmt, ast.ForLoop):
            if (_expr_calls_name(stmt.start, name) or _expr_calls_name(stmt.end, name)
                    or _expr_calls_name(stmt.step, name) or _calls_name(stmt.body, name)):
                return True
        elif isinstance(stmt, ast.RepeatLoop):
            if _expr_calls_name(stmt.count, name) or _calls_name(stmt.body, name):
                return True
        elif isinstance(stmt, ast.CountdownLoop):
            if (_expr_calls_name(stmt.count, name) or _expr_calls_name(stmt.until_cond, name)
                    or _calls_name(stmt.body, name)):
                return True
        elif isinstance(stmt, ast.Loop):
            if _calls_name(stmt.body, name):
                return True
        elif isinstance(stmt, (ast.CallStmt, ast.MacroCall)):
            for arg in stmt.args or []:
                if _expr_calls_name(arg, name):
                    return True
    return False


def _expr_calls_name(expr, name: str) -> bool:
    if expr is None:
        return False
    if isinstance(expr, ast.Call):
        if expr.name == name:
            return True
        return any(_expr_calls_name(a, name) for a in (expr.args or []))
    if isinstance(expr, ast.BinOp):
        return _expr_calls_name(expr.left, name) or _expr_calls_name(expr.right, name)
    if isinstance(expr, ast.UnaryOp):
        return _expr_calls_name(expr.operand, name)
    if isinstance(expr, ast.ArrayAccess):
        return any(_expr_calls_name(i, name) for i in (expr.indices or []))
    if isinstance(expr, ast.MemberAccess):
        return _expr_calls_name(expr.base, name)
    if isinstance(expr, ast.SetReg):
        return _expr_calls_name(expr.value, name)
    if isinstance(expr, (ast.PreIncr, ast.PreDecr, ast.PostIncr, ast.PostDecr)):
        return _expr_calls_name(expr.operand, name)
    return False


def direct_recursion(proc) -> bool:
    """True if the proc body calls its own name (Call / CallStmt / MacroCall)."""
    return _calls_name(getattr(proc, "body", None) or [], proc.name)


def can_inline_proc(proc) -> Tuple[bool, Optional[str]]:
    """Return (ok, reason). ``ok`` is False when the soft hint must fall back to jsr.

    Reasons are always structural when ``inline`` is set: size, unsafe asm, or
    direct recursion. Mutual recursion is not fully analysed in v1.
    """
    if not getattr(proc, "inline", False):
        return False, None
    if proc_has_unsafe_asm(proc):
        return False, "contains unsafe inline asm (rts/rte/unlk/jmp/jsr/bsr)"
    if direct_recursion(proc):
        return False, "direct recursion"
    n = count_stmts(getattr(proc, "body", None) or [])
    if n > MAX_INLINE_STMTS:
        return False, f"body too large ({n} stmts > {MAX_INLINE_STMTS})"
    return True, None


def _public_names(module: ast.Module) -> set:
    names = set()
    for item in module.items:
        if isinstance(item, ast.PublicDecl):
            names.add(item.name)
        elif isinstance(item, ast.CodeSection):
            for code_item in item.items:
                if isinstance(code_item, ast.PublicDecl):
                    names.add(code_item.name)
    return names


def _has_top_level_asm(module: ast.Module) -> bool:
    for item in module.items:
        if isinstance(item, ast.CodeSection):
            for code_item in item.items:
                if isinstance(code_item, ast.AsmBlock):
                    return True
    return False


def _collect_call_names_from_expr(expr, out: List[str]) -> None:
    if expr is None:
        return
    if isinstance(expr, ast.Call):
        out.append(expr.name)
        for arg in expr.args or []:
            _collect_call_names_from_expr(arg, out)
        return
    if isinstance(expr, ast.BinOp):
        _collect_call_names_from_expr(expr.left, out)
        _collect_call_names_from_expr(expr.right, out)
        return
    if isinstance(expr, ast.UnaryOp):
        _collect_call_names_from_expr(expr.operand, out)
        return
    if isinstance(expr, ast.ArrayAccess):
        for idx in expr.indices or []:
            _collect_call_names_from_expr(idx, out)
        return
    if isinstance(expr, ast.MemberAccess):
        _collect_call_names_from_expr(expr.base, out)
        return
    if isinstance(expr, ast.SetReg):
        _collect_call_names_from_expr(expr.value, out)
        return
    if isinstance(expr, (ast.PreIncr, ast.PreDecr, ast.PostIncr, ast.PostDecr)):
        _collect_call_names_from_expr(expr.operand, out)


def _collect_call_names_from_stmt(stmt, out: List[str]) -> None:
    if isinstance(stmt, (ast.CallStmt, ast.MacroCall)):
        for arg in stmt.args or []:
            _collect_call_names_from_expr(arg, out)
        out.append(stmt.name)
        return
    if isinstance(stmt, ast.VarDecl):
        _collect_call_names_from_expr(stmt.init_expr, out)
        return
    if isinstance(stmt, ast.Assign):
        _collect_call_names_from_expr(stmt.expr, out)
        _collect_call_names_from_expr(stmt.target, out)
        return
    if isinstance(stmt, ast.CompoundAssign):
        _collect_call_names_from_expr(stmt.expr, out)
        return
    if isinstance(stmt, ast.Return):
        _collect_call_names_from_expr(stmt.expr, out)
        return
    if isinstance(stmt, ast.ExprStmt):
        _collect_call_names_from_expr(stmt.expr, out)
        return
    if isinstance(stmt, ast.If):
        _collect_call_names_from_expr(stmt.cond, out)
        for s in stmt.then_body or []:
            _collect_call_names_from_stmt(s, out)
        for s in stmt.else_body or []:
            _collect_call_names_from_stmt(s, out)
        return
    if isinstance(stmt, (ast.While, ast.DoWhile, ast.ForLoop, ast.RepeatLoop,
                         ast.CountdownLoop, ast.Loop)):
        if isinstance(stmt, ast.While):
            _collect_call_names_from_expr(stmt.cond, out)
        elif isinstance(stmt, ast.DoWhile):
            _collect_call_names_from_expr(stmt.cond, out)
        elif isinstance(stmt, ast.ForLoop):
            _collect_call_names_from_expr(stmt.start, out)
            _collect_call_names_from_expr(stmt.end, out)
            _collect_call_names_from_expr(stmt.step, out)
        elif isinstance(stmt, ast.RepeatLoop):
            _collect_call_names_from_expr(stmt.count, out)
        elif isinstance(stmt, ast.CountdownLoop):
            _collect_call_names_from_expr(stmt.count, out)
            _collect_call_names_from_expr(stmt.until_cond, out)
        for s in stmt.body or []:
            _collect_call_names_from_stmt(s, out)


def compute_omit_outline_names(module: ast.Module, procs_by_name: dict) -> set:
    """Names of ``inline`` procs whose out-of-line body can be skipped.

    Omit when every HAS call site can expand at depth 0 into a kept caller, the
    proc is not ``public``, and the module has no top-level ``asm`` (which may
    ``jsr``/``lea`` any label). If an ``inline`` caller is itself omitted, calls
    inside it become nested ``jsr`` and the callee outline must stay.
    """
    if _has_top_level_asm(module):
        return set()

    public = _public_names(module)
    candidates = set()
    for name, proc in procs_by_name.items():
        ok, _ = can_inline_proc(proc)
        if ok and name not in public:
            candidates.add(name)
    if not candidates:
        return set()

    # (caller_name, callee_name, caller_native); caller_name None = top-level call
    edges: List[Tuple[Optional[str], str, bool]] = []
    must_keep = set()

    for item in module.items:
        if not isinstance(item, ast.CodeSection):
            continue
        for code_item in item.items:
            if isinstance(code_item, ast.Proc):
                names: List[str] = []
                for stmt in code_item.body or []:
                    _collect_call_names_from_stmt(stmt, names)
                for callee in names:
                    if callee in procs_by_name and getattr(procs_by_name[callee], "inline", False):
                        edges.append((code_item.name, callee, bool(code_item.native)))
            elif isinstance(code_item, (ast.CallStmt, ast.MacroCall)):
                # Top-level calls always use jsr (no caller frame / inline sites).
                if code_item.name in procs_by_name and getattr(
                    procs_by_name[code_item.name], "inline", False
                ):
                    must_keep.add(code_item.name)

    omit = set(candidates) - must_keep
    changed = True
    while changed:
        changed = False
        for caller, callee, caller_native in edges:
            if callee not in omit:
                continue
            need_keep = False
            if caller_native:
                need_keep = True
            elif caller is not None and caller in omit:
                # Caller outline omitted → this site only appears nested → jsr.
                need_keep = True
            else:
                ok, _ = can_inline_proc(procs_by_name[callee])
                if not ok:
                    need_keep = True
            if need_keep:
                omit.remove(callee)
                changed = True
    return omit
