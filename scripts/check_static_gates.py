#!/usr/bin/env python3
"""Static quality gates for antigravity-hub (pure Python stdlib, 3.9 to 3.14).

Gates:
  A: py_compile syntax verification using an isolated temporary bytecode path.
  B: Lexical-scope F821 undefined name detection via AST analysis.
  C: os.replace calls missing fsync (direct or via fsync wrapper) audit.
  D: subprocess.{run,check_output,check_call,call} missing timeout= audit.
  E: hub/dashboard.css var(--ag-*) references defined in :root audit.
"""
from __future__ import annotations

import argparse
import ast
import builtins
import json
import py_compile
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

DYNAMIC_CSS_VARS: frozenset[str] = frozenset(
    {
        "--ag-macos-scroller-style",
        "--ag-macos-scroller-width",
        "--ag-table-overlay-gutter",
        "--ag-modal-overlay-gutter",
    }
)

BUILTIN_NAMES: frozenset[str] = frozenset(dir(builtins)) | frozenset(
    {
        "__name__",
        "__file__",
        "__doc__",
        "__package__",
        "__spec__",
        "__all__",
        "__annotations__",
        "__builtins__",
        "__loader__",
        "__cached__",
    }
)

SUBPROCESS_BLOCKING_FUNCS: frozenset[str] = frozenset(
    {"run", "check_output", "check_call", "call"}
)

_MATCH_NODE = getattr(ast, "Match", None)
_MATCH_AS_NODE = getattr(ast, "MatchAs", None)
_MATCH_STAR_NODE = getattr(ast, "MatchStar", None)
_MATCH_MAPPING_NODE = getattr(ast, "MatchMapping", None)
_TYPE_ALIAS_NODE = getattr(ast, "TypeAlias", None)

def collect_target_files(root: Path) -> list[Path]:
    """Collect core/*.py, hub/*.py, cli/*.py, and start_hub.py under root."""
    files: list[Path] = []
    seen: set[Path] = set()

    for rel_dir in ("core", "hub", "cli"):
        dir_path = root / rel_dir
        if dir_path.is_dir():
            for p in sorted(dir_path.rglob("*.py")):
                if p.is_file() and "__pycache__" not in p.parts:
                    resolved = p.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        files.append(p)

    start_hub = root / "start_hub.py"
    if start_hub.is_file():
        resolved = start_hub.resolve()
        if resolved not in seen:
            seen.add(resolved)
            files.append(start_hub)

    return sorted(files, key=lambda p: p.relative_to(root).as_posix())

def run_gate_a(files: list[Path], root: Path) -> list[dict[str, Any]]:
    """Gate A: Compile each Python file into a temporary directory."""
    errors: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="ag_hub_pyc_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        for idx, file_path in enumerate(files):
            rel = file_path.relative_to(root).as_posix()
            cfile = tmp_root / f"mod_{idx}.pyc"
            try:
                py_compile.compile(str(file_path), cfile=str(cfile), doraise=True)
            except py_compile.PyCompileError as exc:
                line = 0
                exc_val = getattr(exc, "exc_value", None)
                if exc_val is not None:
                    line = getattr(exc_val, "lineno", 0) or 0
                errors.append(
                    {
                        "file": rel,
                        "line": line,
                        "message": str(exc.msg).strip(),
                    }
                )
            except (SyntaxError, OSError) as exc:
                errors.append(
                    {
                        "file": rel,
                        "line": getattr(exc, "lineno", 0) or 0,
                        "message": str(exc),
                    }
                )
    return errors

