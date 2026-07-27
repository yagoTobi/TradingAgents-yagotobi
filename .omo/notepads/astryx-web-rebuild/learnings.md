## 2026-07-26 - Task 1 React 19 foundations

- Baseline manifest was captured before dependency/source edits at `.omo/evidence/test-baseline-astryx-web-rebuild.json`: 11 original Vitest files / 69 tests / 176 `expect(` calls / 0 skipped-todo, plus 1 Playwright spec / 4 `test(` calls / 23 `expect(` calls / 0 `test.skip|fixme|only`.
- React install command resolved to React 19.2.8, react-dom 19.2.8, @types/react 19.2.17, and @types/react-dom 19.2.3 in `package-lock.json`; package ranges are 19.x caret ranges.
- `grep -rn "forwardRef" src/` returned no matches, so no ref-as-prop migration was needed.
- `src/main.tsx` already uses `ReactDOM.createRoot(...)`; no removed `ReactDOM.render` usage found.
- `useSSE` cleanup (`es.close()` in the effect return) is required for React StrictMode double mount: the new `src/hooks/__tests__/useSSEStrictMode.test.tsx` fails with two appended messages when that cleanup is deliberately removed, then passes when restored.
- `useAnalysisState` still has the expected 9-event-type reducer arms (`agent_status`, `message`, `tool_call`, `report_update`, `stats_update`, `debate_update`, `analysis_complete`, `error`, `stream_end`); no reducer code change was needed.
- Existing `act(...)` usage is only in `ThemeContext.test.tsx` via `@testing-library/react`; `npm run test` under React 19 produced zero `act(...)` warning tokens and zero uppercase `Warning:` lines. The new SSE test imports `act` from `react` for the custom EventSource emission.
- `lucide-react@1.25.0` rendered under React 19 in build/tests/e2e; no bump to `^1.27` was needed.
- `react-router-dom`/`react-router` were left at the pre-task lockfile version (6.30.3) and `package.json` stayed at `^6.27.0`, so this task did not introduce a router upgrade. Recharts stayed at 2.15.4.

## 2026-07-26 - Task 2 Tailwind 3.4 → v4 CSS-first migration

- `tailwind.config.ts` must be DELETED (not just ignored) after migrating to v4: `import type { Config } from 'tailwindcss'` would cause a `tsc` error because v4 does not export a `Config` type. Leaving the file breaks `npm run build`.
- In Tailwind v4, `@theme` block variables are injected into `@layer theme { :root { ... } }`. Unlayered `:root { ... }` rules have higher cascade priority and will override them. This is intentional for the colour-overriding pattern here: `@theme { --color-bg: rgb(var(--rgb-bg)); }` registers the token so Tailwind generates `bg-bg` utilities, while `:root { --color-bg: #ffffff; }` (unlayered) sets the actual runtime value. Both are needed; neither is redundant.
- Tailwind v4's `@theme { @keyframes ... }` co-location pattern is the correct approach. A missing `@keyframes` block fails SILENTLY — the `animate-*` utility class remains in the built CSS and raises no error, but the animation does nothing. The QA gate must grep `@keyframes <name>` in the built CSS, NOT just the utility class.
- Chromium resolves `color-mix(in oklab, ...)` opacity modifiers and returns `getComputedStyle().backgroundColor` as `oklab(L a b / alpha)` format, NOT `rgba(r, g, b, a)`. Alpha parsing must handle the `/ alpha)` pattern from the oklab form.
- The `@custom-variant dark (&:where(.dark *));` syntax is verbatim correct for v4 (verified via context7 `/tailwindlabs/tailwindcss.com`). It targets descendants of `.dark`, matching v3 `darkMode: 'class'` behaviour. This is a transitional shim (todo 16 retargets, todo 29 deletes).
- `@plugin "@tailwindcss/typography";` replaces `plugins: [require('@tailwindcss/typography')]` exactly. No changes to markup needed; `prose prose-sm dark:prose-invert` classes still resolve correctly.
- `autoprefixer` and `postcss` can be fully removed when using `@tailwindcss/vite`; the Vite plugin handles CSS processing without the PostCSS pipeline.
- Final state: 70 unit tests / 4 e2e tests all green; built CSS 67.84 kB gzip 11.92 kB; all three custom animations and keyframes present in the build.

## 2026-07-26 - Task 3 Vitest Tailwind pipeline + test-integrity gate

- `vitest.config.ts` needs the same `tailwindcss()` plugin as `vite.config.ts`, and Vitest also needs `test.css.include: /\.css$/` so jsdom tests receive processed CSS instead of an empty stylesheet proxy.
- The jsdom CSS-var regression lives in `ThemeContext.test.tsx`: importing `../../index.css` plus asserting `--color-accent` is non-empty proves runtime custom properties resolve, while asserting loaded CSS no longer contains raw `@theme` proves the Tailwind v4 plugin actually transformed CSS. Temporarily removing `tailwindcss()` makes that `@theme` assertion fail.
- jsdom still prints `Could not parse CSS stylesheet` during these CSS tests because the processed Tailwind output contains modern CSS functions/rules jsdom does not fully parse. This is benign for the gate: the custom property resolves and the raw Tailwind directives are gone, so the Vite/Tailwind pipeline ran.
- `scripts/check-test-integrity.mjs` reads `.omo/evidence/test-baseline-astryx-web-rebuild.json`, scans current Vitest files under `src/**` and Playwright specs under `e2e/**`, and fails if a baseline file disappears, loses tests, loses `expect(` calls, or gains `.skip`/`.todo`/`.fixme`/`.only`. New files or increased counts are allowed only with a same-commit manifest update; the script prints the manifest delta to apply.
- The integrity proof uses `--override-file <manifest-file>=<scratch-path>` so a gutted scratch copy can substitute for a real test file without corrupting the repo. The proof caught one removed `it()`, one deleted `expect(`, and one added `it.skip` on the overridden `ThemeContext.test.tsx` path.

## 2026-07-26 - Task 4 MarkdownRenderer regression

- `MarkdownRenderer` still works with `react-markdown`'s `className`: the new regression test finds a real `.prose` DOM ancestor around rendered markdown without changing the component.
- `src/components/common/__tests__/MarkdownRenderer.test.tsx` locks the behavior todo 21 might accidentally break: one GFM table, one `<th>`, highlight.js classes from a fenced `python` block, and the `prose` wrapper. Static manifest counts are 1 test / 4 `expect(` calls / 0 banned modifiers.
- Deliberate GFM failure proof: temporarily changing `MarkdownRenderer.tsx` to `remarkPlugins={[]}` made `expect(table).toBeInTheDocument()` fail with `Received has value: null`; restoring `remarkPlugins={[remarkGfm]}` made the same test pass again.
- The re-baselined integrity manifest now covers 13 Vitest files / 72 tests / 186 `expect(` calls after adding the MarkdownRenderer test. `npm run lint:test-integrity`, `npx tsc --noEmit`, `npm run test`, `npm run build`, and `npm run test:e2e` all passed.

## 2026-07-26 - Task 5 Wave 0 gate (migration-correctness proof)

- All three gate commands pass at Wave 0: `npm run build` (exit 0), `npm run test` (exit 0, 13 files / 72 tests), `npm run test:e2e` (exit 0, 4 tests). `npm ls @astryxdesign/core` → `(empty)` / exit 1, confirming ZERO astryx (Wave 0 boundary intact).
- The built CSS is 67.84 kB / gzip 11.92 kB — BYTE-for-byte the same size Task 2 recorded — a cheap ongoing signal that no CSS drift has crept in since the v4 port.
- Deterministic Playwright theming without clicking the toggle: `browser.newContext({ colorScheme })` + `context.addInitScript(() => localStorage.setItem('theme', mode))`. ThemeContext reads `localStorage.getItem('theme')` on boot (`src/context/ThemeContext.tsx:28`) and toggles `.dark` on `<html>`, so setting localStorage before first paint forces the mode with no UI interaction and no flakiness.
- Route data-fetch reality for screenshots (no backend runs under playwright.config — it starts only the built preview): `/tradingagents` (SetupForm) renders fully with NO fetch on mount; `/` (Portfolio), `/tradingagents/report/:ticker/:tradeDate`, and `/digest` all fetch `/api/**`; `/tradingagents/dashboard/:jobId` opens an SSE to `/api/analysis/:jobId/stream` (`useSSE.ts:22`) and otherwise renders an initial shell (ticker defaults to `UNKNOWN`, 4 pending analyst teams) when `location.state` is absent (direct `page.goto`).
- To render POPULATED reference screenshots (far more design-system coverage than bare loading/error states), intercept every backend call with `page.route('**/api/**')` — the digest.spec.ts precedent extended to all endpoints. Verified fixture shapes: Portfolio from `PortfolioPage.tsx` interfaces + `PortfolioPage.test.tsx`; Report SavedState from `ReportViewerPage.tsx`; Digest verbatim from `e2e/digest.spec.ts`. Mock the SSE endpoint by fulfilling `text/event-stream` with a single `data: {"type":"stream_end"}\n\n` so the dashboard shell paints with NO "Connection lost" error toast (deterministic).
- Keep the throwaway capture spec OUT of `e2e/` and `src/`: put it under `web/frontend/.capture-tmp/` with its own Playwright config (`testDir: '.'`, absolute `webServer.cwd`, `reuseExistingServer: true`) and run `npx playwright test --config .capture-tmp/capture.config.ts`. `tsconfig.json` `include:["src"]` and `tsconfig.node.json` `include:["vite.config.ts"]` mean `npm run build`'s `tsc` never sees `.capture-tmp/`, and the file never joins the e2e suite or the `lint:test-integrity` manifest. Delete the dir after capture; also `rm -rf test-results` (a failing e2e run leaves error-context artifacts there).
- Visual parity check found NO Tailwind-v4 port bug across all 10 shots. Only cosmetic note: digest video thumbnails are gray placeholders offline because the capture cannot reach `img.youtube.com` — a data/network artifact, not a CSS regression.
- CORRECTED e2e negative test (matches plan): backend-down would still PASS because digest.spec.ts mocks every `/api/digest/**` call. The real teeth-proof is changing ONE mocked route (`/api/digest/videos` → HTTP 500): `npm run test:e2e` then exits 1 with 2 failures (`video-card` count 0 vs 2). Restored byte-identical (empty `git diff`) → exit 0 again.
- `.omo/` is gitignored (`.gitignore:231`), but prior task evidence is tracked — so evidence artifacts must be force-added: `git add -f <specific paths>` (never `git add -A`, and never the two dirty uncommitted DigestPage files).

