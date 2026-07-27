# Task 27 Evidence — DigestPage redesign (VideoEmbed fold-in)

## Gate results
- `npm run test`: 21 files / 99 tests — PASS
- `npm run build`: exit 0 — PASS
- `npm run test:e2e`: 13 tests — PASS
- `npm run lint:test-integrity`: test-integrity PASS, legacy-css-vars PASS
- `grep -rn "dark:" src/pages/DigestPage.tsx src/components/digest/`: 0 matches — PASS

## Module split (LOC)
- `src/pages/DigestPage.tsx`: 175 LOC
- `src/components/digest/DigestVideoEmbed.tsx`: 63 LOC
- `src/components/digest/DigestVideoSection.tsx`: 127 LOC
- `src/components/digest/DigestAnalystDataroma.tsx`: 90 LOC
- `src/components/digest/digestTypes.ts`: 57 LOC

## Test counts
- DigestPage.test.tsx: 16 tests / 40 expects (was 15/37 — added empty-state test)
- e2e/digest.spec.ts: 4 tests / 23 expects (unchanged)

## Screenshots
- screenshots/digest-light-happy.png — happy path, light mode
- screenshots/digest-dark-happy.png — happy path, dark mode
- screenshots/digest-empty-state.png — all sections empty (EmptyState rendered)

## Key decisions
- Timestamp replaced with relativeTime helper (jsdom ESM resolution failure)
- Badge label: ReactNode for ticker+wallet indicator (no nested Badge)
- Button: no isSelected; uses variant switching for wallet toggle
- e2e theme probe: data-testid="video-card" replaces class*=dark:bg-neutral-800
