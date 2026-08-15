"""Structured transcript summarization for the cockpit M3 digest plane.

Provider/model precedence is intentionally explicit and cheap by default:
``NEWS_SUMMARY_PROVIDER`` / ``NEWS_SUMMARY_MODEL`` environment overrides land in
``DEFAULT_CONFIG`` first, then ``news_summary_provider`` / ``news_summary_model``
are used when present, else the run inherits ``llm_provider`` +
``quick_think_llm``. If those are unavailable, it falls back to a cheap Bedrock
tier (Claude Haiku 4.5) rather than OpenAI, so an absent
``NEWS_SUMMARY_PROVIDER`` never silently routes to a provider whose key is
unset. A pre-flight guard additionally refuses to start an OpenAI or
OpenAI-compatible run when the matching API-key env var is missing, persisting a
named error instead of dying at client construction. No summary-specific default
points at Opus.

The ``video_reports`` schema has no status or partial columns. This module
stores report state in ``bullets_json`` as
``{"status": "ok"|"error", "partial": bool, "headline": str, "bullets": [...]}``.
``headline`` is a single plain-text takeaway sentence (distinct from the
bullets, no markdown); each bullet may carry ``**bold**`` markdown on its most
important words. ``headline`` is additive -- reports persisted before it was
introduced omit the key, so every reader must treat it as optional. Error
envelopes additionally carry ``error`` and an ``error_type`` discriminator --
``"credentials_error"`` for AWS/Bedrock auth or expiry failures, else
``"summary_error"`` -- and set ``overall_stance='error'`` so downstream UI can
branch on stance or on ``error_type`` without re-parsing the transcript.

When provider pricing or usage metadata is unavailable, ``cost_estimated`` is
set and cost falls back to the cheap-tier rates baked into this module.
"""
from __future__ import annotations

import datetime as dt
import os
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from typing import Literal, Protocol, TypedDict

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.llm_clients.api_key_env import get_api_key_env
from tradingagents.llm_clients.factory import create_llm_client
from tradingagents.llm_clients.pricing import compute_cost
from tradingagents.storage import news_store

Stance = Literal["bullish", "bearish", "neutral"]
ReducedStance = Literal["bullish", "bearish", "neutral", "mixed"]
Message = dict[str, str]

_CHEAP_PROVIDER = "bedrock"
_CHEAP_MODEL = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
_FALLBACK_INPUT_PER_1M = 0.40
_FALLBACK_OUTPUT_PER_1M = 1.60
_PAGE = 500
_ROLLING_WINDOW = 10

_STANCE_SCORES = {
    "bearish": -1,
    "neutral": 0,
    "bullish": 1,
}
_STANCE_DISPLAY_ORDER = ("bearish", "neutral", "bullish", "mixed", "unknown", "error")
_THEME_KEYWORDS = {
    "AI and semiconductors": (
        "ai",
        "artificial intelligence",
        "semiconductor",
        "semiconductors",
        "chip",
        "chips",
        "nvidia",
        "nvda",
        "amd",
        "tsmc",
    ),
    "interest rates and inflation": (
        "inflation",
        "interest rate",
        "interest rates",
        "federal reserve",
        "fed",
        "bond",
        "bonds",
        "yield",
        "yields",
    ),
    "earnings and valuation": (
        "earnings",
        "valuation",
        "valuations",
        "revenue",
        "margin",
        "margins",
        "cash flow",
        "guidance",
    ),
    "energy and commodities": (
        "oil",
        "gas",
        "energy",
        "commodity",
        "commodities",
        "gold",
        "silver",
        "copper",
    ),
    "consumer and housing": (
        "consumer",
        "retail",
        "housing",
        "mortgage",
        "mortgages",
        "homebuilder",
        "homebuilders",
    ),
    "China and trade policy": (
        "china",
        "tariff",
        "tariffs",
        "trade war",
        "export controls",
    ),
}
_THEME_INTERPRETATIONS = {
    "AI and semiconductors": (
        "AI demand, chip capacity, capital spending, and semiconductor earnings "
        "are recurring inputs to the channel's market view."
    ),
    "interest rates and inflation": (
        "Rates, inflation, bond yields, and central-bank policy repeatedly shape "
        "the channel's assessment of risk and market direction."
    ),
    "earnings and valuation": (
        "Earnings delivery, revenue growth, margins, cash flow, and valuation "
        "expectations repeatedly anchor the investment discussion."
    ),
    "energy and commodities": (
        "Energy and commodity cycles repeatedly appear as drivers of inflation, "
        "company fundamentals, or broader market opportunities."
    ),
    "consumer and housing": (
        "Consumer demand, housing activity, affordability, and financing conditions "
        "recur as signals for economic strength or weakness."
    ),
    "China and trade policy": (
        "China exposure, tariffs, trade friction, and export policy repeatedly "
        "feature in the channel's assessment of market and company risk."
    ),
}

