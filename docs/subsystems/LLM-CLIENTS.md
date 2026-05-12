# LLM Clients

**Status**: in use (multi-provider abstraction shipped upstream, maintained locally)
**Graph community**: 1 (LLM Client Adapters), 15 (OpenAI & DeepSeek Clients)

## Purpose

The agent graph needs to talk to many LLM providers without leaking provider-specific quirks
into agent code. `tradingagents/llm_clients/` is the abstraction layer that does this. It gives
every caller the same `BaseLLMClient` contract, normalizes the response content to a plain
string (so agents can rely on `response.content` being `str`), and lets the orchestrator pick
a "deep think" model and a "quick think" model independently. A factory function dispatches
on the configured `llm_provider` string and returns a ready-to-use LangChain chat model.

## Provider matrix

| Provider | Class | Env var(s) | Tool calling | Notes |
|----------|-------|------------|--------------|-------|
| OpenAI | `OpenAIClient` (returns `NormalizedChatOpenAI`) | `OPENAI_API_KEY` (LangChain default) | yes | Uses Responses API (`use_responses_api=True`) for consistent reasoning_effort across GPT-4.1 and GPT-5 families. |
| Anthropic | `AnthropicClient` (`NormalizedChatAnthropic`) | `ANTHROPIC_API_KEY` (LangChain default) | yes | Direct Claude API. |
| Google | `GoogleClient` (`NormalizedChatGoogleGenerativeAI`) | `GOOGLE_API_KEY` (or `api_key` kwarg, mapped to `google_api_key`) | yes | Maps `thinking_level` to `thinking_budget` for Gemini 2.5; passes `thinking_level` through for Gemini 3. |
| AWS Bedrock | `BedrockClient` (`NormalizedChatBedrockConverse`) | Standard AWS chain (`AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY`, `~/.aws/credentials`, IAM role); region from `AWS_DEFAULT_REGION` or `AWS_REGION` | yes (Converse API) | Uses LangChain's `ChatBedrockConverse`. Default `read_timeout=300`. |
| Azure OpenAI | `AzureOpenAIClient` (`NormalizedAzureChatOpenAI`) | `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT_NAME`, `OPENAI_API_VERSION` | yes | Any deployed model name accepted; `validate_model` always returns `True`. |
| DeepSeek | `DeepSeekChatOpenAI` (subclass of `NormalizedChatOpenAI`) via `OpenAIClient` | `DEEPSEEK_API_KEY` | partial | `deepseek-chat` supports tools; `deepseek-reasoner` does not (raises `NotImplementedError` from `with_structured_output`). Thinking-mode `reasoning_content` is round-tripped on every turn. |
| xAI (Grok) | `OpenAIClient` (compatible) | `XAI_API_KEY` | yes | Base URL `https://api.x.ai/v1`. |
| Qwen | `OpenAIClient` (compatible) | `DASHSCOPE_API_KEY` | yes | Base URL `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`. |
| GLM (Zhipu) | `OpenAIClient` (compatible) | `ZHIPU_API_KEY` | yes | Base URL `https://api.z.ai/api/paas/v4/`. |
| OpenRouter | `OpenAIClient` (compatible) | `OPENROUTER_API_KEY` | depends on selected model | Base URL `https://openrouter.ai/api/v1`. Any model accepted by validator. |
| Ollama | `OpenAIClient` (compatible) | none — local | depends on selected model | Base URL `http://localhost:11434/v1`, dummy api_key `"ollama"`. Any model accepted. |

## Architecture

### `BaseLLMClient` contract

`tradingagents/llm_clients/base_client.py` defines a small abstract base. Subclasses must
implement two methods:

- `get_llm() -> Any` — returns a LangChain chat model ready to be passed to LangGraph nodes.
- `validate_model() -> bool` — checks that the model name is in the known catalog for this
  provider (or returns `True` for providers like Bedrock/OpenRouter/Ollama that accept any
  model ID).

The base also provides:

- `get_provider_name()` — returns `self.provider` if set, else strips `"Client"` from the
  class name and lowercases.
