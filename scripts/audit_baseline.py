#!/usr/bin/env python3
"""Reproducible pre-remediation baseline capture (maintainability audit, task 2).

Emits ``.omo/evidence/task-2-codebase-maintainability-audit.json`` with nine
top-level keys — the baseline itself IS the evidence for every later
diff/lint/LOC gate in the remediation plan.

Guarantees
----------
* Deterministic: two consecutive runs produce byte-identical JSON except for the
  single top-level ``generated_at`` timestamp (QA diffs ignore that key).
* No network access and no API keys required by this script itself.
* Never mutates a tracked source file.
* NEVER uses ``wc -l``. Pure-LOC is a faithful port of the counter in
  ``web/frontend/scripts/check-uniformity.mjs`` (strip blank / ``//`` / ``/*`` /
  ``*`` / ``{/*`` lines, count the rest).

The nine keys: ``pytest``, ``ruff``, ``pure_loc``, ``roster``,
``sqlite_pragmas``, ``frontend_gates``, ``ownership``, ``assertion_free_tests``,
``base_sha``.
"""

from __future__ import annotations

import ast
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType
from typing import Any

REPO = Path(__file__).resolve().parent.parent
FRONTEND = REPO / "web" / "frontend"
SRC = FRONTEND / "src"
EVIDENCE = REPO / ".omo" / "evidence" / "task-2-codebase-maintainability-audit.json"
UPSTREAM_ALL = Path("/tmp/upstream_all.txt")
UPSTREAM_REF = "tauric/main"

# Running ``python scripts/audit_baseline.py`` puts scripts/ on sys.path[0], not
# the repo root. Insert the repo root so ``import tradingagents...`` resolves via
# the editable install path deterministically.
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def _run(cmd: list[str], *, cwd: Path | None = None, timeout: int | None = None) -> subprocess.CompletedProcess:
    """Run a command, capturing text output. Never raises on non-zero exit."""
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=os.environ.copy(),
    )


