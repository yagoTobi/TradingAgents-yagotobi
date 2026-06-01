import os

_TRADINGAGENTS_HOME = os.path.join(os.path.expanduser("~"), ".tradingagents")

DEFAULT_CONFIG = {
    "project_dir": os.path.abspath(os.path.join(os.path.dirname(__file__), ".")),
    "results_dir": os.getenv("TRADINGAGENTS_RESULTS_DIR", os.path.join(_TRADINGAGENTS_HOME, "logs")),
    "data_cache_dir": os.getenv("TRADINGAGENTS_CACHE_DIR", os.path.join(_TRADINGAGENTS_HOME, "cache")),
    "memory_log_path": os.getenv("TRADINGAGENTS_MEMORY_LOG_PATH", os.path.join(_TRADINGAGENTS_HOME, "memory", "trading_memory.md")),
    # Optional cap on the number of resolved memory log entries. When set,
    # the oldest resolved entries are pruned once this limit is exceeded.
    # Pending entries are never pruned. None disables rotation entirely.
    "memory_log_max_entries": None,
    # LLM settings
    "llm_provider": "openai",
    "deep_think_llm": "gpt-5.4",
    "quick_think_llm": "gpt-5.4-mini",
    # When None, each provider's client falls back to its own default endpoint
    # (api.openai.com for OpenAI, generativelanguage.googleapis.com for Gemini, ...).
    # The CLI overrides this per provider when the user picks one. Keeping a
    # provider-specific URL here would leak (e.g. OpenAI's /v1 was previously
    # being forwarded to Gemini, producing malformed request URLs).
    "backend_url": None,
    # Provider-specific thinking configuration
    "google_thinking_level": None,      # "high", "minimal", etc.
    "openai_reasoning_effort": None,    # "medium", "high", "low"
    "anthropic_effort": None,           # "high", "medium", "low"
    # Checkpoint/resume: when True, LangGraph saves state after each node
    # so a crashed run can resume from the last successful step.
    "checkpoint_enabled": False,
    # Output language for analyst reports and final decision
    # Internal agent debate stays in English for reasoning quality
    "output_language": "English",
    # Debate and discussion settings
    "max_debate_rounds": 1,
    "max_risk_discuss_rounds": 1,
    "max_recur_limit": 100,
    # ----- `tradingagents analyze --default` defaults -----
    # Override per-user via env vars without code changes. Empty/unset env
    # vars fall through to the literals below.
    "default_output_language": os.getenv("TRADINGAGENTS_DEFAULT_LANGUAGE", "Spanish"),
    "default_research_depth": int(os.getenv("TRADINGAGENTS_DEFAULT_RESEARCH_DEPTH", "3")),
    "default_llm_provider": os.getenv("TRADINGAGENTS_DEFAULT_LLM_PROVIDER", "bedrock"),
    "default_backend_url": os.getenv("TRADINGAGENTS_DEFAULT_BACKEND_URL") or None,
    "default_deep_think_llm": os.getenv(
        "TRADINGAGENTS_DEFAULT_DEEP_THINK_LLM", "global.anthropic.claude-opus-4-7"
    ),
    "default_quick_think_llm": os.getenv(
        "TRADINGAGENTS_DEFAULT_QUICK_THINK_LLM", "global.anthropic.claude-sonnet-4-6"
    ),
    # Data vendor configuration
    # Category-level configuration (default for all tools in category)
    "data_vendors": {
        "core_stock_apis": "yfinance",       # Options: alpha_vantage, yfinance
        "technical_indicators": "yfinance",  # Options: alpha_vantage, yfinance
        "fundamental_data": "yfinance",      # Options: alpha_vantage, yfinance
        "news_data": "yfinance",             # Options: alpha_vantage, yfinance, finnhub, eodhd
        "social_media": "reddit_praw, reddit",  # Options: reddit_praw, reddit, twitter (comma list = fallback chain)
    },
    # Tool-level configuration (takes precedence over category-level)
    "tool_vendors": {
        # Example: "get_stock_data": "alpha_vantage",  # Override category default
    },
    # ----- IBKR Flex Query / ledger ingestion (M1) -----
    # Trade ledger is broker-of-truth; lives in its own SQLite DB to isolate
    # blast radius from the research analyses DB. Raw XML is preserved on
    # disk under ``ledger_xml_dir`` keyed by pull run id.
    "ledger_db_path": os.getenv(
        "TRADINGAGENTS_LEDGER_DB_PATH",
        os.path.join(_TRADINGAGENTS_HOME, "db", "ledger.db"),
    ),
    "ledger_xml_dir": os.getenv(
        "TRADINGAGENTS_LEDGER_XML_DIR",
        os.path.join(_TRADINGAGENTS_HOME, "ledger", "flex_xml"),
    ),
    # IBKR Flex Web Service. Token + three query IDs:
    #   - TCF: Trade Confirmation Flex (intraday-only, primary trade ledger)
    #   - Activity Daily: positions + cash + corp actions + FX (Last Business Day)
    #   - Activity YTD: one-time historical seed
    "ibkr_flex_token": os.getenv("IBKR_FLEX_TOKEN"),
    "ibkr_flex_query_id_tcf": os.getenv("IBKR_FLEX_QUERY_ID_TCF"),
    "ibkr_flex_query_id_activity_daily": os.getenv("IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY"),
    "ibkr_flex_query_id_activity_ytd": os.getenv("IBKR_FLEX_QUERY_ID_ACTIVITY_YTD"),
}
