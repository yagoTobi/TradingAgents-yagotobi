from dotenv import load_dotenv

from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.graph.trading_graph import TradingAgentsGraph


def main() -> None:
    load_dotenv()

    # DEFAULT_CONFIG already applies TRADINGAGENTS_* env-var overrides
    # (llm_provider, deep_think_llm, quick_think_llm, backend_url, etc.),
    # so users can switch models or endpoints purely via .env without
    # editing this script. Override individual keys here only when you
    # want a hard-coded value that should ignore the environment.
    config = DEFAULT_CONFIG.copy()
    config["deep_think_llm"] = "gpt-5.4-mini"
    config["quick_think_llm"] = "gpt-5.4-mini"
    config["max_debate_rounds"] = 1

    config["data_vendors"] = {
        "core_stock_apis": "yfinance",
        "technical_indicators": "yfinance",
        "fundamental_data": "yfinance",
        "news_data": "yfinance",
    }

    ta = TradingAgentsGraph(debug=True, config=config)
    _, decision = ta.propagate("NVDA", "2024-05-10")
    print(decision)


if __name__ == "__main__":
    main()
