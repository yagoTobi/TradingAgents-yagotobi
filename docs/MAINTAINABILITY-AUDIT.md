# Maintainability Audit — TradingAgents-yagotobi

**Date:** 2026-08-06
**Scope:** Full codebase — `tradingagents/`, `web/`, `cli/`, `tests/`, `infra/`, `scripts/`
**Method:** Fork-zoned analysis. Every finding is cited `path:line`, measured not estimated.
**Governing constraint:** This repo is a fork of `tauric/TradingAgents`. Resync is a live, recurring
activity (`.omo/plans/resync-v031.md`, branches `resync/v0.3.0`, `resync/v0.3.1`). Every
recommendation is zoned by ownership before severity is assigned.

---

## Subsystem Sizing

Measured via the pure-LOC counter (mirroring `web/frontend/scripts/check-uniformity.mjs:47-60`,
never `wc -l`). Comment lines and blank lines are excluded from pure-LOC figures.

| Zone | Files | LOC (pure) | Notes |
|---|---|---|---|
| `web/` (frontend 141 TS + backend) | 142 | 20,537 | Largest subsystem; entirely ungated in CI |
| `tradingagents/` | 112 | 18,811 | Core agent pipeline; mixed fork/upstream ownership |
| `tests/` | 99 | 17,594 | Mixed ownership: 53 upstream files, 46 fork-owned |
| `cli/` | 14 | 3,000 | Split ownership: 6 upstream modules, 8 fork-owned |
| `infra/` (CDK, excl. `node_modules`) | 6 | 529 | Fork-owned |
| `scripts/` | 2 | 393 | Fork-owned |

**Total tracked:** ~60,864 pure LOC across 375 files.

---

## Fork-Ownership Zoning

### Why this governs every other priority

This repo resyncs from `tauric/TradingAgents` on a recurring schedule. Editing an upstream-inherited
file creates a merge conflict on every future resync. The resync plan's own guardrail states:
"NO edits to fork-only subsystems except where the merge strictly requires."

Ownership is computed at runtime via `comm -13` against `git ls-tree tauric/main`. The precise split
(Python files, excluding `tests/`):

- **Upstream-inherited (81 files):** `tradingagents/agents/` (27), `tradingagents/dataflows/` (20),
  `tradingagents/llm_clients/` (12), `tradingagents/graph/` (9), `default_config.py`,
  `reporting.py`, `main.py`, `cli/{utils,stats_handler,models,main,config,announcements}.py`
- **Fork-owned (71 files + all 141 frontend TS):** `web/backend/` (21),
  `tradingagents/storage/` (18), `tradingagents/dataflows/` fork-added vendors (15),
  `tradingagents/cycle/` (6), `cli/{runner,reports,prompts,messages,ledger,display,buffer}.py`,
  all of `web/frontend/`, `infra/`
- Of the 81 upstream files, **65 are pristine** (zero local modifications) — maximum conflict risk.
  Only 16 are already modified.

This zoning changes every priority ranking. `cli/utils.py` (738 LOC, the obvious grab-bag) is
**upstream** — splitting it costs a merge conflict on every resync. `cli/ledger.py` (669 LOC) is
**fork-owned** — free to refactor at any time.

### The two config-file exceptions

`pyproject.toml` and `.github/workflows/ci.yml` are themselves upstream-inherited files. The
absolute "zero upstream files" invariant would make CI improvements literally impossible. These two
are allowlisted as accepted resync conflict points. `.omo/plans/resync-v031.md` (lines 25-26,
100-104) corroborates this: `.env.example` and `pyproject.toml` already have written resync
recipes.

### The ci.yml first-divergence cost

`ci.yml` has **not yet diverged** from upstream at the time of this audit. Adding frontend gates
(the highest-priority CI gap) is this plan's first divergence from upstream's `ci.yml`. That cost
is accepted and recorded here explicitly so future resync authors know to expect a conflict at
`.github/workflows/ci.yml` and can apply the written recipe.

---

