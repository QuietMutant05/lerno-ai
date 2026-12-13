"""Static safety and sanity check for model-written Manim code, run BEFORE anything renders it.

Generated code is untrusted. We parse it (never execute it) and reject anything that could touch the system:
imports outside an allowlist, dangerous builtins, dunder attribute tricks, file or network access.
We also check it defines the promised Scene subclass with a construct() method.
Passing this check is necessary but not sufficient: still render inside a container with no network and a timeout.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

ALLOWED_IMPORTS = {"manim", "math", "numpy", "random", "itertools", "functools", "typing"}
BANNED_CALLS = {"eval", "exec", "compile", "open", "__import__", "input", "breakpoint", "globals", "locals", "vars",
                "getattr", "setattr", "delattr", "memoryview"}
BANNED_NAMES = {"os", "sys", "subprocess", "shutil", "socket", "pathlib", "importlib", "builtins", "ctypes",
                "pickle", "requests", "urllib", "httpx"}


@dataclass
class ValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)


def validate_manim(code: str, scene_name: str, max_chars: int = 20_000) -> ValidationResult:
    errors: list[str] = []
    if len(code) > max_chars:
        return ValidationResult(False, [f"code is longer than {max_chars} characters"])
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return ValidationResult(False, [f"syntax error on line {e.lineno}: {e.msg}"])

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    errors.append(f"line {node.lineno}: import of '{a.name}' is not allowed")
        elif isinstance(node, ast.ImportFrom):
            if node.level or (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                errors.append(f"line {node.lineno}: import from '{node.module}' is not allowed")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in BANNED_CALLS:
            errors.append(f"line {node.lineno}: call to '{node.func.id}' is not allowed")
        elif isinstance(node, ast.Name) and (node.id in BANNED_NAMES or node.id in BANNED_CALLS):
            errors.append(f"line {node.lineno}: use of '{node.id}' is not allowed")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr.endswith("__"):
            errors.append(f"line {node.lineno}: dunder attribute '{node.attr}' is not allowed")
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            errors.append(f"line {node.lineno}: global/nonlocal is not allowed")

    scenes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == scene_name]
    if not scenes:
        errors.append(f"no top-level class named '{scene_name}'")
    else:
        cls = scenes[0]
        if not any(isinstance(b, ast.Name) and b.id.endswith("Scene") or
                   isinstance(b, ast.Attribute) and b.attr.endswith("Scene") for b in cls.bases):
            errors.append(f"'{scene_name}' must inherit from a manim Scene class")
        if not any(isinstance(f, ast.FunctionDef) and f.name == "construct" for f in cls.body):
            errors.append(f"'{scene_name}' has no construct() method")
    top_level_code = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.ClassDef,
                                                                 ast.FunctionDef, ast.Assign, ast.AnnAssign, ast.Expr))]
    for n in top_level_code:
        errors.append(f"line {n.lineno}: top-level statements other than imports, definitions and constants "
                      f"are not allowed")
    return ValidationResult(not errors, sorted(set(errors), key=errors.index))
