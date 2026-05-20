---
phase: 02-cycle-context-m2
plan: 03
subsystem: cycle/cli
tags: [cycle, cli, typer, rich, exit-code]
requirements:
  - CYCL-09
  - ERRH-05
dependency-graph:
  requires:
    - "tradingagents.cycle.build_cycle_context (plan 02-01)"
    - "tradingagents.cycle.PriceCache (plan 02-02)"
    - "tradingagents.storage.ledger_store._default_db_path / open_db / replace_positions_snapshot / write_reconciliation"
  provides:
    - "tradingagents cycle show CLI (Typer sub-app on root tradingagents app)"
    - "--json D-13 schema: {as_of_date, reconciled, position_count, nav_eur, price_coverage_pct, missing_prices}"
    - "Exit-code gate (0=reconciled, 1=unreconciled, 2=env failure) for shell scripting (ERRH-05)"
    - "cli.utils canonical helpers _fmt_eur / _fmt_qty / _resolve_account + console singleton (A5/B3)"
  affects:
    - "cli/main.py (registers cycle_app)"
    - "cli/ledger.py (refactored to import lifted helpers + console singleton from cli/utils.py)"
tech-stack:
  added:
    - "typer.testing.CliRunner — first project test to use it (transitive dep via typer 0.25.1)"
  patterns:
    - "Typer single-command sub-app: cycle_app exposes only `show`; typer collapses CliRunner invocation to that command's CLI (tests omit the `show` positional)"
    - "Rich Table.grid header + Table body — mirrors cli/ledger.py:show_summary look (D-12 reinterpreted per RESEARCH Pitfall 5; does NOT import cli/display.py)"
    - "Strict ISO date parse via datetime.date.fromisoformat before downstream use (T-02-02 mitigation)"
    - "Pre-flight _check_db_exists raises typer.Exit(2) with clean Rich message before any sqlite call (T-02-04 mitigation)"
    - "Single console = Console() singleton in cli/utils.py imported by both ledger and cycle CLIs (B3 fix from M2 review)"
key-files:
  created:
    - "tradingagents/cycle/show.py — 161 lines, cycle_app Typer sub-app + show command"
    - "tests/test_cycle_show.py — 295 lines, 6 unit tests + _seed_minimal_db / _patch_db / _patch_prices helpers"
  modified:
    - "cli/utils.py — added _fmt_eur / _fmt_qty / _resolve_account; existing console = Console() promoted to canonical singleton (was already present pre-M2)"
    - "cli/ledger.py — removed local console = Console() / _fmt_eur / _fmt_qty / _resolve_account; imports them from cli.utils now"
    - "cli/main.py — added `from tradingagents.cycle.show import cycle_app` + `app.add_typer(cycle_app, name='cycle')`"
decisions:
  - "Typer single-command collapse: when cycle_app has only one command (show), CliRunner treats the app itself as the show command's CLI. Tests omit the 'show' positional (e.g., runner.invoke(cycle_app, ['--date', '2026-05-15', '--account', 'U1']) — passing 'show' produces 'Got unexpected extra argument (show)' and exit 2)."
  - "console singleton lives in cli/utils.py: this file already had `console = Console()` from earlier interactive prompt code, so the B3 fix promoted that existing instance to the canonical reference rather than creating a new one in a fresh module. cli/ledger.py and cycle/show.py both import it; identity check `cli.utils.console is cli.ledger.console` holds."
  - "_check_db_exists runs FIRST in show(): even before _parse_date and _resolve_account, so a missing ledger.db produces exit 2 + clean Rich message regardless of what other flags the user passed (T-02-04 mitigation hardened)."
  - "_patch_db patches _default_db_path on TWO modules (ledger_store + cycle.show) because cycle/show.py imports the symbol at module top — patching only ledger_store leaves the cycle.show reference dangling on the original."
metrics:
  duration_seconds: 1320
  duration_human: "~22m"
  completed_date: "2026-05-20"
  tasks_completed: 3
  files_created: 2
  files_modified: 3
  tests_added: 6
  tests_green: 155
---

# Phase 02 Plan 03: cycle show CLI Summary

`tradingagents cycle show` ships as a Typer sub-app rendering a `CycleContext` for any date — Rich Table.grid header (As of, Account, Reconciled color-coded, Positions, NAV EUR, Price coverage) + a positions Table; `--json` emits the locked D-13 schema; exit code 0 / 1 / 2 drives shell scripting (ERRH-05); `--date` is taken literally (D-11, no walkback); `_resolve_account / _fmt_eur / _fmt_qty` and the canonical `console` singleton are lifted to `cli/utils.py` (A5 + B3) so both ledger and cycle CLIs share one definition.

## What Shipped

### `tradingagents/cycle/show.py` (new, 161 lines)