def _has_future_annotations(tree: ast.Module) -> bool:
    """Return True if the module enables `from __future__ import annotations`."""
    for idx, stmt in enumerate(tree.body):
        if (
            idx == 0
            and isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            continue
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
            for alias in stmt.names:
                if alias.name == "annotations":
                    return True
            continue
        break
    return False

def _extract_target_names(node: ast.AST | None, out: set[str]) -> None:
    """Extract all bound identifier names from an assignment/for/with target."""
    if node is None:
        return
    if isinstance(node, ast.Name):
        out.add(node.id)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for elt in node.elts:
            _extract_target_names(elt, out)
    elif isinstance(node, ast.Starred):
        _extract_target_names(node.value, out)

def _extract_match_pattern_names(pattern: ast.AST | None, out: set[str]) -> None:
    """Extract bound names from Python 3.10+ match/case patterns."""
    if pattern is None:
        return
    if _MATCH_AS_NODE is not None and isinstance(pattern, _MATCH_AS_NODE):
        if pattern.name:
            out.add(pattern.name)
        _extract_match_pattern_names(pattern.pattern, out)
        return
    if _MATCH_STAR_NODE is not None and isinstance(pattern, _MATCH_STAR_NODE):
        if pattern.name:
            out.add(pattern.name)
        return
    if _MATCH_MAPPING_NODE is not None and isinstance(pattern, _MATCH_MAPPING_NODE):
        if pattern.rest:
            out.add(pattern.rest)
        for sub in pattern.patterns:
            _extract_match_pattern_names(sub, out)
        return
    for child in ast.iter_child_nodes(pattern):
        _extract_match_pattern_names(child, out)

def _collect_walrus_targets_in_expr(expr: ast.AST, out: set[str]) -> None:
    """Collect NamedExpr targets inside expressions including comprehensions."""
    for sub in ast.walk(expr):
        if isinstance(sub, ast.NamedExpr) and isinstance(sub.target, ast.Name):
            out.add(sub.target.id)

def _collect_type_param_names(node: ast.AST) -> set[str]:
    """Collect PEP 695 type parameter names (Python 3.12+)."""
    names: set[str] = set()
    type_params = getattr(node, "type_params", None)
    if type_params:
        for tp in type_params:
            tp_name = getattr(tp, "name", None)
            if isinstance(tp_name, str):
                names.add(tp_name)
    return names

class _Scope:
    """Represents a single Python lexical scope."""

    def __init__(
        self,
        kind: str,
        parent: _Scope | None = None,
        bindings: set[str] | None = None,
        has_star_import: bool = False,
    ) -> None:
        self.kind = kind  # module, class, function, lambda, comp, except
        self.parent = parent
        self.bindings: set[str] = set(bindings) if bindings else set()
        self.has_star_import = has_star_import

    def is_defined(self, name: str, from_nested: bool = False) -> bool:
        """Resolve a name following Python LEGB rules (skipping class scopes for nested defs)."""
        if name in BUILTIN_NAMES:
            return True
        scope: _Scope | None = self
        crossed_boundary = from_nested
        while scope is not None:
            if not (crossed_boundary and scope.kind == "class"):
                if name in scope.bindings or scope.has_star_import:
                    return True
            if scope.kind in ("function", "lambda", "comp"):
                crossed_boundary = True
            scope = scope.parent
        return False

def _collect_scope_bindings(
    stmts: list[ast.stmt],
    module_bindings: set[str],
    is_module: bool,
) -> tuple[set[str], set[str], set[str], bool]:
    """Collect local bindings, global decls, nonlocal decls, and star imports in a block."""
    raw_bindings: set[str] = set()
    global_names: set[str] = set()
    nonlocal_names: set[str] = set()
    has_star = False

    def scan_expr(expr: ast.AST | None) -> None:
        if expr is None:
            return
        if isinstance(expr, ast.Lambda):
            for d in expr.args.defaults:
                scan_expr(d)
            for d in expr.args.kw_defaults:
                scan_expr(d)
            return
        if isinstance(expr, ast.NamedExpr):
            _extract_target_names(expr.target, raw_bindings)
            scan_expr(expr.value)
            return
        if isinstance(expr, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            _collect_walrus_targets_in_expr(expr, raw_bindings)
            return
        for child in ast.iter_child_nodes(expr):
            scan_expr(child)

    def scan_stmts(body: list[ast.stmt]) -> None:
        nonlocal has_star
        for stmt in body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                raw_bindings.add(stmt.name)
                for dec in stmt.decorator_list:
                    scan_expr(dec)
                for d in stmt.args.defaults:
                    scan_expr(d)
                for d in stmt.args.kw_defaults:
                    scan_expr(d)
                continue
            if isinstance(stmt, ast.ClassDef):
                raw_bindings.add(stmt.name)
                for dec in stmt.decorator_list:
                    scan_expr(dec)
                for base in stmt.bases:
                    scan_expr(base)
                for kw in stmt.keywords:
                    scan_expr(kw.value)
                continue
            if isinstance(stmt, ast.Import):
                for alias in stmt.names:
                    bound = alias.asname if alias.asname else alias.name.split(".")[0]
                    raw_bindings.add(bound)
                continue
            if isinstance(stmt, ast.ImportFrom):
                for alias in stmt.names:
                    if alias.name == "*":
                        has_star = True
                    else:
                        bound = alias.asname if alias.asname else alias.name
                        raw_bindings.add(bound)
                continue
            if isinstance(stmt, ast.Global):
                global_names.update(stmt.names)
                continue
            if isinstance(stmt, ast.Nonlocal):
                nonlocal_names.update(stmt.names)
                continue
            if isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    _extract_target_names(target, raw_bindings)
                scan_expr(stmt.value)
                continue
            if isinstance(stmt, ast.AnnAssign):
                _extract_target_names(stmt.target, raw_bindings)
                scan_expr(stmt.value)
                continue
            if isinstance(stmt, ast.AugAssign):
                _extract_target_names(stmt.target, raw_bindings)
                scan_expr(stmt.value)
                continue
            if isinstance(stmt, (ast.For, ast.AsyncFor)):
                _extract_target_names(stmt.target, raw_bindings)
                scan_expr(stmt.iter)
                scan_stmts(stmt.body)
                scan_stmts(stmt.orelse)
                continue
            if isinstance(stmt, (ast.With, ast.AsyncWith)):
                for item in stmt.items:
                    scan_expr(item.context_expr)
                    _extract_target_names(item.optional_vars, raw_bindings)
                scan_stmts(stmt.body)
                continue
            if isinstance(stmt, ast.If):
                scan_expr(stmt.test)
                scan_stmts(stmt.body)
                scan_stmts(stmt.orelse)
                continue
            if isinstance(stmt, ast.While):
                scan_expr(stmt.test)
                scan_stmts(stmt.body)
                scan_stmts(stmt.orelse)
                continue
            if isinstance(stmt, ast.Try) or (
                hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar)
            ):
                scan_stmts(stmt.body)
                for handler in stmt.handlers:
                    scan_expr(handler.type)
                    # Note: handler.name is scoped strictly to handler.body,
                    # whereas assignments inside handler.body merge into this scope.
                    scan_stmts(handler.body)
                scan_stmts(stmt.orelse)
                scan_stmts(stmt.finalbody)
                continue
            if _MATCH_NODE is not None and isinstance(stmt, _MATCH_NODE):
                scan_expr(stmt.subject)
                for case in stmt.cases:
                    _extract_match_pattern_names(case.pattern, raw_bindings)
                    scan_expr(case.guard)
                    scan_stmts(case.body)
                continue
            if _TYPE_ALIAS_NODE is not None and isinstance(stmt, _TYPE_ALIAS_NODE):
                _extract_target_names(stmt.name, raw_bindings)
                continue
            for child in ast.iter_child_nodes(stmt):
                if isinstance(child, ast.expr):
                    scan_expr(child)

    scan_stmts(stmts)

    if not is_module:
        for gname in global_names:
            if gname in raw_bindings:
                module_bindings.add(gname)
        local_bindings = raw_bindings - global_names - nonlocal_names
    else:
        local_bindings = raw_bindings
        module_bindings.update(local_bindings)

    return local_bindings, global_names, nonlocal_names, has_star

def _precollect_global_assignments(tree: ast.Module, module_bindings: set[str]) -> None:
    """Pre-scan nested functions for `global x` assignments so module scope sees them."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _collect_scope_bindings(node.body, module_bindings, is_module=False)

class _F821Analyzer(ast.NodeVisitor):
    """Exact lexical-scope F821 checker."""

    def __init__(self, rel_path: str, future_annotations: bool) -> None:
        self.rel_path = rel_path
        self.future_annotations = future_annotations
        self.errors: list[dict[str, Any]] = []
        self.module_bindings: set[str] = set()
        self.scope: _Scope | None = None

    def _report(self, node: ast.Name) -> None:
        self.errors.append(
            {
                "file": self.rel_path,
                "line": node.lineno,
                "col": node.col_offset + 1,
                "name": node.id,
                "code": "F821",
                "message": f"undefined name '{node.id}'",
            }
        )

    def _visit_args_defaults_and_annotations(
        self, args: ast.arguments, check_annotations: bool
    ) -> None:
        for d in args.defaults:
            self.visit(d)
        for d in args.kw_defaults:
            if d is not None:
                self.visit(d)
        if check_annotations and not self.future_annotations:
            all_args = (
                list(args.posonlyargs)
                + list(args.args)
                + list(args.kwonlyargs)
            )
            if args.vararg is not None:
                all_args.append(args.vararg)
            if args.kwarg is not None:
                all_args.append(args.kwarg)
            for arg in all_args:
                if arg.annotation is not None:
                    self.visit(arg.annotation)

    @staticmethod
    def _extract_arg_names(args: ast.arguments) -> set[str]:
        names: set[str] = set()
        for arg in args.posonlyargs:
            names.add(arg.arg)
        for arg in args.args:
            names.add(arg.arg)
        for arg in args.kwonlyargs:
            names.add(arg.arg)
        if args.vararg is not None:
            names.add(args.vararg.arg)
        if args.kwarg is not None:
            names.add(args.kwarg.arg)
        return names

    def visit_Module(self, node: ast.Module) -> None:
        local_bindings, _, _, has_star = _collect_scope_bindings(
            node.body, self.module_bindings, is_module=True
        )
        _precollect_global_assignments(node, self.module_bindings)
        self.module_bindings.update(local_bindings)
        self.scope = _Scope(
            kind="module",
            parent=None,
            bindings=self.module_bindings,
            has_star_import=has_star,
        )
        for stmt in node.body:
            self.visit(stmt)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for dec in node.decorator_list:
            self.visit(dec)

        tp_names = _collect_type_param_names(node)
        prev_scope = self.scope
        if tp_names:
            self.scope = _Scope(kind="function", parent=prev_scope, bindings=tp_names)

        self._visit_args_defaults_and_annotations(node.args, check_annotations=True)
        if node.returns is not None and not self.future_annotations:
            self.visit(node.returns)

        arg_names = self._extract_arg_names(node.args)
        local_bindings, _, _, has_star = _collect_scope_bindings(
            node.body, self.module_bindings, is_module=False
        )
        fn_scope = _Scope(
            kind="function",
            parent=self.scope,
            bindings=arg_names | local_bindings,
            has_star_import=has_star,
        )
        self.scope = fn_scope
        for stmt in node.body:
            self.visit(stmt)
        self.scope = prev_scope

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for dec in node.decorator_list:
            self.visit(dec)

        tp_names = _collect_type_param_names(node)
        prev_scope = self.scope
        if tp_names:
            self.scope = _Scope(kind="function", parent=prev_scope, bindings=tp_names)

        for base in node.bases:
            self.visit(base)
        for kw in node.keywords:
            self.visit(kw.value)

        local_bindings, _, _, has_star = _collect_scope_bindings(
            node.body, self.module_bindings, is_module=False
        )
        cls_scope = _Scope(
            kind="class",
            parent=self.scope,
            bindings=local_bindings,
            has_star_import=has_star,
        )
        self.scope = cls_scope
        for stmt in node.body:
            self.visit(stmt)
        self.scope = prev_scope

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._visit_args_defaults_and_annotations(node.args, check_annotations=False)
        arg_names = self._extract_arg_names(node.args)
        prev_scope = self.scope
        self.scope = _Scope(kind="lambda", parent=prev_scope, bindings=arg_names)
        self.visit(node.body)
        self.scope = prev_scope

    def _visit_comprehension(
        self,
        generators: list[ast.comprehension],
        elts: list[ast.AST],
    ) -> None:
        prev_scope = self.scope
        if generators:
            self.visit(generators[0].iter)

        comp_bindings: set[str] = set()
        for gen in generators:
            _extract_target_names(gen.target, comp_bindings)

        comp_scope = _Scope(kind="comp", parent=prev_scope, bindings=comp_bindings)
        self.scope = comp_scope

        for idx, gen in enumerate(generators):
            if idx > 0:
                self.visit(gen.iter)
            self.visit(gen.target)
            for if_expr in gen.ifs:
                self.visit(if_expr)
        for elt in elts:
            self.visit(elt)

        self.scope = prev_scope

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._visit_comprehension(node.generators, [node.elt])

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._visit_comprehension(node.generators, [node.elt])

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._visit_comprehension(node.generators, [node.elt])

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._visit_comprehension(node.generators, [node.key, node.value])

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is not None:
            self.visit(node.type)
        prev_scope = self.scope
        if node.name:
            self.scope = _Scope(
                kind="except", parent=prev_scope, bindings={node.name}
            )
        for stmt in node.body:
            self.visit(stmt)
        self.scope = prev_scope

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self.visit(node.target)
        if not self.future_annotations and node.annotation is not None:
            self.visit(node.annotation)
        if node.value is not None:
            self.visit(node.value)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            if self.scope is not None and not self.scope.is_defined(node.id):
                self._report(node)

    def visit_Import(self, node: ast.Import) -> None:
        return

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        return

    def visit_Global(self, node: ast.Global) -> None:
        return

    def visit_Nonlocal(self, node: ast.Nonlocal) -> None:
        return

def _collect_import_aliases(tree: ast.Module) -> tuple[set[str], set[str], set[str], dict[str, str]]:
    """Collect module aliases for os, os.replace, subprocess, and subprocess functions."""
    os_aliases: set[str] = set()
    os_replace_aliases: set[str] = set()
    sp_aliases: set[str] = set()
    sp_func_aliases: dict[str, str] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name
                if alias.name == "os":
                    os_aliases.add(bound)
                elif alias.name == "subprocess":
                    sp_aliases.add(bound)
        elif isinstance(node, ast.ImportFrom):
            if node.module == "os":
                for alias in node.names:
                    if alias.name == "replace":
                        os_replace_aliases.add(alias.asname or alias.name)
            elif node.module == "subprocess":
                for alias in node.names:
                    if alias.name in SUBPROCESS_BLOCKING_FUNCS:
                        sp_func_aliases[alias.asname or alias.name] = alias.name

    return os_aliases, os_replace_aliases, sp_aliases, sp_func_aliases

def _call_target_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None

def _is_direct_fsync_call(call: ast.Call) -> bool:
    name = _call_target_name(call)
    if name is None:
        return False
    return name == "fsync" or "fsync" in name.lower()

def _is_os_replace_call(
    call: ast.Call,
    os_aliases: set[str],
    os_replace_aliases: set[str],
) -> bool:
    if isinstance(call.func, ast.Attribute):
        if (
            call.func.attr == "replace"
            and isinstance(call.func.value, ast.Name)
            and call.func.value.id in os_aliases
        ):
            return True
    elif isinstance(call.func, ast.Name):
        if call.func.id in os_replace_aliases:
            return True
    return False

def _iter_scope_calls(body: list[ast.stmt]) -> list[ast.Call]:
    """Iterate ast.Call nodes within statements without descending into nested defs/classes."""
    calls: list[ast.Call] = []

    def walk_node(node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.Call):
            calls.append(node)
        for child in ast.iter_child_nodes(node):
            walk_node(child)

    for stmt in body:
        walk_node(stmt)
    return calls

def run_gate_c(
    parsed_files: list[tuple[str, ast.Module]],
) -> list[dict[str, Any]]:
    """Gate C: Detect os.replace calls in functions lacking fsync (direct or wrapper)."""
    direct_fsync_funcs: set[str] = set()
    func_callees: dict[str, set[str]] = {}

    for _, tree in parsed_files:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                calls = _iter_scope_calls(node.body)
                callee_names = func_callees.setdefault(node.name, set())
                for call in calls:
                    if _is_direct_fsync_call(call):
                        direct_fsync_funcs.add(node.name)
                    cname = _call_target_name(call)
                    if cname:
                        callee_names.add(cname)

    fsync_capable: set[str] = set(direct_fsync_funcs)
    changed = True
    while changed:
        changed = False
        for fname, callees in func_callees.items():
            if fname not in fsync_capable and (callees & fsync_capable):
                fsync_capable.add(fname)
                changed = True

    findings: list[dict[str, Any]] = []
    for rel, tree in parsed_files:
        os_aliases, os_replace_aliases, _, _ = _collect_import_aliases(tree)

        def inspect_block(stmts: list[ast.stmt], scope_label: str) -> None:
            calls = _iter_scope_calls(stmts)
            has_fsync = False
            for call in calls:
                if _is_direct_fsync_call(call):
                    has_fsync = True
                    break
                cname = _call_target_name(call)
                if cname and cname in fsync_capable:
                    has_fsync = True
                    break

            for call in calls:
                if _is_os_replace_call(call, os_aliases, os_replace_aliases):
                    if not has_fsync:
                        findings.append(
                            {
                                "file": rel,
                                "line": call.lineno,
                                "function": scope_label,
                                "message": f"os.replace in {scope_label} without fsync",
                            }
                        )

        inspect_block(tree.body, "<module>")
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                inspect_block(node.body, node.name)

    findings.sort(key=lambda item: (item["file"], item["line"]))
    return findings

def run_gate_d(
    parsed_files: list[tuple[str, ast.Module, list[str]]],
) -> list[dict[str, Any]]:
    """Gate D: Detect subprocess.{run,check_output,check_call,call} missing timeout=."""
    findings: list[dict[str, Any]] = []

    for rel, tree, lines in parsed_files:
        _, _, sp_aliases, sp_func_aliases = _collect_import_aliases(tree)

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue

            matched_call: str | None = None
            if isinstance(node.func, ast.Attribute):
                if (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id in sp_aliases
                    and node.func.attr in SUBPROCESS_BLOCKING_FUNCS
                ):
                    matched_call = f"subprocess.{node.func.attr}"
            elif isinstance(node.func, ast.Name):
                if node.func.id in sp_func_aliases:
                    matched_call = f"subprocess.{sp_func_aliases[node.func.id]}"

            if matched_call is None:
                continue

            has_timeout = any(kw.arg == "timeout" for kw in node.keywords)
            if has_timeout:
                continue

            start_line = max(1, node.lineno)
            end_line = max(start_line, getattr(node, "end_lineno", start_line) or start_line)
            snippet = "\n".join(lines[start_line - 1 : end_line])
            if "# no-timeout-ok" in snippet:
                continue

            findings.append(
                {
                    "file": rel,
                    "line": node.lineno,
                    "call": matched_call,
                    "message": f"{matched_call} missing timeout= keyword argument",
                }
            )

    findings.sort(key=lambda item: (item["file"], item["line"]))
    return findings

def run_gate_e(root: Path) -> list[dict[str, Any]]:
    """Gate E: Verify all var(--ag-*) referenced in hub/dashboard.css are defined in :root."""
    css_path = root / "hub" / "dashboard.css"
    if not css_path.is_file():
        return []

    raw = css_path.read_text(encoding="utf-8")
    # Preserve line count when stripping block comments
    stripped = re.sub(
        r"/\*.*?\*/",
        lambda m: "\n" * m.group(0).count("\n"),
        raw,
        flags=re.S,
    )

    defined_in_root: set[str] = set()
    for block in re.findall(r":root\b[^{]*\{([^}]*)\}", stripped):
        defined_in_root.update(re.findall(r"(--ag-[a-zA-Z0-9_-]+)\s*:", block))

    errors: list[dict[str, Any]] = []
    seen_missing: set[str] = set()
    for lineno, line in enumerate(stripped.splitlines(), start=1):
        for var_name in re.findall(r"var\(\s*(--ag-[a-zA-Z0-9_-]+)", line):
            if var_name in defined_in_root or var_name in DYNAMIC_CSS_VARS:
                continue
            if var_name not in seen_missing:
                seen_missing.add(var_name)
                errors.append(
                    {
                        "file": "hub/dashboard.css",
                        "line": lineno,
                        "var": var_name,
                        "message": f"CSS variable '{var_name}' is referenced via var() but not defined in :root",
                    }
                )

    errors.sort(key=lambda item: (item["line"], item["var"]))
    return errors

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="Run static quality gates (A: py_compile, B: F821, C: fsync, D: subprocess timeout, E: CSS vars)."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=default_root,
        help="Repository root directory (default: parent of scripts directory).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON report to stdout.",
    )
    parser.add_argument(
        "--strict-fsync",
        action="store_true",
        help="Exit non-zero if Gate C finds os.replace without fsync.",
    )
    parser.add_argument(
        "--strict-timeout",
        action="store_true",
        help="Exit non-zero if Gate D finds subprocess calls without timeout=.",
    )
    return parser.parse_args(argv)

def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.root.resolve()
    files = collect_target_files(root)

    gate_a_errors = run_gate_a(files, root)
    gate_a_failed_files = {item["file"] for item in gate_a_errors}

    gate_b_errors: list[dict[str, Any]] = []
    parsed_for_c: list[tuple[str, ast.Module]] = []
    parsed_for_d: list[tuple[str, ast.Module, list[str]]] = []

    for file_path in files:
        rel = file_path.relative_to(root).as_posix()
        if rel in gate_a_failed_files:
            continue
        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel)
        except (SyntaxError, OSError, UnicodeDecodeError) as exc:
            gate_a_errors.append(
                {
                    "file": rel,
                    "line": getattr(exc, "lineno", 0) or 0,
                    "message": str(exc),
                }
            )
            continue

        future_ann = _has_future_annotations(tree)
        analyzer = _F821Analyzer(rel_path=rel, future_annotations=future_ann)
        analyzer.visit(tree)
        gate_b_errors.extend(analyzer.errors)

        parsed_for_c.append((rel, tree))
        parsed_for_d.append((rel, tree, source.splitlines()))

    gate_b_errors.sort(key=lambda item: (item["file"], item["line"], item["col"]))
    gate_c_findings = run_gate_c(parsed_for_c)
    gate_d_findings = run_gate_d(parsed_for_d)
    gate_e_errors = run_gate_e(root)

    failed = bool(gate_a_errors) or bool(gate_b_errors) or bool(gate_e_errors)
    if args.strict_fsync and gate_c_findings:
        failed = True
    if args.strict_timeout and gate_d_findings:
        failed = True

    exit_code = 1 if failed else 0

    report: dict[str, Any] = {
        "root": str(root),
        "scanned_files": len(files),
        "strict_fsync": args.strict_fsync,
        "strict_timeout": args.strict_timeout,
        "exit_code": exit_code,
        "gates": {
            "A_py_compile": {
                "count": len(gate_a_errors),
                "status": "FAIL" if gate_a_errors else "PASS",
                "errors": gate_a_errors,
            },
            "B_f821": {
                "count": len(gate_b_errors),
                "status": "FAIL" if gate_b_errors else "PASS",
                "errors": gate_b_errors,
            },
            "C_os_replace_fsync": {
                "count": len(gate_c_findings),
                "status": (
                    "FAIL"
                    if (args.strict_fsync and gate_c_findings)
                    else ("WARN" if gate_c_findings else "PASS")
                ),
                "findings": gate_c_findings,
            },
            "D_subprocess_timeout": {
                "count": len(gate_d_findings),
                "status": (
                    "FAIL"
                    if (args.strict_timeout and gate_d_findings)
                    else ("WARN" if gate_d_findings else "PASS")
                ),
                "findings": gate_d_findings,
            },
            "E_css_vars": {
                "count": len(gate_e_errors),
                "status": "FAIL" if gate_e_errors else "PASS",
                "errors": gate_e_errors,
            },
        },
    }

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"Static Gates Report (root: {root}, files: {len(files)})")
        print(f"[Gate A: py_compile] {report['gates']['A_py_compile']['status']} ({len(gate_a_errors)})")
        for err in gate_a_errors:
            print(f"  {err['file']}:{err['line']}: {err['message']}")

        print(f"[Gate B: F821] {report['gates']['B_f821']['status']} ({len(gate_b_errors)})")
        for err in gate_b_errors:
            print(f"  {err['file']}:{err['line']}:{err['col']}: {err['code']} {err['message']}")

        print(
            f"[Gate C: os.replace fsync] {report['gates']['C_os_replace_fsync']['status']} ({len(gate_c_findings)})"
        )
        for item in gate_c_findings:
            print(f"  {item['file']}:{item['line']}: {item['message']}")

        print(
            f"[Gate D: subprocess timeout] {report['gates']['D_subprocess_timeout']['status']} ({len(gate_d_findings)})"
        )
        for item in gate_d_findings:
            print(f"  {item['file']}:{item['line']}: {item['message']}")

        print(f"[Gate E: CSS var(--ag-*)] {report['gates']['E_css_vars']['status']} ({len(gate_e_errors)})")
        for err in gate_e_errors:
            print(f"  {err['file']}:{err['line']}: {err['message']}")

    return exit_code

if __name__ == "__main__":
    sys.exit(main())
