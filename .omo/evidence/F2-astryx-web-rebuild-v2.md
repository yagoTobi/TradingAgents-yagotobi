# F2 — Astryx web rebuild code-quality re-audit v2

Verdict: **APPROVE** — commit `5cd9eea` fixes all three v1 F2 findings, the required gates pass on current HEAD, and the re-read of the fix-touch files found no newly introduced F2 blocker.

## Baseline

- Read v1 report in full: `.omo/evidence/F2-astryx-web-rebuild.md`.
- V1 verdict was **FAIL** for:
  1. `lint:legacy-css-vars` failing on forbidden CSS variable aliases/uses in `src/index.css`.
  2. `lint:test-integrity` failing because `e2e/a11y.spec.ts` was missing from the manifest.
  3. Introduced `(postCall as any)` in `SetupPage.test.tsx`.
- Re-read plan acceptance at `.omo/plans/astryx-web-rebuild.md:472-474`.

## Fix diff reviewed

Read full `git show --format=fuller --find-renames 5cd9eea` diff. Files changed by the fix commit:

- `.omo/evidence/test-baseline-astryx-web-rebuild.json`
- `web/frontend/src/index.css`
- `web/frontend/src/lib/ratings.ts`
- `web/frontend/src/pages/PortfolioPage.tsx`
- `web/frontend/src/pages/__tests__/SetupPage.test.tsx`
- `web/frontend/src/components/portfolio/PortfolioAllocation.tsx`
- `web/frontend/src/components/portfolio/PortfolioBucketManager.tsx`
- `web/frontend/src/components/portfolio/PortfolioHoldingDetail.tsx`
- `web/frontend/src/components/portfolio/PortfolioHoldingsTable.tsx`
- `web/frontend/src/components/portfolio/PortfolioSparkline.tsx`
- `web/frontend/src/components/report/RecommendationCard.tsx`

## Findings

| Severity | File:line | Evidence | Disposition |
|---|---:|---|---|
| — | — | No remaining F2 findings from this re-audit. | APPROVE |

## Re-verification of v1 findings

| V1 finding | Re-check | Result |
|---|---|---|
| Forbidden legacy CSS variables in `src/index.css` | Re-read current `src/index.css`; grep for `border-border-neutral`, forbidden declarations, and `var(--color-accent)` / `var(--color-border)` uses; ran `node scripts/check-legacy-css-vars.mjs`. | Fixed. Script prints `legacy-css-vars: PASS`. Remaining `border-border-neutral` is comment-only at `src/index.css:50`, not a declaration/use. |
| Test-integrity manifest gap for `e2e/a11y.spec.ts` | Re-read `.omo/evidence/test-baseline-astryx-web-rebuild.json`; confirmed `playwrightStatic.fileCount: 6`, `e2e/a11y.spec.ts` entry with `testCount: 20`, `expectCount: 48`, and totals `totalTestCount: 33`; ran `node scripts/check-test-integrity.mjs`. | Fixed. Script prints `test-integrity: PASS`. |
| Introduced `any` cast in `SetupPage.test.tsx` | Re-read `src/pages/__tests__/SetupPage.test.tsx`; current lines 111-116 use `const [, init] = postCall as [string, RequestInit]` and `JSON.parse(init.body as string)` with no eslint-disable or `as any`; ran `npx tsc --noEmit`. | Fixed. Type-check exits 0. |

## Colour-preservation spot check

- Re-read `web/frontend/node_modules/@astryxdesign/theme-neutral/dist/theme.css` and `src/neutralTheme.ts`.
- Neutral root tokens are equivalent:
  - `--color-accent: light-dark(#262626, #ebebeb)` in generated CSS and `['#262626', '#ebebeb']` in source.
  - `--color-text-accent: light-dark(#262626, #ebebeb)` in generated CSS and `['#262626', '#ebebeb']` in source.
- Therefore the `src/index.css` utility-body replacements from `var(--color-accent)` to `var(--color-text-accent)` preserve the current neutral theme colour for these app utility call sites.
- Also checked `@astryxdesign/core/src/tailwind-theme.css`: `border-border` is generated from `--color-border`, so replacements from removed `border-border-neutral` utility classes to `border-border` remain token-backed.

## Full changed-file review checklist

Re-read every source file touched by `5cd9eea`, plus manifest and spot-check files affected by manifest count deltas (`DigestPage.test.tsx`, `PortfolioChart.test.tsx`, `useChartColors.test.tsx`). Checklist result:

| Check | Result |
|---|---|
| Dead code from old styling | PASS — no stale old-style branches found in touched files. |
| Commented-out Tailwind classes | PASS — none found in touched files. |
| `any` introduced to silence React 19 | PASS — grep found no touched-file `any`; only pre-existing `PortfolioPageStates.test.tsx` mock props and prose text in `ReportViewerPage.tsx`. |
| `@ts-expect-error` / `@ts-ignore` | PASS — no matches in `web/frontend/src`. |
| Duplicated colour/spacing literals introduced by fix | PASS — fix is class/token renaming only; no new duplicated literal sets found. Existing dynamic chart/bucket colours are data/token-driven. |
| Components over 250 pure LOC not split | PASS — no new oversized component introduced by fix; touched `PortfolioPage.tsx` is 258 total lines but below the pure-LOC threshold after comments/blanks/imports. |
| Needless Astryx local wrappers with bespoke styling | PASS — none introduced by fix. |
| Removed `.border-border-neutral` still referenced | PASS — grep of `web/frontend/src` found no TS/TSX references; only comment text in `src/index.css`. |

## Required commands

All commands run from `web/frontend` on current HEAD unless noted.

| Command | Result |
|---|---|
| `node scripts/check-legacy-css-vars.mjs` | PASS — `legacy-css-vars: PASS`. |
| `npm run lint:uniformity` | PASS — `uniformity: PASS (0 violations)`. |
| `node scripts/check-test-integrity.mjs` | PASS — `test-integrity: PASS`. |
| `npx tsc --noEmit` | PASS — exit 0; verifies `SetupPage.test.tsx` tuple cast type-checks. |
| `npm run test` | PASS — `Test Files 21 passed (21)`, `Tests 101 passed (101)`. Non-blocking existing jsdom canvas/CSS parse warnings still appear. |
| `npm run test:e2e` | PASS — `33 passed`. Existing Vite CSS minification warning and chunk-size warning still appear, no failures. |

## Notes

- `npm run test:e2e` web server emitted the same class of non-blocking Vite CSS minification/chunk warnings seen previously; Playwright still completed all 33 tests successfully.
- No product files were edited during this re-audit.