## Findings

Severity is ranked by (maintenance pain relieved ÷ change risk), zoned by fork-ownership.
**HIGH** = blocks correctness or causes silent regressions. **MEDIUM** = degrades maintainability
measurably. **LOW** = quality debt with low immediate impact.

### Code-level findings

---

**F1 — CI gates only Python; the largest subsystem is entirely ungated**
`path:` `.github/workflows/ci.yml:48-61`
Severity: **HIGH** | Zone: config (allowlisted upstream file)

`.github/workflows/ci.yml` has three jobs: `pytest` (py3.10-3.13), `smoke-install`, and
`ruff check .`. There is zero frontend enforcement: no `tsc`, no `vitest`, no `playwright`, and
none of the three custom uniformity gates (`check-uniformity.mjs`, `check-legacy-css-vars.mjs`,
`check-test-integrity.mjs`). `web/` is the largest subsystem at 20,537 LOC and is entirely
unguarded. The one failing gate (`check-test-integrity.mjs` detected a lost `expect()` in
`e2e/app-shell.spec.ts`) proves the CI gap already costs real, undetected regression.

**This plan fixes it.** Adding `tsc --noEmit`, `vitest run`, and the three custom gates to `ci.yml`
is the first divergence from upstream's `ci.yml` (accepted cost, recorded above).

---

**F2 — Unpinned ruff causes silent lint drift (641 errors, 571 fork-owned)**
`path:` `pyproject.toml:46` (`ruff>=0.15`, no upper bound)
Severity: **HIGH** | Zone: config (allowlisted upstream file)

`pyproject.toml:46` pins `ruff>=0.15` with no upper bound. Local ruff 0.15.20 reports
**641 errors** despite the comment at `pyproject.toml:84-88` claiming "the repo is fully clean
under the strict select." Breakdown by rule: UP045 non-pep604-annotation-optional 458, I001
unsorted-imports 49, UP006 27, UP035 21, F401 17, E402 16, SIM117 13, others.

Ownership breakdown (WAVE 5 authoritative figures):
- **571 errors in fork-owned files** — safe to auto-fix with `ruff --fix`
- **70 errors in 6 already-modified upstream files** — needs a decision
- **0 errors in pristine upstream files** — the 65 pristine files are clean

`tests/` is **mixed ownership**: 53 upstream files (including `tests/conftest.py`) and 46
fork-owned. The fork-owned path set must be derived at runtime via `comm -13` against
`git ls-tree tauric/main` — never by passing `tests/` wholesale to `ruff --fix`, which would
modify upstream files and violate the plan's own invariant.

**This plan fixes it.** Pin ruff to `==0.15.20` in `pyproject.toml` and run scoped
`ruff --fix` on fork-owned paths only.

---

**F3 — Analyst roster duplicated across 6 fork-owned files in 2 languages (7 occurrences)**
`path:` `cli/buffer.py:32`, `cli/display.py:85`, `cli/messages.py:85`,
`web/backend/progress_snapshot.py:43`, `web/backend/sse_handler.py:293`, `:308`,
`web/frontend/src/hooks/useAnalysisState.ts:24`
Severity: **HIGH** | Zone: fork-owned (zero merge cost)

The analyst roster / team composition is duplicated verbatim across 6 fork-owned files in 2
languages, with 7 occurrences of the literal
`'Research Team': ['Bull Researcher','Bear Researcher','Research Manager']`.

`web/backend/progress_snapshot.py:32` comment admits it: *"Mirror of useAnalysisState.ts
buildInitialTeams()/TEAM_ORDER/SECTION_TITLES."* `SECTION_TITLES` is byte-identical between
`web/backend/progress_snapshot.py:57-64` and `web/frontend/src/types.ts:120-128`. `web/backend/sse_handler.py:44-45`
holds a further agent-to-team map.

The copies are currently in sync. There is no gate that would detect drift. Adding one analyst
requires 3 coordinated edits across 2 languages. This is the highest-value, zero-merge-cost fix
in the repo.