- `warn_if_unknown_model()` — calls `validate_model()` and emits a `RuntimeWarning` (non-fatal)
  when the model is not on the known list. Each `get_llm()` invokes this before constructing
  the underlying client.

The constructor stores `model`, `base_url`, and `**kwargs` on the instance; provider
subclasses cherry-pick from `self.kwargs` when building the underlying LangChain object.

### Factory dispatch

`tradingagents/llm_clients/factory.py` exposes `create_llm_client(provider, model, base_url, **kwargs)`.
It lower-cases the provider string and dispatches:

- Providers in `_OPENAI_COMPATIBLE = ("openai", "xai", "deepseek", "qwen", "glm", "ollama", "openrouter")`
  → `OpenAIClient(..., provider=provider_lower)`.
- `"anthropic"` → `AnthropicClient`.
- `"google"` → `GoogleClient`.
- `"azure"` → `AzureOpenAIClient`.
- `"bedrock"` → `BedrockClient`.
- Anything else → `ValueError("Unsupported LLM provider: ...")`.

Provider modules are imported lazily inside the dispatch branches so simply importing the
factory does not pull in heavy SDKs (langchain-anthropic, langchain-aws, langchain-google-genai)
or fail at test-collection time when their API keys are absent.

### Normalization layer

Every provider wrapper subclasses its LangChain chat class and overrides `invoke()` to call
`normalize_content()` from `base_client.py`. Reason: several providers (OpenAI Responses API,
Google Gemini 3, Claude with extended thinking, Claude with tool use) return
`response.content` as a list of typed blocks like
`[{'type': 'reasoning', ...}, {'type': 'text', 'text': '...'}]`. Downstream agent code
expects `response.content` to be a plain string. `normalize_content` joins all `text` blocks
with newlines and discards reasoning/metadata blocks, keeping the agent layer ignorant of
provider differences.

`NormalizedChatOpenAI` additionally overrides `with_structured_output` to default to
`method="function_calling"`, avoiding noisy `PydanticSerializationUnexpectedValue` warnings
emitted by langchain-openai's Responses-API parse path.

### Deep vs quick think

The orchestrator instantiates two clients per cycle: one for the "deep think" reasoning model
(used by analyst agents that produce reports) and one for the "quick think" model (used by
agents that need fast tool calls or short summaries). The model catalog at
`tradingagents/llm_clients/model_catalog.py` exposes a per-provider `{"quick": [...], "deep": [...]}`
selection so the CLI can pre-populate the right options for each role.

## Code map

| Layer | File | Role |
|-------|------|------|
| Public API | `tradingagents/llm_clients/__init__.py` | Re-exports `BaseLLMClient` and `create_llm_client`. |
| Contract | `tradingagents/llm_clients/base_client.py` | Abstract base, `normalize_content()` helper, unknown-model warning. |
| Dispatch | `tradingagents/llm_clients/factory.py` | `create_llm_client()` and the `_OPENAI_COMPATIBLE` set. Lazy imports. |
| Validation | `tradingagents/llm_clients/validators.py` | `validate_model(provider, model)`. Returns `True` for ollama/openrouter/bedrock; otherwise checks against the catalog. |
| Catalog | `tradingagents/llm_clients/model_catalog.py` | `MODEL_OPTIONS` (CLI tuples) and `get_known_models()` (sets used by validator). |
| Pricing | `tradingagents/llm_clients/pricing.py` | `_PRICING` table (USD per 1M tokens) and `compute_cost(provider, model_id, tokens_in, tokens_out)`. Substring match handles region prefixes (`eu.anthropic.claude-opus-4-7` resolves to `claude-opus-4-7`). Unknown model → `0.0`. |
| OpenAI-compatible | `tradingagents/llm_clients/openai_client.py` | `NormalizedChatOpenAI`, `DeepSeekChatOpenAI` subclass, `OpenAIClient`. Holds the `_PROVIDER_CONFIG` map of base URLs and API-key env vars for compatible providers. |
| Anthropic | `tradingagents/llm_clients/anthropic_client.py` | `NormalizedChatAnthropic`, `AnthropicClient`. |
| Google | `tradingagents/llm_clients/google_client.py` | `NormalizedChatGoogleGenerativeAI`, `GoogleClient`. Thinking-level mapping for Gemini 2.5 vs 3. |
| Bedrock | `tradingagents/llm_clients/bedrock_client.py` | `NormalizedChatBedrockConverse`, `BedrockClient`. |
| Azure | `tradingagents/llm_clients/azure_client.py` | `NormalizedAzureChatOpenAI`, `AzureOpenAIClient`. |

