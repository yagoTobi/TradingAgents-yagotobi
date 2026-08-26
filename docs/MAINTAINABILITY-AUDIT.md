# Maintainability Audit Retrospective

The August 2026 maintainability audit is complete. This file records the
durable operating decisions from that one-time review; it is not a live quality
scorecard or a substitute for current repository inspection.

## What remains authoritative

- Python behavior is guarded by pytest, Ruff, and the clean-install smoke test.
- Frontend behavior is guarded by TypeScript, Vitest, Playwright, and the
  focused uniformity and legacy-CSS checks.
- Generated frontend contracts are checked against the current Python models
  and roster in CI.
- Focused or disabled tests (`.only`, `.skip`, `.todo`, `.fixme`) are rejected
  without maintaining historical test/assertion counts.
- Playwright screenshots, traces, and Axe reports are generated under
  `web/frontend/test-results/` and retained by CI artifacts rather than Git.

## Retired audit machinery

The audit-specific baseline captures, validators, task receipts, screenshots,
and static test census were intentionally removed after the remediation was
approved. They described a historical checkout and became misleading as the
application evolved.

Do not recreate tracked `.omo/evidence/` archives or update a snapshot merely
to make a gate pass. When a regression is suspected, reproduce it with the
current test suite and add a focused behavioral assertion.

## Future maintainability work

Assess new concerns against current source, references, generated contracts,
lockfiles, and runtime behavior. Keep three boundaries explicit:

1. separate pre-existing repository debt from regressions introduced by a
   focused change;
2. preserve upstream/fork ownership context when deciding where to refactor;
3. keep generated QA evidence out of version control while retaining it through
   the normal Playwright and CI artifact paths.
