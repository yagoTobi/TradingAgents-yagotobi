# Task 24 Evidence — SetupPage redesign on astryx form primitives

## Gate results

| Gate | Result |
|------|--------|
| `npx tsc --noEmit` | PASS — 0 errors |
| `grep -rn "dark:" src/pages/SetupPage.tsx src/components/setup/` | PASS — 0 matches |
| `npm run build` | PASS — exit 0 |
| `npm run test` | PASS — 19 files / 94 tests / 0 failed |
| `npm run test -- SetupPage` | PASS — 5 tests (3 prefill + 2 new) |
| `npm run test:e2e` | PASS — 7/7 |
| `npm run lint:test-integrity` | PASS — test-integrity + legacy-css-vars |
| Playwright QA capture spec | PASS — 4/4 |

## Module split

| File | Raw LOC | Role |
|------|---------|------|
| `src/pages/SetupPage.tsx` | 62 | API handler only; passes submitError to SetupForm |
| `src/components/setup/SetupForm.tsx` | 215 | Orchestrator: wizard state, two-column Grid, ProgressBar, navigation |
| `src/components/setup/SetupFields.tsx` | 115 | Steps: ticker, date, language, analysts |
| `src/components/setup/SetupProviderModels.tsx` | 183 | Steps: depth, provider, models |
| `src/components/setup/RecentReports.tsx` | 123 | List/ListItem/Timestamp/Badge |
| `src/pages/__tests__/SetupPage.test.tsx` | — | New tests: payload shape + FieldStatus a11y |

All production modules under 250 pure LOC. ✓

## Payload shape test proof

POST `/api/analysis` body snapshot verified in `SetupPage.test.tsx`:
```json
{
  "ticker": "AAPL",
  "analysis_date": "YYYY-MM-DD",
  "analysts": ["market", "social", "news", "fundamentals"],
  "llm_provider": "openai",
  "deep_think_llm": "gpt-4o",
  "quick_think_llm": "gpt-4o-mini",
  "max_debate_rounds": 1,
  "max_risk_discuss_rounds": 1,
  "output_language": "English",
  "checkpoint_enabled": false,
  "backend_url": null
}
```

## FieldStatus a11y proof (QA FAILURE scenario)

- `TextInput [A:TextInput]` with `status={{ type: 'error', message: 'Ticker is required' }}`
  renders `aria-invalid="true"` and `aria-describedby="<id>"` automatically
- Vitest assertion: `expect(tickerInput).toHaveAttribute('aria-invalid', 'true')`
- Playwright assertion: `await expect(tickerInput).toHaveAttribute('aria-invalid', 'true')`
  + `expect(describedBy).toBeTruthy()` + error message text verified via id linkage

## QA mock disclosure

- `/api/analysis` POST: mocked → returns `{ job_id: 'qa-test-job' }` (no LLM API keys available)
- All other `/api/*` calls: mocked with realistic fixture data
- Reason: LLM API keys not present; form fill / navigation fully exercised

## Screenshots

- `setuppage-light.png` — redesigned SetupPage in light mode
- `setuppage-dark.png` — redesigned SetupPage in dark mode
- `qa-happy-dashboard-navigation.png` — dashboard URL after happy path submit
- `qa-failure-fielderror-a11y.png` — ticker FieldStatus error state
- `qa-prefill-contract.png` — VWCE.DE prefill + warning Banner