def _load_module_from_path(name: str, path: Path) -> ModuleType:
    """Load a module directly from its file, bypassing package ``__init__`` files.

    Used for the roster constant sources so importing them cannot trigger
    heavyweight package side effects (fastapi app construction, etc.).
    """
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:  # pragma: no cover - defensive
        raise ImportError(f"cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _resolve_ruff() -> list[str]:
    """Mirror the shell resolver: prefer .venv/bin/ruff, then uv, then PATH."""
    venv_ruff = REPO / ".venv" / "bin" / "ruff"
    if venv_ruff.exists() and os.access(venv_ruff, os.X_OK):
        return [str(venv_ruff)]
    if shutil.which("uv"):
        return ["uv", "run", "ruff"]
    return ["ruff"]


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


# --------------------------------------------------------------------------- #
# (a) pytest
# --------------------------------------------------------------------------- #
def capture_pytest() -> dict[str, Any]:
    """Run ``pytest -q`` and parse the summary line into pass/fail/collected counts."""
    proc = _run([sys.executable, "-m", "pytest", "-q"], cwd=REPO, timeout=2400)
    out = _strip_ansi((proc.stdout or "") + "\n" + (proc.stderr or ""))

    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    summary_line = ""
    kinds = r"passed|failed|skipped|error|errors|xfailed|xpassed|deselected|warning|warnings"
    for ln in reversed(lines):
        if re.search(rf"\b\d+\s+(?:{kinds})\b", ln) or "no tests ran" in ln:
            summary_line = ln
            break

    counts: dict[str, int] = {}
    for num, kind in re.findall(rf"(\d+)\s+({kinds})\b", summary_line):
        key = {"error": "errors", "warning": "warnings"}.get(kind, kind)
        counts[key] = counts.get(key, 0) + int(num)

    collected = sum(
        counts.get(k, 0)
        for k in ("passed", "failed", "errors", "skipped", "xfailed", "xpassed")
    )
    # Normalised summary: drop the non-deterministic timing tail and framing '='.
    normalized = re.sub(r"\s+in\s+[\d.]+s\b.*$", "", summary_line).strip("= ").strip()
    return {
        "exit_code": proc.returncode,
        "collected": collected,
        "passed": counts.get("passed", 0),
        "failed": counts.get("failed", 0),
        "errors": counts.get("errors", 0),
        "skipped": counts.get("skipped", 0),
        "xfailed": counts.get("xfailed", 0),
        "xpassed": counts.get("xpassed", 0),
        "deselected": counts.get("deselected", 0),
        "warnings": counts.get("warnings", 0),
        "summary": normalized,
    }


# --------------------------------------------------------------------------- #
# (b) ruff
# --------------------------------------------------------------------------- #
def capture_ruff() -> dict[str, Any]:
    """Run ``ruff check . --output-format=json`` + record the resolved version.

    The version is critical: PATH ruff is 0.15.9 while .venv ruff is 0.15.20, so
    every later lint assertion must be attributable to the pinned version.
    """
    ruff = _resolve_ruff()
    version = _run([*ruff, "--version"], cwd=REPO, timeout=120).stdout.strip()
    proc = _run([*ruff, "check", ".", "--output-format=json"], cwd=REPO, timeout=600)
    try:
        errors = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        errors = []

    # Normalise filenames to repo-relative posix paths for portable, deterministic
    # output, then sort the list on a stable key.
    for err in errors:
        fn = err.get("filename")
        if isinstance(fn, str):
            try:
                err["filename"] = Path(fn).resolve().relative_to(REPO).as_posix()
            except ValueError:
                err["filename"] = fn
    errors.sort(
        key=lambda e: (
            e.get("filename") or "",
            (e.get("location") or {}).get("row") or 0,
            (e.get("location") or {}).get("column") or 0,
            e.get("code") or "",
        )
    )
    return {"version": version, "count": len(errors), "errors": errors}


# --------------------------------------------------------------------------- #
# (c) pure_loc
# --------------------------------------------------------------------------- #
def count_pure_loc(text: str) -> int:
    """Faithful port of countPureLoc() in check-uniformity.mjs (lines 42-54)."""
    count = 0
    for raw_line in re.split(r"\r?\n", text):
        t = raw_line.strip()
        if not t:
            continue
        if t.startswith("//"):
            continue
        if t.startswith("/*"):
            continue
        if t.startswith("*"):
            continue
        if t.startswith("{/*"):
            continue
        count += 1
    return count


def capture_pure_loc() -> dict[str, int]:
    """Per-file pure LOC for every web/frontend/src/**/*.{ts,tsx}."""
    result: dict[str, int] = {}
    for path in SRC.rglob("*"):
        if not path.is_file() or path.suffix not in (".ts", ".tsx"):
            continue
        rel = path.relative_to(FRONTEND).as_posix()
        result[rel] = count_pure_loc(path.read_text(encoding="utf-8"))
    return dict(sorted(result.items()))


# --------------------------------------------------------------------------- #
# (d) roster
# --------------------------------------------------------------------------- #
def _parse_types_ts(path: Path) -> dict[str, Any]:
    """Text-parse the TEAM_ORDER array and SECTION_TITLES object from types.ts."""
    text = path.read_text(encoding="utf-8")
    team_order: list[str] = []
    m = re.search(r"TEAM_ORDER\s*=\s*\[(.*?)\]", text, re.S)
    if m:
        team_order = re.findall(r"'([^']*)'", m.group(1))
    section_titles: dict[str, str] = {}
    m2 = re.search(r"SECTION_TITLES[^=]*=\s*\{(.*?)\}", text, re.S)
    if m2:
        for key, val in re.findall(r"(\w+)\s*:\s*'([^']*)'", m2.group(1)):
            section_titles[key] = val
    return {"TEAM_ORDER": team_order, "SECTION_TITLES": section_titles}


def capture_roster() -> dict[str, Any]:
    """Resolve the runtime roster constants from all three contract owners."""
    buffer_mod = _load_module_from_path("_audit_cli_buffer", REPO / "cli" / "buffer.py")
    ps_mod = _load_module_from_path(
        "_audit_progress_snapshot", REPO / "web" / "backend" / "progress_snapshot.py"
    )
    mb = buffer_mod.MessageBuffer
    return {
        "cli_buffer": {
            "FIXED_AGENTS": mb.FIXED_AGENTS,
            "ANALYST_MAPPING": mb.ANALYST_MAPPING,
            "REPORT_SECTIONS": {k: list(v) for k, v in mb.REPORT_SECTIONS.items()},
            "ANALYST_ORDER": buffer_mod.ANALYST_ORDER,
        },
        "progress_snapshot": {
            "TEAM_ORDER": ps_mod.TEAM_ORDER,
            "SECTION_TITLES": ps_mod.SECTION_TITLES,
            "_ANALYST_AGENTS": ps_mod._ANALYST_AGENTS,
            "_FIXED_TEAMS": ps_mod._FIXED_TEAMS,
        },
        "types_ts": _parse_types_ts(SRC / "types.ts"),
    }


# --------------------------------------------------------------------------- #
# (e) sqlite_pragmas
# --------------------------------------------------------------------------- #
def capture_sqlite_pragmas() -> dict[str, Any]:
    """Open a temp DB via each store's own open_db() and read the three pragmas."""
    from tradingagents.storage import analysis_store, ledger_store, news_store

    stores = {
        "ledger_store": ledger_store.open_db,
        "analysis_store": analysis_store.open_db,
        "news_store": news_store.open_db,
    }
    result: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, open_db in stores.items():
            db_path = Path(tmp) / f"{name}.db"
            with open_db(db_path) as conn:
                result[name] = {
                    "journal_mode": conn.execute("PRAGMA journal_mode").fetchone()[0],
                    "foreign_keys": conn.execute("PRAGMA foreign_keys").fetchone()[0],
                    "synchronous": conn.execute("PRAGMA synchronous").fetchone()[0],
                }
    return result


# --------------------------------------------------------------------------- #
# (f) frontend_gates
# --------------------------------------------------------------------------- #
def capture_frontend_gates() -> dict[str, Any]:
    """Run each frontend gate in web/frontend and record its exit code."""
    gates: dict[str, tuple[list[str], int]] = {
        "tsc": (["npx", "tsc", "--noEmit"], 600),
        "vitest": (["npm", "run", "test"], 600),
        "uniformity": (["node", "scripts/check-uniformity.mjs"], 300),
        "legacy_css_vars": (["node", "scripts/check-legacy-css-vars.mjs"], 300),
        "test_integrity": (["node", "scripts/check-test-integrity.mjs"], 300),
        "playwright": (["npx", "playwright", "test"], 1200),
    }
    result: dict[str, Any] = {}
    for name, (cmd, timeout) in gates.items():
        try:
            proc = _run(cmd, cwd=FRONTEND, timeout=timeout)
            result[name] = {
                "command": " ".join(cmd),
                "exit_code": proc.returncode,
                "timed_out": False,
            }
        except subprocess.TimeoutExpired:
            result[name] = {"command": " ".join(cmd), "exit_code": 124, "timed_out": True}
    return result


# --------------------------------------------------------------------------- #
# (g) ownership
# --------------------------------------------------------------------------- #
def capture_ownership() -> dict[str, Any]:
    """Sorted upstream file list from ``git ls-tree -r --name-only tauric/main``.

    Also mirrored to /tmp/upstream_all.txt for use by later todos.
    """
    ref_sha = _run(["git", "rev-parse", UPSTREAM_REF], cwd=REPO, timeout=60).stdout.strip()
    out = _run(["git", "ls-tree", "-r", "--name-only", UPSTREAM_REF], cwd=REPO, timeout=120).stdout
    files = sorted(ln for ln in out.splitlines() if ln)
    UPSTREAM_ALL.write_text("\n".join(files) + ("\n" if files else ""))
    return {"ref": UPSTREAM_REF, "ref_sha": ref_sha, "count": len(files), "files": files}


# --------------------------------------------------------------------------- #
# (h) assertion_free_tests
# --------------------------------------------------------------------------- #
def _call_is_assertion_like(node: ast.Call) -> bool:
    """True when a call is assert*/pytest.raises/pytest.warns (or bare raises/warns)."""
    func = node.func
    name = ""
    if isinstance(func, ast.Attribute):
        name = func.attr
    elif isinstance(func, ast.Name):
        name = func.id
    if name.startswith("assert"):
        return True
    return name in ("raises", "warns")


def _function_has_assertion(func: ast.AST) -> bool:
    """Any assert statement or assertion-like call anywhere in the function subtree."""
    for child in ast.walk(func):
        if isinstance(child, ast.Assert):
            return True
        if isinstance(child, ast.Call) and _call_is_assertion_like(child):
            return True
    return False


def _iter_test_functions(tree: ast.Module):
    """Yield (qualname, node) for every ``test_*`` function.

    Discovery matches the documented ground truth (5 of ~968): module-level
    ``test_*`` functions PLUS ``test_*`` methods inside ANY class body. Note the
    class filter is intentionally NOT restricted to ``Test*`` — three of the five
    assertion-free tests live in a ``unittest.TestCase`` subclass named
    ``StaleGuardUnitTests`` that a ``Test*``-only filter would silently miss.
    """
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            yield node.name, node
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_"):
                    yield f"{node.name}::{item.name}", item


def capture_assertion_free_tests() -> dict[str, Any]:
    """AST-scan tests/**/test_*.py for test functions with no assertion at all."""
    items: list[str] = []
    for path in (REPO / "tests").rglob("test_*.py"):
        rel = path.relative_to(REPO).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError:
            continue
        for qualname, node in _iter_test_functions(tree):
            if not _function_has_assertion(node):
                items.append(f"{rel}::{qualname}")
    items.sort()
    return {"count": len(items), "items": items}


# --------------------------------------------------------------------------- #
# (i) base_sha
# --------------------------------------------------------------------------- #
def capture_base_sha() -> dict[str, Any]:
    """HEAD commit + working-tree porcelain, captured before any mutation.

    The evidence file itself is filtered out (it is gitignored anyway) so the
    porcelain is identical across repeated runs.
    """
    sha = _run(["git", "rev-parse", "HEAD"], cwd=REPO, timeout=60).stdout.strip()
    porcelain = _run(["git", "status", "--porcelain"], cwd=REPO, timeout=60).stdout
    rel_evidence = EVIDENCE.relative_to(REPO).as_posix()
    lines = sorted(ln for ln in porcelain.splitlines() if ln and rel_evidence not in ln)
    return {"sha": sha, "dirty": "\n".join(lines)}


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def build_baseline() -> dict[str, Any]:
    """Capture base_sha FIRST (pre-mutation reference), then the rest."""
    base_sha = capture_base_sha()
    return {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "base_sha": base_sha,
        "pytest": capture_pytest(),
        "ruff": capture_ruff(),
        "pure_loc": capture_pure_loc(),
        "roster": capture_roster(),
        "sqlite_pragmas": capture_sqlite_pragmas(),
        "frontend_gates": capture_frontend_gates(),
        "ownership": capture_ownership(),
        "assertion_free_tests": capture_assertion_free_tests(),
    }


def main() -> int:
    baseline = build_baseline()
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(
        json.dumps(baseline, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    af = baseline["assertion_free_tests"]
    pl = baseline["pure_loc"].get("src/pages/DashboardPage.tsx")
    print(f"baseline written: {EVIDENCE.relative_to(REPO)}")
    print(f"  ruff: {baseline['ruff']['version']}  ({baseline['ruff']['count']} findings)")
    print(f"  pytest: {baseline['pytest']['summary']}  exit={baseline['pytest']['exit_code']}")
    print(f"  pure_loc DashboardPage.tsx = {pl}")
    print(f"  assertion_free_tests: {af['count']}")
    print(f"  ownership: {baseline['ownership']['count']} upstream files")
    print(f"  frontend_gates: {[ (k,v['exit_code']) for k,v in baseline['frontend_gates'].items() ]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
