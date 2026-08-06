#!/usr/bin/env python3
"""Docstring-coverage gate for the fork's public API surface.

The fork extends upstream TradingAgents; only fork-authored modules follow the
"document every public seam" rule. Ownership is derived at runtime from
``git ls-tree -r --name-only tauric/main`` — anything present upstream is out of
scope, so inherited files such as ``cli/utils.py`` never count against coverage.

Two independent modes:

``--min N``
    AST-measure public-definition docstring coverage over fork-owned files in
    the four product zones (``web/backend/``, ``tradingagents/storage/``,
    ``tradingagents/cycle/``, ``cli/``). A "public definition" is a module-level
    function or class, or a public method of a module-level class, whose name
    does not start with an underscore. Exit non-zero when coverage is below N%,
    or when any present docstring is filler — its alphanumeric words, minus the
    words of the definition's own name, are empty (e.g. ``Get store.`` on
    ``get_store`` adds nothing).

``--docs-only BASE``
    Prove the working tree changed documentation only since ``BASE``. For every
    product-zone ``.py`` file present in both revisions whose bytes differ,
    parse both revisions, strip all module/class/function docstrings, and
    require the two stripped trees to be identical under ``ast.dump`` (which
    ignores line numbers). Also require the examined set to be non-empty and no
    new ``.py`` file to appear under any product zone — the only file this task
    adds is the checker itself, which lives outside those zones.
"""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

PRODUCT_ZONES = (
    "web/backend/",
    "tradingagents/storage/",
    "tradingagents/cycle/",
    "cli/",
)
UPSTREAM_REF = "tauric/main"
SELF_PATH = "scripts/check_docstring_coverage.py"

_WORD = re.compile(r"[a-z0-9]+")


def _git(*args: str) -> str:
    """Run a git command from the repo root and return its stdout, raising on failure."""
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout


def _py_lines(text: str) -> set[str]:
    """Keep only the ``.py`` paths from newline-separated git output."""
    return {line for line in text.splitlines() if line.endswith(".py")}


def _upstream_py() -> set[str]:
    """Return the ``.py`` paths that exist in the upstream tree (out of scope)."""
    return _py_lines(_git("ls-tree", "-r", "--name-only", UPSTREAM_REF))


def _worktree_py() -> set[str]:
    """Return every ``.py`` path in the working tree, tracked or newly added."""
    tracked = _py_lines(_git("ls-files"))
    untracked = _py_lines(_git("ls-files", "--others", "--exclude-standard"))
    return tracked | untracked


def _base_py(base: str) -> set[str]:
    """Return the ``.py`` paths present in revision ``base``."""
    return _py_lines(_git("ls-tree", "-r", "--name-only", base))


def _source_at(base: str, path: str) -> str | None:
    """Return the source of ``path`` at revision ``base``, or None if absent there."""
    proc = subprocess.run(
        ["git", "show", f"{base}:{path}"], capture_output=True, text=True
    )
    if proc.returncode != 0:
        return None
    return proc.stdout


def _public_defs(tree: ast.Module) -> list[ast.stmt]:
    """Collect module-level public functions/classes and their public methods.

    Nested closures and private (underscore-prefixed) names are excluded; this
    is the API surface other modules import, not every callable in the file.
    """
    defs: list[ast.stmt] = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if node.name.startswith("_"):
            continue
        defs.append(node)
        if isinstance(node, ast.ClassDef):
            for member in node.body:
                if isinstance(
                    member, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                ) and not member.name.startswith("_"):
                    defs.append(member)
    return defs