**Legitimately out of scope** (not roster definitions): `cli/reports.py:101,176` and
`tradingagents/reporting.py:54` (report-section tuples), `web/frontend/src/components/report/DebateView.tsx:112`
(UI label), and the upstream LangGraph node identifiers in
`tradingagents/graph/setup.py:33-34,104-105,138` and `tradingagents/graph/conditional_logic.py:60-61`.
The new roster must match these exactly, never redefine them.

**This plan fixes it.** Canonical Python source in `web/backend/progress_snapshot.py`; TypeScript
reads via the existing SSE stream.

---

**F4 — Test coverage is inverted against ownership (~1,994 LOC of fork-owned CLI untested)**
`path:` `cli/ledger.py`, `cli/runner.py`, `cli/display.py`, `cli/prompts.py`, `cli/reports.py`,
`cli/buffer.py`, `cli/messages.py`
Severity: **HIGH** | Zone: fork-owned

| Module | Tests | LOC | Owner |
|---|---|---|---|
| `cli/utils.py` | 8 | 738 | UPSTREAM |
| `cli/main.py` | 2 | 62 | UPSTREAM |
| `cli/models.py` | 2 | 15 | UPSTREAM |
| `cli/ledger.py` | 0 | 669 | **FORK** |
| `cli/runner.py` | 0 | 393 | **FORK** |
| `cli/display.py` | 0 | 211 | **FORK** |
| `cli/prompts.py` | 0 | 209 | **FORK** |
| `cli/reports.py` | 0 | 204 | **FORK** |
| `cli/buffer.py` | 0 | 184 | **FORK** |
| `cli/messages.py` | 0 | 124 | **FORK** |

The tested modules are the upstream-inherited ones. Our own fork-owned code is the unguarded part.
Upstream regressions get caught by upstream's suite; our additions do not.

**This plan defers it** (see Follow-ups). Adding tests for ~1,994 LOC is a separate workstream.

---

**F5 — Storage triplication: `open_db` / `_default_db_path` / `_init_schema` in 3 stores**
`path:` `tradingagents/storage/ledger_store.py:279`,
`tradingagents/storage/analysis_store.py` (open_db),
`tradingagents/storage/news_store.py` (open_db)
Severity: **MEDIUM** | Zone: fork-owned

`ledger_store.py`, `analysis_store.py`, and `news_store.py` each independently define
`_default_db_path()`, `open_db()` (a `@contextmanager` with identical `sqlite3.connect(str(path),
isolation_level=None)` body and the same trailing comment), and `_init_schema()`. All three are
fork-owned.

`store.py` is a Protocol backend selector (SQLite/DynamoDB) but covers **only `analysis_store`**.
Its own docstring states "CLI and batch tools still use the SQLite free-function API directly."
`ledger_store` and `news_store` have **no cloud/DynamoDB path at all** — portfolio and digest data
have no cloud story while analyses do. This is an architectural asymmetry that blocks cloud-deploy
completeness.

**This plan fixes it.** Extract a shared `_sqlite_store_base.py` with the three common helpers.

---

**F6 — Layering inversion: `web/backend` imports from `cli/`**
`path:` `web/backend/sse_handler.py:19,25`, `web/backend/analysis_worker.py:27,28`
Severity: **MEDIUM** | Zone: fork-owned (partial)

`web/backend/sse_handler.py:19,25` and `web/backend/analysis_worker.py:27,28` import
`MessageBuffer`, `StatsCallbackHandler`, and the private `_model_from_serialized` from
`cli/stats_handler.py`. The web backend depends on the CLI presentation layer and reaches into a
private function of an upstream module. This is the structural reason the analyst roster got
duplicated: the shared state lives in the wrong layer.

The roster half is fixed by F3's remediation. The `MessageBuffer`/`StatsCallbackHandler` half
is a recorded follow-up — `cli/stats_handler.py` is upstream-inherited, so moving those classes
requires an upstream-touching refactor.

