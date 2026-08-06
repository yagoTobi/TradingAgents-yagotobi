#!/usr/bin/env python3
"""Fail if any fork-owned CLI test function lacks an explicit pytest marker.

AST-parses each of the seven fork-owned ``tests/test_cli_<module>.py`` files
added for the CLI-coverage task, collects EVERY ``test_*`` function
(module-level and inside ``Test*`` classes), and fails naming any function not
covered by an explicit ``@pytest.mark.*`` decorator or a module-level (or
class-level) ``pytestmark`` assignment.

Exit 0 = all marked; exit 1 = one or more unmarked (offenders printed).
"""

from __future__ import annotations

import ast
import pathlib
import sys

# The seven fork-owned CLI test modules this gate guards. Other pre-existing
# tests/test_cli_*.py files (symbol_handling, config_precedence, env_skip) are
# out of scope: this gate enforces the marker discipline introduced with these
# modules, not the whole legacy CLI test surface.
_TARGET_MODULES = (
    "test_cli_buffer.py",
    "test_cli_messages.py",
    "test_cli_reports.py",
    "test_cli_display.py",
    "test_cli_prompts.py",
    "test_cli_ledger.py",
    "test_cli_runner.py",
)


def _is_pytest_mark(dec: ast.expr) -> bool:
    """True for ``@pytest.mark.<name>`` and ``@pytest.mark.<name>(...)``."""
    node = dec.func if isinstance(dec, ast.Call) else dec
    if not isinstance(node, ast.Attribute):
        return False
    parent = node.value
    return isinstance(parent, ast.Attribute) and parent.attr == "mark"


def _defines_pytestmark(body: list[ast.stmt]) -> bool:
    for node in body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets
        ):
            return True
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "pytestmark"
        ):
            return True
    return False


def _decorated_with_mark(node: ast.AST) -> bool:
    return any(_is_pytest_mark(d) for d in getattr(node, "decorator_list", []))


def _collect_unmarked(path: pathlib.Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    module_marked = _defines_pytestmark(tree.body)
    offenders: list[str] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
            "test"
        ):
            if not module_marked and not _decorated_with_mark(node):
                offenders.append(f"{path}::{node.name}")
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            class_marked = (
                module_marked
                or _decorated_with_mark(node)
                or _defines_pytestmark(node.body)
            )
            for sub in node.body:
                is_test_fn = isinstance(
                    sub, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and sub.name.startswith("test")
                if is_test_fn and not class_marked and not _decorated_with_mark(sub):
                    offenders.append(f"{path}::{node.name}::{sub.name}")
    return offenders


def main() -> int:
    tests_dir = pathlib.Path("tests")
    files = [tests_dir / name for name in _TARGET_MODULES]
    missing = [str(f) for f in files if not f.exists()]
    if missing:
        print("Missing expected CLI test modules:")
        for name in missing:
            print(f"  {name}")
        return 1

    unmarked: list[str] = []
    for path in files:
        unmarked.extend(_collect_unmarked(path))

    if unmarked:
        print("Unmarked test functions (need @pytest.mark.* or module-level pytestmark):")
        for name in unmarked:
            print(f"  {name}")
        return 1

    print(f"All test functions in {len(files)} tests/test_cli_*.py file(s) are marked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