def _name_words(name: str) -> set[str]:
    """Split an identifier into lowercased words across ``_`` and camelCase seams."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name).replace("_", " ")
    return set(_WORD.findall(spaced.lower()))


def _is_filler(name: str, doc: str) -> bool:
    """True when the docstring adds nothing beyond restating the definition name."""
    residual = [w for w in _WORD.findall(doc.lower()) if w not in _name_words(name)]
    return not residual


def _strip_docstrings(tree: ast.AST) -> ast.AST:
    """Remove the leading string-literal statement from every scope in the tree.

    Applied identically to both revisions in ``--docs-only`` so that a pure
    documentation change collapses to an unchanged AST. An emptied body is
    normalised to ``pass`` symmetrically, keeping the comparison well-formed.
    """
    for node in list(ast.walk(tree)):
        if not isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        body = node.body
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            remainder = body[1:]
            node.body = remainder if remainder else [ast.Pass()]
    return tree


def run_min(threshold: float) -> int:
    """Fail when fork-owned product-zone coverage is below ``threshold`` or filler exists."""
    upstream = _upstream_py()
    in_scope = sorted(
        path
        for path in (_worktree_py() - upstream)
        if path.startswith(PRODUCT_ZONES) and Path(path).exists()
    )

    total = 0
    documented = 0
    undocumented: list[str] = []
    fillers: list[str] = []
    for path in in_scope:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        for node in _public_defs(tree):
            total += 1
            doc = ast.get_docstring(node)
            if doc and doc.strip():
                documented += 1
                if _is_filler(node.name, doc):
                    fillers.append(f"{path}:{node.lineno} {node.name}")
            else:
                undocumented.append(f"{path}:{node.lineno} {node.name}")

    coverage = 100.0 * documented / total if total else 100.0
    print(
        f"docstring coverage: {documented}/{total} = {coverage:.1f}% "
        f"(min {threshold:.0f}%) across {len(in_scope)} fork-owned product-zone file(s)"
    )
    if undocumented:
        print(f"\nundocumented public definitions ({len(undocumented)}):")
        for entry in undocumented:
            print(f"  {entry}")
    if fillers:
        print(f"\nfiller docstrings ({len(fillers)}):")
        for entry in fillers:
            print(f"  {entry}")

    ok = coverage >= threshold and not fillers
    if not ok:
        print("\nFAIL")
    return 0 if ok else 1


def run_docs_only(base: str) -> int:
    """Fail unless every product-zone change since ``base`` is documentation only."""
    base_py = _base_py(base)
    worktree_py = _worktree_py()

    added = worktree_py - base_py
    added_in_zone = sorted(p for p in added if p.startswith(PRODUCT_ZONES))
    if added_in_zone:
        print("new .py files added under product zones (not documentation only):")
        for path in added_in_zone:
            print(f"  {path}")
        print("\nFAIL")
        return 1
    if SELF_PATH not in added:
        print(f"expected {SELF_PATH} to be a new file relative to {base}")
        print("\nFAIL")
        return 1

    candidates = sorted(
        p
        for p in base_py
        if p.startswith(PRODUCT_ZONES) and p in worktree_py and Path(p).exists()
    )
    examined: list[str] = []
    mismatches: list[str] = []
    for path in candidates:
        base_src = _source_at(base, path)
        work_src = Path(path).read_text(encoding="utf-8")
        if base_src is None or base_src == work_src:
            continue
        examined.append(path)
        base_tree = _strip_docstrings(ast.parse(base_src))
        work_tree = _strip_docstrings(ast.parse(work_src))
        if ast.dump(base_tree) != ast.dump(work_tree):
            mismatches.append(path)

    print(
        f"documentation-only check vs {base[:12]}: "
        f"{len(examined)} product-zone file(s) changed"
    )
    for path in examined:
        print(f"  {path}")
    if not examined:
        print("\nno product-zone files changed — expected documentation edits")
        print("FAIL")
        return 1
    if mismatches:
        print(f"\nnon-documentation changes detected ({len(mismatches)}):")
        for path in mismatches:
            print(f"  {path}")
        print("FAIL")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and dispatch to exactly one of the two check modes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--min",
        type=float,
        metavar="N",
        help="fail if fork-owned product-zone docstring coverage is below N%%",
    )
    parser.add_argument(
        "--docs-only",
        metavar="BASE",
        help="fail unless product-zone changes since BASE are documentation only",
    )
    args = parser.parse_args(argv)

    if (args.min is None) == (args.docs_only is None):
        parser.error("exactly one of --min or --docs-only is required")
    if args.min is not None:
        return run_min(args.min)
    return run_docs_only(args.docs_only)


if __name__ == "__main__":
    sys.exit(main())
