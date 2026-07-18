# M3 Digest — Operator Smoke (Optional, Non-Gating)

**Status**: optional operator check — **NOT part of CI, NOT a gate**
**Type**: manual live verification

> This check hits **live** external sources (YouTube, Dataroma, an LLM provider).
> It is **optional** and **must never gate** a merge, release, or the mandatory
> deterministic suite in `M3-DIGEST-VERIFICATION.md`. Run it only when you want to
> confirm that the real sources are reachable from your machine.

## Success criterion

**Sources reachable / partial failures reported.**

The pass condition is that a single local "Pull now" completes and the refresh job
reports per-source `counts` and `errors` — i.e. reachable sources ingest and any
unreachable source is recorded as a partial failure without aborting the run.

The success criterion is explicitly **NOT** "a held ticker appears in a fresh
video" and **NOT** any assertion about specific tickers, stances, or wallet
matches. Live video content is non-deterministic; asserting on it would make this
check flaky. Wallet-relevance is validated deterministically in the mandatory gate
from seeded fixtures instead.

## Preconditions

- Local (non-cloud) run: `TRADINGAGENTS_STORAGE` unset or not `cloud`. In cloud mode
  every `/api/digest*` route short-circuits to `{available: false, reason: "local-only"}`
  and no pull occurs.
- A summarization provider/model is configured (`NEWS_SUMMARY_PROVIDER` /
  `NEWS_SUMMARY_MODEL`, else the DEFAULT_CONFIG quick tier) with a valid API key.
- Outbound internet access (YouTube RSS + transcripts, Dataroma).

## Procedure

```bash
# 1. Start the backend locally (local storage mode).
uv run tradingagents-web            # serves the API + built SPA

# 2. In another shell, trigger one refresh and capture the job id.
curl -s -X POST http://localhost:8000/api/digest/refresh
#   → {"job_id": "<id>", "status": "queued"}   (409 if one is already running)

# 3. Poll the job until it reaches a terminal state.
curl -s http://localhost:8000/api/digest/refresh/<id>
#   → {"status": "done", "counts": {...}, "errors": [...]}   (or "error")
```

Or, from the UI: open the **Information & Analyst Digest** tab and click **Pull now**;
watch the spinner, then the per-source counts banner (and any partial-failure notice).

## Interpreting the result

- **PASS** — the job reaches `done` (or `error` with a clear per-source reason) and
  the `counts`/`errors` fields are populated. Reachable sources ingested; any
  unreachable source is reported as a partial failure. A source being temporarily
  blocked (e.g. YouTube rate-limiting a datacenter IP, Dataroma TTL cache) is an
  **acceptable partial failure**, not a smoke failure.
- **INVESTIGATE** — the job never leaves `queued`/`running` (stuck worker), the API
  is unreachable, or the response is a hard crash rather than a recorded per-source
  error.

## Why this is not in the gate

The mandatory suite (`M3-DIGEST-VERIFICATION.md`) must be deterministic and offline.
Live sources change minute to minute and can rate-limit or block cloud/datacenter
IPs, so any live assertion is inherently non-reproducible. This smoke exists purely
to answer "can my machine reach the real sources today?" and is kept strictly
separate from CI.