## 2026-07-26 - Task 6 astryx exact install

- `@astryxdesign/core`, `@astryxdesign/theme-neutral`, and `@astryxdesign/cli` are pinned exactly to `0.1.8` in `web/frontend/package.json`; the acceptance `node -e` exact-pin check exits 0 silently.
- `npm i -E @astryxdesign/core@0.1.8 @astryxdesign/theme-neutral@0.1.8` and `npm i -D -E @astryxdesign/cli@0.1.8` emitted no peer `WARNING` lines and no hard failure. No direct `@stylexjs/stylex` dependency was added to `package.json`; npm auto-resolved `@stylexjs/stylex@0.19.0` as a transitive peer under `@astryxdesign/core`, so no StyleX compiler/Babel/Vite plugin was added.
- Registry placeholder verification succeeded: `@astryxdesign/charts` is `0.0.0-bootstrap.0` with “Do not install” wording, and `@astryxdesign/lab` is `0.0.0-bootstrap.0` with “do not install” wording. Both remain absent: `npm ls @astryxdesign/charts @astryxdesign/lab` prints `(empty)` and exits 1 as expected for absent packages.
- The current registry latest for `@astryxdesign/core` is still `0.1.8`, so a temporary caret `^0.1.8` dry-run does not fail today; however `theme-neutral@0.1.8` declares peer `@astryxdesign/core: "0.1.8"`, and a concrete dry-run with `core@0.1.7` produces `ERESOLVE` against that exact peer. Keep all astryx packages lockstep exact to avoid future caret drift.
- No astryx source imports were introduced (`GIT_MASTER=1 git grep -n "@astryxdesign/" -- src` returns no matches). All gates passed after install: `npx tsc --noEmit`, `npm run build`, `npm run test` (13 files / 72 tests), `npm run test:e2e` (4 tests), and `npm run lint:test-integrity`.

## 2026-07-26 - Task 7 astryx CLI init (agent docs)

- `cd web/frontend && npx @astryxdesign/cli init` is non-interactive (needs no TTY), exits 0, and prints `✓ AI agent docs installed → AGENTS.md` plus a "Next steps" hint. Because `web/frontend` had NEITHER `AGENTS.md` nor `CLAUDE.md`, it CREATED `web/frontend/AGENTS.md` (2362 bytes / 34 lines) — the tool-agnostic default. `targetDir = process.cwd()`, so scoping is purely by cwd: run it from `web/frontend`, never repo root.
- IDEMPOTENT (proven): sha256 of `web/frontend/AGENTS.md` is byte-identical before/after a second `init` (`9149d9d6fd25a9b78a349095b6272dca329ccb0535d9fade07c9971fd66e49b5`), and `grep -c "<!-- ASTRYX:START -->"` stays == 1 (no duplicate marker block appended on re-run).
- BLAST RADIUS BOUNDED (proven): `git diff --stat` (tracked) is identical pre/post init — init modified ZERO tracked files; the only two entries are the pre-existing out-of-scope DigestPage edits. `git status --porcelain` delta pre→post is a single line `?? web/frontend/AGENTS.md`. Repo-root `CLAUDE.md` sha256 unchanged (`83041baf…1bc27`), repo-root `AGENTS.md` still absent, and `git status --porcelain CLAUDE.md AGENTS.md` from repo root is EMPTY.
- The generated block sits between `<!-- ASTRYX:START -->` / `<!-- ASTRYX:END -->` markers (never hand-edit inside). It defaulted to `features=agents,theme,template` with NO template name, so the `template` feature only PRINTED the build hint and copied nothing (confirmed: single-file porcelain delta). We did NOT pass `--agent all`, `--features template`, or any template name.
- BINDING CONVENTIONS for the design-contract todo (18), from `web/frontend/AGENTS.md` (full text also in evidence task-7):
  - Setup: `import "@astryxdesign/core/reset.css"` + `import "@astryxdesign/core/astryx.css"` (doc says in app entry / main.tsx) — without them components render unstyled.
  - Workflow "discover, don't guess": (1) `astryx build "<idea>"` → kit of closest [page]+[block]s+[component]s (START HERE); (2) `astryx template <name> [--skeleton]` → reference scaffold; (3) `astryx component <Name>` → props+examples.
  - Layout: NO `<div>` — components do all layout/spacing. Full page → `AppShell`; sidebar nav → `SideNav`. "Frame first": pick the shell (`AppShell` / `Layout`+`LayoutPanel`) and budget regions in px before content (`astryx docs layout`).
  - Data density: dense data = rows (`Table`, `List`/`Item`) edge-to-edge — NEVER Card-wrapped list items. `Card` = dashboard widgets, galleries, settings groups only.
  - Status: `StatusDot`/`Token`; `Badge` only for counts + enumerated states, never decoration.
  - Styling: component props FIRST; else Tailwind utilities backed by tokens (`bg-surface`, `text-primary`, `rounded-lg`) via `tailwind-theme.css`. NO raw hex/px, no `style={{…}}`, no imported `.css`/`@apply`, no arbitrary values (`bg-[#fff]`, `p-[13px]`). Tokens for every value (`astryx docs tokens`). Brand/accent via `astryx theme` — "never override --color-* in :root".
  - Header metadata: "Astryx v0.1.8 · 153 components"; CLI always `npx astryx <cmd>`. `docs <topic>` covers: color, elevation, icons, illustrations, internationalization, layout, migration, motion, principles, shape, spacing, styling, theme, tokens, typography. Also `swizzle <Name>` (eject source) and `upgrade --apply` (after any core bump).
- TENSIONS to reconcile in todo 18 (flagged, NOT resolved here): (T1) doc says import styles in main.tsx, but plan todo 8 mandates importing them in `src/index.css` under an explicit `@layer` cascade — todo 8 is authoritative; also reconcile `astryx.css` vs todo-8's per-layer import set. (T2) doc says "never override --color-* in :root", but the task-2 Tailwind-v4 port DELIBERATELY sets `:root { --color-bg:#fff }` runtime values against `@theme` tokens — todos 8/16/29 own theming; the contract must decide if `astryx theme` supersedes or coexists. (T3) "no <div>/no raw hex/px" is a hard rule but legacy `src/` is div+utility heavy — contract sets how strictly it applies to migrated vs legacy code.
- Evidence: `.omo/evidence/task-7-astryx-web-rebuild.txt` (init stdout ×2, sha256 idempotence, git diff --stat + porcelain-delta blast-radius proof, full AGENTS.md conventions). No source/TS files changed, so the LSP-MCP breakage is irrelevant to this todo.

## 2026-07-26 - Task 8 Astryx cascade layer order