# Error-envelope discriminator (``bullets_json.error_type``). Credential/auth
# failures are separated from every other terminal error so the digest UI can
# distinguish "Bedrock credentials unavailable or expired" from "Summary
# failed" (parse or other).
_CREDENTIALS_ERROR_TYPE = "credentials_error"
_SUMMARY_ERROR_TYPE = "summary_error"
_CREDENTIALS_ERROR_SUMMARY = "Bedrock credentials unavailable or expired"

# botocore ``ClientError`` codes that mean the request was not authenticated or
# authorized (expired STS/SSO token, revoked/invalid bearer token, denied IAM).
# Throttling and validation errors are deliberately excluded -- they are not a
# credential problem and continue to propagate as before.
_AWS_AUTH_ERROR_CODES = frozenset({
    "ExpiredTokenException",
    "ExpiredToken",
    "InvalidSignatureException",
    "UnrecognizedClientException",
    "InvalidClientTokenId",
    "AccessDeniedException",
    "UnauthorizedException",
    "AuthFailure",
    "MissingAuthenticationTokenException",
})


class SummaryRunStats(TypedDict):
    total: int
    summarized: int
    skipped_existing: int
    skipped_empty: int
    errors: int


class LLMResponse(Protocol):
    content: str
    usage_metadata: Mapping[str, int] | None


class SummaryLLM(Protocol):
    def invoke(self, messages: list[Message]) -> LLMResponse: ...


class SummaryClient(Protocol):
    def get_llm(self) -> SummaryLLM: ...


@dataclass(frozen=True, slots=True)
class InvocationResult:
    report: ReportPayload | None
    responses: list[LLMResponse]
    error: str | None


@dataclass(frozen=True, slots=True)
class ReducedTicker:
    ticker: str
    stance: ReducedStance


@dataclass(frozen=True, slots=True)
class ReducedReport:
    headline: str
    bullets: list[str]
    tickers: list[ReducedTicker]
    overall_stance: ReducedStance
    partial: bool


@dataclass(frozen=True, slots=True)
class ChunkPlan:
    chunks: list[str]
    partial: bool


class TickerPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    ticker: str
    stance: Stance

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            msg = "ticker cannot be empty"
            raise ValueError(msg)
        return cleaned


class ReportPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    headline: str
    bullets: list[str]
    tickers: list[TickerPayload]
    overall_stance: Stance

    @model_validator(mode="before")
    @classmethod
    def coerce_bare_string_tickers(cls, data: object) -> object:
        """Coerce a bare-string ticker list into the required object shape.

        Despite the prompt requesting objects, the model sometimes returns
        ``"tickers": ["NFLX", "GOLD"]`` instead of
        ``[{"ticker": "NFLX", "stance": "..."}]`` -- verified against real
        production output (three real videos failed with
        "Input should be an object [type=model_type, input_value='NFLX'...]").
        A bare string carries no per-ticker stance, so it inherits the
        report's overall_stance rather than being rejected outright.
        """
        if not isinstance(data, dict):
            return data
        tickers = data.get("tickers")
        if not isinstance(tickers, list):
            return data
        overall_stance = data.get("overall_stance", "neutral")
        coerced = [
            {"ticker": item, "stance": overall_stance} if isinstance(item, str) else item
            for item in tickers
        ]
        return {**data, "tickers": coerced}

    @field_validator("headline")
    @classmethod
    def require_headline(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            msg = "no headline extracted"
            raise ValueError(msg)
        return cleaned

    @field_validator("bullets")
    @classmethod
    def require_bullets(cls, value: list[str]) -> list[str]:
        cleaned = [bullet.strip() for bullet in value if bullet.strip()]
        if not cleaned:
            msg = "no bullets extracted"
            raise ValueError(msg)
        return cleaned[:6]


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _select_provider_model(cfg: Mapping[str, str | int | None]) -> tuple[str, str]:
    provider = cfg.get("news_summary_provider") or cfg.get("llm_provider") or _CHEAP_PROVIDER
    model = cfg.get("news_summary_model") or cfg.get("quick_think_llm") or _CHEAP_MODEL
    return str(provider), str(model)


_KEY_GUARDED_PROVIDERS = frozenset({"openai", "openai_compatible"})


def _missing_api_key_error(provider: str) -> str | None:
    """Return an explicit error when an OpenAI-family provider has no key set.

    Scoped to the OpenAI and OpenAI-compatible providers whose client
    construction dies immediately when the key is unset -- which is exactly what
    stamped 25 summaries as failed within 2ms once an absent
    ``NEWS_SUMMARY_PROVIDER`` fell through to the OpenAI default. Presence-only
    check via ``os.environ.get``; the key value is never read or logged.
    Providers that authenticate by other means (e.g. ``bedrock`` via the AWS
    credential chain) are not guarded and always return ``None``.
    """
    if provider not in _KEY_GUARDED_PROVIDERS:
        return None
    env_var = get_api_key_env(provider)
    if env_var is None or os.environ.get(env_var):
        return None
    return (
        f"API key for provider {provider!r} is not set: environment variable "
        f"{env_var} is empty or missing"
    )


def _token_count(text: str, llm: SummaryLLM) -> int:
    """Best-effort token estimate used only to decide whether to chunk.

    ``llm.get_num_tokens`` on LangChain chat models with no native tokenizer
    falls back to a HuggingFace ``transformers`` tokenizer, which is an
    OPTIONAL dependency not installed in this environment. That fallback
    raises ``ImportError`` (not ``TypeError``/``ValueError``/``RuntimeError``),
    which previously propagated out of this function, aborted the entire
    ``summarize_pending`` batch before any video was persisted, and made
    every "Pull now" and per-video retry fail instantly with no error row
    ever written. This is only ever used to size chunks -- a crude
    chars/4 estimate is a perfectly safe fallback for that purpose, so ANY
    tokenizer failure (import, network, or otherwise) must degrade to the
    heuristic rather than crash the run.
    """
    tokenizer = getattr(llm, "get_num_tokens", None)
    if callable(tokenizer):
        try:
            return int(tokenizer(text))
        except Exception:
            pass
    return max(1, len(text) // 4)


def _chunk_transcript(
    transcript: str,
    *,
    llm: SummaryLLM,
    token_cap: int,
    max_chunks: int,
) -> ChunkPlan:
    if _token_count(transcript, llm) <= token_cap:
        return ChunkPlan(chunks=[transcript], partial=False)
    chunk_chars = max(1, token_cap * 4)
    overlap_tokens = 200 if token_cap > 200 else max(0, token_cap // 4)
    overlap_chars = overlap_tokens * 4
    step_chars = max(1, chunk_chars - overlap_chars)
    chunks: list[str] = []
    start = 0
    while start < len(transcript):
        chunks.append(transcript[start:start + chunk_chars])
        start += step_chars
    return ChunkPlan(chunks=chunks[:max_chunks], partial=len(chunks) > max_chunks)


_FENCE_PATTERN = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?```\s*$", re.DOTALL)


def _strip_markdown_fence(content: str) -> str:
    """Strip a wrapping markdown code fence, if present.

    Claude/Bedrock models frequently wrap "strict JSON" output in a
    ```json ... ``` fence despite explicit instructions not to. Pydantic's
    ``model_validate_json`` then fails immediately with "Invalid JSON:
    expected value at line 1 column 1" on the leading backticks -- this
    silently drops every summary from a model with this habit (verified: two
    real videos failed this exact way, and the JSON-repair retry in
    ``_invoke_structured`` re-fenced the output and failed identically on the
    second attempt too, so retrying alone never recovers from this). Stripping
    the fence before parsing is the correct fix, not a prompt tweak, because
    LLM adherence to "no markdown" instructions is not reliable enough to
    depend on.
    """
    match = _FENCE_PATTERN.match(content.strip())
    return match.group(1).strip() if match else content


def _parse_report(content: str) -> ReportPayload:
    return ReportPayload.model_validate_json(_strip_markdown_fence(content))


def _parse_error(content: str) -> str | None:
    try:
        _parse_report(content)
    except ValidationError as exc:
        return str(exc)[:500]
    return None


def _credentials_error(exc: BaseException) -> str | None:
    """Return a message when ``exc`` is an AWS/Bedrock credential or auth failure.

    Bedrock authentication is resolved lazily -- client construction never
    touches the network, so an expired SSO session, a revoked bearer token, or
    denied IAM surfaces at *invoke* time, not at ``get_llm()``. This is checked
    around the summarization call for exactly that reason.

    ``botocore`` is the optional ``[bedrock]`` extra, so its exception types are
    imported defensively and looked up by name (older botocore may lack some);
    when botocore is absent this returns ``None``. The returned message is the
    truncated exception string -- botocore auth errors describe the failure
    (e.g. "The security token ... is expired") and never echo the token value,
    and it is stored for debugging but never logged.
    """
    try:
        from botocore import exceptions as boto_exc
    except ImportError:
        return None
    creds_exc_types: list[type] = []
    for name in (
        "NoCredentialsError",
        "PartialCredentialsError",
        "CredentialRetrievalError",
        "TokenRetrievalError",
        "SSOTokenLoadError",
        "UnauthorizedSSOTokenError",
    ):
        candidate = getattr(boto_exc, name, None)
        if isinstance(candidate, type):
            creds_exc_types.append(candidate)
    if creds_exc_types and isinstance(exc, tuple(creds_exc_types)):
        return str(exc)[:500]
    client_error = getattr(boto_exc, "ClientError", None)
    if isinstance(client_error, type) and isinstance(exc, client_error):
        response = getattr(exc, "response", None)
        code = ""
        if isinstance(response, Mapping):
            err = response.get("Error")
            if isinstance(err, Mapping):
                code = str(err.get("Code", ""))
        if code in _AWS_AUTH_ERROR_CODES:
            return str(exc)[:500]
    return None


def _messages_for_video(video: Mapping[str, str | None], transcript: str) -> list[Message]:
    title = video.get("title") or video["video_id"]
    return [
        {
            "role": "system",
            "content": (
                "Summarize the transcript as strict JSON with keys headline, "
                "bullets, tickers, overall_stance. "
                "headline: one concise sentence capturing the single main "
                "takeaway of the video -- plain text, NO markdown, and NOT a "
                "restatement of the first bullet. "
                "bullets: 3-6 items, each a single concise sentence stating "
                "what the creator actually claimed (not 'the video "
                "discusses...'); in each bullet wrap the 1-3 most important "
                "words, phrases, or numbers in **bold** markdown. "
                "Stances: bullish, bearish, neutral."
            ),
        },
        {
            "role": "user",
            "content": f"Title: {title}\nTranscript:\n{transcript}",
        },
    ]


def _tokens_from_usage(response: LLMResponse) -> tuple[int, int] | None:
    usage = response.usage_metadata
    if usage is None:
        return None
    tokens_in = int(usage.get("input_tokens", 0))
    tokens_out = int(usage.get("output_tokens", 0))
    return tokens_in, tokens_out


def _cost_for_responses(
    provider: str,
    model: str,
    responses: list[LLMResponse],
) -> tuple[float, bool]:
    tokens_in = 0
    tokens_out = 0
    complete_usage = True
    estimated_out = 0
    for response in responses:
        tokens = _tokens_from_usage(response)
        if tokens is None:
            complete_usage = False
            estimated_out += max(1, len(response.content) // 4)
            continue
        response_in, response_out = tokens
        tokens_in += response_in
        tokens_out += response_out
    cost = compute_cost(provider, model, tokens_in, tokens_out)
    if complete_usage and cost > 0.0:
        return cost, False
    fallback_in = tokens_in
    fallback_out = tokens_out + estimated_out
    fallback = (
        (fallback_in / 1_000_000.0) * _FALLBACK_INPUT_PER_1M
        + (fallback_out / 1_000_000.0) * _FALLBACK_OUTPUT_PER_1M
    )
    return fallback, True


def _majority(stances: list[ReducedStance]) -> ReducedStance:
    counts = Counter(stances)
    best_count = max(counts.values())
    winners = [stance for stance, count in counts.items() if count == best_count]
    if len(winners) == 1:
        return winners[0]
    return "mixed"


def _reduce_reports(reports: list[ReportPayload], *, partial: bool) -> ReducedReport:
    bullets = list(dict.fromkeys(
        bullet for report in reports for bullet in report.bullets
    ))
    by_ticker: dict[str, list[ReducedStance]] = {}
    for report in reports:
        for ticker in report.tickers:
            by_ticker.setdefault(ticker.ticker, []).append(ticker.stance)
    tickers = [
        ReducedTicker(ticker=ticker, stance=_majority(stances))
        for ticker, stances in sorted(by_ticker.items())
    ]
    overall_stance = _majority([report.overall_stance for report in reports])
    headline = reports[0].headline if reports else ""
    return ReducedReport(
        headline=headline,
        bullets=bullets,
        tickers=tickers,
        overall_stance=overall_stance,
        partial=partial,
    )


def _invoke_structured(llm: SummaryLLM, messages: list[Message]) -> InvocationResult:
    first = llm.invoke(messages)
    first_error = _parse_error(first.content)
    if first_error is None:
        return InvocationResult(
            report=_parse_report(first.content),
            responses=[first],
            error=None,
        )
    repair_messages = [
        *messages,
        {"role": "assistant", "content": first.content},
        {
            "role": "user",
            "content": "Repair the previous response. Return only valid JSON matching the schema.",
        },
    ]
    repaired = llm.invoke(repair_messages)
    repaired_error = _parse_error(repaired.content)
    if repaired_error is None:
        return InvocationResult(
            report=_parse_report(repaired.content),
            responses=[first, repaired],
            error=None,
        )
    return InvocationResult(
        report=None,
        responses=[first, repaired],
        error=repaired_error,
    )


def _persist_report(
    conn,
    *,
    video_id: str,
    report: ReducedReport,
    provider: str,
    model: str,
    cost: float,
    cost_estimated: bool,
    now_iso: str,
) -> None:
    news_store.upsert_video_report(
        conn,
        video_id=video_id,
        summary="\n".join(report.bullets),
        bullets={
            "status": "ok",
            "partial": report.partial,
            "headline": report.headline,
            "bullets": report.bullets,
        },
        overall_stance=report.overall_stance,
        summary_model=model,
        summary_provider=provider,
        summary_cost_usd=cost,
        cost_estimated=cost_estimated,
        summarized_at=now_iso,
    )
    for ticker in report.tickers:
        news_store.upsert_report_ticker(
            conn,
            video_id=video_id,
            ticker=ticker.ticker,
            ticker_unverified=False,
            stance=ticker.stance,
            held=None,
            matched_symbol=None,
            cross_ref_status="ok",
        )


def _error_summary(error_type: str, error: str) -> str:
    """Human-readable ``summary`` column text for a terminal error.

    Credential failures get a fixed, user-facing line (no exception detail,
    which stays in ``bullets_json.error``); everything else keeps the existing
    "Summary failed: ..." form so unrelated UI copy is unchanged.
    """
    if error_type == _CREDENTIALS_ERROR_TYPE:
        return _CREDENTIALS_ERROR_SUMMARY
    return f"Summary failed: {error[:200]}"


def _persist_error(
    conn,
    *,
    video_id: str,
    provider: str,
    model: str,
    cost: float,
    cost_estimated: bool,
    now_iso: str,
    error: str,
    error_type: str = _SUMMARY_ERROR_TYPE,
) -> None:
    news_store.upsert_video_report(
        conn,
        video_id=video_id,
        summary=_error_summary(error_type, error),
        bullets={
            "status": "error",
            "partial": False,
            "bullets": [],
            "error": error[:500],
            "error_type": error_type,
        },
        overall_stance="error",
        summary_model=model,
        summary_provider=provider,
        summary_cost_usd=cost,
        cost_estimated=cost_estimated,
        summarized_at=now_iso,
    )


def _pending_videos(conn) -> list[dict]:
    videos: list[dict] = []
    offset = 0
    while True:
        batch = news_store.list_videos(
            conn,
            transcript_status="ok",
            limit=_PAGE,
            offset=offset,
        )
        videos.extend(batch)
        if len(batch) < _PAGE:
            return videos
        offset += _PAGE


def _videos_to_summarize(conn, video_ids: Collection[str] | None) -> list[dict]:
    """Videos eligible for this run.

    Without ``video_ids`` this is every transcript-ready video (the batch digest
    refresh). With ``video_ids`` it is exactly those videos, fetched directly so a
    single-video re-summarise never pages the whole table. Unknown ids are simply
    dropped here; the re-summarise endpoint does its own 404 before calling in.
    """
    if video_ids is None:
        return _pending_videos(conn)
    videos: list[dict] = []
    for video_id in dict.fromkeys(video_ids):
        video = news_store.get_video(conn, video_id)
        if video is not None:
            videos.append(video)
    return videos


def _is_existing_or_empty(conn, video: Mapping[str, str | None], *, force: bool) -> str | None:
    if not force and news_store.get_video_report(conn, video["video_id"]) is not None:
        return "existing"
    transcript = video.get("transcript") or ""
    if not transcript.strip():
        return "empty"
    return None


def _record_startup_error(
    conn,
    videos: list[dict],
    *,
    provider: str,
    model: str,
    force: bool,
    now: Callable[[], dt.datetime],
    error: str,
    error_type: str = _SUMMARY_ERROR_TYPE,
) -> SummaryRunStats:
    stats = _empty_stats()
    for video in videos:
        stats["total"] += 1
        skip_reason = _is_existing_or_empty(conn, video, force=force)
        if skip_reason == "existing":
            stats["skipped_existing"] += 1
            continue
        if skip_reason == "empty":
            stats["skipped_empty"] += 1
            continue
        _persist_error(
            conn,
            video_id=video["video_id"],
            provider=provider,
            model=model,
            cost=0.0,
            cost_estimated=True,
            now_iso=now().isoformat(),
            error=error,
            error_type=error_type,
        )
        stats["errors"] += 1
    _update_analyst_views(conn, _all_report_channel_ids(conn), now=now)
    return stats


def _empty_stats() -> SummaryRunStats:
    return {
        "total": 0,
        "summarized": 0,
        "skipped_existing": 0,
        "skipped_empty": 0,
        "errors": 0,
    }


def _stance_mix(rows: list[Mapping[str, str | None]]) -> str:
    tally = Counter((row["overall_stance"] or "unknown").lower() for row in rows)
    ordered = [
        f"{tally[stance]} {stance}"
        for stance in _STANCE_DISPLAY_ORDER
        if tally[stance]
    ]
    ordered.extend(
        f"{count} {stance}"
        for stance, count in sorted(tally.items())
        if stance not in _STANCE_DISPLAY_ORDER
    )
    return " · ".join(ordered)


def _average_stance(rows: list[Mapping[str, str | None]]) -> float | None:
    scores = [
        _STANCE_SCORES[stance]
        for row in rows
        if (stance := (row["overall_stance"] or "").lower()) in _STANCE_SCORES
    ]
    if not scores:
        return None
    return sum(scores) / len(scores)


def _global_posture(rows: list[Mapping[str, str | None]]) -> str:
    average = _average_stance(rows)
    if average is None:
        return "There is not enough completed stance data to establish a global view yet."
    if average >= 0.6:
        posture = "strongly bullish"
    elif average >= 0.2:
        posture = "broadly bullish"
    elif average <= -0.6:
        posture = "strongly bearish"
    elif average <= -0.2:
        posture = "broadly bearish"
    else:
        posture = "mixed to neutral"
    return (
        f"The channel is maintaining a {posture} macro view across the "
        f"last {len(rows)} videos."
    )


def _trend_direction(rows: list[Mapping[str, str | None]]) -> str:
    comparable = [
        row
        for row in rows
        if (row["overall_stance"] or "").lower() in _STANCE_SCORES
    ]
    if len(comparable) < 3:
        return "More completed summaries are needed before a direction can be established."

    comparison_size = min(3, len(comparable) // 2)
    newest = _average_stance(comparable[:comparison_size])
    oldest = _average_stance(comparable[-comparison_size:])
    if newest is None or oldest is None:
        return "More completed summaries are needed before a direction can be established."

    change = newest - oldest
    if change >= 0.5:
        return "The newer videos have shifted more bullish than the older videos in this window."
    if change <= -0.5:
        return "The newer videos have shifted more bearish than the older videos in this window."
    return "The overall tone is broadly steady between the newer and older videos in this window."


def _stance_pattern(rows: list[Mapping[str, str | None]]) -> str:
    stances = [
        (row["overall_stance"] or "").lower()
        for row in rows
        if (row["overall_stance"] or "").lower() in _STANCE_SCORES
    ]
    if not stances:
        return "No completed stance data is available yet."
    if len(set(stances)) == 1:
        return f"All {len(stances)} completed reports are {stances[0]}, so the tone is consistent."
    if len(stances) >= 3 and len(set(stances[:3])) == 1:
        return f"The 3 newest reports are consistently {stances[0]}, despite variation earlier."

    tally = Counter(stances)
    stance, count = tally.most_common(1)[0]
    if count > len(stances) / 2:
        return f"{stance.capitalize()} is the recurring stance ({count} of {len(stances)}), but the sequence is not uniform."
    return "Stance varies across the window, with no single view appearing in a majority of reports."


def _contains_term(text: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text) is not None


def _dominant_theme_bullets(rows: list[Mapping[str, str | None]]) -> list[str]:
    theme_counts: Counter[str] = Counter()

    for row in rows:
        row_data = dict(row)
        text = f"{row_data.get('title') or ''}\n{row_data.get('summary') or ''}".lower()
        matched_themes = {
            theme
            for theme, keywords in _THEME_KEYWORDS.items()
            if any(_contains_term(text, keyword) for keyword in keywords)
        }
        theme_counts.update(matched_themes)

    denominator = len(rows)
    themes = [
        (
            f"- **{theme[:1].upper() + theme[1:]} ({count} of {denominator}):** "
            f"{_THEME_INTERPRETATIONS[theme]}"
        )
        for theme, count in sorted(
            theme_counts.items(),
            key=lambda item: (-item[1], item[0]),
        )
        if count >= 2
    ][:3]
    if themes:
        return themes
    return [
        "- No broad theme appears in at least two videos yet, so the channel's "
        "macro focus is still too dispersed to summarize confidently."
    ]


def _render_rolling_commentary(rows: list[Mapping[str, str | None]]) -> str:
    if not rows:
        return "_No summarized videos yet._"
    theme_bullets = "\n".join(_dominant_theme_bullets(rows))
    return "\n\n".join([
        f"**Global view**\n\n{_global_posture(rows)}",
        f"**Trend**\n\n{_trend_direction(rows)}",
        f"**Dominant themes**\n\n{theme_bullets}",
        f"**Stance mix**\n\n{_stance_mix(rows)}",
        f"**Consistency**\n\n{_stance_pattern(rows)}",
        "",
        "_This is a channel-level synthesis of up to 10 videos, not an individual video summary or investment recommendation._",
    ])


def _all_report_channel_ids(conn) -> set[str]:
    rows = conn.execute(
        "SELECT DISTINCT v.channel_id FROM videos v "
        "JOIN video_reports r ON r.video_id = v.video_id "
        "WHERE v.channel_id IS NOT NULL"
    ).fetchall()
    return {row["channel_id"] for row in rows}


def refresh_analyst_views(conn, *, now: Callable[[], dt.datetime] = _utcnow) -> int:
    """Re-render every channel's rolling commentary from its current reports.

    ``summarize_pending`` already calls this unconditionally on every run, so
    the view self-heals as new videos land. This standalone entry point exists
    for backfilling channels whose ``rolling_summary`` predates a renderer
    change (e.g. the old JSON-dump format) without needing a working LLM
    provider — it only reads already-persisted ``video_reports`` rows.
    Returns the number of channels refreshed.
    """
    channel_ids = _all_report_channel_ids(conn)
    _update_analyst_views(conn, channel_ids, now=now)
    return len(channel_ids)


def _update_analyst_views(
    conn,
    channel_ids: set[str],
    *,
    now: Callable[[], dt.datetime],
) -> None:
    for channel_id in channel_ids:
        rows = conn.execute(
            """
            SELECT
                v.video_id,
                v.title,
                v.published_at,
                r.summary,
                r.overall_stance,
                (
                    SELECT group_concat(rt.ticker, ',')
                    FROM report_tickers rt
                    WHERE rt.video_id = v.video_id
                      AND COALESCE(rt.ticker_unverified, 0) = 0
                ) AS tickers
            FROM videos v
            JOIN video_reports r ON r.video_id = v.video_id
            WHERE v.channel_id = ?
            ORDER BY v.published_at DESC
            LIMIT ?
            """,
            (channel_id, _ROLLING_WINDOW),
        ).fetchall()
        news_store.upsert_analyst_view(
            conn,
            channel_id=channel_id,
            rolling_summary=_render_rolling_commentary(rows),
            window_n=len(rows),
            updated_at=now().isoformat(),
        )


def summarize_pending(
    conn,
    cfg: Mapping[str, str | int | None] | None = None,
    *,
    llm_factory: Callable[[str, str], SummaryClient] = create_llm_client,
    force: bool = False,
    video_ids: Collection[str] | None = None,
    now: Callable[[], dt.datetime] = _utcnow,
) -> SummaryRunStats:
    run_cfg = cfg or DEFAULT_CONFIG
    provider, model = _select_provider_model(run_cfg)
    token_cap = int(run_cfg["news_summary_token_cap"])
    max_chunks = int(run_cfg["news_summary_max_chunks"])
    videos = _videos_to_summarize(conn, video_ids)
    key_error = _missing_api_key_error(provider)
    if key_error is not None:
        return _record_startup_error(
            conn,
            videos,
            provider=provider,
            model=model,
            force=force,
            now=now,
            error=key_error,
        )
    try:
        client = llm_factory(provider, model)
        llm = client.get_llm()
    except (RuntimeError, ValueError) as exc:
        return _record_startup_error(
            conn,
            videos,
            provider=provider,
            model=model,
            force=force,
            now=now,
            error=str(exc),
        )
    stats = _empty_stats()
    credentials_error: str | None = None

    def _stamp_credentials(video_id: str, message: str) -> None:
        _persist_error(
            conn,
            video_id=video_id,
            provider=provider,
            model=model,
            cost=0.0,
            cost_estimated=True,
            now_iso=now().isoformat(),
            error=message,
            error_type=_CREDENTIALS_ERROR_TYPE,
        )
        stats["errors"] += 1

    for video in videos:
        stats["total"] += 1
        skip_reason = _is_existing_or_empty(conn, video, force=force)
        if skip_reason == "existing":
            stats["skipped_existing"] += 1
            continue
        if skip_reason == "empty":
            stats["skipped_empty"] += 1
            continue
        # A credential/auth failure recurs for every remaining video; latch it
        # and stamp the rest without re-hitting a dead endpoint.
        if credentials_error is not None:
            _stamp_credentials(video["video_id"], credentials_error)
            continue
        transcript = video.get("transcript") or ""
        chunk_plan = _chunk_transcript(
            transcript,
            llm=llm,
            token_cap=token_cap,
            max_chunks=max_chunks,
        )
        reports: list[ReportPayload] = []
        responses: list[LLMResponse] = []
        error: str | None = None
        auth_failure: str | None = None
        for chunk in chunk_plan.chunks:
            try:
                invocation = _invoke_structured(llm, _messages_for_video(video, chunk))
            except Exception as exc:
                # Bedrock auth fails at invoke time (construction is lazy);
                # classify it, but re-raise anything else rather than swallow it.
                auth_failure = _credentials_error(exc)
                if auth_failure is None:
                    raise
                break
            responses.extend(invocation.responses)
            if invocation.report is None:
                error = invocation.error or "invalid summary JSON"
                break
            reports.append(invocation.report)
        if auth_failure is not None:
            credentials_error = auth_failure
            _stamp_credentials(video["video_id"], auth_failure)
            continue
        cost, cost_estimated = _cost_for_responses(provider, model, responses)
        if error is not None:
            _persist_error(
                conn,
                video_id=video["video_id"],
                provider=provider,
                model=model,
                cost=cost,
                cost_estimated=cost_estimated,
                now_iso=now().isoformat(),
                error=error,
            )
            stats["errors"] += 1
            continue
        report = _reduce_reports(reports, partial=chunk_plan.partial)
        _persist_report(
            conn,
            video_id=video["video_id"],
            report=report,
            provider=provider,
            model=model,
            cost=cost,
            cost_estimated=cost_estimated,
            now_iso=now().isoformat(),
        )
        stats["summarized"] += 1
    _update_analyst_views(conn, _all_report_channel_ids(conn), now=now)
    return stats
