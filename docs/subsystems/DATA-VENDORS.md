# Data Vendors

**Status**: in service
**Graph communities**: 4 (Data Vendor Tests & Flex Client), 7 (YFinance & Stockstats Tools), 8 (Vendor Routing Interface), 14 (Alpha Vantage Vendor), 19 (Reddit Data Fetcher)

> Broker-of-truth ledger ingestion (IBKR Flex Web Service) is a separate subsystem.
> See [`M1-LEDGER.md`](M1-LEDGER.md). This document covers market-data vendors only.

## Purpose

Insulate analyst agents from the differences between market-data providers. An agent calls a single LangGraph tool — `get_stock_data`, `get_news`, `get_fundamentals`, etc. — and the dataflows layer decides which concrete vendor function fulfils it. Swapping yfinance for Alpha Vantage, or adding EODHD as a news fallback, is a config-only change and never touches agent code.

The abstraction has two halves: a **routing dispatcher** (`route_to_vendor` in `dataflows/interface.py`) and a **tool-wrapper layer** (`agents/utils/*_tools.py`) that exposes routed methods as `@tool`-decorated LangChain functions. Agents only see the wrappers.

## Vendor matrix

| Vendor | Categories served | Key required | Env var | Notes |
|--------|-------------------|--------------|---------|-------|
| `yfinance` | core_stock_apis, technical_indicators, fundamental_data, news_data | No | — | Default for most categories. Public Yahoo endpoints, no auth. Subject to silent throttling and 429s. |
| `alpha_vantage` | core_stock_apis, technical_indicators, fundamental_data, news_data | Yes | `ALPHA_VANTAGE_API_KEY` | Free tier: 25 req/day. Raises `AlphaVantageRateLimitError` when exhausted. |
| `finnhub` | news_data (per-ticker, global, insider_transactions) | Yes | `FINNHUB_API_KEY` | Free tier: ~60 req/min. Uses the official `finnhub-python` client. |
| `eodhd` | news_data (per-ticker, global) | Yes | `EODHD_API_KEY` | Paid (~$20/mo). News-only here; OHLCV not wired in. |
| `reddit_praw` | social_media (`get_reddit_sentiment`) | Yes | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | OAuth via PRAW (read-only script app). Default primary. Single call per subreddit returns score, upvote ratio, selftext, and top comments — no separate enrichment request. |
| `reddit` | social_media (`get_reddit_sentiment`) | No | `REDDIT_USER_AGENT` (recommended) | RSS-based fallback. Two-step: search RSS feed, then enrich top 5 posts via `<post>.json`. Used automatically if PRAW fails (auth, rate limit, network). |
| `twitter` | social_media (`get_twitter_sentiment`) | Yes | `TWITTER_BEARER_TOKEN` | X API v2 `tweets/search/recent`. Basic tier covers last 7 days only. Returns a polite "unavailable" string when token is missing. |

The canonical list lives in `VENDOR_LIST` in `tradingagents/dataflows/interface.py`. A vendor only needs to appear in `VENDOR_METHODS` for the methods it actually supports — partial coverage is fine and is exactly how Finnhub and EODHD work today (news-only).

## Routing architecture

Every public vendor function is registered in two places in `tradingagents/dataflows/interface.py`:

1. **`TOOLS_CATEGORIES`** — groups tool method names into the five categories: `core_stock_apis`, `technical_indicators`, `fundamental_data`, `news_data`, `social_media`. Each category has a human-readable `description` and a list of `tools` (method names).
2. **`VENDOR_METHODS`** — `{method_name: {vendor_name: callable}}` lookup, e.g. `VENDOR_METHODS["get_news"]["finnhub"] = get_news_finnhub`. The order of vendors inside the inner dict defines the implicit fallback order when no primary vendor is configured.

`route_to_vendor(method, *args, **kwargs)` is the single entry point used by every tool wrapper:

```
route_to_vendor("get_news", ticker, start, end)
  └─ get_category_for_method("get_news") → "news_data"
  └─ get_vendor("news_data", "get_news")  → reads tool_vendors override
                                            then data_vendors[category]
  └─ build fallback chain: [primary, ...remaining vendors for this method]
  └─ for each vendor: call impl_func, on transient error fall through
```

Tool-level overrides in `tool_vendors` take precedence over category-level defaults in `data_vendors`. Both live in `default_config.py` (see Configuration below).

`get_category_for_method` raises `ValueError` if the method name isn't registered in any category — this catches typos in tool wrappers at first invocation rather than producing a silent fallthrough.