**This plan partially fixes it** (roster half). `MessageBuffer`/`StatsCallbackHandler` is deferred.

---

**F7 — `docs/ARCHITECTURE.md` omits `web/` (20,537 LOC) and `cli/`**
`path:` `docs/ARCHITECTURE.md:156-198`
Severity: **MEDIUM** | Zone: fork-owned

The "Where things live" tree at `docs/ARCHITECTURE.md:156-198` documents `tradingagents/` in
detail but omits `web/` entirely (20,537 LOC, the largest subsystem) and `cli/`. Subsystem docs
`docs/subsystems/WEB-BACKEND.md` and `docs/subsystems/CLI.md` exist but are not linked from the
main architecture reference. A new contributor reading `ARCHITECTURE.md` has no map to the largest
part of the codebase.

**This plan fixes it.** Add `web/` and `cli/` entries to the "Where things live" tree and link
the subsystem docs.

### Presentation-quality findings

---

**V1 — App is effectively single-width: zero `xl:` or `2xl:` breakpoints**
`path:` `web/frontend/src/` (61 tsx files)
Severity: **HIGH** | Zone: fork-owned

Breakpoint usage across all 61 tsx files in `web/frontend/src/`: `sm:` 3, `md:` 7, `lg:` 3,
`xl:` **0**, `2xl:` **0** — 13 total, in only 7 of 61 files. Nothing adapts above the `lg`
breakpoint, which is exactly the laptop-and-wider range where the layout degrades. On a ~2000px
viewport, content spans the full width.

**This plan fixes it.** Add `xl:` and `2xl:` breakpoints as part of the page-shell layout contract.

---

**V2 — No page shell has a max-width cap**
`path:` `web/frontend/src/pages/PortfolioPage.tsx:135`,
`web/frontend/src/pages/InstrumentPage.tsx:139`,
`web/frontend/src/pages/DigestPage.tsx:178`,
`web/frontend/src/pages/SvenCarlinPage.tsx:40`
Severity: **HIGH** | Zone: fork-owned

All four page shells use `flex-1 overflow-auto px-6 ...` with no `max-w-*`. The only max-width
in the entire app is `web/frontend/src/components/setup/SetupForm.tsx:144` (`maxWidth={1100}`).
On a wide viewport the content spans edge to edge, which is the primary driver of the
"spread out" appearance.

**This plan fixes it.** Shared page-shell container with a `max-w-screen-xl` cap.

---

**V3 — All 7 `<table>` elements use auto-layout with no column widths**
`path:` `web/frontend/src/components/portfolio/ClosedPositionsTable.tsx:100-101`,
`web/frontend/src/components/portfolio/PortfolioHoldingsTable.tsx`,
`web/frontend/src/components/portfolio/PortfolioAllocation.tsx`,
`web/frontend/src/components/portfolio/WatchlistTab.tsx`,
`web/frontend/src/components/instrument/InstrumentLots.tsx`,
`web/frontend/src/components/instrument/InstrumentTransactions.tsx`
Severity: **HIGH** | Zone: fork-owned

Measured across all table elements (comment lines excluded):

| Component | `w-full` | `table-fixed` | `<colgroup>` | Explicit col widths |
|---|---|---|---|---|
| `ClosedPositionsTable.tsx` | yes | no | no | none |
| `PortfolioHoldingsTable.tsx` | yes | no | no | none |
| `PortfolioAllocation.tsx` | yes | no | no | none |
| `WatchlistTab.tsx` | yes | no | no | none |
| `InstrumentLots.tsx` | yes | no | no | none |
| `InstrumentTransactions.tsx` (trades table) | yes | no | no | none |
| `InstrumentTransactions.tsx` (corporate-actions table) | yes | no | no | 1 (`max-w-[16rem]`) |

**7 `<table>` elements across 6 files.** `web/frontend/src/components/portfolio/PortfolioHoldingsTable.tsx:2`
mentions `<table>` in a comment only — it has no second table element.
`web/frontend/src/components/instrument/InstrumentTransactions.tsx` holds two
(`data-testid="trades-table"` and `data-testid="corporate-actions-table"`).

