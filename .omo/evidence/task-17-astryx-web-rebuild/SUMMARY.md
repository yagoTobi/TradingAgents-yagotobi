# Task 17 — Wave 2b exit gate: single dark-mode owner verified

Date: 2026-07-27 · Plan: `.omo/plans/astryx-web-rebuild.md` lines 296-303 (LAST todo of Wave 2b).

## Acceptance results — ALL PASS

| Check | Result | Evidence file |
|-------|--------|---------------|
| `npx astryx doctor` | exit **0** (5 pass / 1 warn[themes, expected] / 0 fail / 2 info) | `doctor.txt`, `doctor.json` |
| `npm run build` | exit **0** (dist CSS 211.34 kB) | `gate-build.txt` |
| `npm run test` | exit **0** — 14 files / 75 tests | `gate-test.txt` |
| `npm run test:e2e` | exit **0** — 6 tests (incl theme toggle) | `gate-test-e2e.txt` |
| `npm run lint:test-integrity` | exit **0** — test-integrity PASS + legacy-css-vars PASS | `gate-lint-test-integrity.txt` |
| `grep -rn "classList.*'dark'" src/` | **0 matches** | `grep-classlist-dark.txt` |
| Per-commit worktree build proof | **11/11 PASS** | `worktree-build-proof.txt`, `package-unchanged-proof.txt`, `w2-commit-range.txt` |
| QA failure proof (break `setTheme`) | broken → test:e2e exit **1** (toggle test fails); restored → exit **0** | `failure-proof-setTheme.txt` |

## Single dark-mode mechanism (confirmed)

- **Sole writer:** astryx `data-theme` (`light`/`dark`), driven by `<Theme mode={effectiveTheme}>` in `src/main.tsx`.
- `data-astryx-theme="neutral"` is the theme NAME (unrelated to dark/light).
- **Zero `.dark` class** usage anywhere in `src/` (grep = 0 matches).
- e2e toggle path exercises the REAL built app: `aria-label="Toggle theme"` button (`CockpitLayout.tsx:45` → site `setTheme`) flips `<html data-theme>` light↔dark (`e2e/digest.spec.ts:199-221`).

## W2a/W2b commits build-verified (range `fab108a..42d5281`, 11 commits)

Each checked out in a `git worktree` with the main checkout's `node_modules` symlinked (package-lock byte-identical across the range → no reinstall needed); each `npm run build` exit 0:

1. `fab108a` refactor(web): namespace legacy CSS variables (todo 11)
2. `8df0dea` test(web): add legacy CSS variable gate (todo 11)
3. `2c00edd` test(web): prove astryx cascade token ownership (todo 11)
4. `8dce97e` docs(web): record task 11 evidence (todo 11)
5. `1378035` docs(web): note task 11 migration findings (todo 11)
6. `6f6a19f` fix(web): close legacy utility shim gaps found in exhaustive audit (todo 11 follow-up)
7. `6f5d2f4` test(web): assert chart colours resolve after legacy var rename (todo 12)
8. `c4c73b5` docs(web): record task 12 portfolio colour proof (todo 12)
9. `bb5bf88` test(web): centralise dark-mode assertion behind a helper (todo 13)
10. `6f68a16` refactor(web): make astryx Theme the single dark-mode owner … (todo 14+16, atomic)
11. `42d5281` refactor(web): rename site theme hook to useThemePreference … (todo 15)

## QA failure proof (toggle test is meaningful, not decorative)

- Broke `setTheme` in `src/context/ThemeContext.tsx` into a compiling no-op (`void newTheme; void setThemeState` — needed because `tsconfig` has `noUnusedLocals`+`noUnusedParameters`, so a commented body would fail the build instead of the test).
- `npm run test:e2e` → exit **1**; ONLY `digest.spec.ts:199` "theme toggle" failed (`<html>` stayed `data-theme="light"` across 14 retries at line 209); other 5 tests passed (build compiled fine).
- Restored `ThemeContext.tsx` byte-exact via `git checkout --` (empty diff) → `npm run test:e2e` exit **0**, 6/6 pass.

## Hygiene
- `git worktree list` = only main; no `/tmp/w17-*` strays.
- `ThemeContext.tsx` restored (clean, empty diff).
- The two dirty `DigestPage.tsx`/`DigestPage.test.tsx` files were NOT touched and are excluded from the commit.
