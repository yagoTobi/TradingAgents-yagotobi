## 2026-07-26 - Task 1 React 19 foundations

- LSP diagnostics MCP could not complete in this environment (`Connection closed` / `Not connected`), and `typescript-language-server` plus `bun` were not on PATH. No user decision was needed; `npx tsc --noEmit` and `npm run build` both passed as TypeScript diagnostic fallback, with the failed LSP attempts recorded in `.omo/evidence/task-1-astryx-web-rebuild.txt`.

## 2026-07-26 - Task 4 MarkdownRenderer regression

- No blockers encountered. Vite still prints the pre-existing React plugin deprecation notices and build chunk-size warning, and Vitest still prints the known jsdom CSS parser warnings; all required gates passed without task-specific remediation.

## 2026-07-26 - Task 5 Wave 0 gate

- No blockers. One honest caveat recorded in the evidence (not a defect): screenshots were captured with all `/api/**` calls mocked via `page.route` (no live backend runs under playwright.config), and digest video thumbnails render as gray placeholders offline because `img.youtube.com` is unreachable during capture — a data/network artifact, not a Tailwind-v4 CSS regression. All 10 reference shots render populated, correctly-themed UI in both light and dark.

## 2026-07-26 - Task 6 astryx exact install

- No blockers. Registry was reachable for charts/lab placeholder checks. Caveat recorded in evidence: npm emitted no peer warnings and auto-resolved `@stylexjs/stylex@0.19.0` as a transitive peer under `@astryxdesign/core`; it was not added as a direct dependency and no StyleX build plugin was added. Current core latest is `0.1.8`, so the caret `^0.1.8` dry-run could not show a future-drift failure today; a concrete non-0.1.8 core dry-run captured the expected `ERESOLVE` against theme-neutral's exact peer.
