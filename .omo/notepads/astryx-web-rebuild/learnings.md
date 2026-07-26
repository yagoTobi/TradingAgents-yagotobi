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
