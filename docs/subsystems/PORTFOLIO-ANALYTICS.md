# Portfolio Analytics

Route-backed analytics for IBKR account `U12126276` live at:

```text
/portfolio/analytics/overview
/portfolio/analytics/mandate
/portfolio/analytics/risk
/portfolio/analytics/backcast
/portfolio/analytics/data-quality
```

The feature is read-only with respect to IBKR. It does not prepare, submit, or
execute trades.

## Source hierarchy

1. IBKR `EquitySummaryByReportDateInBase` is the authoritative daily EUR NAV.
2. IBKR `CashTransaction` rows classified as deposits/withdrawals are external
   capital flows. Other cash rows are portfolio return components.
3. IBKR `ChangeInNAV` is the authoritative period return decomposition and
   official TWR validation source.
4. Current `OpenPosition` rows are the source for concentration and instrument
   currency exposure.
5. The versioned mandate is policy. It is never treated as proof of current
   holdings, and the first active version is effective `2026-08-29`.

The system keeps three dates separate:

- account history: `2025-01-01`, with the `2024-12-31` NAV retained as its
  opening anchor;
- active investment program: `2025-09-30`;
- mandate effective date: `2026-08-29`.

## Configuration

Keep the Flex token and query IDs in local environment configuration:

```dotenv
IBKR_ACCOUNT_ID=U12126276
IBKR_FLEX_TOKEN=...
IBKR_FLEX_QUERY_ID_TCF=...
IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY=...
IBKR_FLEX_QUERY_ID_PERFORMANCE_HISTORY=1619916
```

The live performance query is optional during holdings refresh. If it fails,
current holdings still refresh and the analytics page reports stale source
quality.

## Historical import

Replay the two private XML backfills once:

```bash
python -m tradingagents.storage.ledger_backfill_xml \
  --query-id 1619916 \
  "/path/to/Last_30_Days_Daily_Breakout(1).xml" \
  "/path/to/Last_30_Days_Daily_Breakout.xml"
```

The command copies each XML into the private ledger archive using a
deterministic SHA-based run id, then performs an idempotent database write.
Private source statements are not committed to Git.

## Deterministic calculations

- Daily TWR uses IBKR's start-of-day external-flow convention:
  `end NAV / (start NAV + external flow) - 1`.
- The independently chained daily TWR is retained for validation.
- The headline uses official `ChangeInNAV.twr` only when a non-overlapping set
  of official periods covers the complete requested interval.
- XIRR uses investor-sign cash flows: opening NAV and deposits are negative;
  withdrawals and terminal NAV are positive.
- Monetary investment result is:
  `ending NAV - opening NAV - net external contributions`.
- Drawdown is calculated from daily broker NAV; volatility is annualized with
  `sqrt(252)`.
- Return attribution is summed only from the selected non-overlapping official
  periods.

For the supplied historical files through `2026-08-28`, a clean replay yields:

- opening NAV: `€1,102,417.09`;
- net external contributions: `€8,731,332.04`;
- ending NAV: `€10,599,330.12`;
- net investment result: `€765,580.99`;
- official chained TWR: `8.8938275%`;
- independent daily TWR: `8.8978202%`.

The small TWR residual is surfaced as a validation difference, not silently
discarded.

## Mandate versions

Mandates have `draft`, `active`, and `superseded` states. Editing creates a new
draft; activation explicitly supersedes the previous active version. Prior
portfolio history is not judged under the mandate that began on `2026-08-29`.

Compliance compares broker market values with mapped portfolio subcategories.
Mapping coverage is displayed. Rules that cannot be inferred deterministically,
such as whether a position is “speculative,” remain `unknown`.

## Three-year backcast

The backcast is fetched only when its tab opens. It is a hypothetical
buy-and-hold history of today's holdings:

- current holdings and initial current weights;
- adjusted Yahoo price history;
- explicit conversion from instrument currency to EUR;
- cash held flat at 0%;
- no rebalancing, tax, or trading-cost model;
- minimum 90% current invested-value coverage.

It is not actual account performance. It contains survivorship bias because it
uses today's holdings. A relative benchmark is intentionally omitted until its
constituents and weights are configured.

## API

```text
GET  /api/portfolio/analytics
GET  /api/portfolio/analytics/backcast?years=3
GET  /api/portfolio/analytics/mandates
POST /api/portfolio/analytics/mandates
POST /api/portfolio/analytics/mandates/{mandate_id}/activate
```

## Validation

Focused checks:

```bash
python -m pytest \
  tests/test_flex_parser.py \
  tests/test_flex_client.py \
  tests/test_ledger_store.py \
  tests/test_ledger_backfill_xml.py \
  tests/web/test_portfolio_analytics.py \
  tests/web/test_portfolio_backcast.py \
  tests/web/test_portfolio_refresh.py

cd web/frontend
npm test -- --run src/pages/__tests__/PortfolioAnalyticsPage.test.tsx
npm run build
```
