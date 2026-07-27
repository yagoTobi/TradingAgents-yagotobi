# Task 22 — Astryx shell replacement evidence

## Scope

- Replaced the bespoke app shell with Astryx `AppShell` + `SideNav`.
- Preserved all current app and legacy redirect routes inside the shell.
- Kept dashboard footer behavior by moving the former dashboard layout markup into `DashboardPage`.

## Passing checks after restoration

- `npm run test -- CockpitLayout` → 3 tests passed.
- `npx tsc --noEmit` → exit 0.
- `npm run test -- routes` → 3 tests passed.
- `npm run build` → passed with existing CSS minifier/chunk warnings.
- `npm run test` → 16 files / 82 tests passed.
- `npm run lint:test-integrity` → PASS.
- `npm run test:e2e` → 7 tests passed.

## Route-freezing failure proof

Temporary mutation:

```tsx
return <Navigate to={`/tradingagents/dashboard-broken/${jobId}`} replace />
```

Expected failures observed:

- `npm run test -- routes` failed: `/dashboard/:jobId redirects to /tradingagents/dashboard/:jobId` could not find `dashboard-page` after redirecting to the broken route.
- `npm run test:e2e` failed: `e2e/app-shell.spec.ts` could not find the Astryx side navigation for the broken legacy dashboard redirect.

Mutation was reverted and both checks passed afterward.

## Manual Playwright route screenshots

- `setup.png`
- `portfolio.png`
- `dashboard.png`
- `report.png`
- `digest.png`
- `legacy-dashboard-redirect.png`
- `legacy-report-redirect.png`