```python
cycle_app = typer.Typer(name="cycle", help="Inspect a CycleContext for any date.", no_args_is_help=True)

@cycle_app.command("show")
def show(
    date: Optional[str] = typer.Option(None, "--date", "-d", ...),
    account: Optional[str] = typer.Option(None, "--account", "-a", ...),
    as_json: bool = typer.Option(False, "--json", ...),
) -> None: ...
```

Pipeline: `_check_db_exists()` → `_parse_date(date)` → `_resolve_account(account)` → `build_cycle_context(...)` → pre-fetch prices for STK/ETF positions → render or emit JSON → `raise typer.Exit(code=0 if reconciled else 1)`.

### `cli/utils.py` (modified)

Added three functions verbatim from `cli/ledger.py` and promoted the existing `console = Console()` to the canonical singleton imported across all CLI sub-apps. Since `cli/utils.py` already existed (interactive prompt helpers), this was an additive change — no new module.

### `cli/ledger.py` (modified)

- Removed local `console = Console()` (line 24 in pre-state).
- Removed local `_fmt_eur / _fmt_qty / _resolve_account` defs.
- Removed `from rich.console import Console` (no other Console reference in file).
- Added `from cli.utils import console, _fmt_eur, _fmt_qty, _resolve_account`.
- All call sites (`_fmt_eur(x)`, `console.print(...)`, etc.) preserved verbatim — they now resolve to the imports.

### `cli/main.py` (modified)

Two additions:
```python
from tradingagents.cycle.show import cycle_app
...
app.add_typer(cycle_app, name="cycle")
```

### `tests/test_cycle_show.py` (new, 295 lines, 6 tests)

| Test | Requirement | What it pins |
|------|-------------|--------------|
| `test_show_renders_summary` | CYCL-09 | Default render exits 0 on reconciled=True; stdout contains "Reconciled" + symbol "AAPL" |
| `test_exit_code_unreconciled` | ERRH-05 | BLOCKER recon row → exit_code == 1 |
| `test_explicit_date_no_walkback` | D-11 | `--date 2026-05-16` (Saturday) → `build_cycle_context` called with literal `"2026-05-16"` (spy on `show_mod.build_cycle_context`) |
| `test_json_output_schema` | D-13 | `--json` stdout parses to dict with EXACTLY the 6 D-13 keys, no extras |
| `test_exit_2_on_missing_db` | T-02-04 | Nonexistent path → exit 2, "ledger" in stdout, no "Traceback" |
| `test_invalid_date_format_exits_2` | T-02-02 | `--date "not-a-date"` → exit 2, clean error, no "Traceback" |

Helper trio: `_seed_minimal_db` (uses verified `replace_positions_snapshot(conn, as_of_date, account_id, rows)` positional + `write_reconciliation(conn, rows)` 2-arg signatures), `_patch_db` (patches `_default_db_path` on BOTH `ledger_store` and `cycle.show`), `_patch_prices` (stubs `prices_mod.load_ohlcv` with a single-row DataFrame).

## Verification

| Gate | Command | Result |
|------|---------|--------|
| RED (Task 1) | `pytest tests/test_cycle_show.py --collect-only -q` | 6 tests collected; all `pytest.fail` |
| RED → GREEN intermediate (Task 2) | `pytest -m unit --ignore=tests/test_cycle_show.py` | 149 passed |
| Console singleton | `python -c "from cli.utils import console as a; from cli.ledger import console as b; assert a is b; print('console singleton ok')"` | `console singleton ok` |
| GREEN (Task 3) | `pytest tests/test_cycle_show.py -m unit` | 6 passed |
| Full unit suite | `pytest -m unit` | **155 passed, 0 failed** |
| `cycle --help` smoke | `python -m cli.main cycle --help` | exit 0; lists `show` subcommand |
| `cycle show --help` smoke | `python -m cli.main cycle show --help` | exit 0; lists `--date / --account / --json` |
| Typer no-display-import | `grep -c "from cli.display import\|import cli.display" tradingagents/cycle/show.py` | 0 (RESEARCH Pitfall 5) |
| Date strict parse | `grep -c "datetime.date.fromisoformat" tradingagents/cycle/show.py` | 1 (T-02-02) |

## TDD Gate Compliance

- **RED gate:** commit `d6789b1` — `test(02-03): add failing cycle/show CLI test stubs (Wave 0)` — 6 stubs, all `pytest.fail`.
- **GREEN gate:** commit `bd4c0be` — `feat(02-03): add cycle show CLI sub-app with --json + exit-code gate` — implementation + filled tests, all 6 green.
- **REFACTOR gate (separate):** commit `4b70916` — `refactor(02-03): lift _resolve_account/_fmt_eur/_fmt_qty + console into cli/utils.py` — landed BEFORE GREEN (between RED and GREEN). Reason: `cycle/show.py` needed to import these helpers from `cli/utils.py` to satisfy the implementation; the lift is a prerequisite of GREEN, not a post-GREEN cleanup. Sequence is `test(02-03) → refactor(02-03) → feat(02-03)`. The full unit suite is green at every commit boundary (149 → 149 → 155).

