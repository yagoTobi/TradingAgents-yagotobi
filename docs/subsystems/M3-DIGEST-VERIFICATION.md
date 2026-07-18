# M3 Digest — Verification (Mandatory Offline Gate)

**Status**: shipped (cockpit-m3-ingestion, Todo 9)
**Type**: verification / CI reference

## Purpose

The single source of truth for the **mandatory, deterministic** verification gate
of the Information & Analyst Digest (M3). Every command here runs **fully offline**
— all external I/O (YouTube feeds, `youtube-transcript-api`, Dataroma HTML, the LLM,
the portfolio provider) is mocked by the tests, and a backend network-denial fixture
(`tests/conftest.py::_deny_external_network`) makes any real outbound socket in the
m3 test modules fail loudly. Wallet-relevance is asserted from **seeded fixtures**,
never from live videos.

For the *optional, non-gating* live check, see `M3-DIGEST-OPERATOR-SMOKE.md`.

## Deterministic gate — exact offline commands

Run from the repository root. Nothing below touches the network except the
one-time dependency install / browser download in step 0.

```bash
# ── 0. Deps: pin + install (one-time, or after a lockfile change) ───────────
uv lock --check                     # verify pyproject <-> uv.lock coherence
uv sync --extra dev                 # backend deps incl youtube-transcript-api==1.2.4,
                                    # feedparser, pytest
cd web/frontend
npm ci                              # frontend deps incl @playwright/test
npx playwright install chromium     # one-time Chromium download for the e2e run
cd ../..

# ── 1. Backend — deterministic pytest (network denied on the m3 modules) ────
uv run pytest -q                    # whole suite (recommended)

# ...or just the cockpit-m3 deterministic gate (all run under network denial):
uv run pytest -q \
  tests/test_news_store.py \
  tests/test_youtube_ingest.py \
  tests/test_transcripts.py \
  tests/test_dataroma.py \
  tests/test_summarize.py \
  tests/test_wallet_crossref.py \
  tests/web/test_digest_endpoints.py \
  tests/test_network_denial.py

# ── 2. Frontend — build + typecheck (tsc) + RTL (vitest) ────────────────────
cd web/frontend
npm run build                       # tsc && vite build
npm run test                        # vitest run (React Testing Library)

# ── 3. Playwright e2e — Digest (route-mocked, NO backend, NO network) ───────
npm run test:e2e                    # playwright test
```

### What each step proves

| Step | Command | Determinism guarantee |
| --- | --- | --- |
| 1 | `uv run pytest -q` | m3 modules run under `_deny_external_network`; a real socket raises `BlockedNetworkError`. `tests/test_network_denial.py` proves the block is real (public host/IP blocked, loopback allowed). |
| 2 | `npm run build && npm run test` | `tsc` typechecks `src`; `vitest` RTL suite (incl. `DigestPage.test.tsx`) stubs `fetch` — no network. |
| 3 | `npm run test:e2e` | Playwright serves the built `dist` via `vite preview` and intercepts **every** `**/api/digest/**` request with seeded fixtures (`page.route`). No backend runs; no `/api` request reaches the network. |

## Network-denial fixture (backend)

`tests/conftest.py` defines an autouse fixture, `_deny_external_network`, that
monkeypatches `socket.socket.connect`, `socket.socket.connect_ex`, and
`socket.create_connection` to raise `BlockedNetworkError` on any **non-loopback**
INET address. Loopback (`127.0.0.0/8`, `::1`, `localhost`) and `AF_UNIX` remain
open so the FastAPI `TestClient` and local SQLite keep working.

It is **scoped to the m3 test modules** (`_NETWORK_DENIED_MODULES`) on purpose:
enabling it repo-wide breaks two **pre-existing** live-network suites that are
unrelated to M3 —

- `tests/test_data_vendors.py::TestEODHDIntegration` (`@pytest.mark.integration`, live EODHD), and
- `tests/test_structured_agents.py::TestSentimentAnalystAgent` (hits `api.stocktwits.com`).

The plan's floor is "at minimum the m3 tests run under network denial", so the gate
is enforced across the M3 modules without regressing those pre-existing suites.

## Playwright e2e — how the mock works

- `web/frontend/playwright.config.ts` — `testDir: ./e2e`, `colorScheme: 'light'`,
  and a `webServer` that runs `npm run build && npm run preview --port 4173`
  (serves the built SPA; `/digest` is served via SPA fallback).
- `web/frontend/e2e/digest.spec.ts` — `page.route('**/api/digest/**', …)` serves
  seeded fixtures for `videos` / `analysts` / `dataroma` / `refresh` / `refresh/{id}`.
  Specs: (1) renders seeded data (video card + stance chips + wallet badge +
  bullets + analyst + Dataroma lag/citation); (2) Pull-now POST → poll → counts
  banner; (3) wallet filter → request carries `wallet_relevant=true` and the list
  narrows to the seeded held-ticker video; (4) light/dark toggle flips the
  `dark` class on `<html>`. The held ticker (NVDA, `held=true`) is a property of
  the **seeded fixture**, never fetched live.

## Known pre-existing lint note (not part of this gate)

`ruff check .` reports a pre-existing `UP045` (Optional → `X | None`) finding on
`tradingagents/storage/news_store.py`. It predates and is independent of this
verification gate and does **not** affect the pytest / build / e2e commands above.
It is tracked separately and is intentionally not touched here.