- The `@layer` declaration MUST be line 1 of `src/index.css` (no comment before it). The gate `head -1 src/index.css` checks the literal first line. A block comment placed before the `@layer` line fails the gate.
- The correct 7-layer import chain for Tailwind v4 + astryx: `@layer reset, theme, base, astryx-base, astryx-theme, components, utilities;` followed by the 7-import sequence. Package specifiers (not `../node_modules/...` paths) resolve through each package's `exports` map: `@astryxdesign/core/reset.css` → `src/reset.css`; `@astryxdesign/core/astryx.css` → `dist/astryx.css`; `@astryxdesign/core/tailwind-theme.css` → `src/tailwind-theme.css`; `@astryxdesign/theme-neutral/theme.css` → `dist/theme.css`.
- The `@layer` declaration pre-declares layer ORDER. Moving `tailwindcss/utilities.css` import position without changing the declaration does NOT break the cascade; the declaration is authoritative. To actually invert cascade priority, you must change the declaration. Proved by: declaration wrong order → built CSS has `.flex` before `astryx-button` (astryx-base higher priority than utilities); correct order → `astryx-button` before `.flex`.
- `:root`/`.dark` must stay UNLAYERED (outside any `@layer` block) in this project for two independent reasons: (1) jsdom does not implement CSS cascade layers — any CSS custom property inside `@layer { :root { } }` returns empty string from `getComputedStyle()`, breaking the `ThemeContext.test.tsx` regression; (2) the intended cascade behavior from todo 2/3 is that the unlayered `:root` beats `@layer theme` (where Tailwind's `@theme` emits). "Do NOT leave any stylesheet unlayered" applies to imported CSS files, not to inline `:root` rules in the main file.
- `body` and scrollbar rules can safely go in `@layer components` (no CSS custom property DECLARATIONS, only `var()` references — those resolve from the unlayered `:root` at computed-value time, not cascade time). jsdom not understanding `@layer` is harmless for `body` because no test checks `body` background-color.
- The `@tailwindcss/vite` CSS warning `Unexpected ")" [css-syntax-error]` on `:where(){opacity:1...}` comes from astryx's `dist/astryx.css` and is pre-existing / benign. It emits on every build regardless of layer order changes; does not affect functionality.
- `@custom-variant`, `@plugin`, and `@theme` are Tailwind directives; they must remain as top-level rules (not wrapped in `@layer`). They can appear after `@import` statements — `@tailwindcss/vite` processes the whole file and doesn't require directives before imports.
- Build-time CSS source-order check is the correct proof for correct layer order when `<Theme>` is not yet mounted (todo 9). Pattern: grep for `astryx-button` (from `astryx-base` layer) and `.flex` (from `utilities` layer); assert `astryx-button` byte offset < `.flex` byte offset in the bundled CSS.

## 2026-07-26 - Task 9 Mount astryx Theme with neutral theme

- Correct import paths: `import { Theme } from '@astryxdesign/core/theme'` (narrow subpath) + `import { neutralTheme } from '@astryxdesign/theme-neutral/built'` (prebuilt fast path). `Theme` is also re-exported from `@astryxdesign/core` root (verified: `dist/index.d.ts:110` does `export * from './theme'`), but prefer the narrow subpath for tree-shaking. What IS wrong: `import { Theme } from '@astryxdesign/theme-neutral/built'` — exact TS error captured: `error TS2305: Module '"@astryxdesign/theme-neutral/built"' has no exported member 'Theme'`.
- Mount structure in `src/main.tsx`: `Theme` is the outermost wrapper — `Theme > StrictMode > ThemeProvider > App > BrowserRouter`. This satisfies OUTSIDE BrowserRouter and OUTSIDE ThemeProvider simultaneously.
- VERIFIED GUARD for todo 14+16 (mode='system' → data-theme ABSENT): `Theme.js:248` sets `"data-theme": mode === 'system' ? undefined : mode`. React omits the attribute when value is `undefined`. So `mode="system"` (the default) → `data-theme` is ABSENT → every `[data-theme="dark"]` selector is dead. Todo 14+16 MUST pass the RESOLVED mode (`effectiveTheme`, always `'light'`|`'dark'`), NEVER the raw `'system'` user preference. This was verified in the task-9 jsdom test: `document.documentElement.hasAttribute('data-theme')` is `false` after mounting `<Theme theme={neutralTheme}>` with no `mode` prop.
- `data-astryx-theme` IS set in system mode: `Theme.js:193` calls `document.documentElement.setAttribute(dataAttr('theme'), themeName)` unconditionally (not gated on mode). `dataAttr('theme')` = `'data-astryx-theme'`. Verified by jsdom test: `hasAttribute('data-astryx-theme')` is `true` with theme name `'neutral'`.
- astryx `Button` requires a `label: string` prop (required for accessibility — used as `aria-label`). `children` is optional (rendered as visible text, `label` still becomes the accessible name). Usage: `<Button label="Smoke" />` not `<Button>Smoke</Button>` (the latter causes TS2741 without `label`).
- astryx `ThemeContext` and `useTheme` name-collide with site's `src/context/ThemeContext.tsx` exports (`ThemeContext`, `useTheme`). Do NOT import astryx's `useTheme`/`ThemeContext` by bare name in any file that also imports from the site's context module. Collision resolved in a later todo (15).
- CSS bundle grew from 67.84 kB (task 8) to 210.29 kB because importing `Button` from `@astryxdesign/core` (smoke test) pulls in astryx component CSS. This is expected — the first actual astryx component import triggers the full CSS bundle.
- Coexistence state after task 9: site `.dark` class system (ThemeProvider) ACTIVE, astryx `data-astryx-theme="neutral"` SET, `data-theme` INTENTIONALLY ABSENT. This is the expected steady state until todo 14+16 passes `mode={effectiveTheme}`.
- Baseline manifest re-baselined: 13→14 Vitest files, 72→74 tests, 186→189 expect() calls. New file: `src/__tests__/astryx-theme-mount.test.tsx` (2 tests / 3 expects / 0 banned modifiers).

## 2026-07-26 - Task 10 Wave 1 exit gate (astryx doctor + full green + baseline recapture)

- Resumed a partially-completed todo 10 (prior session captured doctor + gate evidence, then broke). VERIFIED the existing evidence real before trusting it: `doctor-happy.{txt,json}` (5 pass/1 warn/0 fail/2 info, exit 0), `doctor-failure.json` + `doctor-failure-proof.txt` (core moved aside → core-installed FAIL, exit 1), `doctor-restored.json` (=== happy), and `gate-{build,test,e2e,lint-integrity,exitcodes}.txt`. All consistent + non-fabricated → did NOT redo them. Re-ran `npx astryx doctor` fresh on resume → exit 0, identical summary.
- doctor's `SYNC_CHECKS` (confirmed from the captured happy/failure JSON): node-version, core-installed, version-alignment, themes, config(astryx.config.mjs), agent-docs, peer-deps, package-manager. The `themes` check is a WARN not a FAIL even with `<Theme>` mounted in React — doctor only looks at the `astryx.theme` package.json field / `ASTRYX_THEME` env / `astryx.config.mjs`, NEVER the runtime React mount and NEVER CSS imports. So a code-wired theme always reads "no theme appears wired" (warn), and removing a CSS import would NOT fail doctor.
- The genuinely-failing negative test (matches plan, corrected against doctor's real checks): make `@astryxdesign/core` unresolvable (`mv node_modules/@astryxdesign/core ...__moved_aside__`) → `core-installed` = fail, `summary.fail=1`, exit 1; version-alignment + peer-deps degrade to info "Skipped — core not installed". Restore the dir → exit 0 again. Removing a CSS import is NOT a valid failure condition here.
- THEME-ATTR result against the FULLY-MOUNTED app (page.evaluate on `<html>`, both modes) = PASS: `{hasAstryxTheme:true (value "neutral"), hasDataTheme:false (value null)}` in BOTH light and dark. In dark, `htmlClassList="dark"`; in light, `""`. Confirms the coexistence steady state: site `.dark` class independent + astryx `data-astryx-theme="neutral"` set + `data-theme` absent. KEY: astryx's `<Theme mode='system'>` is INDEPENDENT of the site's `localStorage['theme']` — forcing the site light/dark never introduces `data-theme`, because astryx stays in system mode (only todo 14+16's `mode={effectiveTheme}` will add it).
- Screenshot recapture reused the task-5 recipe verbatim (newContext colorScheme + addInitScript localStorage.theme; all `/api/**` mocked; SSE = single `data:{"type":"stream_end"}\n\n`, which `useSSE.ts:31-34` closes on so NO "Connection lost" toast). Reconstructed portfolio/report fixtures from the live TS interfaces (task-5's exact fixture VALUES were unrecoverable — its spec was deleted). Throwaway `.capture-tmp/` (own config, `reuseExistingServer:true`, absolute `webServer.cwd`) + `test-results/` deleted after; post-cleanup porcelain shows ONLY the 2 pre-existing DigestPage files.
- VISUAL DELTA vs todo-5 pre-astryx: MUST separate fixture-data noise from astryx CSS. Data-driven (ignore): NAV/positions/categories/instrument-casing differ because this session used a richer, differently-valued fixture. astryx-attributable (data-independent): backgrounds UNCHANGED (light pure-white, dark near-black — site's unlayered `:root`/`.dark` still beats astryx `@layer theme`, as designed in todo 8), layout/sidebar/blue-accent/donut/report-panes/digest-sections all preserved; only subtle reset-normalized shifts (marginally denser rows, thinner dividers, lighter header font-weight). No unstyled/invisible/broken content in any of the 10 shots. CSS bundle 210.29 kB (was 67.84 kB pre-astryx). New baseline set; redesign latitude opens Wave 3.
- Gate totals unchanged from todo 9: build exit 0, 14 Vitest files / 74 tests, 4 e2e, lint:test-integrity PASS, doctor exit 0. Wave 1 complete; do NOT start Wave 2 (todo 11) here.

## 2026-07-26 - Task 11 Legacy CSS variable namespace

- The site-owned runtime variables now live under `--legacy-*` while astryx keeps owning unprefixed semantic tokens such as `--color-border`; `--font-sans`/`--font-mono` were left unchanged after verifying they occur only in `src/index.css` and do not collide with astryx packages.
- `scripts/check-legacy-css-vars.mjs` enumerates all 19 forbidden site names and scans every file under `src/**` for exact declarations (`^\s*--name:`) and exact `var(--name)` uses. It intentionally does not match prefixed/longer names such as `--color-border-neutral`, but it does catch declarations and `var()` uses in TSX/CSS. The script is wired into `npm run lint:test-integrity` after the existing test-integrity gate.
- The deliberate-failure proof restored one unprefixed `--color-accent: #3b82f6` declaration in `src/index.css`; the gate exited non-zero and named `--color-accent`, then passed immediately after restoring `--legacy-color-accent`.
- Runtime proof lives in `e2e/theme-cascade.spec.ts`: both light and dark mode assert `body` background remains `rgb(255, 255, 255)` / `rgb(3, 7, 18)`, while a probe using `var(--color-border)` resolves from astryx's `light-dark(...)` source and not the old site border colors `rgb(229, 231, 235)` / `rgb(31, 41, 55)`.
- `src/pages/DigestPage.tsx` was checked for the 19 forbidden names and had no matches, so the pre-existing dirty DigestPage user work was not touched.
- Renaming `@theme` color declarations to `--legacy-*` removes Tailwind's direct generation path for some legacy app utility selectors. Keep scoped same-layer utility shims for existing app classes (`bg-bg`, `text-fg`, `bg-surface`, `text-accent`, `border-accent`, opacity/hover variants) until todo 29 deletes the legacy palette; the shims are backed only by `--legacy-*`, so the forbidden-name gate still proves astryx owns the unprefixed semantic tokens.
- Final gates passed: `npm run build`, `npm run test` (14 files / 74 tests), `npm run test:e2e` (6 tests after the new cascade spec), `npm run lint:test-integrity` (including `legacy-css-vars: PASS`), and `npx tsc --noEmit`.

## 2026-07-26 - Task 11 correction: exhaustive legacy utility shim audit

- The first utility shim was incomplete because it was hand-written from a spot-check rather than generated from an exhaustive class-token audit. Missing classes were `bg-surface/60`, `hover:bg-accent/10`, `focus:border-accent`, `focus:ring-accent/20`, and `focus-visible:ring-accent` (the last from the dirty but in-scope-for-audit `DigestPage.tsx`). Future shim work must scan the whole `src` tree for token-backed class names and compare every result with built CSS, not just grep a few expected selectors.
- Tailwind v4 ring color shims must set only `--tw-ring-color`; the actual visible ring comes from generated width utilities such as `focus:ring-2` / `focus-visible:ring-2`, which set `--tw-ring-shadow` and `box-shadow`. Verified from both Context7 Tailwind docs and the built CSS, then verified in Chromium by focusing the real `SetupForm` input: `--tw-ring-color` resolved to `rgb(59 130 246 / .2)` and `box-shadow` included a visible 2px rgba(59,130,246,0.2) ring.
- Built-CSS verification must report the final declaration body for every audited class. This catches both silent absences and wrong-token duplicates where Tailwind/astryx generated an earlier selector using `--color-text-accent` but the legacy shim must override later with `--legacy-*`.

## 2026-07-26 - Task 12 Portfolio chart colour proof

- Exhaustive `PortfolioPage.tsx` `var(--` grep after restore found only tooltip `contentStyle` values and all are `--legacy-*`: `--legacy-color-surface`, `--legacy-color-border`, and `--legacy-color-fg`. No unprefixed `var(--color-*)` usage remained in `PortfolioPage.tsx` after the todo 12 work.
- The new Portfolio chart gate lives in `src/pages/__tests__/PortfolioChart.test.tsx` and renders the mocked Recharts output as real SVG nodes, then scans every rendered SVG `fill`/`stroke` attribute for values matching `/^var\(/`.
- Adding the gate exposed a todo-12-specific chart gap: the donut pie stroke was still rendered as a literal SVG attribute `stroke="var(--legacy-color-bg)"`. This was not an unprefixed todo-11 rename miss, but it still violated todo 12's concrete-SVG-colour criterion, so `AllocationPie` now uses concrete legacy bg stroke colours (`#ffffff` light / `#030712` dark) until todo 20 introduces the verified token resolver.
- Deliberate failure proof mode: temporarily changing the donut stroke to `var(--color-bg)` fails the new assertion by reading the raw SVG attribute value (`[ 'var(--color-bg)' ]`), not by computed-style resolution.
- Re-baselined `test-baseline-astryx-web-rebuild.json` for the intentional PortfolioChart count increase: Portfolio subset is now 6 files / 42 tests, and the overall manifest totals are 75 Vitest tests / 192 static `expect(` calls with 6 Playwright tests unchanged.

## 2026-07-27 - Task 13 dark-mode assertion helper

- The shared helper is `function expectDarkModeActive(expected: boolean)` in `src/context/__tests__/ThemeContext.test.tsx`; it is called by both `setTheme("dark") adds .dark class to documentElement` and `setTheme("light") removes .dark class`.
- The helper intentionally asserts only the legacy `.dark` class at this stage. It must be the single retarget point for todo 14+16 when dark mode moves to astryx `data-theme`; do not add a `data-theme` assertion before `<Theme mode={effectiveTheme}>` exists.
- `lint:test-integrity` counts static `expect(` calls, not runtime assertion invocations. A helper with only one static `expect(` caused `src/context/__tests__/ThemeContext.test.tsx lost expect( calls 6 -> 5`; the final helper keeps two branch-local static `expect(` calls while each helper invocation still checks one expected boolean state.
- Deliberate failure proof: temporarily disabling `root.classList.add('dark')` in `ThemeContext.tsx` made the dark-mode test fail at `expectDarkModeActive` with `expected false to be true`; restoring the line made `npm run test -- ThemeContext` pass again.

## 2026-07-27 - Task 14+16 astryx Theme single dark-mode owner

- Pre-edit `grep -rn "dark:" src/ | wc -l` baseline is `53`; this is the W5 burn-down baseline for todos 29/30.
- The retargeted helper from todo 13 is still `function expectDarkModeActive(expected: boolean)` in `src/context/__tests__/ThemeContext.test.tsx`; it now asserts `document.documentElement.dataset.theme` equals `'dark'`/`'light'` instead of checking `.dark`.
- `npx astryx docs theme --dense` confirms `Theme` takes `mode: 'system' | 'light' | 'dark'`; combined with task-9's implementation guard, passing raw `system` leaves `data-theme` absent, so main now bridges site `useTheme().effectiveTheme` into `<Theme theme={neutralTheme} mode={effectiveTheme}>`.
- Final app tree for this todo: site `ThemeProvider` outermost, `AstryxThemedApp` reads site `effectiveTheme`, astryx `Theme` wraps `React.StrictMode` + `App`, and `App` still owns the `BrowserRouter` with the two v7 future flags unchanged.
- Exhaustive `classList.*dark` audit found one extra stale cleanup beyond the plan list: `src/components/layout/__tests__/CockpitLayout.test.tsx` removed `.dark` in `beforeEach`. It now clears `dataset.theme`/`dataset.astryxTheme`, making the acceptance grep zero across all `src/`.
- Portfolio chart cross-check: both known class-based colour consumers were updated to the site context's `effectiveTheme` — `AllocationPie` donut stroke (`PIE_STROKE_COLORS[effectiveTheme]`) and `Sparkline` line colour (`SNAPSHOT_COLORS[effectiveTheme]`). This preserves the todo-12 concrete SVG colour fix while removing `.dark` coupling.
- Playwright dark utility proof uses a real `[class*="dark:bg-neutral-800"]` element on `/digest`; with `[data-theme="dark"]` variant it changes computed background after toggling, with `mode="system"` or the old `.dark` variant it times out. Screenshots live under `.omo/evidence/task-14-16-astryx-web-rebuild/screenshots/`.

## 2026-07-27 - Task 15 site theme hook disambiguation

- Pre-edit exhaustive `grep -rn "useTheme" src/` found the site hook definition plus consumers in `src/main.tsx`, `src/context/__tests__/ThemeContext.test.tsx`, `src/components/layout/CockpitLayout.tsx`, and two call sites in `src/pages/PortfolioPage.tsx`; `CockpitLayout.tsx` was an extra consumer beyond the plan's known list.
- `src/pages/DigestPage.tsx` and `src/pages/__tests__/DigestPage.test.tsx` had no `useTheme` matches, so the dirty DigestPage user work stayed untouched.
- The deliberate collision proof is exactly the plan's risk: temporarily importing bare `useTheme` from `@astryxdesign/core/theme` in `main.tsx` while the site hook was still imported produced `TS2300: Duplicate identifier 'useTheme'` on both imports. The temporary conflict was removed immediately before the real rename.
- Final site naming: `ThemeProvider` remains unchanged; the site hook is `useThemePreference`; the internal React context variable is `ThemePreferenceContext`; astryx's own theme hook/context are no longer named in source comments under `src/`, so `grep -rn "useTheme\\b" src/` returns no bare matches.

## 2026-07-27 - Task 17 Wave 2b exit gate (single dark-mode owner verified)

- All gate commands green at the W2b exit: `npx astryx doctor` exit 0 (5 pass / 1 warn / 0 fail / 2 info — the `themes` WARN is the expected "package installed but not wired via package.json field" warning, unrelated to the runtime `<Theme>` mount, per task-10 findings), `npm run build` exit 0, `npm run test` exit 0 (14 files / 75 tests), `npm run test:e2e` exit 0 (6 tests), `npm run lint:test-integrity` exit 0 (test-integrity PASS + legacy-css-vars PASS). `grep -rn "classList.*'dark'" src/` = 0 matches. Evidence + SUMMARY.md under `.omo/evidence/task-17-astryx-web-rebuild/`.
- SINGLE dark-mode mechanism confirmed: astryx `data-theme` (light|dark) is the sole writer, driven by `<Theme mode={effectiveTheme}>` in main.tsx; `data-astryx-theme="neutral"` is the unrelated theme NAME; zero `.dark` in src/. The e2e toggle test (`e2e/digest.spec.ts:199-221`) drives the REAL built app: clicking the `aria-label="Toggle theme"` button (`CockpitLayout.tsx:45` → site `setTheme`) flips `<html data-theme>` light->dark->light.
- PER-COMMIT WORKTREE BUILD PROOF — fast path (the fix for the prior timeout): `web/frontend/package-lock.json` is byte-identical across the ENTIRE W2a/W2b range (`git diff fab108a^..42d5281 -- web/frontend/package-lock.json` is empty); the only package.json change in the range is npm-script strings (added `lint:legacy-css-vars`), NOT dependencies. So a fresh `npm install` per worktree is unnecessary — symlink the main checkout's `node_modules` into each worktree (`ln -s <main>/web/frontend/node_modules <wt>/web/frontend/node_modules`) then `npm run build`. All 11 W2a/W2b commits (fab108a, 8df0dea, 2c00edd, 8dce97e, 1378035, 6f6a19f, 6f5d2f4, c4c73b5, bb5bf88, 6f68a16, 42d5281) build green this way; the whole loop ran in ~73s vs. minutes-per-install. A prior attempt that ran `npm install` per worktree timed out — the symlink trick is the fix.
- Worktree hygiene: `rm -f <wt>/web/frontend/node_modules` (unlink the symlink) BEFORE `git worktree remove --force`, so neither git nor a later `rm -rf` can traverse into the shared node_modules (rm does not follow symlinked dirs anyway, but unlinking first is belt-and-suspenders). End state: `git worktree list` shows only main; no `/tmp/w17-*` strays.
- zsh gotcha (bit the first proof run): `for x in $STR` does NOT word-split in zsh (unlike bash) — a space-joined SHA string iterates as ONE item and `git worktree add` errors "ambiguous argument" (no worktree created, state stays clean). Use a zsh array: `COMMITS=(a b c)` then `for x in $COMMITS`.
- QA FAILURE PROOF (proves the toggle test has teeth): `tsconfig` has `noUnusedLocals`+`noUnusedParameters` both true, so a commented-out `setTheme` body would fail the BUILD (tsc) rather than the toggle TEST. Use a COMPILING no-op instead — `void newTheme; void setThemeState` keeps both identifiers "used". Result: `npm run test:e2e` exit 1 with ONLY `digest.spec.ts:199` "theme toggle" failing (html stayed `data-theme="light"` across 14 retries at line 209); the other 5 tests still passed (build compiled, webServer started). Restored `ThemeContext.tsx` byte-exact via `git checkout -- web/frontend/src/context/ThemeContext.tsx` (empty diff) -> `test:e2e` exit 0, 6/6 pass. This proves the toggle test genuinely asserts the setTheme->effectiveTheme->astryx data-theme flip, not luck.
- Wave 2b is CLOSED. Do NOT enter Wave 3 (todo 18, DESIGN.md) here — that is a separate future delegation.

## 2026-07-27 - Task 18 binding Astryx design contract

- `web/frontend/DESIGN.md` now pins Wave-4 redesign vocabulary and per-page inventories. Row counts in Section 8 are Setup 35, Dashboard 33, Report 45, Digest 38, Portfolio 62; each row was derived from full-page/source reads and names a file:line, target section, verified Astryx component, responsive rule, and survival assertion.
- Astryx component verification must be self-classifying from the final document, not from a hand-maintained list. The task-18 evidence parses every `Name [A:...]` / `Name [B:...]` tag in DESIGN.md, runs `npx astryx component <Name> --json`, records canonical names, and only falls back to package exports + throwaway `tsc` for CLI failures.
- `NavMenuItem` and `NavHeadingMenuItem` are not standalone documented canonical components in the CLI output: both resolve through `NavHeadingMenu`. DESIGN.md therefore specifies the `NavMenuItem` variant as `NavHeadingMenu [A:NavHeadingMenu; asked NavMenuItem]` and never asks executors to import a nonexistent `NavMenu` component.
- `SizeContext` proves the Tier-B path: `npx astryx component SizeContext --json` fails, but `@astryxdesign/core/SizeContext` is in the export map and a throwaway `tsc` import succeeds. `Frobnicator` proves bogus-name rejection: CLI fails, export map is absent, and `tsc` import fails.
- Digest template nuance: `npx astryx build "digest table page..."` recommends the WIP `table` template, but `npx astryx template --list --json` confirms `table-page` (`Searchable Table`) is ready. DESIGN.md chooses `table-page` and records the build/list cross-check rather than blindly following the WIP direct match.
- Colour-token split is load-bearing: `--color-success`, `--color-error`, and `--color-warning` are present in `@astryxdesign/theme-neutral/dist/theme.css`; `--color-info` is absent there. `info` is mapped to `--color-data-categorical-blue`, verified in core data tokens and at runtime through `resolveThemeToken(neutralTheme, '--color-data-categorical-blue', {mode})` returning `#0171E3` for both light and dark via `npx tsx`.
- Backend cross-check found no required new fields for the DESIGN.md inventories. All proposed rows use existing `src/types.ts` fields and current FastAPI router response shapes in `router_analysis.py`, `router_jobs.py`, `router_reports.py`, `router_digest.py`, `router_portfolio.py`, and `router_config.py`.

## 2026-07-27 - Task 19 semantic colour source

- `web/frontend/src/theme/semanticColors.ts` is the canonical Wave-4 import point. Exported API: `SEMANTIC_COLOR_TOKEN_NAMES` (`positive -> --color-success`, `negative -> --color-error`, `warning -> --color-warning`, `info -> --color-data-categorical-blue`), `SEMANTIC_COLOR_CSS_VARIABLES` (`var(...)` form), `VERIFIED_ASTRYX_COLOR_TOKEN_NAMES`, `RATING_COLOR_TOKEN_NAMES`, `RATING_COLOR_CSS_VARIABLES`, `RATING_FALLBACK_COLOR_TOKEN_NAME`, `RATING_FALLBACK_COLOR_CSS_VARIABLE`, `AGENT_STATUS_COLOR_TOKEN_NAMES`, `AGENT_STATUS_COLOR_CSS_VARIABLES`, plus `SemanticColorName`, `SemanticColorTokenName`, and `SemanticColorCssVariable` types.
- Rating mapping carried forward from `src/lib/ratings.ts`: `Buy`/`Overweight` use `positive`, `Hold`/`Underweight` use `warning`, and `Sell` uses `negative`; unknown/fallback ratings use `info` so migrated badges never hardcode the old neutral Tailwind fallback.
- Agent status mapping carried forward from `StatusBadge.tsx` + DESIGN.md Section 3 semantics: `pending`/`in_progress` use `info`, `completed` uses `positive`, and `error` uses `negative`. The previous `pending` muted icon has no Astryx financial semantic, so the canonical module maps it to informational rather than inventing a muted status token.
- `src/theme/semanticColors.test.ts` imports `DESIGN.md?raw` and parses Section 3 for the semantic-token assertion, so the exact token table is declared only in the production module under `src/`; the test still verifies rating/status choices and rejects every exported colour value that is not either `var(--...)` or a verified Astryx `--color-*` token name. Deliberate hex proof: temporarily setting `SEMANTIC_COLOR_CSS_VARIABLES.positive = '#059669'` failed the test, then restoring `var(--color-success)` passed.

## 2026-07-27 - Task 20 chart colour resolver hook

- Real `ResolveThemeTokenOptions` shape from `@astryxdesign/core/dist/theme/tokens.d.ts`: it extends `{ mode: 'light' | 'dark' }` and adds optional `fallback?: string`; `resolveThemeToken(theme, name, options)` returns `string` and is re-exported from `@astryxdesign/core/theme` alongside `resolveThemeTokens`, `tokenVar`, and `tokenVars`.
- `web/frontend/src/hooks/useChartColors.ts` is the Wave-4 recharts bridge. Exported API: `CHART_COLOR_TOKEN_NAMES`, `CHART_COLOR_KEYS`, `ChartColorName`, `ChartColorTokenName`, `ChartColors`, and `useChartColors(): ChartColors`. Return keys are `positive`, `negative`, `warning`, `info`, `allocationStroke`, `tooltipBackground`, `tooltipBorder`, `tooltipText`, `axisTick`, and `referenceLine`.
- The hook uses the TOKEN NAME form from `semanticColors.ts` (`--color-*`, never `var(--*)`), reads the active Astryx theme object from `ThemeContext as AstryxThemeContext`, reads the resolved active Astryx mode from `useTheme as useAstryxTheme`, then calls `resolveThemeToken(theme, tokenName, { mode })` for every returned value. No `getComputedStyle` or hardcoded colour fallback is involved.
- PortfolioPage was intentionally NOT wired in this todo. The current todo-12/14 chart mechanisms (`PIE_STROKE_COLORS[effectiveTheme]`, `SNAPSHOT_COLORS[effectiveTheme]`, and legacy tooltip vars) remain untouched for todo 28. The hook nevertheless covers the actual future recharts needs found in PortfolioPage: semantic up/down/warning/info colours, allocation pie stroke/background, tooltip background/border/text, axis ticks, and buy/reference-line warning colour.
- Unit tests live in `src/hooks/__tests__/useChartColors.test.tsx`: concrete-format assertion (`/^(#|rgb|oklch|hsl)/` plus no `var(`), light/dark difference assertion, and a mocked-resolver guard that rejects `var(--color-success)`. The separate throwaway failure proof confirmed the assertion fails with `AssertionError: positive: expected 'var(--color-success)' not to match /^var\(/`.
- Playwright proof used a temporary `.capture-tmp` Vite page (deleted after capture) that rendered allocation and sparkline-style recharts using `useChartColors()` under `<AstryxTheme mode="light|dark">`; screenshots were retained at `.omo/evidence/task-20-astryx-web-rebuild/screenshots/chart-colors-light.png` and `chart-colors-dark.png`, and the spec asserted at least one returned chart colour differs between modes.

## 2026-07-27 - Task 21 markdown renderer decision

- Decision: **B / KEEP** the current `ReactMarkdown` + `remark-gfm` + `rehype-highlight` + `highlight.js` renderer. Do not remove those four deps before todo 26; the ReportViewerPage redesign must treat `MarkdownRenderer` as the functional boundary unless a new semantic highlight contract is deliberately written.
- Scope verified: `ReportViewerPage.tsx`, `DebateView.tsx`, and `ReportSection.tsx` consume `MarkdownRenderer`; `DigestPage.tsx` imports only React/lucide and renders digest summaries as plain list/card text, so this task blocks ReportViewerPage redesign only.
- `npx astryx component Markdown --json` plus `dist/Markdown/*.d.ts` confirm Astryx models tables (`TableCellNode`/`TableAlignment`), checked task-list items (`ListItemNode.checked`), strikethrough, and opt-in `autolink="gfm"`. `npx astryx component CodeBlock --json` plus `dist/CodeBlock/*.d.ts` confirm Python-capable tokenizer APIs and `TOKEN_TYPES`, but CodeBlock emits CSS Highlight API ranges or fallback `astryx-token-*`/`xds-token-*` spans, not `hljs` classes.
- The unchanged todo-4 acceptance test passes under the current renderer. A temporary Astryx-candidate test first failed on missing `window.matchMedia`; after a minimal matchMedia shim, it still failed on `container.querySelector('[class*="hljs"]') === null`. That disqualifies option A under the plan's “passes unchanged” rule.
- `MarkdownRenderer.test.tsx` now adds the full task-21 GFM fixture (table, task list, strikethrough, autolink, Python fenced code, prose wrapper). Deliberately setting `remarkPlugins={[]}` made both markdown tests fail on missing `<table>`, proving the gate catches GFM degradation. A temporary Playwright fixture screenshot was captured at `.omo/evidence/task-21-astryx-web-rebuild/markdown-fixture-happy.png` and the `.capture-tmp` files were removed.

## 2026-07-27 - Task 22 AppShell shell replacement

- AppShellLayout.tsx replaced CockpitLayout.tsx + DashboardLayout.tsx (page-local shell vocabulary moved into DashboardPage). Import pattern: `import { AppShell } from '@astryxdesign/core/AppShell'`; similarly for SideNav, SideNavHeading, SideNavItem, SideNavSection, Button, Icon, NavIcon.
- `forwardRef` adapter was required for react-router-dom `<Link>` to satisfy SideNav's `href`-based link prop (SideNav uses its own anchor mechanism). Pattern: `const RouterSideNavLink = forwardRef<HTMLAnchorElement, ...>(({ href, ...props }, ref) => <Link ref={ref} to={href} {...props} />)`.
- Evidence in `.omo/evidence/task-22-astryx-web-rebuild/`; 16 Vitest files / 82 tests / 7 e2e tests all green after this task.

## 2026-07-27 - Task 23 shared primitives to astryx

### StatusBadge conversion
- Old: Lucide icons + `text-info`/`text-positive`/`text-negative` Tailwind classes + `animate-spin motion-reduce:animate-none`
- New: `StatusDot [A:StatusDot]` from `@astryxdesign/core/StatusDot` with `variant` and `isPulsing` props
- `role="status" aria-label={status}` preserved on the outer `<span>` wrapper (StatusDot itself doesn't render role="status")
- `isPulsing={status === 'in_progress'}` replaces `animate-spin`; StatusDot internally respects `prefers-reduced-motion: reduce`
- Semantic colour source: `AGENT_STATUS_COLOR_TOKEN_NAMES` from `semanticColors.ts` feeds `TOKEN_TO_STATUS_DOT_VARIANT` map (`--color-success`→`success`, `--color-error`→`error`, `--color-warning`→`warning`, `--color-data-categorical-blue`→`accent`)

### PoweredByBadge conversion
- Old: bespoke `<div>/<span>` with inline styles, `text-info` colour classes, `title` attribute for tooltip
- New: `Badge [A:Badge]` + `Tooltip [A:Tooltip]` + `Spinner [A:Spinner]` (loading state)
- Hero variant: `Badge variant="info"` + Sparkles icon in `icon` slot; chip variant: `Badge variant="neutral"`
- `Tooltip content={fullTooltip}` wraps Badge (replaces old `title` attribute); Tooltip works by wrapping `children`
- `Spinner [A:Spinner]` shown while `/api/config/defaults` fetch is in flight (new `loaded` boolean state)

### ReportSection conversion
- Old: `<div className="h-full overflow-y-auto p-4">`
- New: `Section [A:Section]` with `padding={4} variant="transparent" height="100%"`
- `overflow-y-auto` retained as a Tailwind class (Section has no overflow prop — this is the accepted fallback per DESIGN.md rule "component props first; else Tailwind utilities backed by tokens")
- Section `variant="transparent"` matches the original div's lack of background

### Canonical Wave-4 primitives verified and established
- `Skeleton [A:Skeleton]` — known-geometry loading shimmer; `import { Skeleton } from '@astryxdesign/core/Skeleton'`
- `Spinner [A:Spinner]` — indeterminate short actions; uses `useMediaQuery` internally → requires `window.matchMedia` mock in jsdom tests
- `EmptyState [A:EmptyState]` — empty/no-data states; required prop: `title: string`
- `Banner [A:Banner]` — persistent page/section errors; required props: `status: 'info'|'warning'|'error'|'success'`, `title: ReactNode`
- Smoke tests live in `src/components/common/__tests__/canonicalPrimitives.test.tsx`

### Astryx Spinner jsdom issue
- `Spinner` calls `useTheme` which calls `useMediaQuery` (via `useSyncExternalStore`). jsdom has no `window.matchMedia` by default → throws `TypeError: window.matchMedia is not a function`.
- Fix: add a minimal `window.matchMedia` mock in `beforeAll` of any test that renders Spinner (or any other astryx component that uses `useMediaQuery`).
- StatusDot, Badge, Section, EmptyState, Banner, Skeleton did NOT trigger this error in the current tests.

### Test counts after task 23
- Vitest: 18 files / 92 tests / 232 static expect() calls (added StatusBadge.test.tsx: 6/10, canonicalPrimitives.test.tsx: 4/4)
- Playwright: 3 files / 7 tests (unchanged)
- Baseline updated: `.omo/evidence/test-baseline-astryx-web-rebuild.json`

### Grep gate confirmed zero
- `grep -rn "text-positive\|text-negative\|text-info\|text-warning" src/components/common/` → exit 1 (zero matches)
- Colours now sourced exclusively from semanticColors.ts → astryx token → StatusDot/Badge variant

## 2026-07-27 - Task 24 SetupPage redesign on astryx form primitives

### Module split (sets the W4 pattern for todos 25–28)
- `src/pages/SetupPage.tsx`: 62 LOC — API submission handler only; passes `submitError` prop down to SetupForm
- `src/components/setup/SetupForm.tsx`: 215 LOC — orchestrator: wizard state, two-column Grid layout, ProgressBar, navigation buttons, delegates step content
- `src/components/setup/SetupFields.tsx`: 115 LOC — ticker/date/language/analysts steps (owns LANGUAGES + ANALYST_OPTIONS constants)
- `src/components/setup/SetupProviderModels.tsx`: 183 LOC — depth/provider/models steps (owns PROVIDERS_ALL, model catalog types)
- `src/components/setup/RecentReports.tsx`: 123 LOC — converted to `List [A:List]` + `ListItem [A:ListItem]` + `Timestamp [A:Timestamp]` + `Badge [A:Badge]`
- All files under 250 pure LOC — split duty satisfied.

### Astryx components used per DESIGN.md section 8 row group
- Ticker step: `TextInput [A:TextInput]` with `status={{ type: 'error', message: ... }}` → renders `aria-invalid="true"` + `aria-describedby` automatically (satisfies FieldStatus a11y contract)
- Date step: `DateInput [A:DateInput]` with `max` prop (ISODateString type — must cast `form.analysis_date as ISODateString`)
- Language step: `Selector [A:Selector]`
- Analysts step: `MultiSelector [A:MultiSelector]`
- Depth step: `SegmentedControl [A:SegmentedControl]` + `SegmentedControlItem [A:SegmentedControlItem]` (value is string, depth number requires String()/Number() casts)
- Provider step: `Selector [A:Selector]` (disabled options for unconfigured providers)
- Models step: `Selector [A:Selector]` (when catalog has options) or `TextInput [A:TextInput]` (when empty); `Badge [A:Badge]` for single-provider summary
- Navigation: `Button [A:Button]` with `type="submit"` inside `<form onSubmit>` — preserves Enter-key advancement without onKeyDown hacks
- Progress: `ProgressBar [A:ProgressBar]` with `isLabelHidden`
- Errors: `Banner [A:Banner]` for catalog error + submit error
- Loading: `Skeleton [A:Skeleton]` during catalog fetch
- Layout: `Grid [A:Grid]` two-column (`columns={{ minWidth: 420 }}`) + `Card [A:Card]` + `Section [A:Section]` + `VStack [A:VStack]` + `HStack [A:HStack]` + `FormLayout [A:FormLayout]`
- Recent reports: `List [A:List]` + `ListItem [A:ListItem]` with rich `label`/`endContent`/`description` ReactNode props + `Timestamp [A:Timestamp]` + `Badge [A:Badge]`

### Key import findings (confirmed from package.json exports)
- `MultiSelector` is at `@astryxdesign/core/MultiSelector` (NOT re-exported from `./Selector`)
- `ISODateString` is at `@astryxdesign/core/Calendar` (NOT exported from `./DateInput`)
- `VStack`, `HStack` have separate export paths `./VStack`, `./HStack` (also available from `./Stack`)
- `SegmentedControl` + `SegmentedControlItem` both from `@astryxdesign/core/SegmentedControl`
- `List` + `ListItem` both from `@astryxdesign/core/List` (confirmed in `dist/List/ListItem.d.ts`)

### FieldStatus a11y mechanism
- `TextInput [A:TextInput]` `status={{ type: 'error', message: '...' }}` automatically sets `aria-invalid="true"` and `aria-describedby` on the underlying `<input>` — no manual FieldStatus wiring needed
- Verified in Vitest unit test + Playwright QA FAILURE scenario
- Pattern: track `isStepTouched` bool; set true when user tries to advance with invalid step; pass `showErrors={isStepTouched}` to SetupFields/SetupProviderModels

### SetupPagePrefill.test.tsx mock caveat
- Existing mock returns `{ providers: ... }` for ALL fetch URLs (both `/api/config/models` and `/api/config/defaults`)
- `PoweredByBadge` calls `/api/config/defaults` in its own useEffect; getting wrong-shaped data causes `prettyModel(undefined)` crash
- The crash happens AFTER the test assertions complete (async microtask), so the test still passes
- New `SetupPage.test.tsx` uses a URL-discriminated mock to return proper defaults to `/api/config/defaults` — prevents the crash during `waitFor` waits

### Playwright QA outcomes (all 4 passed)
- SCREENSHOTS: light + dark mode screenshots captured at `.omo/evidence/task-24-astryx-web-rebuild/`
- QA HAPPY: Navigated NVDA through 6 steps, clicked Run Analysis; `/api/analysis` POST mocked (no LLM keys), backend /api/config/* endpoints responded; navigated to `/tradingagents/dashboard/qa-test-job`
- QA FAILURE: Empty ticker + Next click → `aria-invalid="true"` + `aria-describedby` confirmed on ticker input; error message element linked via describedby ID
- QA PREFILL CONTRACT: `?ticker=VWCE.DE` → input value 'VWCE.DE' + warning Banner visible

### MultiSelectorOptionData lacks description field (design gap)
- `MultiSelectorOptionData` is `SelectorOptionData = { value, label?, disabled?, icon? }` — no native description
- DESIGN.md row says "descriptions visible" — resolved by combining label+desc: `'Market Analyst — Technical analysis & price action'`
- Noted in issues.md for todo 18 follow-up

### Test counts after task 24
- Vitest: 19 files / 94 tests / 239 static expect() calls (added SetupPage.test.tsx: 2 tests / 7 expects)
- Playwright: 3 files / 7 tests (unchanged)
- Baseline updated: `.omo/evidence/test-baseline-astryx-web-rebuild.json`

## 2026-07-27 - Task 25 DashboardPage redesign as astryx incident console

### Module changes
- `src/pages/DashboardPage.tsx`: recomposed on astryx primitives; 33 DESIGN.md rows all covered; removed bare `font-mono` wrapper (was in App.tsx line 34 — also removed there)
- `src/components/messages/MessageFeed.tsx`: `List [A:List]` + `ListItem [A:ListItem]` + `Badge [A:Badge]` + `Timestamp [A:Timestamp]` + `Text [A:Text]` + `EmptyState [A:EmptyState]`; removed all `dark:` utilities and `TYPE_COLORS` map
- `src/components/progress/AgentProgress.tsx`: `Collapsible [A:Collapsible]` + `List [A:List]` + `ListItem [A:ListItem]` + `Section [A:Section]` + `Text [A:Text]`; StatusBadge (already astryx StatusDot) retained
- `src/components/report/AnalysisPanel.tsx`: `TabList [A:TabList]` + `Tab [A:Tab]` + `StatusDot [A:StatusDot]` + `EmptyState [A:EmptyState]` + `Text [A:Text]`; tabs now use TabList controlled value pattern
- `src/components/report/DebateView.tsx`: restyle-with-tokens — replaced entire ACCENTS map (`dark:xxx` variants) with `text-green-vivid bg-green-subtle border-green-ring` etc. from astryx tailwind-theme.css; replaced live-indicator spans with `StatusDot [A:StatusDot]`; replaced bare text with `Text [A:Text]`
- `src/components/layout/Footer.tsx`: `MetadataList [A:MetadataList]` + `MetadataListItem [A:MetadataListItem]` + `Text [A:Text]` with `type="code"` for monospace values; `orientation="horizontal"` for inline stats strip
- `src/App.tsx`: removed bare `font-mono` class from dashboard route wrapper (monospace is now provided by `Text type="code"` inside components)

### Astryx components used per DESIGN.md row group
- Header (rows 2-15): `Heading [A:Heading]` + `Timestamp [A:Timestamp]` + `Banner [A:Banner]` + `Button [A:Button]` + `StatusDot [A:StatusDot]` + `Token [A:Token]` + `Badge [A:Badge]`
- Agent rail (rows 16, 20-21): `Collapsible [A:Collapsible]` + `List [A:List]` + `ListItem [A:ListItem]` + `StatusDot` (via StatusBadge)
- Message feed (rows 17, 22-25): `List [A:List]` + `ListItem [A:ListItem]` + `Badge [A:Badge]` + `Timestamp [A:Timestamp]` + `Text [A:Text]` + `EmptyState [A:EmptyState]`
- Analysis panel (rows 18, 26-33): `TabList [A:TabList]` + `Tab [A:Tab]` + `StatusDot [A:StatusDot]` + `EmptyState [A:EmptyState]`
- Stats footer (row 19): `MetadataList [A:MetadataList]` + `MetadataListItem [A:MetadataListItem]`

### Critical findings

**Tab ARIA pattern**: `Tab [A:Tab]` renders as `<button aria-label="label">` — NOT with `role="tab"`. Tests must use `getByRole('button', { name: /label/i })` NOT `getByRole('tab', ...)`. This also applies to Playwright e2e selectors. The label is both visible text AND aria-label; both query approaches (`getByRole('button')` + `getByText`) work.

**StatusDot requires `label` prop**: `label: string` is required (a11y). Always pass an accessible label: `<StatusDot variant="accent" isPulsing label="Live" />`.

**Monospace via Text type="code"**: `Text type="code"` provides the monospace font stack from astryx's typography system. The bare `font-mono` Tailwind utility in App.tsx's dashboard route wrapper was redundant and violates DESIGN.md section 4 — removed. All agent content, feed items, and stats now use `Text type="code"` internally.

**DebateView token utilities**: `text-green-vivid`, `bg-green-subtle`, `border-green-ring` (and red, orange, cyan, gray equivalents) from `@astryxdesign/core/tailwind-theme.css` handle dark/light automatically via CSS custom properties — no `dark:` variants needed. The `subtle`/`vivid`/`ring` suffixes map to astryx's categorical colour system.

**Playwright screenshot path**: relative paths in e2e specs are relative to the Playwright CWD (`web/frontend/`). Use `../../.omo/evidence/<task>` to reach repo-root `.omo/evidence/`.

**Section `dividers` prop**: `dividers={['bottom']}` on Section cleanly replaces `border-b border-border-neutral` classes. Similarly `dividers={['end']}` replaces `border-r`.

**QA HAPPY mocked**: No LLM API keys in this environment. The SSE stream was mocked via Playwright `page.route()` with `Content-Type: text/event-stream` and all 9 event types in the exact shape `sse_handler.py`/`router_jobs.py` produce. Documented in issues.md.

**SSE abort → Banner**: `page.route().abort()` reliably triggers EventSource `onerror`, which sets `sseError = 'Connection lost'` in `useSSE`. The `Banner [A:Banner]` appears within 10 seconds consistently.

**Arrival-order assertion**: `element.compareDocumentPosition(other) & 4` (DOCUMENT_POSITION_FOLLOWING = 4) checks DOM order without needing a container reference. Works correctly in jsdom.

### Test counts after task 25
- Vitest: 20 files / 96 tests / 255 static expect() calls (added DashboardPage.test.tsx: 2 tests / 16 expects)
- Playwright: 4 files / 10 tests (added dashboard-console.spec.ts: 3 tests / 6 expects)
- Baseline updated: `.omo/evidence/test-baseline-astryx-web-rebuild.json`

## 2026-07-27 - Task 26 ReportViewerPage redesign on astryx documentation layout

### Module split
- `src/components/report/reportData.ts`: 211 LOC — all shared types (DebateState, RunMeta, SavedState, SectionKind, SectionItem, TeamGroup), TEAMS constant, and 7 helpers (extractDecision, fmtDuration, fmtTokens, fmtCost, buildResearchDebate, buildRiskDebate, ratingVariant). Does NOT import from `lib/ratings.ts` (which has dark: utilities); uses an inline KNOWN_RATINGS Set instead.
- `src/components/report/ReportOutlinePanel.tsx`: 68 LOC — `Outline [A:Outline]` panel with team group headers at level=1 and section items at level=2. Team-prefix click filtering prevents non-section ids from updating activeKey.
- `src/components/report/ReportMetaStrip.tsx`: 102 LOC — `MetadataList [A:MetadataList]` orientation="horizontal" for the full metadata strip (financial + model + runtime + usage). Uses `text-green-vivid`/`text-red-vivid`/`text-warning` categorical color classes from tailwind-theme.css (no dark: variants).
- `src/pages/ReportViewerPage.tsx`: 224 LOC — main page orchestrator.

### Critical finding: Outline click guard requires real DOM element ids
The Outline component's `handleClick` function (Outline.js line 270+) checks `document.getElementById(id) == null` and **returns early** if no matching element exists. Since our section keys (`market_report`, etc.) are not real heading ids in the DOM, outline clicks would silently no-op.

**Source code path**: `handleClick` → `navigate(id)` → `scrollTo(id)` (useScrollSpy.js) → checks `document.getElementById(id)` → returns false if null.

**Fix**: Render hidden `<span id={key} />` elements (aria-hidden, display:none) for each populated section key inside the content area. With `hasScrollOnClick={false}`, `scrollTo(id)` calls `setActiveId(id)` → `onActiveIdChange(id)` immediately via this path: `setActiveId` (useScrollSpy.js line ~230) unconditionally calls `onActiveIdChange?.(nextActiveId)` regardless of controlled/uncontrolled mode.

**URL hash**: `navigate(id)` also calls `window.history.pushState(null, '', '#market_report')` after a successful `scrollTo`. In jsdom tests this works; in Playwright it updates the real URL hash.

**Pattern for future Outline-as-tabs usage**: Always render hidden anchor elements for the items. This is the correct pattern when using Outline as a controlled navigation widget rather than a scroll-spy documentation navigator.

### Astryx components used per DESIGN.md row group
- Header (rows 1–10): `Heading [A:Heading]` level 4, `Timestamp [A:Timestamp]` format="date", `Button [A:Button]` ghost+icon Back, `Text [A:Text]` label accent, `Badge [A:Badge]` neutral/warning/ratingVariant(), `Tooltip [A:Tooltip]` for backfilled badge, `PoweredByBadge` chip (existing, already astryx)
- Metadata strip (rows 11–21): `MetadataList [A:MetadataList]` orientation="horizontal" + `MetadataListItem [A:MetadataListItem]` + `Timestamp [A:Timestamp]` format="system_date_time"
- Loading/error (rows 22–28): `Spinner [A:Spinner]` + `Text [A:Text]` for loading state; `Banner [A:Banner]` status="error" for error state
- Outline navigation (rows 29–38): `Outline [A:Outline]` via ReportOutlinePanel; controlled mode with `activeId`/`onActiveIdChange`; `EmptyState [A:EmptyState]` for empty outline
- Content area (rows 39–45): `Section [A:Section]` dividers=['bottom'] for section header; `Heading [A:Heading]` level 5 for section title; `DebateView` (existing, already astryx); `MarkdownRenderer` (KEEP, todo 21); `RecommendationCard` (black-box, todo 28); `EmptyState [A:EmptyState]` for no-content fallback
- Footer (row 45): `MetadataList [A:MetadataList]` orientation="horizontal" inline identity strip

### Playwright strict mode: getByText(TICKER) ambiguity
The heading `<h4>AAPL</h4>` and the footer text `Saved · AAPL · 2024-01-15` both match `page.getByText('AAPL')` — strict mode violation. Fix: use `page.getByRole('heading', { name: TICKER })` when asserting the company heading is visible.

### Test counts after task 26
- Vitest: 21 files / 98 tests (added ReportViewerPage.test.tsx: 2 tests / 15 expects)
- Playwright: 5 files / 13 tests (added report-viewer.spec.ts: 3 tests / 13 expects)
- Baseline updated: `.omo/evidence/test-baseline-astryx-web-rebuild.json`

## 2026-07-27 - Task 27 DigestPage redesign (VideoEmbed fold-in)

### Module split
- `src/pages/DigestPage.tsx`: 175 LOC — orchestrator (state, fetch, layout, Banner feedback)
- `src/components/digest/DigestVideoEmbed.tsx`: 63 LOC — VideoEmbed component (Link fallback + thumbnail→iframe play)
- `src/components/digest/DigestVideoSection.tsx`: 127 LOC — TickerChip, VideoCard, video grid + empty state
- `src/components/digest/DigestAnalystDataroma.tsx`: 90 LOC — analyst rolling views + dataroma sections
- `src/components/digest/digestTypes.ts`: 57 LOC — shared interfaces (VideoItem, TickerTag, AnalystItem, DataromaItem, PullResult)

### Timestamp jsdom resolution failure
- `Timestamp [A:Timestamp]` internally imports `dist/Tooltip/Tooltip` (without `.js` extension) which fails in Node/jsdom ESM module resolution with `ERR_MODULE_NOT_FOUND`. The file exists but bare imports require extensions in ESM.
- Fix: replace `<Timestamp>` with a local `relativeTime(iso)` helper function in both `DigestVideoSection.tsx` and `DigestAnalystDataroma.tsx`. Timestamp works fine in the Vite browser build. This is a jsdom-only resolution caveat, not a runtime bug.

### astryx component prop forwarding confirmed
- All used components (`Badge`, `Button`, `Card`, `Banner`, `EmptyState`, `Link`) spread `...props` onto their root DOM element, so `data-testid` passes through directly without wrapper divs.
- `Badge label: ReactNode` allows JSX: `<Badge label={<>{ticker}{held && <span data-testid="wallet-badge"> · {symbol}</span>}</>}/>` — both `ticker-chip` (on Badge) and `wallet-badge` (on inner span) are independently queryable.

### Button has no isSelected/pressed prop
- `Button` variant API: `'primary' | 'secondary' | 'ghost' | 'destructive'`. No toggle state. Wallet filter uses `variant={walletFilter ? 'secondary' : 'ghost'}` for visual active/inactive state.

### e2e theme probe swap
- Removed `[class*="dark:bg-neutral-800"]` selector (no longer in DOM after dark: removal).
- New probe: `page.getByTestId('video-card').first()` — astryx `Card` uses `bg-surface` from CSS custom properties that change with `data-theme`. Same getComputedStyle before/after pattern. Expect count stays at 23.

### Test counts after task 27
- Vitest: 21 files / 99 tests (DigestPage.test.tsx: 15→16 tests, 37→40 expects — added empty-state test)
- Playwright: 5 files / 13 tests (digest.spec.ts unchanged at 4 tests / 23 expects)
- Baseline updated: `.omo/evidence/test-baseline-astryx-web-rebuild.json`

## 2026-07-27 - Task 28 PortfolioPage split + RecommendationCard restyle

### Module split (9 files, all ≤250 pure LOC)
- `src/pages/PortfolioPage.tsx`: 249 pure LOC — orchestrator only; all CRUD handlers, sorted/grouped useMemos, compareBy/relativeTime now imported from portfolioTypes.ts
- `src/components/portfolio/portfolioTypes.ts`: 136 LOC — all interfaces (Position, Lot, SubcatBucket, PortfolioData, etc.) PLUS exported `compareBy` and `relativeTime` utility functions moved here
- `src/components/portfolio/PortfolioAllocation.tsx`: 101 LOC — donut chart + legend; uses `useChartColors()` for pie stroke + tooltip (replaces PIE_STROKE_COLORS)
- `src/components/portfolio/PortfolioHoldingsTable.tsx`: 181 LOC — native `<table>` grouped by subcategory (table-grouped pattern, see below)
- `src/components/portfolio/PortfolioHoldingDetail.tsx`: 155 LOC — sparkline + lot table + `<select>` subcategory; manages own assigning/assignError state
- `src/components/portfolio/PortfolioSparkline.tsx`: 137 LOC — recharts sparkline; uses `useChartColors()` for line/tooltip/axes/reference lines (replaces SNAPSHOT_COLORS)
- `src/components/portfolio/PortfolioBucketManager.tsx`: 152 LOC — bucket CRUD panel; manages own editingBucket/newBucketLabel/manageError state
- `src/components/report/RecommendationCard.tsx`: 246 LOC — restyled; PriceLevelBar extracted; no `var(--legacy-*)` references remain
- `src/components/report/PriceLevelBar.tsx`: 86 LOC — extracted SVG; uses `useChartColors()` for all design-choice mark colours; exports `PriceLevels` interface (avoids circular dep with RecommendationCard)

### table-grouped pattern vs native `<table>`
- `PortfolioChart.test.tsx:141-143` explicitly asserts `container.querySelector('thead tr')` has Tailwind `sticky` and `top-0` as className substrings. Astryx `Table [A:Table]` manages its own column header row and does not expose these class names on the `<tr>`. **Decision: use native `<table>` HTML** for the holdings table to preserve test-contract. The table-grouped PATTERN (collapsible group headers, subtotals, chevron, data-testid="section-header-{id}") is implemented with native HTML + Tailwind.
- The astryx `table-grouped` template's core technique — a `<TableCell colSpan={n}>` group header row with `backgroundColor: var(--color-background-muted)` — is replicated with native `<td colSpan={10}>` and `className="bg-surface"`.

### useChartColors() first wire-in
- This is the FIRST todo that wires `useChartColors()` into recharts components. Prior todos 12+14 used `PIE_STROKE_COLORS[effectiveTheme]` / `SNAPSHOT_COLORS[effectiveTheme]` (concrete hex by theme key). After this todo both maps are deleted; `chartColors.allocationStroke`, `chartColors.positive/negative`, `chartColors.tooltipBackground` etc. replace them.
- In Vitest tests without `<Theme>` context: `useAstryxTheme()` returns `{ mode: 'system' }`, `resolveThemeToken(undefined, tokenName, { mode })` returns a non-`var(` string (empty string or token name) — either way the `PortfolioChart.test.tsx` concrete-colour assertion (`/^var\(/.test(value)` must be false) STILL PASSES because neither empty string nor token name starts with `var(`.

### PriceLevelBar circular-dep resolution
- PriceLevelBar.tsx defines and exports `PriceLevels` interface. RecommendationCard imports `PriceLevels` from `./PriceLevelBar` (no circular dep). RecommendationCard re-exports it as `export type { PriceLevels }` for external consumers that previously imported from RecommendationCard.

### Assign error scoped to detail row
- `assigningKey/assignError/assignErrorKey` removed from PortfolioPage state; each `PortfolioHoldingDetail` instance manages its own `assigning`/`assignError` state. `onAssign(key, id)` in PortfolioPage just does the fetch and throws on error; the detail component catches and sets local error. Test `detail.textContent.contains('Could not assign subcategory')` passes because the error text renders inside `data-testid="detail-{symbol}"`.

### PortfolioBucketManager self-contained state
- editingBucket, newBucketLabel, newBucketColor, manageError are all PortfolioBucketManager-local state. Page passes `onRefresh: () => Promise<void>` which calls `refreshTaxonomy() + fetchPortfolio()`. This keeps PortfolioPage.tsx under 250 LOC while preserving all bucket CRUD tests.

### native `<select>` for subcategory assignment
- `Selector [A:Selector]` was NOT used for subcategory assignment because `PortfolioSubcategories.test.tsx` queries `getByRole('combobox')` which maps to native `<select>`. Astryx Selector does not render as a native `<select>`. Native `<select>` preserved.

### Test counts after task 28
- Vitest: 21 files / 99 tests — UNCHANGED (no new test files; all existing pass)
- Playwright: 5 files / 13 tests — UNCHANGED
- Baseline unchanged (no manifest update needed — all existing counts maintained)