## Configuration

Driven from `tradingagents/default_config.py`:

- `llm_provider` — provider key passed to `create_llm_client`. Default `"openai"`.
- `deep_think_llm` — model ID for the deep-reasoning role. Default `"gpt-5.4"`.
- `quick_think_llm` — model ID for the fast role. Default `"gpt-5.4-mini"`.
- `backend_url` — optional base URL override; falls through to each provider's own default
  (api.openai.com, generativelanguage.googleapis.com, etc.). Kept `None` by default to avoid
  cross-provider URL leakage; the CLI sets it per provider.
- `google_thinking_level` — `"high" | "low" | "minimal" | ...`, mapped per Gemini family.
- `openai_reasoning_effort` — `"low" | "medium" | "high"`, forwarded as `reasoning_effort`.
- `anthropic_effort` — `"low" | "medium" | "high"`, forwarded as `effort`.

Provider-specific env vars (read by the clients, not by the config):

- OpenAI-compatible: `OPENAI_API_KEY`, `XAI_API_KEY`, `DEEPSEEK_API_KEY`, `DASHSCOPE_API_KEY`,
  `ZHIPU_API_KEY`, `OPENROUTER_API_KEY`. Ollama uses the literal string `"ollama"`.
- Anthropic: `ANTHROPIC_API_KEY` (LangChain default).
- Google: `GOOGLE_API_KEY` or pass `api_key=` / `google_api_key=` as kwarg.
- Azure: `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT_NAME`,
  `OPENAI_API_VERSION`.
- Bedrock: standard AWS chain plus `AWS_DEFAULT_REGION` or `AWS_REGION`.

## AWS Bedrock specifics

`BedrockClient` wraps `langchain_aws.ChatBedrockConverse` and uses the Bedrock Converse API
(unified tool calling and content-block format across Claude, Nova, and other Bedrock-hosted
families).

- **Auth.** Standard AWS credential chain — env vars (`AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY`, optional `AWS_SESSION_TOKEN`), `~/.aws/credentials`, or an instance
  IAM role. The client does not handle credentials directly; boto3 does.
- **Region.** Resolved in this order: `region_name` kwarg → `AWS_DEFAULT_REGION` →
  `AWS_REGION` → `~/.aws/config`. The model catalog's Bedrock entries use `eu.` cross-region
  inference profile IDs (e.g. `eu.anthropic.claude-opus-4-7`,
  `eu.anthropic.claude-sonnet-4-5-20250929-v1:0`, `eu.amazon.nova-pro-v1:0`); the user is
  expected to be on a Europe AWS region. If you run elsewhere, swap the `eu.` prefix for the
  region-appropriate one (`us.`, `apac.`, etc.).
- **Model IDs.** Pass the full Bedrock model ID, not the bare Anthropic name. Bedrock
  validation always returns `True`, so any deployed model works without catalog updates;
  pricing falls back to `0.0` for IDs not in `_PRICING`, but substring matching (e.g.
  `claude-opus-4-7` inside `eu.anthropic.claude-opus-4-7`) makes the standard region-prefixed
  IDs resolve cleanly.
- **Timeouts.** `read_timeout` defaults to 300 s via a `botocore.config.Config`; override by
  passing `read_timeout=` in kwargs (long deep-think calls need this — Anthropic-direct
  defaults are tighter).
- **Endpoint URL.** Setting `base_url` on the client forwards as `endpoint_url` to boto3,
  useful for VPC endpoints or staging environments.

