# Maintainability Audit Retrospective

The full-repository maintainability audit completed on 2026-08-06. Its remediation
work is complete; this document preserves the decisions, not a permanent second
CI system.

## What changed

- Frontend type checking, unit tests, Playwright coverage, and the active
  frontend integrity checks became part of the normal development workflow.
- The audit distinguished fork-owned modules from upstream-inherited modules.
  Avoid unnecessary edits to pristine upstream files because this repository
  periodically resyncs with `tauric/TradingAgents`.
- Historical claims were measured before action. In particular, the test suite
  was not assertion-free, the CLI was not untested, and the dashboard did not
  exceed its pure-LOC limit.

## Ongoing guidance

- Treat normal project tests, lint, and build commands as the source of truth.
  Do not revive the completed audit validators or their audit-only baseline files.
- Keep generated QA evidence out of Git. Playwright reports and screenshots
  belong in its per-test output directory; CI uploads that directory as a
  build artifact.
- Prefer a focused, current investigation for new maintenance concerns rather
  than relying on the 2026-08 audit measurements.

## Historical context

The original report covered code ownership, CI gaps, documentation, frontend
uniformity, and several proposed refactors. Deferred ideas remain ordinary
backlog candidates, not standing audit obligations. New work should be assessed
against current consumers, current tests, and the resync cost at the time it is
considered.
