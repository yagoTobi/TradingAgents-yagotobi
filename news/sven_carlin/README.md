# Sven Carlin Research Platform — committed data snapshot

This directory is a **copied, committed snapshot** of `data-extracted/` from the
standalone [Sven Carlin Research Platform] project
(`/Users/yagotobi/Downloads/Sven-Carlin-Research-Platform`), served read-only by
`web/backend/router_sven_carlin.py` under the "Sven Carlin Research" sub-tab of
Analyst Digest.

Mirrors the same "committed config, not resolved live" pattern as
`news/youtube_channels.yaml`: the data lives here so the app has no runtime
dependency on a path outside this repo (required for cloud deploys and CI).

## Refreshing

This snapshot goes stale as Sven Carlin's own research platform is updated. To
refresh:

1. In the source project, re-run `data-extracted/scripts/*.py` to regenerate
   its `data-extracted/` JSON/MDX.
2. Re-copy `meta/`, `stocks/`, `portfolios/`, `timeline/`, `valuations/` from
   there into this directory (JSON + MDX files only — `scripts/` is not
   copied here).
3. Commit the diff.

There is currently no automated sync job; this is a manual, occasional refresh.

## Layout

- `meta/` — coverage/watchlist table, investing philosophy, risk/reward quadrant, FTSE-AIM notes
- `stocks/<TICKER>.json` (+ matching `.mdx` long-form write-up where available) — per-stock profile
- `portfolios/<id>.json` — model / diversified / personal / old-educational portfolios
- `timeline/events.json` — dated event log (emails, analyses) per ticker
- `valuations/excel.json` — extracted valuation spreadsheet data
