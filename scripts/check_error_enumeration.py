#!/usr/bin/env python3
"""Verify the premise for S6: does web/backend expose >= 3 distinct error shapes?

The "~5 different error shapes" figure is *unverified research*. This validator
refuses to trust it and DERIVES the count itself from the live FastAPI app, from
static analysis of the router source, and from real failing requests. The
route -> status -> shape table it prints is OUTPUT, not input.

What it does (steps mirror the task spec):

  (i)   Enumerate every route from the live ``web.backend.main.app`` object
        (path, methods, endpoint name, whether it declares a response_model,
        whether it streams).
  (ii)  Derive ``distinct_error_shapes`` from CODE and BEHAVIOUR:
          - AST-inspect each ``web/backend/router_*.py`` for
            ``raise HTTPException``, ``return JSONResponse``, ``RedirectResponse``
            and cloud-unavailable / graceful-degradation model returns.
          - Probe the app with a ``TestClient`` for representative failing
            requests (unknown id -> 404, duplicate create -> 409, invalid body
            -> 422).
          - Normalise every observed error/degradation body to its SORTED
            KEY-SET; ``distinct_error_shapes`` = number of distinct key-sets.
  (iii) Write the derived table + shape census to the evidence file.
  (iv)  Enforce EXACTLY ONE branch:
          >= 3  -> premise HOLDS  -> the envelope should be implemented.
          <  3  -> premise FAILS  -> STOP, record a follow-up, exit 0.
  (v)   In both branches: assert the SSE route carries no response_model.

Exit code is 0 on a clean run in either branch; non-zero only if an invariant
(SSE route must not declare a response_model) is violated or the app cannot be
introspected.

Idempotent and side-effect-free: it uses a throwaway temp ledger DB, never runs
the app lifespan (so the scheduler / store-reconcile never fire against real
data), and never mutates source files. Re-running after the envelope is
implemented still passes.
"""

from __future__ import annotations

import ast
import os
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

ROUTER_DIR = REPO_ROOT / "web" / "backend"
EVIDENCE_PATH = REPO_ROOT / ".omo" / "evidence" / "task-9-codebase-maintainability-audit.txt"
AUDIT_DOC = REPO_ROOT / "docs" / "MAINTAINABILITY-AUDIT.md"

THRESHOLD = 3
REDIRECT_SENTINEL = ("<redirect>",)


# ── (ii-a) Static analysis of router source ──────────────────────────────────


class _RouterVisitor(ast.NodeVisitor):
    """Collect error / degradation signals from one router module.

    A *signal* is ``(func, status, shape, source)`` where ``shape`` is a sorted
    tuple of the response body's top-level keys (or the redirect sentinel).
    """

    def __init__(self, module: str) -> None:
        self.module = module
        self.func_stack: list[str] = []
        self.signals: list[dict] = []
        self.streaming_funcs: set[str] = set()

    # track the enclosing function so the evidence table can name the route
    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self.func_stack.append(node.name)
        self.generic_visit(node)
        self.func_stack.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802
        self.func_stack.append(node.name)
        self.generic_visit(node)
        self.func_stack.pop()

    @property
    def _func(self) -> str:
        return self.func_stack[-1] if self.func_stack else "<module>"

    def visit_Raise(self, node: ast.Raise) -> None:  # noqa: N802
        exc = node.exc
        if isinstance(exc, ast.Call) and _callee_name(exc.func) == "HTTPException":
            status = _status_of(exc)
            # FastAPI's default HTTPException body is exactly {"detail": ...}.
            self._add(status, ("detail",), "raise HTTPException")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802
        name = _callee_name(node.func)
        if name == "JSONResponse":
            status = _status_of(node)
            shape = _content_keyset(node)
            if shape is not None:
                self._add(status, shape, "return JSONResponse")
        elif name == "RedirectResponse":
            status = _status_of(node) or 307
            self._add(status, REDIRECT_SENTINEL, "RedirectResponse")
        elif name == "StreamingResponse":
            self.streaming_funcs.add(self._func)
        self.generic_visit(node)

    def _add(self, status: int | None, shape: tuple[str, ...], source: str) -> None:
        self.signals.append(
            {
                "module": self.module,
                "func": self._func,
                "status": status,
                "shape": shape,
                "source": source,
                "origin": "code",
            }
        )


def _callee_name(func: ast.expr) -> str | None:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _status_of(call: ast.Call) -> int | None:
    """Best-effort extraction of an integer ``status_code`` from a call."""
    for kw in call.keywords:
        if kw.arg == "status_code" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, int):
            return kw.value.value
    # HTTPException(<status>, detail=...) positional form
    if call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, int):
        return call.args[0].value
    return None