**Bedrock vs Anthropic direct.** Same Claude model, two routes:

- Bedrock: AWS-native auth, IAM-scoped, billed against the AWS account. Use when the rest of
  your stack lives in AWS or you need IAM-controlled access. Same per-token rate as
  Anthropic-direct on global endpoints (regional endpoints add ~10%, not modeled in
  `pricing.py`).
- Anthropic direct: simpler API key, latest model versions usually land here first. Use when
  you do not need AWS integration or want the freshest model availability.

## Adding a new provider

1. **Subclass `BaseLLMClient`** in a new file `tradingagents/llm_clients/<provider>_client.py`.
   Implement `get_llm()` (return a LangChain chat model wrapped to call `normalize_content`
   in `invoke`) and `validate_model()` (delegate to `validators.validate_model("<provider>", self.model)`
   or hard-code `True` if the provider has an open model namespace).
2. **Register in the factory.** Add a branch in `tradingagents/llm_clients/factory.py` that
   imports your client lazily and dispatches on the provider string. If the provider speaks
   the OpenAI Chat Completions protocol, add it to `_OPENAI_COMPATIBLE` and add an entry to
   `_PROVIDER_CONFIG` in `openai_client.py` instead.
3. **Add to the model catalog.** Add a `"<provider>": {"quick": [...], "deep": [...]}` entry
   to `MODEL_OPTIONS` in `tradingagents/llm_clients/model_catalog.py`. The validator picks
   this up automatically via `get_known_models()` unless you exclude it (Bedrock, Ollama,
   OpenRouter are excluded so any model passes).
4. **Document the env var(s)** for auth in `.env.example` and update the provider matrix above.
5. **Add pricing rows** in `tradingagents/llm_clients/pricing.py` (`_PRICING` dict) so cost
   tracking is non-zero.
6. **Smoke test:** `from tradingagents.llm_clients import create_llm_client; llm = create_llm_client("<provider>", "<model>").get_llm(); print(llm.invoke("hello").content)`.

## Where to look when something breaks

- **Auth fails / 401 / 403.** Check the env var named in the provider matrix above. For
  Bedrock, run `aws sts get-caller-identity` and confirm the region matches the model ID
  prefix. For Azure, all four env vars (`AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`,
  `AZURE_OPENAI_DEPLOYMENT_NAME`, `OPENAI_API_VERSION`) must be set.
- **Model not in catalog.** You will see a `RuntimeWarning` from `warn_if_unknown_model()`
  but the call proceeds. To silence, add the model to `MODEL_OPTIONS` in
  `model_catalog.py`. For Bedrock/Ollama/OpenRouter, the validator always returns `True` and
  no warning fires.
- **Structured output parse fail.** OpenAI-compatible clients default to function-calling
  via `with_structured_output(..., method="function_calling")`. For `deepseek-reasoner`,
  structured output is unavailable (no `tool_choice`); `with_structured_output` raises
  `NotImplementedError` and agent factories fall back to free-text generation
  (see `tradingagents/agents/utils/structured.py`).
- **Tool calling not supported.** Confirm the provider/model combination supports tools.
  `deepseek-reasoner` does not. Some Ollama or OpenRouter models do not. For Bedrock,
  Converse API tool support varies per model family.
- **Content is a list of dicts, not a string.** `normalize_content()` only fires inside the
  wrapped `invoke()`. If a caller bypasses `invoke()` (e.g. `astream`, `batch` without our
  wrapper hooked) the raw block list comes through. Either route through `invoke()` or call
  `normalize_content(response)` explicitly.
- **Cost reported as 0.0.** Provider/model pair is missing from `_PRICING`. Add a row, or
  rely on substring matching by aligning the catalog ID with an existing key.
- **Cross-provider URL leakage.** If `backend_url` was set to an OpenAI URL and you switched
  provider mid-run, `default_config.py` documents this footgun: `backend_url` is now `None`
  by default and the CLI sets it per provider. Inspect the active config when in doubt.
