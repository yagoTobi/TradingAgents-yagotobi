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
