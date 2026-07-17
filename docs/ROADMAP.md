# Roadmap: TradingAgents — Portfolio Cockpit

> Supersedes the old linear M1–M10 "automated portfolio engine" roadmap.
> Product spine flipped: **TradingAgents = embedded analyst engine, NOT the product. Product = a personal portfolio cockpit.**
> Each milestone gets its own decision-complete plan under `.omo/plans/` when it becomes active.

## Why reconsidered

The old roadmap (data-plane-first, UI forbidden until M3+, strict M1→M10 automated rebalancing engine) drifted from reality:
- M1 Ledger shipped; M2 CycleContext code largely landed (tests pass) but roadmap never marked done.
- M3–M6 automated engine (orchestrator → analyst council → synthesizer → paper trade list): **never built**.
- Despite "UI deferred", a full web app + AWS cloud deploy + cost tracking + Bedrock provider WERE built.
- New product understanding: an interactive **cockpit** the user drives, with the analyst flow as one tool.

## Product = 3-tab cockpit

- **Portfolio** — IBKR portfolio breakdown (positions, NAV, allocation pie, P/L graphs) over the existing ledger + CycleContext (near-live Flex data). Each holding has a **"send to analyst"** button.
- **TradingAgents** — the EXISTING web app preserved as a tab: manual ticker/date/model input, live analyst run (SSE), and the **history of past scans** (existing reports viewer). "Send to analyst" routes here pre-filled.
- **Information & Analyst Digest** — YouTube/creator ingestion → per-video + per-analyst reports + info digest; surfaced in-tab AND emailed.

## Milestones

| # | Milestone | Delivers | Status |
|---|---|---|---|
| M0 | Housekeeping | Merge upstream v0.3.1 + Bedrock catalog refresh; sync roadmap docs. | PLANNED — `.omo/plans/resync-v031.md` |
| M1 | Pipeline shell | 3-tab cockpit nav; wrap existing analyst app as the **TradingAgents** tab; scaffold empty Portfolio + Digest tabs. | not planned |
| M2 | Portfolio pane + send-to-analyst | IBKR breakdown over ledger/CycleContext; per-instrument **send-to-analyst** button wired to the TradingAgents tab. | not planned |
| M3 | Source ingestion | YT channels (RSS + `youtube-transcript-api`) → per-video + per-analyst reports; Dataroma 13F scrape. | not planned |
| M4 | Digest tab + email | Information & Analyst Digest surfaced in-tab + emailed via AWS SES. | not planned |

## Deferred

- **Stock knowledge page + RAG** — per-stock LLM-wiki + Q&A via Bedrock Managed Knowledge Base. After cockpit foundation.
- **Automated engine** — the old M3–M6 closed loop. Only after the cockpit has validated-by-hand what good decisions look like.
- **Live IBKR (`ib_async` TWS/Gateway)** and **backtest/eval**. Portfolio tab uses near-live Flex until then.

## Locked defaults / decisions

- RAG store = Bedrock Managed Knowledge Base (deferred milestone).
- Email = AWS SES. Scheduler = EventBridge.
- Digest = cadence-aware batching, configurable schedule + optional early-trigger threshold.
- Portfolio data = existing ledger/CycleContext (Flex, near-live). No `ib_async` until "way later".
- Cloud deploy (CDK/Fargate/CloudFront, acct 256773975029) retained; cockpit ships through it.