### Fallback semantics

`route_to_vendor` walks the fallback chain when an attempt raises a transient error. Transient errors are exactly:

- `AlphaVantageRateLimitError`
- `requests.exceptions.Timeout`
- `requests.exceptions.ConnectionError`
- `requests.exceptions.HTTPError`
- `OSError`

`ValueError` (used for missing API keys) is **not** transient and propagates immediately so misconfiguration is loud, not silent. Any other unexpected exception falls through to the next vendor rather than crashing the agent. If every vendor fails, the function returns the literal string `"[Data unavailable: all vendors for '<method>' failed or are unconfigured]"` so the agent gets a benign message instead of a stack trace.

The fallback chain is built from the configured primary vendor(s) plus every other vendor registered for that method, in registration order. The category list is comma-aware: setting `"news_data": "finnhub, alpha_vantage"` makes Finnhub primary, Alpha Vantage second, then yfinance and EODHD pick up the tail.

## Tool wrapper layer

Agents do not import vendor modules. They import `@tool`-decorated wrappers from `tradingagents/agents/utils/`. Each wrapper is a thin LangChain tool that calls `route_to_vendor`:

| Tool | File | Routed method |
|------|------|---------------|
| `get_stock_data` | `core_stock_tools.py` | `get_stock_data` |
| `get_indicators` | `technical_indicators_tools.py` | `get_indicators` (splits comma-separated indicator names) |
| `get_fundamentals`, `get_balance_sheet`, `get_cashflow`, `get_income_statement` | `fundamental_data_tools.py` | same names |
| `get_news`, `get_global_news`, `get_insider_transactions` | `news_data_tools.py` | same names |
| `get_reddit_sentiment`, `get_twitter_sentiment` | `social_media_tools.py` | same names |

Wrappers carry the docstring and type-annotated signature that the LLM sees. The docstring in `core_stock_tools.py` and friends is the only place the prompt-facing description lives. A vendor swap is therefore invisible to the LLM — same tool name, same signature, same prose.

The technical-indicators wrapper does one extra thing: it accepts a comma-separated string of indicator names (LLMs sometimes batch them) and splits + dispatches one routing call per indicator, concatenating the results. Per-indicator `ValueError` (unsupported indicator) is captured and rendered as a string in the output rather than aborting the batch.

## Code map

| Vendor | Files | Categories supported |
|--------|-------|----------------------|
| yfinance | `dataflows/y_finance.py`, `dataflows/yfinance_news.py`, `dataflows/stockstats_utils.py` | OHLCV, technical indicators (via `stockstats`), fundamentals (overview + balance sheet + cashflow + income statement + insider transactions), news (per-ticker via `Ticker.get_news`, global via `yf.Search`) |
| Alpha Vantage | `dataflows/alpha_vantage.py` (re-exports), `alpha_vantage_common.py`, `alpha_vantage_stock.py`, `alpha_vantage_indicator.py`, `alpha_vantage_fundamentals.py`, `alpha_vantage_news.py` | OHLCV (`TIME_SERIES_DAILY_ADJUSTED`), indicators (`SMA`, `EMA`, `MACD`, `RSI`, `BBANDS`, `ATR`), fundamentals (`OVERVIEW`, `BALANCE_SHEET`, `CASH_FLOW`, `INCOME_STATEMENT`), news (`NEWS_SENTIMENT`), insider (`INSIDER_TRANSACTIONS`) |
| Finnhub | `dataflows/finnhub_data.py` | per-ticker news, general/global news, insider transactions |
| EODHD | `dataflows/eodhd_data.py` | per-ticker news, global news |
| Reddit (PRAW) | `dataflows/reddit_praw.py` | Authenticated search across `wallstreetbets`, `stocks`, `investing`, `StockMarket` via `praw.Reddit().subreddit().search(...)`; comments fetched via `submission.comments.replace_more(limit=0)` |
| Reddit (RSS, fallback) | `dataflows/reddit_data.py` | RSS search across the same four subreddits; optional per-thread enrichment via `<post>.json` |
| Twitter/X | `dataflows/twitter_data.py` | `tweets/search/recent` cashtag query |
| Shared | `dataflows/utils.py` (`safe_ticker_component`, date helpers), `dataflows/config.py` (singleton config getter/setter), `dataflows/__init__.py` | tooling reused by all vendors |