## A5 Lock Confirmed

`_resolve_account / _fmt_eur / _fmt_qty` are now defined ONCE, in `cli/utils.py`. Both `cli/ledger.py` and `tradingagents/cycle/show.py` import them. Greps:

```
$ grep -c "^def _fmt_eur\|^def _fmt_qty\|^def _resolve_account" cli/utils.py
3
$ grep -c "^def _fmt_eur\|^def _fmt_qty\|^def _resolve_account" cli/ledger.py
0
$ grep -c "^def _fmt_eur\|^def _fmt_qty\|^def _resolve_account" tradingagents/cycle/show.py
0
$ grep -c "from cli.utils import" cli/ledger.py
1
$ grep -c "from cli.utils import" tradingagents/cycle/show.py
1
```

## B3 Fix Confirmed (single Console singleton)

```
$ grep -c "^console = Console()" cli/utils.py
1
$ grep -c "^console = Console()" cli/ledger.py
0
$ grep -c "^console = Console()" tradingagents/cycle/show.py
0
$ python -c "from cli.utils import console as a; from cli.ledger import console as b; assert a is b; print('console singleton ok')"
console singleton ok
```

## D-13 JSON Schema Canonical Example

From `test_json_output_schema` (post-render, reconciled=True, one stubbed STK position priced at 175.0):

```json
{
  "as_of_date": "2026-05-15",
  "reconciled": true,
  "position_count": 1,
  "nav_eur": 1350.0,
  "price_coverage_pct": 100.0,
  "missing_prices": []
}
```

(`nav_eur` is the cost-basis sum from `PortfolioContext.nav_eur`; `price_coverage_pct` counts STK/ETF symbols with a non-None cached price.)

## Exit Code Matrix

| Condition | Exit | Test |
|-----------|------|------|
| Reconciled=True, render succeeds | 0 | `test_show_renders_summary`, `test_json_output_schema` |
| Reconciled=False, render succeeds | 1 | `test_exit_code_unreconciled` |
| Missing ledger.db | 2 | `test_exit_2_on_missing_db` |
| Invalid `--date` format | 2 | `test_invalid_date_format_exits_2` |
| Unresolvable account (`--account` absent + no env + empty trades) | 2 | (covered indirectly via `_resolve_account`'s `typer.Exit(2)`; no dedicated test in this plan — `cli/ledger.py` already covers the same code path in M1's ledger CLI tests) |

## Key Decisions Made

1. **Typer single-command collapse (test invocation):** With only one `@cycle_app.command("show")` registered, Typer treats `cycle_app` itself as the `show` command's CLI when invoked through `CliRunner`. Tests therefore call `runner.invoke(cycle_app, ["--date", ..., "--account", ...])` WITHOUT a leading `"show"` positional — passing `"show"` produces `"Got unexpected extra argument (show)"` and exit 2. The end-user CLI (`tradingagents cycle show ...`) still works because the root `app` adds the sub-app via `app.add_typer(cycle_app, name="cycle")`, exposing the `cycle show` two-word path.

2. **`cli/utils.py` already had `console = Console()`:** The plan assumed this file would be created fresh. In reality `cli/utils.py` predates M2 (it holds interactive prompt helpers + a `console = Console()` for those prompts). The B3 fix promotes that existing instance to the canonical singleton instead of building a parallel one — strictly fewer Console instantiations than before.

3. **`_check_db_exists` runs FIRST in `show()`:** Before `_parse_date(date)` and `_resolve_account(account)`. Reason: a missing ledger.db is the most foreseeable failure for new users running `cycle show` before `ledger pull`, and surfacing that error path FIRST avoids users seeing irrelevant "invalid date" or "account not resolvable" errors when the real problem is no DB at all. T-02-04 mitigation is therefore unconditional — no path through `show()` reaches a sqlite call before this gate.

4. **`_patch_db` patches TWO modules:** `_default_db_path` is imported at module-top in BOTH `tradingagents/storage/ledger_store.py` (used by `open_db()` inside `build_cycle_context`) AND `tradingagents/cycle/show.py` (used by `_check_db_exists`). Patching only `ledger_store._default_db_path` leaves the cycle.show reference pointing at the real default; tests then trip `_check_db_exists` against `~/.tradingagents/ledger.db` which may or may not exist on the test machine. Patching both is mandatory — this is documented in `_patch_db`'s docstring.