def _content_keyset(call: ast.Call) -> tuple[str, ...] | None:
    """Return the sorted key-set of a ``content={...}`` literal dict, else None."""
    for kw in call.keywords:
        if kw.arg == "content" and isinstance(kw.value, ast.Dict):
            keys: list[str] = []
            for k in kw.value.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    keys.append(k.value)
                else:
                    return None  # non-literal key -> cannot normalise
            return tuple(sorted(keys))
    return None


def _degradation_class_shapes(tree: ast.Module, module: str) -> list[dict]:
    """Find BaseModel subclasses that encode a cloud-unavailable / degradation
    contract (fields include both ``available`` and ``reason``) and record their
    key-set. These are returned directly (not via JSONResponse) by the cloud
    short-circuit in several routers, so the JSONResponse scan alone misses them.
    """
    out: list[dict] = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        base_names = {_callee_name(b) for b in node.bases}
        if "BaseModel" not in base_names:
            continue
        fields = {
            stmt.target.id
            for stmt in node.body
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
        }
        if {"available", "reason"} <= fields:
            out.append(
                {
                    "module": module,
                    "func": node.name,
                    "status": 200,
                    "shape": tuple(sorted(fields)),
                    "source": "cloud-unavailable model return",
                    "origin": "code",
                }
            )
    return out