Browser auto-layout apportions width by content, so long "Instrument" strings claim a large share
while numeric columns bunch together.
`web/frontend/src/components/portfolio/ClosedPositionsTable.tsx:2` states "Dense-table pattern
mirroring PortfolioHoldingsTable.tsx" — the defect was propagated by copy-paste. Only
`web/frontend/src/components/portfolio/WatchlistTab.tsx:83` wraps its table in `overflow-x-auto`;
the other five have no horizontal overflow strategy.

**This plan fixes it.** Shared dense-table shell with `table-fixed` + `<colgroup>` width tokens.
Column percentages sum to 100% of **remaining width** after fixed `rem` columns (Holdings has
toggle 2.5rem + actions 3rem; Watchlist has actions 3rem).

---

**V4 — Sparkline rendering defects in the "Since Exit" column**
`path:` `web/frontend/src/components/portfolio/ClosedPositionsTable.tsx` (sparkline cell)
Severity: **MEDIUM** | Zone: fork-owned

Visible in the reported screenshot: the `exit` reference-line label collides with the dashed
reference line, and the chart is clipped at the row boundary on the last visible row. The sparkline
stroke colour appears not to track P&L sign (a positive-P&L row renders a red line; a negative-P&L
row renders a green line). The colour may legitimately encode post-exit price direction rather than
P&L, but two rows with near-identical "missed gain" percentages rendering in opposite colours is a
real read-ambiguity. Semantics must be confirmed and made unambiguous.

**This plan fixes it.** Clip fix, label repositioning, and colour-semantics clarification.

---

**V5 — No visual quality gate exists**
`path:` `web/frontend/e2e/` (6 specs), `web/frontend/playwright.config.ts`
Severity: **HIGH** | Zone: fork-owned

`web/frontend/e2e/` has 6 specs including `a11y.spec.ts` (731 LOC, axe-based) — but accessibility
is not layout. There is no viewport matrix, no width-dependent assertion, and no check that content
respects a max-width cap. `playwright.config.ts` defines a single project/viewport. A layout
regression at laptop width cannot fail any check, which is why the reported defect shipped.

**This plan fixes it.** Four unconditional assertions at 1280×800, 1440×900, 1920×1080, and
2560×1440: (a) no horizontal overflow; (b) main content respects the max-width cap at 1920 and
2560; (c) every flexible column within ±2 percentage points of the declared column matrix, measured
against remaining width (table width minus fixed `rem` columns); (d) no intersecting text boxes in
sticky headers. Assertions (a)+(b) catch edge-to-edge sprawl; (c) catches the auto-layout column
imbalance that produced the reported screenshot.

---

### Post-ship correction: S10 DenseTable action-column clipping

**Shipped in commit `df67a11`; fixed in commit `a8932be`.**

The S10 DenseTable migration hard-coded the "actions" column to `3rem` (48px) in two tables without
measuring the real button content: `web/frontend/src/components/portfolio/PortfolioHoldingsTable.tsx:23` (single "Analyse →" button, needs
~72px) and `web/frontend/src/components/portfolio/WatchlistTab.tsx:22` (five buttons, needs ~180px). The plan's own COLUMN SPEC MATRIX
picked `3rem` for both without measurement, and the F3 manual QA screenshot pass only checked the
Closed Positions tab (no action buttons) — Holdings and Watchlist were never visually checked before
shipping. A user caught it live.