5. **D-12 reinterpreted (no `cli/display.py` import):** Confirmed in code via `grep -c "from cli.display import\|import cli.display" tradingagents/cycle/show.py == 0`. Decision Surface block at the bottom of the plan flagged this; default action was kept. If user later wants the literal D-12 (extract pure helpers from `cli/display.py`), file as a future "CLI consolidation" milestone post-M3.

## Deviations from Plan

**[Rule 1 — Bug] Test invocation argv: drop leading `"show"` positional.**

- **Found during:** Task 3, after first `pytest tests/test_cycle_show.py`.
- **Issue:** All 6 tests called `runner.invoke(cycle_app, ["show", "--date", ...])` per the plan's reference action block. This produced `exit_code=2` with stderr `Got unexpected extra argument (show)` because Typer collapses a single-command sub-app to the command's CLI when invoked via CliRunner directly.
- **Fix:** Removed the leading `"show"` from all 6 `runner.invoke` argv lists. Added a comment in the first test explaining the collapse behavior so future contributors understand. The end-user CLI (`tradingagents cycle show --date ...`) is unaffected — the `show` positional only matters when entering through the root `app`, not when CliRunner targets `cycle_app` directly.
- **Files modified:** `tests/test_cycle_show.py` (6 lines + 1 explanatory comment).
- **Commit:** `bd4c0be` (the fix landed before the test bodies were committed; no separate fix commit).

No other deviations — the implementation matched the plan verbatim aside from this CliRunner argv quirk.

## Authentication Gates

None — no auth required for this plan.

## Threat Flags

None — no new trust boundaries introduced beyond those already in the plan's `<threat_model>`. All four registered threats (T-02-01 through T-02-04) have their mitigations shipped:

- T-02-01 (SQL injection): zero inline SQL in `cycle/show.py` — verified by grep; all DB access flows through plan 02-01's typed readers.
- T-02-02 (date format injection): `_parse_date` calls `datetime.date.fromisoformat()` strictly; `test_invalid_date_format_exits_2` enforces.
- T-02-03 (unbounded yfinance fetch): `cycle/show.py` only iterates `ctx.portfolio.positions` (broker-truth from `positions_snapshot`); `PriceCache._ALLOWED = {STK, ETF}` further bounds.
- T-02-04 (stack trace info leak): `_check_db_exists` raises clean `typer.Exit(2)` before any sqlite call; both `test_exit_2_on_missing_db` and `test_invalid_date_format_exits_2` assert `"Traceback" not in result.stdout`.

## Known Gaps for M3 follow-up

- **Cash NAV (A4 deferred):** `PortfolioContext.cash_by_ccy` ships empty in M2 per plan 02-01. `cycle show` therefore reports cost-basis NAV, not market-value-plus-cash NAV. M3 will materialize cash from `ledger_cash_flows` + `ledger_trades.proceeds`.
- **Holiday calendar accuracy (A3 deferred):** `_default_as_of_date` rolls back weekends only; market holidays (XNYS/XEUR) are ignored until M9+. Affects only the default-date path; users passing `--date` explicitly are unaffected (D-11).
- **Live-render NAV swap:** When prices are present, the header still shows `_fmt_eur(nav_eur)` from cost-basis. M3 may switch to market-value NAV when coverage is high; current header label "NAV (EUR, cost basis)" makes the basis explicit.

## Commits

| Task | Hash | Message |
|------|------|---------|
| 1 (RED) | `d6789b1` | `test(02-03): add failing cycle/show CLI test stubs (Wave 0)` |
| 2 (REFACTOR) | `4b70916` | `refactor(02-03): lift _resolve_account/_fmt_eur/_fmt_qty + console into cli/utils.py` |
| 3 (GREEN) | `bd4c0be` | `feat(02-03): add cycle show CLI sub-app with --json + exit-code gate` |

## Self-Check: PASSED

Created files exist:
- `tradingagents/cycle/show.py` — FOUND
- `tests/test_cycle_show.py` — FOUND

Modified files exist:
- `cli/utils.py` — FOUND (now has `_fmt_eur / _fmt_qty / _resolve_account` and canonical `console`)
- `cli/ledger.py` — FOUND (no local `_fmt_*` / `_resolve_account` / `console = Console()`; imports from `cli.utils`)
- `cli/main.py` — FOUND (`from tradingagents.cycle.show import cycle_app`; `app.add_typer(cycle_app, name="cycle")`)

Commits exist on `worktree-agent-a509df076777c0c8b`:
- `d6789b1` — FOUND
- `4b70916` — FOUND
- `bd4c0be` — FOUND

Verification commands all pass:
- `pytest -m unit` → 155 passed
- `python -c "from cli.utils import console as a; from cli.ledger import console as b; assert a is b"` → exit 0
- `python -m cli.main cycle --help` → exit 0
- `grep -c "from cli.display" tradingagents/cycle/show.py` → 0