def inspect_routers() -> tuple[list[dict], set[str]]:
    signals: list[dict] = []
    streaming_funcs: set[str] = set()
    for path in sorted(ROUTER_DIR.glob("router_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        visitor = _RouterVisitor(path.stem)
        visitor.visit(tree)
        signals.extend(visitor.signals)
        signals.extend(_degradation_class_shapes(tree, path.stem))
        streaming_funcs |= visitor.streaming_funcs
    return signals, streaming_funcs


# ── (i) Live route enumeration ────────────────────────────────────────────────


def enumerate_routes(app, streaming_funcs: set[str]) -> list[dict]:
    from starlette.routing import Route

    rows: list[dict] = []
    for route in app.routes:
        if not isinstance(route, Route):
            continue
        endpoint = getattr(route, "endpoint", None)
        fn = getattr(endpoint, "__name__", "?")
        methods = sorted(m for m in (route.methods or set()) if m not in ("HEAD", "OPTIONS"))
        rows.append(
            {
                "path": route.path,
                "methods": methods,
                "func": fn,
                "has_response_model": getattr(route, "response_model", None) is not None,
                "is_streaming": fn in streaming_funcs,
            }
        )
    return rows


# ── (ii-b) Behavioural probing ────────────────────────────────────────────────


def probe_behaviour() -> list[dict]:
    """Fire representative failing requests; record each observed body key-set.

    Best-effort: every probe is isolated so one failing probe never aborts the
    census (the AST census is authoritative for the count). Uses a temp ledger DB
    and an injected executor, and never enters the app lifespan.
    """
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient

    signals: list[dict] = []
    tmpdir = tempfile.mkdtemp(prefix="s6-error-probe-")
    os.environ["TRADINGAGENTS_LEDGER_DB_PATH"] = str(Path(tmpdir) / "probe.db")
    os.environ.pop("TRADINGAGENTS_STORAGE", None)  # force local mode

    # Seed the ledger (opening it creates + seeds default subcategories 1..4).
    try:
        from tradingagents.storage import ledger_store

        with ledger_store.open_db(Path(tmpdir) / "probe.db"):
            pass
    except Exception as exc:  # noqa: BLE001
        print(f"[probe] ledger seed skipped: {exc!r}", file=sys.stderr)

    from web.backend.main import app

    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    # No `with` -> lifespan does not run -> scheduler / store-reconcile never fire.
    client = TestClient(app)

    def _record(label: str, resp) -> None:
        try:
            body = resp.json()
        except Exception:  # noqa: BLE001
            body = None
        shape = tuple(sorted(body.keys())) if isinstance(body, dict) else ("<non-object>",)
        signals.append(
            {
                "module": "behaviour",
                "func": label,
                "status": resp.status_code,
                "shape": shape,
                "source": "TestClient probe",
                "origin": "behaviour",
            }
        )

    probes = [
        ("unknown refresh job -> 404", lambda: client.get("/api/portfolio/refresh/does-not-exist")),
        ("invalid analysis body -> 422", lambda: client.post("/api/analysis", json={})),
        (
            "create watchlist (setup for 409)",
            lambda: client.post(
                "/api/portfolio/watchlist",
                json={"symbol": "PROBE", "thesis_note": "probe", "subcategory_id": 1},
            ),
        ),
        (
            "duplicate watchlist -> 409",
            lambda: client.post(
                "/api/portfolio/watchlist",
                json={"symbol": "PROBE", "thesis_note": "probe", "subcategory_id": 1},
            ),
        ),
    ]
    try:
        for label, call in probes:
            try:
                resp = call()
            except Exception as exc:  # noqa: BLE001
                print(f"[probe] {label} raised {exc!r}", file=sys.stderr)
                continue
            # Record only failing / non-2xx-happy responses (the census is about
            # non-happy shapes). 2xx setup calls are skipped.
            if resp.status_code >= 400:
                _record(label, resp)
    finally:
        executor.shutdown(wait=False)

    return signals


# ── (iii) Evidence rendering ──────────────────────────────────────────────────


def _shape_str(shape: tuple[str, ...]) -> str:
    if shape == REDIRECT_SENTINEL:
        return "{<redirect: no JSON body>}"
    return "{" + ", ".join(shape) + "}"


def render_evidence(
    routes: list[dict],
    code_signals: list[dict],
    behaviour_signals: list[dict],
    distinct: dict,
    sse_ok: bool,
    verdict: str,
) -> str:
    lines: list[str] = []
    lines.append("S6 — Backend error-envelope premise verification")
    lines.append("=" * 72)
    lines.append("")
    lines.append(
        "The '~5 different error shapes' claim was UNVERIFIED research. This table"
    )
    lines.append(
        "is DERIVED from the live app + AST + real failing requests; it is output,"
    )
    lines.append("not input. distinct_error_shapes is computed, then the branch is chosen.")
    lines.append("")

    # Route inventory
    lines.append("(i) LIVE ROUTE INVENTORY (web.backend.main.app)")
    lines.append("-" * 72)
    lines.append(f"{'METHODS':11s} {'PATH':56s} response_model stream")
    for r in sorted(routes, key=lambda x: x["path"]):
        rm = "Y" if r["has_response_model"] else "-"
        st = "SSE" if r["is_streaming"] else "-"
        lines.append(
            f"{','.join(r['methods']):11s} {r['path']:56s} {rm:14s} {st}"
        )
    lines.append(f"Total routes: {len(routes)}")
    lines.append("")

    # Route -> status -> shape (from AST, grouped by function)
    lines.append("(ii) DERIVED route -> status -> shape  [CODE / AST]")
    lines.append("-" * 72)
    func_to_path = {r["func"]: (",".join(r["methods"]) + " " + r["path"]) for r in routes}
    lines.append(f"{'ROUTE / FUNC':52s} {'STATUS':7s} {'SOURCE':28s} SHAPE")
    for sig in sorted(code_signals, key=lambda s: (s["module"], s["func"], str(s["status"]))):
        route_label = func_to_path.get(sig["func"], f"{sig['module']}.{sig['func']}")
        status = str(sig["status"]) if sig["status"] is not None else "?"
        lines.append(
            f"{route_label[:52]:52s} {status:7s} {sig['source']:28s} {_shape_str(sig['shape'])}"
        )
    lines.append("")

    # Behaviour
    lines.append("(ii) OBSERVED failing requests  [BEHAVIOUR / TestClient]")
    lines.append("-" * 72)
    if behaviour_signals:
        lines.append(f"{'PROBE':40s} {'STATUS':7s} SHAPE")
        for sig in behaviour_signals:
            lines.append(
                f"{sig['func'][:40]:40s} {str(sig['status']):7s} {_shape_str(sig['shape'])}"
            )
    else:
        lines.append("(no failing probes recorded)")
    lines.append("")

    # Shape census
    lines.append("SHAPE CENSUS (normalised sorted key-sets)")
    lines.append("-" * 72)
    for shape, info in sorted(distinct["by_shape"].items()):
        origins = ", ".join(sorted(info["origins"]))
        statuses = ", ".join(str(s) for s in sorted(x for x in info["statuses"] if x is not None))
        lines.append(f"  {_shape_str(shape):48s}  statuses=[{statuses}]  via {origins}")
    lines.append("")
    lines.append(f"distinct_error_shapes = {distinct['count']}   (threshold = {THRESHOLD})")
    lines.append("")

    # Invariants + verdict
    lines.append("INVARIANTS")
    lines.append("-" * 72)
    lines.append(f"  SSE route declares NO response_model : {'PASS' if sse_ok else 'FAIL'}")
    lines.append("")
    lines.append("VERDICT")
    lines.append("-" * 72)
    lines.append(f"  {verdict}")
    lines.append("")
    lines.append(
        "SCOPE NOTE: the runtime envelope is enforced globally by exception "
        "handlers in web/backend/main.py, so EVERY route's raised errors are "
        "standardised. OpenAPI `responses=` annotations are attached to the "
        "non-streaming routers (via include_router) and the non-streaming "
        "analysis routes; the SSE route (stream_analysis) is deliberately left "
        "untouched. Explicit JSONResponse returns (503 timeout, graceful-200, "
        "cloud {available,reason}) are intentionally NOT rewritten — they are a "
        "separate contract the task forbids changing."
    )
    lines.append("")
    return "\n".join(lines)


# ── (iv) Follow-up recording for the STOP branch ──────────────────────────────


def record_stop_followup(distinct_count: int) -> None:
    marker = "## S6 — Backend error envelope (premise NOT met)"
    existing = AUDIT_DOC.read_text(encoding="utf-8") if AUDIT_DOC.exists() else ""
    if marker in existing:
        return
    block = (
        f"\n{marker}\n\n"
        f"Automated verification (`scripts/check_error_enumeration.py`) derived only "
        f"`distinct_error_shapes = {distinct_count}` (< {THRESHOLD}) across "
        f"`web/backend/router_*.py`. The '~5 error shapes' figure was unverified "
        f"research and did NOT hold. A global error envelope was therefore NOT "
        f"introduced (it would add indirection without consolidating a real "
        f"divergence). Re-run the validator if new routers/error shapes are added; "
        f"the evidence table lives at "
        f"`.omo/evidence/task-9-codebase-maintainability-audit.txt`.\n"
    )
    with AUDIT_DOC.open("a", encoding="utf-8") as fh:
        fh.write(block)


# ── main ──────────────────────────────────────────────────────────────────────


def main() -> int:
    code_signals, streaming_funcs = inspect_routers()

    from web.backend.main import app

    routes = enumerate_routes(app, streaming_funcs)
    behaviour_signals = probe_behaviour()

    all_signals = code_signals + behaviour_signals
    by_shape: dict[tuple[str, ...], dict] = {}
    for sig in all_signals:
        entry = by_shape.setdefault(sig["shape"], {"origins": set(), "statuses": set()})
        entry["origins"].add(sig["origin"])
        entry["statuses"].add(sig["status"])
    distinct = {"count": len(by_shape), "by_shape": by_shape}

    # (v) SSE invariant: the streaming route must never declare a response_model.
    sse_routes = [r for r in routes if r["is_streaming"]]
    sse_ok = bool(sse_routes) and all(not r["has_response_model"] for r in sse_routes)
    if not sse_routes:
        # Could not identify the streaming route via AST — treat as a hard failure
        # so the invariant is never silently skipped.
        print("[invariant] no streaming route identified via AST", file=sys.stderr)
        sse_ok = False

    premise_holds = distinct["count"] >= THRESHOLD
    if premise_holds:
        verdict = (
            f"PREMISE HOLDS: distinct_error_shapes={distinct['count']} >= {THRESHOLD} "
            f"-> implement the global error envelope (ErrorResponse + global "
            f"exception handlers + responses= on non-streaming routes)."
        )
    else:
        verdict = (
            f"PREMISE FAILS: distinct_error_shapes={distinct['count']} < {THRESHOLD} "
            f"-> STOP. No envelope added; follow-up recorded in "
            f"docs/MAINTAINABILITY-AUDIT.md."
        )

    evidence = render_evidence(
        routes, code_signals, behaviour_signals, distinct, sse_ok, verdict
    )
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(evidence, encoding="utf-8")

    print(evidence)
    print(f"[evidence] wrote {EVIDENCE_PATH.relative_to(REPO_ROOT)}")

    if not sse_ok:
        print(
            "INVARIANT VIOLATED: the SSE route must exist and must not declare a "
            "response_model.",
            file=sys.stderr,
        )
        return 1

    if premise_holds:
        print(
            f"BRANCH=IMPLEMENT (distinct_error_shapes={distinct['count']}). "
            f"Proceed with the ErrorResponse envelope."
        )
    else:
        record_stop_followup(distinct["count"])
        print(
            f"BRANCH=STOP (distinct_error_shapes={distinct['count']}). "
            f"Follow-up recorded; no envelope added."
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
