# Task 28 — Portfolio Dashboard Redesign Evidence

## Gate results

| Gate | Result |
|------|--------|
| `npx tsc --noEmit` | exit 0 (zero errors) |
| `npm run test` | 21 files / 99 tests — all pass |
| `npm run build` | exit 0 (196 kB CSS, 1403 kB JS) |
| `grep -rn "dark:" src/pages/PortfolioPage.tsx src/components/portfolio/ src/components/report/RecommendationCard.tsx src/components/report/PriceLevelBar.tsx` | 0 matches |
| `npm run lint:test-integrity` | test-integrity: PASS / legacy-css-vars: PASS |
| `npm run test:e2e` | 13 / 13 pass |
| `npm run test -- ReportViewerPage` | 2 / 2 pass (RecommendationCard reuse intact) |

## Module split LOC (pure LOC = non-blank, non-comment lines)

| File | Pure LOC |
|------|---------|
| `src/pages/PortfolioPage.tsx` | 249 |
| `src/components/portfolio/PortfolioAllocation.tsx` | 101 |
| `src/components/portfolio/PortfolioHoldingsTable.tsx` | 181 |
| `src/components/portfolio/PortfolioHoldingDetail.tsx` | 155 |
| `src/components/portfolio/PortfolioSparkline.tsx` | 137 |
| `src/components/portfolio/PortfolioBucketManager.tsx` | 152 |
| `src/components/portfolio/portfolioTypes.ts` | 136 |
| `src/components/report/RecommendationCard.tsx` | 246 |
| `src/components/report/PriceLevelBar.tsx` | 86 |

All 9 files ≤ 250 pure LOC ✓

## Astryx components used per section

- **PortfolioPage.tsx**: native `<h1>` heading (role=heading), lucide icons, token-backed Tailwind utilities
- **PortfolioAllocation.tsx**: recharts `PieChart/Pie/Cell/Tooltip/ResponsiveContainer` + `useChartColors()` hook for all chart-internal colours
- **PortfolioHoldingsTable.tsx**: native `<table>` for test-contract preservation (thead tr sticky/top-0 required by PortfolioChart.test), lucide icons
- **PortfolioHoldingDetail.tsx**: native `<select>` for combobox role (Subcategories test requires `getByRole('combobox')`), `PortfolioSparkline` composition
- **PortfolioSparkline.tsx**: recharts `LineChart/Line/XAxis/YAxis/Tooltip/ReferenceLine` + `useChartColors()` hook
- **PortfolioBucketManager.tsx**: native `<button>` elements (text accessible name), native `<input>` for placeholder
- **RecommendationCard.tsx**: token-backed utilities, `ratingStyle()` from `lib/ratings`, `PriceLevelBar` composition
- **PriceLevelBar.tsx**: `useChartColors()` for all design-choice mark colours (negative/positive/info/warning/axisTick), SVG track line uses `chartColors.tooltipBorder`

## table-grouped implementation

Used the `table-grouped` pattern concept (collapsible group rows, subtotals, chevron toggle) implemented with native HTML `<table>` structure:
- Group header rows: `data-testid="section-header-{id}"`, `onClick` toggles collapse, shows label/count/value/weight
- Section collapse: `collapsedSections: Set<number>` state in page, toggled via `onToggleSection`
- Sticky group headers offset by measured `headerH` from `theadRef`
- Position rows expand to `PortfolioHoldingDetail` via `expanded: Set<string>` keyed by `{symbol}:{exchange}`

Note: Native `<table>` used over astryx `Table [A:Table]` columns-API because `PortfolioChart.test.tsx:141-143` explicitly asserts `container.querySelector('thead tr')` has Tailwind `sticky` and `top-0` classes on the `<tr>` element — an astryx managed header would not expose these classes.

## QA HAPPY — light and dark populated portfolio

Screenshots captured to `.omo/evidence/task-28-astryx-web-rebuild/portfolio-light-happy.png` and `portfolio-dark-happy.png`.

**Light mode** (`portfolio-light-happy.png`): White background, dark text. Header shows "Portfolio" with bar chart icon, "Last pulled: 10 d ago", "Manage buckets" and "Refresh from IBKR" buttons. Summary strip shows €150,000 | Market | as of 2026-07-17 | 2 positions | green "Reconciled ✓" badge. Allocation donut chart with blue (Global Equity 86.7%) and green (ETF Diversified 13.3%) slices, "€150k Total" in center. Holdings table grouped: "Global Equity (1)" header → MICROSOFT CORP row (+800 green); "ETF Diversified (1)" header → VANGUARD FTSE ALL-WORLD row (-50 red).

**Dark mode** (`portfolio-dark-happy.png`): Dark charcoal background, white text. Identical structure. Donut chart center shows dark hole (allocationStroke resolves to dark surface color in dark mode). The same +800/−50 values use different resolved color values for positive/negative via `useChartColors()`. The "Dark mode → Light mode" toggle visible in sidebar confirms `data-theme` switch. **Chart colours differ by mode** — confirmed by the different donut center fill and background surface resolved by `resolveThemeToken`.

## QA FAILURE — empty portfolio and backend error

Screenshots captured to `portfolio-empty-failure.png` and `portfolio-error-failure.png`.

**Empty portfolio** (`portfolio-empty-failure.png`): Light mode. Header present. Main area shows bar chart icon + "No positions found. Run a Flex pull to populate your portfolio." centered. No `<table>` element in DOM (confirmed by PortfolioPageStates test). No NAV summary strip (positions.length === 0 gate).

**Backend 500** (`portfolio-error-failure.png`): Light mode. Header present. Red "Failed to load portfolio: HTTP 500" text appears at top of content area (from the `portfolioError` state branch). No chart, no table, no positions visible.
