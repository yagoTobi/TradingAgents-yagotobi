# Task 29 Evidence — Delete transitional dark-mode and legacy token shims

**Date:** 2026-07-27  
**Commit:** see git log for `refactor(web): remove transitional dark-mode and legacy token shims`  
**Plan ref:** `.omo/plans/astryx-web-rebuild.md` lines 438–445

---

## Acceptance Grep Results (all zero matches — exit code 1 from grep)

All commands run from `web/frontend/`:

### 1. `grep -rn -- "--legacy-" src/`
```
(no output)
EXIT_CODE=1
```

### 2. `grep -rn "custom-variant dark" src/`
```
(no output)
EXIT_CODE=1
```

### 3. `grep -rn "dark:" src/`
```
(no output)
EXIT_CODE=1
```

### 4. `grep -rn "\.dark\b" src/`
```
(no output)
EXIT_CODE=1
```

---

## Build / Test / E2E Gate Results

### `npm run build`
```
vite v5.4.21 building for production...
✓ 3361 modules transformed.
dist/index.html                     0.83 kB │ gzip:   0.46 kB
dist/assets/index-C1qR7A2O.css    194.07 kB │ gzip:  35.13 kB
dist/assets/index-BEGzQGa8.js   1,403.66 kB │ gzip: 411.58 kB
✓ built in 3.37s
```
Exit: 0

### `npm run test`
```
Test Files  21 passed (21)
      Tests  99 passed (99)
   Duration  9.42s
```
Exit: 0

### `npm run test:e2e`
```
Running 13 tests using 1 worker

  ✓  [chromium] › e2e/app-shell.spec.ts
  ✓  [chromium] › e2e/dashboard-console.spec.ts (3 tests)
  ✓  [chromium] › e2e/digest.spec.ts (4 tests)
  ✓  [chromium] › e2e/report-viewer.spec.ts (3 tests)
  ✓  [chromium] › e2e/theme-cascade.spec.ts (2 tests)

  13 passed (13.0s)
```
Exit: 0

---

## Theme Toggle Playwright Assertion

Verified by `e2e/digest.spec.ts` test #8:
```
✓ [chromium] › e2e/digest.spec.ts:199:1 › theme toggle switches between light and dark
```
And by `e2e/theme-cascade.spec.ts`:
```
✓ [chromium] › theme-cascade.spec.ts:54 › body background resolves from astryx and border token resolves from astryx in light mode
✓ [chromium] › theme-cascade.spec.ts:66 › body background resolves from astryx and border token resolves from astryx in dark mode
```
The `data-theme` flip from `ThemeProvider` + astryx `Theme` mount is confirmed working. Body background in light mode is `rgb(241, 241, 241)` (astryx `--color-background-body`) and dark is `rgb(27, 27, 27)`.

---

## Negative-Gate Proof (per plan QA FAILURE scenario)

### Step 1 — Baseline: gate exits 0 (clean)
```
$ bash -c '! grep -rn "dark:" src/'
Gate exit code: 0
```

### Step 2 — Inject `dark:bg-red-500` into `src/components/report/DebateView.tsx:47`
Added: `bg: 'bg-gray-subtle dark:bg-red-500'`

### Step 3 — Gate exits NON-ZERO, prints offending file
```
$ bash -c '! grep -rn "dark:" src/'
src/components/report/DebateView.tsx:47:  slate:   { border: 'border-gray-ring',   text: 'text-gray-vivid',   bg: 'bg-gray-subtle dark:bg-red-500'   },
Gate exit code: 1
```
Gate correctly catches the regression and prints the offending file.

### Visual no-op check
Built with injected `dark:bg-red-500` and searched compiled CSS:
```
$ grep -oc "dark.bg-red" dist/assets/index-*.css
0
```
No `dark:bg-red` rule was emitted to the CSS bundle. The `@custom-variant dark` machinery is **genuinely gone** — the class is inert in HTML/JS and produces zero visual effect.

### Step 4 — Remove injected utility, re-confirm gate exits 0
```
$ bash -c '! grep -rn "dark:" src/'
Gate exit code: 0
```

---

## Files Changed

| File | Change |
|------|--------|
| `web/frontend/src/index.css` | Removed `@custom-variant dark`, all `--legacy-*` vars from `@theme`/`:root`/`[data-theme="dark"]`, the entire `[data-theme="dark"]` block, old `.dark`-era comments, and `@layer utilities` legacy refs. Added `[data-theme="dark"] .prose { @apply prose-invert; }` in `@layer components`. Scrollbar + body now use astryx tokens. `@theme` aliases backed by astryx tokens (no legacy refs). |
| `web/frontend/src/lib/ratings.ts` | Removed all `dark:` variants from `RATING_STYLES` and `RATING_FALLBACK_STYLE`. |
| `web/frontend/src/components/common/MarkdownRenderer.tsx` | Removed `dark:prose-invert` from className; dark inversion now handled by CSS in `index.css`. |
| `web/frontend/src/components/report/DebateView.tsx` | Updated comment to remove `dark:` substring. |
| `web/frontend/src/context/__tests__/ThemeContext.test.tsx` | Updated line 98 to check `--font-mono` (non-legacy, always defined) instead of `--legacy-color-accent`. |
| `web/frontend/e2e/theme-cascade.spec.ts` | Updated `BODY_BACKGROUND` constants to astryx values (`rgb(241,241,241)` light / `rgb(27,27,27)` dark); updated test names. |

---

## Screenshot Record (10 PNG files, this directory)

All routes in both light and dark mode — the final design record:

| File | Route | Mode |
|------|-------|------|
| `portfolio-light.png` | `/` | light |
| `portfolio-dark.png` | `/` | dark |
| `setup-light.png` | `/tradingagents` | light |
| `setup-dark.png` | `/tradingagents` | dark |
| `dashboard-light.png` | `/tradingagents/dashboard/:jobId` | light |
| `dashboard-dark.png` | `/tradingagents/dashboard/:jobId` | dark |
| `report-viewer-light.png` | `/tradingagents/report/:ticker/:tradeDate` | light |
| `report-viewer-dark.png` | `/tradingagents/report/:ticker/:tradeDate` | dark |
| `digest-light.png` | `/digest` | light |
| `digest-dark.png` | `/digest` | dark |
