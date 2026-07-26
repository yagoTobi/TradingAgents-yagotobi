## 2026-07-26 - Task 1 React 19 foundations

- LSP diagnostics MCP could not complete in this environment (`Connection closed` / `Not connected`), and `typescript-language-server` plus `bun` were not on PATH. No user decision was needed; `npx tsc --noEmit` and `npm run build` both passed as TypeScript diagnostic fallback, with the failed LSP attempts recorded in `.omo/evidence/task-1-astryx-web-rebuild.txt`.
