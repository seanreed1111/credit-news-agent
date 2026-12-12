"""Source scanners behind features/architecture.feature. Plain Python, no pytest, no credsim imports."""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path


def split(csv: str) -> list[str]:
    return [part.strip() for part in csv.split(",") if part.strip()]


def python_files(root: Path) -> list[Path]:
    """Production code only: tests live beside the code (``<pkg>/tests/``) and are not scanned."""
    return sorted(
        p
        for p in root.rglob("*.py")
        if "__pycache__" not in p.parts and "tests" not in p.relative_to(root).parts
    )


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def is_under(relpath: str, entries: Iterable[str]) -> bool:
    """``entries`` are directories (trailing slash) or exact files, relative to the package root."""
    return any(
        relpath.startswith(e) if e.endswith("/") else relpath == e for e in entries
    )


def scoped_files(root: Path, where: Sequence[str]) -> list[Path]:
    """Files under ``where``. An empty scope is an error: a typo must not pass as 'no violations'."""
    candidates = python_files(root)
    for entry in where:
        if not any(
            p.name != "__init__.py" and is_under(rel(root, p), [entry])
            for p in candidates
        ):
            raise AssertionError(f"no modules to scan under {entry!r} in {root}")
    return [p for p in candidates if is_under(rel(root, p), where)]


def _package_of(root: Path, path: Path) -> list[str]:
    """The package a file belongs to (``__init__.py`` belongs to its own directory)."""
    return [root.name, *path.relative_to(root).parts[:-1]]


def imported_modules(root: Path, path: Path) -> set[str]:
    """Absolute dotted names imported by a file, with relative imports resolved."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = _package_of(root, path)
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - (node.level - 1)]
            else:
                base = []
            module = [
                *base,
                *(node.module.split(".") if node.module is not None else []),
            ]
            if module:
                found.add(".".join(module))
            for alias in node.names:
                found.add(".".join([*module, alias.name]))
    return found


def matches(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


def imports_outside(
    root: Path, packages: Sequence[str], allowed: Sequence[str]
) -> list[str]:
    bad: list[str] = []
    for path in python_files(root):
        relpath = rel(root, path)
        if is_under(relpath, allowed):
            continue
        if any(matches(m, p) for m in imported_modules(root, path) for p in packages):
            bad.append(relpath)
    return bad


def imports_in(root: Path, where: Sequence[str], packages: Sequence[str]) -> list[str]:
    bad: list[str] = []
    for path in scoped_files(root, where):
        relpath = rel(root, path)
        if any(matches(m, p) for m in imported_modules(root, path) for p in packages):
            bad.append(relpath)
    return bad


def credsim_imports_other_than(
    root: Path, where: Sequence[str], allowed: str
) -> list[str]:
    bad: list[str] = []
    for path in scoped_files(root, where):
        relpath = rel(root, path)
        for module in imported_modules(root, path):
            # The bare package name `credsim` (from `from credsim import x`) is not a violation.
            if (
                matches(module, root.name)
                and module != root.name
                and not matches(module, allowed)
            ):
                bad.append(relpath)
                break
    return bad


def third_party_imports(root: Path, where: Sequence[str]) -> list[str]:
    bad: list[str] = []
    for path in scoped_files(root, where):
        relpath = rel(root, path)
        for module in imported_modules(root, path):
            top = module.split(".")[0]
            if top in sys.stdlib_module_names or top == root.name:
                continue
            bad.append(relpath)
            break
    return bad


def mentions(root: Path, where: Sequence[str], terms: Sequence[str]) -> list[str]:
    bad: list[str] = []
    for path in scoped_files(root, where):
        text = path.read_text(encoding="utf-8")
        if any(term in text for term in terms):
            bad.append(rel(root, path))
    return bad


def _base_name(node: ast.expr) -> str:
    if isinstance(node, ast.Subscript):
        return _base_name(node.value)
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def protocol_classes(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and any(_base_name(b) == "Protocol" for b in node.bases)
    ]


def protocols_outside(root: Path, allowed: Sequence[str]) -> list[str]:
    return [
        rel(root, path)
        for path in python_files(root)
        if not is_under(rel(root, path), allowed) and protocol_classes(path)
    ]


def environment_reads_outside(root: Path, allowed: Sequence[str]) -> list[str]:
    bad: list[str] = []
    for path in python_files(root):
        relpath = rel(root, path)
        if is_under(relpath, allowed):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            reads_attr = (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "os"
                and node.attr in {"environ", "getenv"}
            )
            from_import = (
                isinstance(node, ast.ImportFrom)
                and node.module == "os"
                and any(a.name in {"environ", "getenv"} for a in node.names)
            )
            if reads_attr or from_import:
                bad.append(relpath)
                break
    return bad


def class_names(path: Path) -> set[str]:
    if not path.exists():
        return set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}


def all_python_files(root: Path) -> list[Path]:
    """Every file including test code, for rules that apply everywhere."""
    return sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)


def relative_imports(root: Path) -> list[str]:
    bad: list[str] = []
    for path in all_python_files(root):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(tree)):
            bad.append(rel(root, path))
    return bad


def sys_path_edits(root: Path) -> list[str]:
    bad: list[str] = []
    for path in all_python_files(root):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            touches = (
                isinstance(node, ast.Attribute)
                and node.attr == "path"
                and isinstance(node.value, ast.Name)
                and node.value.id == "sys"
            )
            from_import = (
                isinstance(node, ast.ImportFrom)
                and node.module == "sys"
                and any(a.name == "path" for a in node.names)
            )
            if touches or from_import:
                bad.append(rel(root, path))
                break
    return bad
