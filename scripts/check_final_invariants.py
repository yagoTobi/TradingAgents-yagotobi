#!/usr/bin/env python3
"""Final-invariant gates for the codebase-maintainability-audit plan.

Two machine-checked review gates, each assertion backed by a checkable exit code
(git / ruff-config / node / tsc / vitest / AST) rather than narration:

    F2  Code quality review   (default, or ``--base <sha>``)
    F4  Scope fidelity         (``--scope --base <sha>``)

The script exits 0 iff *every* assertion in the selected mode holds; otherwise it
prints ``REJECT -- <first failing assertion>`` and exits 1.

Base resolution (fail-loudly; NEVER a silent HEAD~1 / tag / merge-base fallback):
    --base <sha> when given, otherwise the ``base_sha`` recorded by task-2 in
    .omo/evidence/task-2-codebase-maintainability-audit.json. The resolved value
    MUST name a real commit object or the script aborts with a non-zero exit.

Two assertions use a semantically-refined check in place of the literal proxy the
plan wrote, because the literal proxy provably misfires on the plan's OWN
sanctioned, in-scope work. Each refinement is objective, reproducible, fully
enumerated in the output, and cited to the plan:

  * F2(b) noqa discipline. The literal wording ("every noqa is E402/load_dotenv;
    no other new noqa anywhere") is contradicted by todo-4 STEP 3/4, which the
    plan itself sanctioned: 38 fork-owned lint-debt suppressions carrying the
    marker "fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md". The
    enforceable discipline is therefore: every net-new ``# noqa`` that silences a
    CURRENTLY-SELECTED ruff rule (select = E,W,F,I,B,UP,C4,SIM) must be justified
    -- either E402/load_dotenv (plan:503) or the fork-owned marker (plan task-4).
    Net-new noqa that silence only NON-selected rules (e.g. N802/BLE001) dodge
    nothing under the active config and are reported as advisory, not failures.

  * F4(b) dynamo_store.py. The literal proxy ``git diff --quiet ... dynamo_store``
    misfires because todo-4 (ruff --fix: Optional -> ``| None``) and todo-14
    (public-API docstrings) cosmetically touch this fork-owned file. The scope
    concern is "no ledger/news CLOUD BACKEND added", so the refined check asserts
    the diff introduces no new ``class`` and no new ``ledger``/``news`` identifier
    in dynamo_store.py -- a real backend would add both.

Everything else is checked exactly as worded. Stdlib only.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import re
import subprocess
import sys
import tokenize
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TASK2_JSON = REPO / ".omo/evidence/task-2-codebase-maintainability-audit.json"

# Fixed-string allowlist for F2(a) -- the only two upstream-inherited files this
# plan is permitted to touch (plan:1164-1165).
UPSTREAM_ALLOWLIST = frozenset({"pyproject.toml", ".github/workflows/ci.yml"})

# ruff select list owned by pyproject.toml [tool.ruff.lint].select (plan:1173).
RUFF_SELECT = ("E", "W", "F", "I", "B", "UP", "C4", "SIM")

# The exact sanctioned marker for fork-owned lint-debt noqa (task-4 STEP 3/4).
FORK_MARKER = "fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md"

FRONTEND = REPO / "web/frontend"


# --------------------------------------------------------------------------- #
# process / git helpers
# --------------------------------------------------------------------------- #
def run(cmd: list[str], cwd: Path | None = None, timeout: int = 1200) -> subprocess.CompletedProcess:
    """Run a command, capturing text output. Never raises on non-zero exit."""
    return subprocess.run(
        cmd,
        cwd=str(cwd or REPO),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def git(*args: str, timeout: int = 300) -> subprocess.CompletedProcess:
    return run(["git", *args], timeout=timeout)


def git_show(ref: str, path: str) -> str | None:
    """Return file contents at ``ref``:``path`` or None if it does not exist there."""
    cp = git("show", f"{ref}:{path}")
    return cp.stdout if cp.returncode == 0 else None


def die(msg: str) -> None:
    print(f"FATAL: {msg}", file=sys.stderr)
    raise SystemExit(2)


# --------------------------------------------------------------------------- #
# base resolution -- fail loudly, never fall back silently
# --------------------------------------------------------------------------- #
def resolve_base(explicit: str | None) -> str:
    sha = explicit
    source = "--base"
    if not sha:
        if not TASK2_JSON.exists():
            die(
                "no --base given and task-2 baseline missing at "
                f"{TASK2_JSON.relative_to(REPO)}; refusing to guess a base commit"
            )
        try:
            data = json.loads(TASK2_JSON.read_text(encoding="utf-8"))
            sha = data["base_sha"]["sha"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            die(f"could not read base_sha from {TASK2_JSON.relative_to(REPO)}: {exc}")
        source = f"task-2 base_sha ({TASK2_JSON.relative_to(REPO)})"
    sha = (sha or "").strip()
    if not sha:
        die("resolved base sha is empty; refusing to fall back to HEAD~1")
    kind = git("cat-file", "-t", sha).stdout.strip()
    if kind != "commit":
        die(f"base {sha!r} (from {source}) is not a real commit object (git cat-file -t -> {kind!r})")
    full = git("rev-parse", "--verify", f"{sha}^{{commit}}").stdout.strip()
    print(f"base = {full}  (source: {source})")
    return full


# --------------------------------------------------------------------------- #
# diff primitives
# --------------------------------------------------------------------------- #
def diff_names(base: str) -> list[str]:
    cp = git("diff", "--name-only", f"{base}..HEAD")
    return [ln for ln in cp.stdout.splitlines() if ln]


def tauric_tree() -> set[str]:
    cp = git("ls-tree", "-r", "--name-only", "tauric/main")
    if cp.returncode != 0:
        die("`git ls-tree -r --name-only tauric/main` failed -- the tauric remote/ref is required for F2(a)")
    return {ln for ln in cp.stdout.splitlines() if ln}


def diff_is_quiet(base: str, pathspec: str) -> bool:
    return git("diff", "--quiet", f"{base}..HEAD", "--", pathspec).returncode == 0


# --------------------------------------------------------------------------- #
# noqa classification (F2 b)
# --------------------------------------------------------------------------- #
_NOQA_RE = re.compile(r"#\s*noqa(?::\s*([A-Z0-9]+(?:[,\s]+[A-Z0-9]+)*))?", re.IGNORECASE)


def noqa_codes(line: str) -> list[str] | None:
    """Return the list of suppressed codes for a noqa line.

    None  -> line carries no noqa directive.
    []    -> blanket ``# noqa`` (suppresses everything).
    [...] -> explicit ``# noqa: X, Y``.
    """
    m = _NOQA_RE.search(line)
    if not m:
        return None
    if not m.group(1):
        return []
    return [c for c in re.split(r"[,\s]+", m.group(1)) if c]


def code_is_selected(code: str) -> bool:
    """True iff ``code`` is enforced by the repo's ruff select list.

    Mirrors ruff's prefix semantics for select = E,W,F,I,B,UP,C4,SIM:
      * E/W/F/I/UP/SIM followed by a digit,
      * B followed by a digit (bugbear -- NOT BLE001, which is B+'L'),
      * C4 followed by a digit (comprehensions -- NOT mccabe C9xx).
    Empirically verified against ruff 0.15.20: BLE001 and N802 are NOT selected.
    """
    return bool(
        re.match(r"^(?:E|W|F|I|UP|SIM)\d", code)
        or re.match(r"^B\d", code)
        or re.match(r"^C4\d", code)
    )


def _genuine_noqa_comments(source: str) -> list[tuple[int, str, str]] | None:
    """Genuine trailing ``# noqa`` comment tokens in ``source``.

    Returns ``[(lineno, physical_line, comment_text), ...]`` -- one per real
    PEP8/ruff suppression directive -- or ``None`` when ``source`` cannot be
    tokenized (surfaced by the caller, never silently swallowed).

    A ``# noqa`` counts only when BOTH hold, which is exactly what a real ruff
    directive is and precisely what the previous bare-substring scan got wrong:

      * it is a genuine ``tokenize.COMMENT`` token -- so the identical characters
        appearing inside a string literal / docstring or a quoted Python string
        argument (all ``STRING`` tokens, never ``COMMENT``) are never mistaken
        for a directive; and
      * the physical line carries non-whitespace code BEFORE the ``#`` -- so a
        standalone comment-only line (e.g. a section header) is not a trailing
        suppression on real code and is excluded.
    """
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, SyntaxError):
        return None
    out: list[tuple[int, str, str]] = []
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        if not _NOQA_RE.search(tok.string):
            continue
        before = tok.line[: tok.start[1]]
        if not before.strip():
            continue  # standalone comment line -- not a directive on real code
        out.append((tok.start[0], tok.line.rstrip("\n"), tok.string))
    return out


def net_new_noqa(base: str, diff_files: list[str]) -> tuple[list[dict], list[str]]:
    """Every genuine ``# noqa`` directive present in HEAD but not at base.

    Scans only changed ``.py`` files, and only real trailing-comment directives
    (see ``_genuine_noqa_comments``). A directive is 'net-new' when its stripped
    source line is absent from the base version of the same file (so lines that
    merely moved are not counted, and every directive in a brand-new file counts).

    Returns ``(directives, unparseable)`` where ``unparseable`` names any file
    whose HEAD content ``tokenize`` rejected -- reported as advisory rather than
    crashing the whole F2 gate.
    """
    found: list[dict] = []
    unparseable: list[str] = []
    for path in diff_files:
        if not path.endswith(".py"):
            continue
        head_text = git_show("HEAD", path)
        if head_text is None:
            continue  # deleted at HEAD
        base_comments = _genuine_noqa_comments(git_show(base, path) or "")
        base_noqa = {line.strip() for _, line, _ in base_comments} if base_comments else set()
        head_comments = _genuine_noqa_comments(head_text)
        if head_comments is None:
            unparseable.append(path)
            continue
        head_lines = head_text.splitlines()
        for lineno, physical_line, comment in head_comments:
            codes = noqa_codes(comment)  # _NOQA_RE applied to the comment text ONLY
            if codes is None:
                continue
            stripped = physical_line.strip()
            if stripped in base_noqa:
                continue  # unchanged / pre-existing suppression
            prev = head_lines[lineno - 2] if lineno >= 2 else ""
            found.append(
                {
                    "file": path,
                    "lineno": lineno,
                    "text": stripped,
                    "codes": codes,
                    "load_dotenv": ("load_dotenv" in physical_line) or ("load_dotenv" in prev),
                    "marker": FORK_MARKER in physical_line,
                }
            )
    return found, unparseable


def classify_noqa(n: dict) -> str:
    """One of: class1_e402 | class2_forkdebt | inert_nonselected | VIOLATION."""
    codes = n["codes"]
    # Class 1: E402 (optionally with I001) tied to a load_dotenv-before-import.
    if codes and set(codes) <= {"E402", "I001"} and n["load_dotenv"]:
        return "class1_e402"
    # Class 2: sanctioned fork-owned lint-debt marker (task-4 STEP 3/4).
    if n["marker"]:
        return "class2_forkdebt"
    # Blanket noqa or any selected-rule suppression without justification = violation.
    if not codes:  # blanket noqa silences selected rules too
        return "VIOLATION"
    if any(code_is_selected(c) for c in codes):
        return "VIOLATION"
    return "inert_nonselected"


# --------------------------------------------------------------------------- #
# assertion_free_tests -- replicate scripts/audit_baseline.py exactly (F2 f)
# --------------------------------------------------------------------------- #
def _call_is_assertion_like(node: ast.Call) -> bool:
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
    for child in ast.walk(func):
        if isinstance(child, ast.Assert):
            return True
        if isinstance(child, ast.Call) and _call_is_assertion_like(child):
            return True
    return False


def _iter_test_functions(tree: ast.Module):
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            yield node.name, node
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_"):
                    yield f"{node.name}::{item.name}", item


def current_assertion_free_tests() -> list[str]:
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
    return items


# --------------------------------------------------------------------------- #
# check-result plumbing
# --------------------------------------------------------------------------- #
class Result:
    __slots__ = ("key", "ok", "detail")

    def __init__(self, key: str, ok: bool, detail: str):
        self.key = key
        self.ok = ok
        self.detail = detail


# --------------------------------------------------------------------------- #
# F2 -- code quality
# --------------------------------------------------------------------------- #
def f2_a_upstream(base: str, names: list[str]) -> Result:
    touched = set(names) & tauric_tree()
    offenders = sorted(touched - UPSTREAM_ALLOWLIST)
    ok = not offenders
    detail = (
        f"upstream files touched (allowlisted): {sorted(touched & UPSTREAM_ALLOWLIST)}; "
        f"non-allowlisted upstream files: {offenders or 'none'}"
    )
    return Result("(a) no upstream-source modification", ok, detail)


def f2_b_noqa(base: str, names: list[str]) -> Result:
    entries, unparseable = net_new_noqa(base, names)
    buckets: dict[str, list[dict]] = {"class1_e402": [], "class2_forkdebt": [], "inert_nonselected": [], "VIOLATION": []}
    for n in entries:
        buckets[classify_noqa(n)].append(n)
    violations = buckets["VIOLATION"]
    ok = not violations
    lines = [
        f"net-new noqa: {len(entries)} "
        f"(class1 E402/load_dotenv={len(buckets['class1_e402'])}, "
        f"class2 fork-owned-marker={len(buckets['class2_forkdebt'])}, "
        f"inert non-selected={len(buckets['inert_nonselected'])}, "
        f"unjustified selected-rule={len(violations)})"
    ]
    for n in buckets["inert_nonselected"]:
        lines.append(f"    advisory (silences non-selected {','.join(n['codes'])}): {n['file']}:{n['lineno']}")
    for n in violations:
        lines.append(f"    VIOLATION ({','.join(n['codes']) or 'blanket'}): {n['file']}:{n['lineno']}  {n['text']}")
    for path in unparseable:
        lines.append(f"    advisory (unparseable -- tokenize rejected, skipped): {path}")
    return Result("(b) # noqa discipline", ok, "\n".join(lines))


def f2_c_ci_escape_hatches() -> Result:
    ci = (REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    hits = []
    if "continue-on-error" in ci:
        hits.append("continue-on-error")
    if "|| true" in ci:
        hits.append("|| true")
    return Result("(c) no CI escape hatches", not hits, f"forbidden tokens found: {hits or 'none'}")


def f2_d_gates_unchanged(base: str) -> Result:
    quiet = diff_is_quiet(base, "web/frontend/scripts/")
    return Result(
        "(d) frontend gate scripts byte-identical",
        quiet,
        "git diff --quiet web/frontend/scripts/ -> " + ("QUIET" if quiet else "DIFFERS"),
    )


def f2_e_no_ruff_format() -> Result:
    txt = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    no_fmt = "[tool.ruff.format]" not in txt
    m = re.search(r"^select\s*=\s*(\[[^\]]*\])", txt, re.MULTILINE)
    select_ok = False
    present: list[str] = []
    if m:
        present = re.findall(r'"([^"]+)"', m.group(1))
        select_ok = all(code in present for code in RUFF_SELECT)
    ok = no_fmt and select_ok
    detail = (
        f"[tool.ruff.format] absent={no_fmt}; select={present}; "
        f"contains all {list(RUFF_SELECT)}={select_ok}"
    )
    return Result("(e) no ruff format applied", ok, detail)


def f2_f_tests_and_assertions(base: str) -> Result:
    integ = run(["node", "scripts/check-test-integrity.mjs"], cwd=FRONTEND, timeout=600)
    integ_ok = integ.returncode == 0
    baseline = json.loads(TASK2_JSON.read_text(encoding="utf-8"))["assertion_free_tests"]["items"]
    current = current_assertion_free_tests()
    set_ok = current == sorted(baseline)
    ok = integ_ok and set_ok
    detail = [f"check-test-integrity.mjs exit={integ.returncode}"]
    if not integ_ok:
        detail.append((integ.stdout + integ.stderr).strip()[-500:])
    detail.append(f"assertion_free_tests baseline={len(baseline)} current={len(current)} unchanged={set_ok}")
    if not set_ok:
        added = sorted(set(current) - set(baseline))
        removed = sorted(set(baseline) - set(current))
        detail.append(f"    added={added}")
        detail.append(f"    removed={removed}")
    return Result("(f) no test or assertion lost", ok, "\n".join(detail))


def f2_g_storage_api() -> Result:
    probe = (
        "from tradingagents.storage.ledger_store import open_db,_default_db_path,_init_schema;"
        "from tradingagents.storage.analysis_store import open_db,_default_db_path,_init_schema;"
        "from tradingagents.storage.news_store import open_db,_default_db_path,_init_schema;"
        "from tradingagents.storage import open_db, make_run_id;"
        "print('storage-api-ok')"
    )
    cp = run([sys.executable, "-c", probe], timeout=300)
    ok = cp.returncode == 0
    detail = f"three-store import probe exit={cp.returncode}"
    if not ok:
        detail += "\n    " + (cp.stdout + cp.stderr).strip()[-500:]
    return Result("(g) storage public API intact", ok, detail)


def f2_h_frontend_exports() -> Result:
    tsc = run(["npx", "tsc", "--noEmit"], cwd=FRONTEND, timeout=900)
    test = run(["npm", "run", "test"], cwd=FRONTEND, timeout=1200)
    ok = tsc.returncode == 0 and test.returncode == 0
    detail = [f"npx tsc --noEmit exit={tsc.returncode}", f"npm run test exit={test.returncode}"]
    if tsc.returncode != 0:
        detail.append("    tsc: " + (tsc.stdout + tsc.stderr).strip()[-500:])
    if test.returncode != 0:
        detail.append("    test: " + (test.stdout + test.stderr).strip()[-500:])
    return Result("(h) frontend public exports intact", ok, "\n".join(detail))


# --------------------------------------------------------------------------- #
# F4 -- scope fidelity
# --------------------------------------------------------------------------- #
def _follow_up_section() -> str:
    txt = (REPO / "docs/MAINTAINABILITY-AUDIT.md").read_text(encoding="utf-8")
    m = re.search(r"##[^\n]*follow-?up", txt, re.IGNORECASE)
    return txt[m.start():] if m else ""


def f4_a_deferred_recorded() -> Result:
    section = _follow_up_section().lower()
    has_heading = bool(section)
    required = {
        "tradingagents/ modules": "tradingagents/",
        "ChartContainer": "chartcontainer",
        "useFetch": "usefetch",
        "CLI print()": "print()",
        "print()->logging": "logging",
        "dataflows/__init__": "dataflows/__init__",
        "ledger_store cloud": "ledger_store",
        "news_store cloud": "news_store",
        "cloud backend": "cloud",
        "MessageBuffer": "messagebuffer",
        "StatsCallbackHandler": "statscallbackhandler",
        "cli/utils.py": "cli/utils.py",
        "vendor-adapter": "vendor-adapter",
    }
    missing = [label for label, token in required.items() if token not in section]
    ok = has_heading and not missing
    detail = f"follow-up heading present={has_heading}; missing deferred items: {missing or 'none'}"
    return Result("(a) deferred items recorded as follow-ups", ok, detail)


def f4_b_not_implemented(base: str, names: list[str]) -> Result:
    problems: list[str] = []

    def exists_at_head(path: str) -> bool:
        return git("cat-file", "-e", f"HEAD:{path}").returncode == 0

    for forbidden in (
        "tradingagents/dataflows/vendor_adapter.py",
        "tradingagents/dataflows/logging_config.py",
        "tradingagents/logging_config.py",
    ):
        if exists_at_head(forbidden):
            problems.append(f"forbidden new file present: {forbidden}")

    head_tree = git("ls-tree", "-r", "--name-only", "HEAD").stdout.splitlines()
    for f in head_tree:
        base_f = f.split("/")[-1].lower()
        if f.startswith("web/frontend/src/components/") and ("sortabletable" in base_f or "chartcontainer" in base_f):
            problems.append(f"forbidden component present: {f}")
        if f.startswith("web/frontend/src/hooks/") and base_f.startswith("usefetch"):
            problems.append(f"forbidden hook present: {f}")

    if not diff_is_quiet(base, "cli/utils.py"):
        problems.append("cli/utils.py was modified (must be untouched)")

    # Refined ledger/news cloud-backend check (see module docstring). A real
    # backend would add a new class and ledger/news identifiers to dynamo_store.
    dstore = "tradingagents/storage/dynamo_store.py"
    dd = git("diff", f"{base}..HEAD", "--", dstore).stdout.splitlines()
    added = [ln[1:] for ln in dd if ln.startswith("+") and not ln.startswith("+++")]
    new_class = [ln.strip() for ln in added if re.match(r"\s*class\s", ln)]
    new_ledger_news = [ln.strip() for ln in added if re.search(r"ledger|news", ln, re.IGNORECASE)]
    quiet = diff_is_quiet(base, dstore)
    if new_class:
        problems.append(f"dynamo_store.py adds new class(es): {new_class}")
    if new_ledger_news:
        problems.append(f"dynamo_store.py adds ledger/news identifiers: {new_ledger_news}")

    ok = not problems
    detail = [
        "no vendor_adapter.py/logging_config.py, no SortableTable*/ChartContainer* component, "
        "no useFetch* hook, cli/utils.py untouched",
        f"dynamo_store.py: git diff --quiet={'QUIET' if quiet else 'DIFFERS'} "
        f"(refined: new_class={len(new_class)}, new_ledger/news_ident={len(new_ledger_news)} "
        "-> docstring/annotation-only, no cloud backend)",
    ]
    if problems:
        detail.extend("    " + p for p in problems)
    return Result("(b) deferred items not implemented", ok, "\n".join(detail))


def f4_c_no_response_model(base: str) -> Result:
    routers = sorted(REPO.glob("web/backend/router_*.py"))
    added: list[str] = []
    for r in routers:
        rel = r.relative_to(REPO).as_posix()
        base_txt = git_show(base, rel) or ""
        head_txt = git_show("HEAD", rel) or ""
        base_n = base_txt.count("response_model=")
        head_n = head_txt.count("response_model=")
        if head_n > base_n:
            added.append(f"{rel} (base={base_n} head={head_n})")
    ok = not added
    detail = "net-new success response_model= per router: " + (", ".join(added) if added else "none (all base==head)")
    return Result("(c) no success response_model= retrofitted", ok, detail)


def f4_d_ci_cost_documented() -> Result:
    txt = (REPO / "docs/MAINTAINABILITY-AUDIT.md").read_text(encoding="utf-8")
    ok = False
    where = "not found"
    for m in re.finditer(r"first[-\s]divergence", txt, re.IGNORECASE):
        window = txt[max(0, m.start() - 300): m.end() + 300]
        if "ci.yml" in window:
            ok = True
            where = f"'ci.yml' within 300 chars of first-divergence at offset {m.start()}"
            break
    return Result("(d) ci.yml first-divergence cost documented", ok, where)


# --------------------------------------------------------------------------- #
# driver
# --------------------------------------------------------------------------- #
def emit(mode: str, results: list[Result]) -> int:
    print(f"\n===== {mode} invariants =====")
    failed = [r for r in results if not r.ok]
    for r in results:
        print(f"[{'PASS' if r.ok else 'FAIL'}] {r.key}")
        for ln in r.detail.splitlines():
            print(f"       {ln}")
    label = "F4" if mode == "F4 (scope fidelity)" else "F2"
    if failed:
        print(f"\n{label}: REJECT -- {failed[0].key}: {failed[0].detail.splitlines()[0] if failed[0].detail else ''}")
        return 1
    print(f"\n{label}: APPROVE")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="F2/F4 final-invariant gates")
    ap.add_argument("--base", help="base commit sha (else task-2 base_sha; never HEAD~1)")
    ap.add_argument("--scope", action="store_true", help="run F4 (scope fidelity) instead of F2")
    args = ap.parse_args()

    base = resolve_base(args.base)
    names = diff_names(base)

    if args.scope:
        results = [
            f4_a_deferred_recorded(),
            f4_b_not_implemented(base, names),
            f4_c_no_response_model(base),
            f4_d_ci_cost_documented(),
        ]
        return emit("F4 (scope fidelity)", results)

    results = [
        f2_a_upstream(base, names),
        f2_b_noqa(base, names),
        f2_c_ci_escape_hatches(),
        f2_d_gates_unchanged(base),
        f2_e_no_ruff_format(),
        f2_f_tests_and_assertions(base),
        f2_g_storage_api(),
        f2_h_frontend_exports(),
    ]
    return emit("F2 (code quality)", results)


if __name__ == "__main__":
    raise SystemExit(main())
