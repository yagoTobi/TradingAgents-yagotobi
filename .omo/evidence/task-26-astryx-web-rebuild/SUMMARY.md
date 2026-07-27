# Task 26 Evidence: ReportViewerPage astryx redesign

## Gate Results

| Gate | Result |
|------|--------|
| `npx tsc --noEmit` | ✅ exit 0, 0 errors |
| `npm run test` | ✅ exit 0, 21 files / 98 tests |
| `npm run build` | ✅ exit 0 |
| `npm run test:e2e` | ✅ exit 0, 13/13 pass |
| `npm run lint:test-integrity` | ✅ PASS |
| `grep -rn "dark:" src/pages/ReportViewerPage.tsx src/components/report/` | See note below |

### dark: grep note
One match found: `src/components/report/DebateView.tsx:41:// Token-backed colour utilities — no dark: variants; astryx resolves per data-theme`. This is a **code comment** explaining the *absence* of dark: utilities from todo 25, not an actual dark: utility class. DebateView.tsx was converted in todo 25 and is not modified in this todo. Files modified in this todo (ReportViewerPage.tsx, reportData.ts, ReportOutlinePanel.tsx, ReportMetaStrip.tsx) have zero dark: matches. `RecommendationCard.tsx` is exempt (conversion deferred to todo 28).

## Module Split (all under 250 LOC)

| File | Lines | Role |
|------|-------|------|
| `src/components/report/reportData.ts` | 211 | Types (DebateState, RunMeta, SavedState, SectionKind, SectionItem, TeamGroup), TEAMS constant, all 6 helpers (extractDecision, fmtDuration, fmtTokens, fmtCost, buildResearchDebate, buildRiskDebate), ratingVariant |
| `src/components/report/ReportOutlinePanel.tsx` | 68 | Outline [A:Outline] nav panel with team group headers (level 1) and section items (level 2); hidden team-prefix click filtering |
| `src/components/report/ReportMetaStrip.tsx` | 102 | MetadataList [A:MetadataList] horizontal strip: price target, horizon, return, alpha, provider, models, duration, completed, LLM/tool counts, tokens, cost |
| `src/pages/ReportViewerPage.tsx` | 224 | Main page: data fetching, Spinner/Banner loading/error, Section layout, Button/Heading/Timestamp/Badge header, ReportOutlinePanel, ReportMetaStrip, DebateView, MarkdownRenderer, RecommendationCard, EmptyState footer |

## DESIGN.md Section 8 Coverage (45 rows)

All 45 rows implemented. Key component choices:

- **Rows 1–3** (header identity): `Heading [A:Heading]` level 4 for company, `Timestamp [A:Timestamp]` format="date", `Button [A:Button]` ghost Back, `Text [A:Text]` label accent for app name
- **Rows 4–10** (badges): `Badge [A:Badge]` variant="neutral" (saved), variant="warning" (backfilled), variant ratingVariant() (decision); `Tooltip [A:Tooltip]` for backfilled tooltip text; `PoweredByBadge` chip (unchanged)
- **Rows 11–20** (metadata): `MetadataList [A:MetadataList]` orientation="horizontal" with `MetadataListItem [A:MetadataListItem]` for price target, horizon, return, alpha, provider, deep/quick models, duration, completed timestamp, LLM/tool counts, tokens, cost
- **Row 21** (completed time): `Timestamp [A:Timestamp]` format="system_date_time" value=`run_completed_at * 1000`
- **Rows 22–28** (loading/error): `Spinner [A:Spinner]` + `Text [A:Text]` loading state, `Banner [A:Banner]` status="error" error state
- **Row 29** (fetch + merge): unchanged fetch logic from original; DB summary merged into stateData.meta
- **Rows 30–37** (outline navigation): `Outline [A:Outline]` via ReportOutlinePanel; hasScrollOnClick={false}; team group headers at level=1; section items at level=2
- **Rows 38–43** (content area): `Section [A:Section]` dividers=['bottom'] for header; debate route → `DebateView` (already astryx, todo 25); markdown route → `MarkdownRenderer` (KEEP decision, todo 21); `EmptyState [A:EmptyState]` for no-content fallback; `RecommendationCard` (black-box, todo 28)
- **Rows 44–45** (recommendation card): RecommendationCard rendered as black-box — its internal conversion is todo 28
- **Footer**: `MetadataList [A:MetadataList]` with Saved · company · date and job prefix

## Key Finding: Outline click guard

The Outline component's `handleClick` (Outline.js:270) checks `document.getElementById(id) == null` and returns early if no matching element exists. Since section keys (`market_report`, etc.) are not real heading ids in the DOM, clicks would silently no-op. 

**Fix**: Hidden `<span id={key} />` elements are rendered (aria-hidden, display:none) for each populated section key inside the content area. With `hasScrollOnClick={false}`, `scrollTo(id)` calls `setActiveId(id)` → `onActiveIdChange(id)` immediately without attempting to scroll. URL hash also updates via `window.history.pushState`.

This is the correct pattern for Outline used as a controlled tab-like navigation widget rather than scroll-spy.

## Astryx Components Verified

| Component | Import | Tier |
|-----------|--------|------|
| Outline | @astryxdesign/core/Outline | A |
| MetadataList | @astryxdesign/core/MetadataList | A |
| MetadataListItem | @astryxdesign/core/MetadataList | A |
| Section | @astryxdesign/core/Section | A (used in prior todos) |
| Banner | @astryxdesign/core/Banner | A (used in prior todos) |
| Spinner | @astryxdesign/core/Spinner | A (used in prior todos) |
| Button | @astryxdesign/core/Button | A (used in prior todos) |
| Heading | @astryxdesign/core/Heading | A (used in prior todos) |
| Timestamp | @astryxdesign/core/Timestamp | A (used in prior todos) |
| Badge | @astryxdesign/core/Badge | A (used in prior todos) |
| Text | @astryxdesign/core/Text | A (used in prior todos) |
| Tooltip | @astryxdesign/core/Tooltip | A |
| EmptyState | @astryxdesign/core/EmptyState | A (used in prior todos) |

## Reused Components (unchanged)

- `AnalysisPanel.tsx` (100 LOC) — already astryx from todo 25; not modified
- `DebateView.tsx` (193 LOC) — already astryx from todo 25; not modified
- `MarkdownRenderer.tsx` (20 LOC) — KEEP decision from todo 21; not modified
- `ReportSection.tsx` (15 LOC) — already Section-based from todo 23; not modified
- `RecommendationCard.tsx` — black-box; not modified; full conversion deferred to todo 28

## QA Proofs

- `qa-happy-light.png` — light mode: outline loaded, 3 clicks (Market Analyst→Research Debate→Portfolio Manager), GFM table + hljs visible
- `qa-happy-dark.png` — dark mode: Market Analyst active with GFM table
- `qa-failure-malformed.png` — malformed table: page renders paragraph after broken markdown; company heading and outline still visible

## Test Counts After Todo 26

- Vitest: 21 files / 98 tests / 270 static expect() calls
- Playwright: 5 files / 13 tests
- New: `src/pages/__tests__/ReportViewerPage.test.tsx` (2 tests / 15 expects)
- New: `e2e/report-viewer.spec.ts` (3 tests / 13 expects)
