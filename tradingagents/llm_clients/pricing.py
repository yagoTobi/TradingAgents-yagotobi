"""LLM pricing table and per-call cost computation.

Prices are USD per 1M tokens (input, output). Unknown models cost 0.0
(graceful degradation — no fake numbers). Substring matching on model_id
keys lets region-prefixed Bedrock IDs (``eu.anthropic.claude-opus-4-7``)
resolve to the same row as the bare ID.

Sources:
- Anthropic API model pricing (platform.claude.com/docs/en/about-claude/pricing).
  AWS Bedrock charges the same per-token rates for Claude models on global
  endpoints; regional endpoints add ~10% which we don't model here.
- OpenAI / Google / xAI / DeepSeek public pricing pages, Nov 2025 snapshot.
"""

from __future__ import annotations

from typing import Dict, Tuple


# (input_per_1M, output_per_1M) USD. Keys are matched against
# (provider_lower, model_id_lower) using longest-substring match on the model.
_PRICING: Dict[Tuple[str, str], Tuple[float, float]] = {
    # --- Anthropic Claude (direct API + Bedrock + Vertex; same base rates) ---
    # Newer Opus generations (4.5/4.6/4.7) are cheaper than 4/4.1.
    ("anthropic", "claude-opus-4-7"):   (5.00, 25.00),
    ("anthropic", "claude-opus-4-6"):   (5.00, 25.00),
    ("anthropic", "claude-opus-4-5"):   (5.00, 25.00),
    ("anthropic", "claude-opus-4-1"):   (15.00, 75.00),
    ("anthropic", "claude-opus-4"):     (15.00, 75.00),
    ("anthropic", "claude-opus-3"):     (15.00, 75.00),
    ("anthropic", "claude-sonnet-4-6"): (3.00, 15.00),
    ("anthropic", "claude-sonnet-4-5"): (3.00, 15.00),
    ("anthropic", "claude-sonnet-4"):   (3.00, 15.00),
    ("anthropic", "claude-sonnet-3-7"): (3.00, 15.00),
    ("anthropic", "claude-haiku-4-5"):  (1.00, 5.00),
    ("anthropic", "claude-haiku-3-5"):  (0.80, 4.00),
    ("anthropic", "claude-haiku-3"):    (0.25, 1.25),

    # --- Bedrock (mirrors Anthropic rates for global endpoints) ---
    ("bedrock", "claude-opus-4-7"):     (5.00, 25.00),
    ("bedrock", "claude-opus-4-6"):     (5.00, 25.00),
    ("bedrock", "claude-opus-4-5"):     (5.00, 25.00),
    ("bedrock", "claude-opus-4-1"):     (15.00, 75.00),
    ("bedrock", "claude-opus-4"):       (15.00, 75.00),
    ("bedrock", "claude-sonnet-4-6"):   (3.00, 15.00),
    ("bedrock", "claude-sonnet-4-5"):   (3.00, 15.00),
    ("bedrock", "claude-sonnet-4"):     (3.00, 15.00),
    ("bedrock", "claude-sonnet-3-7"):   (3.00, 15.00),
    ("bedrock", "claude-haiku-4-5"):    (1.00, 5.00),
    ("bedrock", "claude-haiku-3-5"):    (0.80, 4.00),
    ("bedrock", "claude-haiku-3"):      (0.25, 1.25),
    # Amazon Nova on Bedrock.
    ("bedrock", "nova-pro"):            (0.80, 3.20),
    ("bedrock", "nova-lite"):           (0.06, 0.24),
    ("bedrock", "nova-micro"):          (0.035, 0.14),

    # --- OpenAI ---
    ("openai", "gpt-5.4-pro"):  (30.00, 180.00),
    ("openai", "gpt-5.4-mini"): (0.40, 1.60),
    ("openai", "gpt-5.4-nano"): (0.10, 0.40),
    ("openai", "gpt-5.4"):      (2.50, 10.00),
    ("openai", "gpt-5.2"):      (1.50, 6.00),
    ("openai", "gpt-4.1"):      (2.50, 10.00),
    ("openai", "gpt-4o-mini"):  (0.15, 0.60),
    ("openai", "gpt-4o"):       (2.50, 10.00),

    # --- Google Gemini ---
    ("google", "gemini-3.1-pro"):        (3.50, 10.50),
    ("google", "gemini-3.1-flash-lite"): (0.075, 0.30),
    ("google", "gemini-3-flash"):        (0.30, 2.50),
    ("google", "gemini-2.5-pro"):        (1.25, 10.00),
    ("google", "gemini-2.5-flash-lite"): (0.10, 0.40),
    ("google", "gemini-2.5-flash"):      (0.30, 2.50),

    # --- xAI Grok ---
    ("xai", "grok-4-1-fast"): (0.20, 0.50),
    ("xai", "grok-4-fast"):   (0.20, 0.50),
    ("xai", "grok-4"):        (3.00, 15.00),

    # --- DeepSeek ---
    ("deepseek", "deepseek-reasoner"): (0.55, 2.19),
    ("deepseek", "deepseek-chat"):     (0.27, 1.10),
    ("deepseek", "deepseek-v4"):       (0.27, 1.10),

    # --- Qwen ---
    ("qwen", "qwen3-max"):     (10.00, 30.00),
    ("qwen", "qwen3.6-plus"):  (1.20, 6.00),
    ("qwen", "qwen3.5-plus"):  (0.80, 4.00),
    ("qwen", "qwen-plus"):     (0.80, 4.00),
    ("qwen", "qwen3.5-flash"): (0.20, 0.80),

    # --- GLM ---
    ("glm", "glm-5.1"): (1.50, 6.00),
    ("glm", "glm-5"):   (0.60, 2.20),
    ("glm", "glm-4.7"): (0.40, 1.40),
}


def compute_cost(
    provider: str | None,
    model_id: str | None,
    tokens_in: int,
    tokens_out: int,
) -> float:
    """USD cost for one LLM call. Returns 0.0 for unknown providers/models."""
    if not provider or not model_id or (tokens_in <= 0 and tokens_out <= 0):
        return 0.0

    provider_l = provider.lower()
    model_l = model_id.lower()

    best: Tuple[float, float] | None = None
    best_len = -1
    for (prov_key, model_key), prices in _PRICING.items():
        if prov_key != provider_l:
            continue
        if model_key in model_l and len(model_key) > best_len:
            best = prices
            best_len = len(model_key)

    if best is None:
        return 0.0

    in_price, out_price = best
    return (tokens_in / 1_000_000.0) * in_price + (tokens_out / 1_000_000.0) * out_price