Notable Alpha Vantage detail: `alpha_vantage_indicator.get_indicator` maps the project's internal indicator names (`close_50_sma`, `macd`, `boll_ub`, ...) to Alpha Vantage's CSV column names (`SMA`, `MACD`, `Real Upper Band`, ...) via `col_name_map`. VWMA isn't a native Alpha Vantage function and returns an explanatory message rather than fabricating a value.

Notable yfinance detail: `_get_stock_stats_bulk` in `y_finance.py` fetches once and computes the indicator across the full window in a single `stockstats.wrap` pass, then returns a `{date_str: value}` dict. The original per-date `get_stockstats_indicator` is kept as a fallback if the bulk path raises.

### Indicator coverage

Both yfinance and Alpha Vantage handle the same family of indicator names but compute them very differently:

| Indicator | yfinance (via `stockstats`) | Alpha Vantage |
|-----------|-----------------------------|---------------|
| `close_50_sma`, `close_200_sma`, `close_10_ema` | Computed locally from cached OHLCV | `SMA` / `EMA` endpoint, time_period parameterised |
| `macd`, `macds`, `macdh` | Computed locally; one call yields all three | `MACD` endpoint; `col_name_map` picks the right column |
| `rsi` | Computed locally | `RSI` endpoint, default `time_period=14` |
| `boll`, `boll_ub`, `boll_lb` | Computed locally | `BBANDS` endpoint, default `time_period=20` |
| `atr` | Computed locally | `ATR` endpoint |
| `vwma` | Computed locally | Not supported — returns explanatory string |
| `mfi` | Computed locally | Not registered in Alpha Vantage's `supported_indicators` |

Because yfinance computes locally from cached OHLCV, indicator queries hit the network exactly once per symbol per day (cache hit) and then never again. Alpha Vantage hits the network on every call and consumes one quota unit per indicator per request. For a typical analysis cycle that asks for a few indicators across one symbol, yfinance is effectively free; Alpha Vantage burns through the 25/day budget fast.

The full list of supported indicator names lives in `best_ind_params` (`y_finance.py`, around line 60) and `supported_indicators` (`alpha_vantage_indicator.py`, around line 30). The prompt-facing descriptions of each indicator are duplicated across both files and should be kept in sync if either is edited.

## Caching

Only yfinance OHLCV is cached. All other vendor calls are uncached — the network is hit on every invocation.

`stockstats_utils.load_ohlcv(symbol, curr_date)` is the single cache implementation:

- Cache directory: `data_cache_dir` from `default_config.py` (defaults to `~/.tradingagents/cache/`, overridable via `TRADINGAGENTS_CACHE_DIR`).
- Filename: `<symbol>-YFin-data-<start>-<today>.csv`. The window is fixed (currently 5 years back to today, despite the comment that says 15 — the code uses `pd.DateOffset(years=5)`).
- Symbol component is sanitised by `safe_ticker_component` to block path traversal from LLM-controlled ticker values. Tickers must match `^[A-Za-z0-9._\-\^]+$`, be ≤32 chars, and cannot consist solely of dots.
- Download uses `yf.download(..., auto_adjust=True, multi_level_index=False, progress=False)` and is wrapped in `yf_retry` for rate-limit handling.
- After load, rows where `Date > curr_date` are filtered out. **This is the look-ahead-bias guard** — backtests at `curr_date = 2025-06-01` never see rows from after 2025-06-01 even though the cache file holds them.
- `_clean_dataframe` parses the date column, drops rows missing `Close`, coerces price columns to numeric, and forward/backward-fills price gaps for `Open/High/Low/Close/Volume`.

`filter_financials_by_date` is the equivalent guard for yfinance balance sheet / cash flow / income statement calls (which use fiscal-period end dates as columns, not rows). `_filter_reports_by_date` in `alpha_vantage_fundamentals.py` does the same thing for Alpha Vantage's `annualReports` / `quarterlyReports` arrays. `_filter_csv_by_date_range` in `alpha_vantage_common.py` filters Alpha Vantage daily-adjusted OHLCV CSVs after fetch.

The cache is intentionally unbounded — files accumulate as new symbols are queried. Today's-date in the filename means yesterday's file is implicitly orphaned the next day; cleanup is manual (`rm ~/.tradingagents/cache/<symbol>-YFin-data-*.csv`).

## Rate limits & failure modes