**Fix:** `PortfolioHoldingsTable.tsx` actions column `3rem` → `5.5rem` (88px); `WatchlistTab.tsx`
actions column `3rem` → `11.5rem` (184px). Both measured live via `getBoundingClientRect()`. A new
regression test added to `web/frontend/e2e/responsive.spec.ts` ("action columns: Holdings and
Watchlist buttons fit without clipping at 1280×800") measures live DOM rects and asserts button/content
width ≤ cell width, so this defect class cannot silently ship again.

**Lesson:** Fixed-`rem` column widths for interactive content (buttons, icons) must be measured
against real rendered content, never estimated from font-size/padding arithmetic. This is a distinct
failure mode from the auto-layout sprawl that DenseTable was built to fix. No existing gate checked
for it. The new regression test closes this specific gap; any NEW fixed-rem column with interactive
content should get the same live-measurement treatment before shipping.

### Post-ship correction: noqa-detector false positives on prose, docstrings, and section headers

**Shipped in commit `48c9eb6`; fixed in commit `1c26aac`.**

`scripts/check_final_invariants.py` was untracked in git until commit `48c9eb6`, so the F2 gate's `git diff --name-only base..HEAD` never included it in any scan. Once tracked, the file appeared in its own diff and immediately tripped its own `# noqa` compliance rule — but the rule was wrong. The detector used a bare `_NOQA_RE.search(line)` against every full physical line, so it matched the literal substring `# noqa` anywhere in the source text: inside docstring prose, inside a Python string literal, and on standalone section-header comment lines that carry no code at all. This produced four false "VIOLATION (blanket)" entries at `scripts/check_final_invariants.py:27,147,156,330`, plus a fifth softer hit at line 157 classified as inert advisory. None of these lines suppressed a real lint warning; they were documentation text and structural comments that happened to contain the substring.

**Fix:** Commit `1c26aac` rewrote the detector to use Python's `tokenize` module. Only genuine `tokenize.COMMENT` tokens are examined (docstrings and string literals are `STRING` tokens and are never reached). A comment token only counts as a real suppression directive if there is non-whitespace code before the `#` on that physical line, which excludes standalone comment-only lines such as section headers. This is a general fix, not a file-specific exemption: it still correctly flags a genuine blanket `# noqa` placed on a real code line.

**Lesson:** Any diff-based or regex-based compliance scanner needs to prove both directions before trusting it: that it still catches the real violation, and that it doesn't fire on prose, docstrings, or comments that merely contain the target substring. A substring match on a raw source line is never sufficient for a code-syntax-aware rule. When the target is a specific token kind (comment, string, identifier), use the language's own tokenizer or AST rather than a text pattern that can appear inside any of them.

### Documentation finding

---

**D1 — Public-API docstring coverage is 51% on fork-owned code**
`path:` `web/backend/` (56/122 = 45%), `tradingagents/storage/` (71/137 = 51%),
`tradingagents/cycle/` (21/27 = 77%), `cli/` (18/36 = 50%)
Severity: **LOW** | Zone: fork-owned

AST-measured over fork-owned files, public (non-underscore) defs and classes:
**166/322 = 51%** have docstrings.

`docs/ARCHITECTURE.md:205` sets the repo convention: "No comments unless surprising." The correct
remediation is docstrings on **public API contracts** — the seams other modules and the web layer
call across — not inline commentary. Recommending mass commenting would violate the documented
convention.

**This plan defers it** (see Follow-ups). Targeting the 156 missing public-API docstrings is a
separate workstream.

---

## Claims Investigated and DISPROVED

Four findings from subagent research lanes were independently verified and found to be false.
They are recorded here so they are not re-introduced in future audits.

### 1. "427 tests have no assertions" (tests lane, ranked HIGH)

**Measurement that disproved it:** AST parse of all `tests/**/test_*.py` files.
Result: **949 test functions, 5 without any assertion** — all legitimate "does not raise" guards:
`test_memory_log::test_update_noop_when_no_log_path`, `test_network_denial::test_loopback`, and
3× `test_yfinance_stale_ohlcv_guard`. The 427 figure was a regex artifact that matched function
definitions rather than assertion calls. The test suite is healthy.

### 2. "CLI has 0% test coverage" (tests lane, ranked CRITICAL)

**Measurement that disproved it:** File-level grep for `cli.` imports across `tests/`.
Result: **8 test files exercise `cli/`** — 7 target `cli.utils`, 2 target `cli.models`, 2 target
`cli.main`. The 0% claim confused "fork-owned CLI modules have no tests" (true, see F4) with
"CLI has no tests at all" (false). The tested modules happen to be the upstream-inherited ones.

### 3. "DashboardPage 279 LOC violates the 250 ceiling" (frontend lane, ranked CRITICAL)

**Measurement that disproved it:** Reimplementing the gate's own pure-LOC counter from
`web/frontend/scripts/check-uniformity.mjs:47-60`.
Result: **240 pure LOC / 280 raw LOC**. The gate counts pure LOC (excluding blank lines and
comment lines), not raw lines. The gate **passes**. The 279 figure was a raw `wc -l` count, which
the gate explicitly does not use.

### 4. "DebateAgentFactory refactor" (core lane, ranked HIGH)

**Measurement that disproved it:** `git ls-tree tauric/main` ownership check on all 5 files
involved in the proposed refactor.
Result: **all 5 files are pristine upstream** — zero local modifications, maximum conflict risk.
Applying this refactor would create merge conflicts on every future resync with no fork-specific
benefit. The recommendation is actively harmful and is rejected.

---

## Follow-ups (Not Executed Here)

These items were identified during the audit but are explicitly deferred. They are recorded here
so they are not forgotten and so future work can pick them up with full context.

1. **84 untested `tradingagents/` modules.** The inverted coverage finding (F4) covers `cli/`
   only. `tradingagents/` has 84 modules with no direct test coverage. Addressing this is a
   separate, large workstream.

2. **`ChartContainer` / `useFetch` extraction.** The frontend has 13 duplicated `Wrapper`
   components and 8 duplicated fetch mocks in tests, with no shared test-utils. Extracting a
   `ChartContainer` and a `useFetch` hook would reduce this duplication but is not load-bearing
   for any current defect.

3. **`cli/` `print()` to `logging` migration.** The CLI uses `print()` at approximately 90 call
   sites; `web/backend` uses `logging`. This asymmetric observability makes production diagnosis
   harder. Migrating requires touching `cli/runner.py`, `cli/display.py`, and others — all
   fork-owned, but a large change with no immediate correctness impact.

4. **`tradingagents/dataflows/__init__.py` public API.** The file is empty, forcing callers to
   deep-import `dataflows.config`, `dataflows.interface`, etc. Adding a public re-export surface
   would improve discoverability but touches a file that is upstream-inherited.

5. **`ledger_store` / `news_store` cloud backend gap.** F5 fixes the SQLite triplication. The
   deeper gap — that `ledger_store` and `news_store` have no DynamoDB/cloud path while
   `analysis_store` does — requires designing and implementing cloud backends for those two stores.
   That is a separate architectural workstream.

6. **Residual `web/backend` to `cli/` layering inversion (`MessageBuffer` / `StatsCallbackHandler`).**
   F6 fixes the roster half of the inversion. The `MessageBuffer` and `StatsCallbackHandler`
   classes live in `cli/stats_handler.py`, which is upstream-inherited. Moving them to a shared
   layer requires an upstream-touching refactor and is deferred.

7. **`cli/utils.py` split.** At 738 LOC, `cli/utils.py` is the obvious grab-bag. It is
   upstream-inherited, so splitting it creates a merge conflict on every resync. Deferred until
   upstream splits it or the resync cadence slows.

8. **Vendor-adapter base class.** Each vendor adapter in `tradingagents/dataflows/` reinvents
   UA/timeout/retry-after/fetch handling. A shared base class would reduce duplication, but 20 of
   the ~35 dataflows files are upstream-inherited. Deferred.

9. **Pixel regression gate.** The visual gate delivered by this plan is assertion-only (no
   screenshots). Pixel baselines are not portable across OSes — macOS-generated baselines fail on
   Ubuntu CI, and a conditionally-skipped screenshot test (`test.skip(!process.env.PW_DOCKER, ...)`)
   passes while protecting nothing. A portable pixel regression gate requires a pinned container
   image. This is a follow-up, not a gap in the delivered gate.

---

## How to Re-Run This Audit

### Resolver snippets

Always resolve the interpreter and linter before running any command. Never use bare `python` or
`ruff` — the PATH versions may differ from the project's pinned versions.

```bash
PY=$( [ -x .venv/bin/python ] && echo .venv/bin/python || (command -v uv >/dev/null && echo "uv run python") || echo python3 )
RUFF=$( [ -x .venv/bin/ruff ] && echo .venv/bin/ruff || (command -v uv >/dev/null && echo "uv run ruff") || echo ruff )
"$RUFF" --version   # MUST print 0.15.20
```

### Ruff error census

```bash
# Total errors and breakdown by rule:
"$RUFF" check . --statistics

# Full JSON output for scripted analysis:
"$RUFF" check . --output-format=json
```

### Fork-ownership diff

```bash
# Compute fork-owned .py files at runtime (never hardcode the list):
comm -13 \
  <(git ls-tree -r --name-only tauric/main | grep '\.py$' | sort) \
  <(git ls-tree -r --name-only HEAD        | grep '\.py$' | sort)
```

### Pure-LOC counter (mirrors `web/frontend/scripts/check-uniformity.mjs:47-60`)

```bash
# Count pure LOC for a file (excludes blank lines and comment lines):
"$PY" - <<'EOF'
import sys, re
def pure_loc(path):
    lines = open(path).readlines()
    return sum(
        1 for l in lines
        if l.strip() and not l.strip().startswith('#')
        and not l.strip().startswith('//')
        and not l.strip().startswith('*')
        and not l.strip().startswith('/*')
    )
for p in sys.argv[1:]:
    print(pure_loc(p), p)
EOF
```

### Assertion-free test scanner

```bash
"$PY" - <<'EOF'
import ast, pathlib, sys

def has_assertion(func_node):
    for node in ast.walk(func_node):
        if isinstance(node, ast.Assert):
            return True
        if isinstance(node, ast.Call):
            func = node.func
            name = (func.attr if isinstance(func, ast.Attribute) else
                    func.id if isinstance(func, ast.Name) else "")
            if name.startswith("assert") or name in ("raises", "warns"):
                return True
    return False

no_assert = []
for path in pathlib.Path("tests").rglob("test_*.py"):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_") and not has_assertion(node):
                no_assert.append(f"{path}:{node.lineno}  {node.name}")

print(f"{len(no_assert)} assertion-free test functions:")
for item in no_assert:
    print(" ", item)
EOF
```

### Public-API docstring counter

```bash
"$PY" - <<'EOF'
import ast, pathlib, subprocess, sys

upstream = set(
    subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", "tauric/main"]
    ).decode().splitlines()
)
fork_owned = [
    p for p in pathlib.Path(".").rglob("*.py")
    if str(p) not in upstream and not str(p).startswith(".venv")
]

total = covered = 0
for path in fork_owned:
    try:
        tree = ast.parse(path.read_text())
    except SyntaxError:
        continue
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith("_"):
                total += 1
                if (ast.get_docstring(node)):
                    covered += 1

print(f"{covered}/{total} = {covered/total*100:.0f}% fork-owned public defs have docstrings")
EOF
```

### `<table>` element count (comment lines excluded)

```bash
# Count actual <table> elements, excluding comment lines:
grep -rn '<table' web/frontend/src --include='*.tsx' \
  | grep -v '^\s*//' \
  | grep -v '<!--'
```

### Breakpoint census

```bash
# Count Tailwind responsive breakpoints across all tsx files:
for bp in sm: md: lg: xl: 2xl:; do
  count=$(grep -rl "$bp" web/frontend/src --include='*.tsx' | wc -l | tr -d ' ')
  echo "$bp  $count files"
done
```

### Validator

```bash
"$PY" scripts/check_audit_report.py
```

The validator exits 0 on success and non-zero with a named reason on any failure. Run it after
every edit to this document.