| Vendor | Limit / failure | How it surfaces |
|--------|-----------------|-----------------|
| yfinance | Silent throttling, occasional HTTP 429 → `YFRateLimitError` | `yf_retry` (in `stockstats_utils.py`) wraps every call: 3 retries with exponential backoff (2s, 4s, 8s). After max retries, raises. `route_to_vendor` then catches the resulting `OSError`/`HTTPError` if it bubbles up, and tries the next vendor. |
| Alpha Vantage | Free tier: 25 req/day. Returns HTTP 200 with a JSON `Information` field containing "rate limit" or "api key" | `_make_api_request` parses the JSON and raises `AlphaVantageRateLimitError`. Caught as transient by `route_to_vendor`. |
| Alpha Vantage | Missing key | `get_api_key()` raises `ValueError`. Propagates — does **not** trigger fallback. Fix the env. |
| Finnhub | Free tier: ~60 req/min | Generic exceptions wrapped in a polite "unavailable" string by `get_news_finnhub` / `get_global_news_finnhub` / `get_insider_transactions_finnhub`. `ValueError` for missing key still propagates. |
| EODHD | HTTP errors | `requests.raise_for_status()` raises `HTTPError`, caught as transient by `route_to_vendor`. Missing key → `ValueError`, propagates. |
| Reddit (PRAW) | OAuth token issues, rate limits, network | Per-subreddit failures are tolerated (skip and continue). If **every** configured subreddit fails, the vendor re-raises the last `PrawcoreException` so `route_to_vendor` falls through to the RSS vendor. `ValueError` for missing `REDDIT_CLIENT_ID/SECRET` propagates immediately. |
| Reddit (RSS) | RSS endpoints sometimes 429 or hang | Each subreddit fetch is wrapped in try/except; failures skip that subreddit. `socket.setdefaulttimeout(15)` caps individual requests. Per-thread `.json` enrichment uses a 1.0s delay (`_THREAD_DELAY`) and silently skips on error. |
| Twitter/X | Basic tier covers last 7 days only; paid tier required for full search | If `start_date` is older than 7 days, returns a "out of range" string. If `TWITTER_BEARER_TOKEN` is unset, returns the `_UNAVAILABLE_MSG` string suggesting Reddit instead. |

Two failure modes are intentionally non-transient and propagate up the stack:

- Missing API key (`ValueError` from `get_api_key` / `_get_api_key` / `_get_client`).
- Indicator name not in the supported list (`ValueError` raised by both `get_stock_stats_indicators_window` and the Alpha Vantage `get_indicator`).

Everything else either falls back or returns a graceful "unavailable" string.

## Configuration

Vendor selection is config-driven. Defaults live in `tradingagents/default_config.py`:

```python
"data_vendors": {
    "core_stock_apis": "yfinance",       # alpha_vantage | yfinance
    "technical_indicators": "yfinance",  # alpha_vantage | yfinance
    "fundamental_data": "yfinance",      # alpha_vantage | yfinance
    "news_data": "yfinance",             # alpha_vantage | yfinance | finnhub | eodhd
    "social_media": "reddit_praw, reddit",  # reddit_praw | reddit | twitter (comma list = fallback chain)
},
"tool_vendors": {
    # Per-method override, e.g.:
    # "get_stock_data": "alpha_vantage",
},
```

To switch the default for a category at runtime, mutate config via `tradingagents.dataflows.config.set_config({...})` before the agent graph is built. To override one specific tool method, add it to `tool_vendors`. Tool-level wins over category-level (`get_vendor` checks `tool_vendors` first).

The `data_vendors` value can also be a comma-separated list, e.g. `"news_data": "finnhub, alpha_vantage"`. `route_to_vendor` splits on commas and treats them as the head of the fallback chain; remaining vendors registered for the method are appended automatically.

### Environment variables

| Variable | Used by | Required for |
|----------|---------|--------------|
| `ALPHA_VANTAGE_API_KEY` | `alpha_vantage_common.get_api_key` | Any Alpha Vantage call |
| `FINNHUB_API_KEY` | `finnhub_data._get_client` | Any Finnhub call |
| `EODHD_API_KEY` | `eodhd_data._get_api_key` | Any EODHD call |
| `TWITTER_BEARER_TOKEN` | `twitter_data.get_twitter_sentiment` | Twitter/X social_media |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | `reddit_praw._get_client` | Required for the `reddit_praw` vendor (default primary). Issued by Reddit when registering a script app. |
| `REDDIT_USER_AGENT` | `reddit_praw._get_client`, `reddit_data.HEADERS` | Defaults to `"tradingagents/1.0"`; set a custom UA following Reddit's API rules (`<purpose>/<version> by u/<reddit_username>`). |
| `TRADINGAGENTS_CACHE_DIR` | `default_config.DEFAULT_CONFIG["data_cache_dir"]` | Override yfinance OHLCV cache location |

`REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` power the `reddit_praw` vendor (default primary). The RSS-based `reddit` vendor is kept as the fallback and ignores these credentials.

## Adding a new vendor

1. Write a fetcher module under `tradingagents/dataflows/`. Each public function should accept the same positional args as its peers in `VENDOR_METHODS` (e.g. `(ticker, start_date, end_date)` for news) and return either a plain string for direct agent consumption or a dict/JSON string. Validate API keys with `ValueError` so missing-key errors propagate.
2. Import the new function(s) in `tradingagents/dataflows/__init__.py` so they live in the package namespace.
3. Register the vendor in `tradingagents/dataflows/interface.py`:
   - Add the vendor name to `VENDOR_LIST`.
   - Add an entry under each relevant method in `VENDOR_METHODS`, e.g. `VENDOR_METHODS["get_news"]["my_vendor"] = get_news_my_vendor`.
4. (Optional) Update `default_config.DEFAULT_CONFIG["data_vendors"]` if the new vendor should be the default for a category, or document how to enable it via `set_config`.
5. (Optional) Add the env var(s) to `.env.example`.
6. No tool wrapper change is needed unless the new vendor introduces a category not yet in `TOOLS_CATEGORIES`. If it does, also add a wrapper file under `tradingagents/agents/utils/` and wire the `@tool` into the analyst that should call it.
7. Add tests under `tests/dataflows/` mirroring the existing vendor test patterns.

If the new vendor accepts user-supplied tickers and uses them in any filesystem-adjacent way (cache file, log file), pipe the value through `safe_ticker_component` from `dataflows/utils.py`. Tickers can flow in from LLM tool calls and have already been a path-traversal vector once.

## Where to look when something breaks

- **Empty result, wrong dates**: check that `curr_date` is being passed through. yfinance OHLCV silently filters in `load_ohlcv`; financial statements filter in `filter_financials_by_date`; Alpha Vantage fundamentals filter in `_filter_reports_by_date`. A missing `curr_date` short-circuits the filter and you may get future-dated rows.
- **Look-ahead bias suspected**: re-run with the cache cleared (`rm -rf ~/.tradingagents/cache/`). If the symptom disappears, the cache file is fine but your `curr_date` filter is being bypassed somewhere upstream. If the symptom persists, the vendor itself is leaking future data — inspect the raw response.
- **Rate-limit storm**: Alpha Vantage 25/day is the most common culprit. `AlphaVantageRateLimitError` is logged via the fallback chain, not raised, so to spot it run with verbose logging or temporarily comment out the `except _TRANSIENT: continue` branch in `route_to_vendor`.
- **All vendors failed**: `route_to_vendor` returned `"[Data unavailable: all vendors for '<method>' failed or are unconfigured]"`. Read backwards from there: which method, which category, which vendors are wired, what are their env vars.
- **Stale data from yfinance cache**: the cache filename is keyed on today's date, so files rotate naturally. If you suspect a stale row, delete the matching `<symbol>-YFin-data-*.csv` under `~/.tradingagents/cache/` and let it rebuild.
- **Reddit returns nothing**: PRAW search is `time_filter="month"` per subreddit; tickers with low volume on `wallstreetbets`/`stocks`/`investing`/`StockMarket` simply have no recent posts. If you suspect auth failure rather than empty results, watch for the implicit fallback to RSS — set both vendors' creds to bad values and confirm `route_to_vendor` returns the "Data unavailable" string. Twitter remains the cross-platform option but requires a paid bearer token.
- **Twitter says "out of range"**: Basic tier `tweets/search/recent` only covers the last 7 days; the wrapper rejects older `start_date` values up front rather than wasting a request.
- **Indicator returns "N/A: Not a trading day"**: `_get_stock_stats_bulk` couldn't find a row for that exact date because it's a weekend or holiday. Expected — the indicator window will fill once a real trading date is reached.
- **`ValueError: ticker contains characters not allowed in a filesystem path`**: `safe_ticker_component` rejected a tool input. Likely an LLM hallucinated a ticker like `"foo/bar"` or prompt injection in fetched news produced a payload that flowed into a fetcher. Fix the upstream caller, do not relax the regex.
- **Method not found errors**: `get_category_for_method` raising `ValueError("Method '...' not found in any category")` means a tool wrapper is calling `route_to_vendor` with a method name that isn't in `TOOLS_CATEGORIES`. Either add it there or fix the wrapper.
