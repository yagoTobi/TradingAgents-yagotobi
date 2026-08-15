from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest
from pydantic import ValidationError

from tradingagents.dataflows import summarize
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.storage import news_store


@dataclass(frozen=True, slots=True)
class _Message:
    content: str
    usage_metadata: dict[str, int] | None = None


class _StubLLM:
    def __init__(self, responses: list[_Message]):
        self._responses = responses
        self.calls: list[list[dict[str, str]]] = []

    def invoke(self, messages: list[dict[str, str]]) -> _Message:
        self.calls.append(messages)
        return self._responses.pop(0)


class _StubClient:
    def __init__(self, llm: _StubLLM):
        self._llm = llm

    def get_llm(self) -> _StubLLM:
        return self._llm


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "news.db"


def _cfg(**overrides):
    cfg = dict(DEFAULT_CONFIG)
    cfg.update({
        "news_summary_provider": "openai",
        "news_summary_model": "gpt-5.4-mini",
        "news_summary_token_cap": 12000,
        "news_summary_max_chunks": 8,
    })
    cfg.update(overrides)
    return cfg


def _seed_video(
    conn,
    video_id: str,
    *,
    transcript: str = "Apple good. Tesla flat.",
    channel_id: str = "UCsummary",
    published_at: str = "2026-07-18T12:00:00+00:00",
) -> None:
    news_store.upsert_video(
        conn,
        video_id=video_id,
        channel_id=channel_id,
        channel_name="Analyst",
        lang="en",
        title=f"Video {video_id}",
        published_at=published_at,
        url=f"https://www.youtube.com/watch?v={video_id}",
        transcript=transcript,
        transcript_status="ok",
    )


def _summary_json(bullets, tickers, overall_stance="neutral", headline="Overall takeaway") -> str:
    return json.dumps({
        "headline": headline,
        "bullets": bullets,
        "tickers": tickers,
        "overall_stance": overall_stance,
    })


@pytest.mark.unit
def test_valid_json_persists_report_and_ticker_rows(db_path: Path):
    response = _Message(
        content=json.dumps({
            "headline": "Apple leads while Tesla holds steady",
            "bullets": ["Apple demand is strong", "Tesla remains neutral"],
            "tickers": [
                {"ticker": "AAPL", "stance": "bullish"},
                {"ticker": "TSLA", "stance": "neutral"},
            ],
            "overall_stance": "bullish",
        }),
        usage_metadata={"input_tokens": 100, "output_tokens": 50},
    )
    llm = _StubLLM([response])

    def factory(provider: str, model: str):
        assert provider == "openai"
        assert model == "gpt-5.4-mini"
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_valid")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)

        report = news_store.get_video_report(conn, "vid_valid")
        tickers = news_store.list_report_tickers(conn, "vid_valid")

    assert result["summarized"] == 1
    assert report["overall_stance"] == "bullish"
    assert report["summary_provider"] == "openai"
    assert report["summary_model"] == "gpt-5.4-mini"
    assert report["cost_estimated"] == 0
    assert json.loads(report["bullets_json"]) == {
        "status": "ok",
        "partial": False,
        "headline": "Apple leads while Tesla holds steady",
        "bullets": ["Apple demand is strong", "Tesla remains neutral"],
    }
    assert [(row["ticker"], row["stance"]) for row in tickers] == [
        ("AAPL", "bullish"),
        ("TSLA", "neutral"),
    ]


@pytest.mark.unit
def test_malformed_json_repairs_once_then_records_error(db_path: Path):
    llm = _StubLLM([
        _Message(content="not json", usage_metadata={"input_tokens": 10, "output_tokens": 2}),
        _Message(content="still not json", usage_metadata={"input_tokens": 8, "output_tokens": 2}),
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_bad")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)

        report = news_store.get_video_report(conn, "vid_bad")
        tickers = news_store.list_report_tickers(conn, "vid_bad")

    assert result["errors"] == 1
    assert result["summarized"] == 0
    assert len(llm.calls) == 2
    assert "valid JSON" in llm.calls[1][-1]["content"]
    assert report["overall_stance"] == "error"
    assert json.loads(report["bullets_json"])["status"] == "error"
    assert tickers == []


@pytest.mark.unit
def test_oversized_transcript_truncates_to_max_chunks_and_marks_partial(db_path: Path):
    llm = _StubLLM([
        _Message(content=_summary_json(["chunk one"], [], "neutral")),
        _Message(content=_summary_json(["chunk two"], [], "neutral")),
        _Message(content=_summary_json(["chunk three"], [], "neutral")),
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    transcript = " ".join(f"token{i}" for i in range(240))
    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_large", transcript=transcript)
        result = summarize.summarize_pending(
            conn,
            _cfg(news_summary_token_cap=20, news_summary_max_chunks=3),
            llm_factory=factory,
        )

        report = news_store.get_video_report(conn, "vid_large")

    payload = json.loads(report["bullets_json"])
    assert result["summarized"] == 1
    assert len(llm.calls) <= 3
    assert payload["partial"] is True
    assert payload["bullets"] == ["chunk one", "chunk two", "chunk three"]


@pytest.mark.unit
def test_reduce_merges_conflicting_ticker_to_mixed_and_dedups_bullets(db_path: Path):
    llm = _StubLLM([
        _Message(content=_summary_json(
            ["duplicate", "first insight"],
            [
                {"ticker": "AAPL", "stance": "bullish"},
                {"ticker": "MSFT", "stance": "bearish"},
            ],
            "bullish",
        )),
        _Message(content=_summary_json(
            ["duplicate", "second insight"],
            [
                {"ticker": "AAPL", "stance": "bearish"},
                {"ticker": "GOOG", "stance": "neutral"},
            ],
            "bearish",
        )),
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_reduce", transcript="x" * 100)
        summarize.summarize_pending(
            conn,
            _cfg(news_summary_token_cap=20, news_summary_max_chunks=4),
            llm_factory=factory,
        )

        report = news_store.get_video_report(conn, "vid_reduce")
        tickers = news_store.list_report_tickers(conn, "vid_reduce")

    assert json.loads(report["bullets_json"])["bullets"] == [
        "duplicate",
        "first insight",
        "second insight",
    ]
    assert {row["ticker"]: row["stance"] for row in tickers} == {
        "AAPL": "mixed",
        "GOOG": "neutral",
        "MSFT": "bearish",
    }


@pytest.mark.unit
def test_missing_credentials_factory_error_records_report_error(db_path: Path):
    def factory(provider: str, model: str):
        raise RuntimeError("missing api key")

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_creds")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)

        report = news_store.get_video_report(conn, "vid_creds")

    assert result["errors"] == 1
    assert report["overall_stance"] == "error"
    payload = json.loads(report["bullets_json"])
    assert payload["status"] == "error"
    assert "missing api key" in payload["error"]


@pytest.mark.unit
def test_unknown_pricing_records_estimated_nonzero_cost(db_path: Path):
    llm = _StubLLM([
        _Message(
            content=_summary_json(["unknown price"], [], "neutral"),
            usage_metadata={"input_tokens": 1000, "output_tokens": 500},
        )
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_cost")
        summarize.summarize_pending(
            conn,
            _cfg(news_summary_model="not-in-pricing"),
            llm_factory=factory,
        )

        report = news_store.get_video_report(conn, "vid_cost")

    assert report["cost_estimated"] == 1
    assert report["summary_cost_usd"] > 0.0


@pytest.mark.unit
def test_rolling_view_synthesizes_latest_ten_without_repeating_video_summaries(db_path: Path):
    llm = _StubLLM([
        _Message(content=_summary_json([f"summary {i}"], [], "neutral"))
        for i in range(12)
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        for i in range(12):
            _seed_video(
                conn,
                f"vid{i:02d}",
                channel_id="UCrolling",
                published_at=f"2026-07-{i + 1:02d}T12:00:00+00:00",
            )
        summarize.summarize_pending(conn, _cfg(), llm_factory=factory)

        view = news_store.get_analyst_view(conn, "UCrolling")

    rolling_summary = view["rolling_summary"]
    assert view["window_n"] == 10
    assert "**Global view**\n\n" in rolling_summary
    assert "mixed to neutral macro view across the last 10 videos" in rolling_summary
    assert "**Trend**\n\n" in rolling_summary
    assert "**Dominant themes**\n\n" in rolling_summary
    assert "**Stance mix**\n\n10 neutral" in rolling_summary
    assert "**Consistency**\n\nAll 10 completed reports are neutral" in rolling_summary
    assert "summary 11" not in rolling_summary
    assert "Video vid11" not in rolling_summary
    assert "channel-level synthesis of up to 10 videos" in rolling_summary


@pytest.mark.unit
def test_rolling_view_derives_comparative_direction_and_recurring_mentions(db_path: Path):
    rows = [
        (
            "old_bull_01",
            "Bullish NVDA AI demand",
            "NVDA demand and semiconductor revenue are improving.",
            "bullish",
        ),
        (
            "old_bull_02",
            "AI chip upside",
            "The AI chip cycle supports NVDA earnings.",
            "bullish",
        ),
        (
            "old_bull_03",
            "Semiconductor earnings improve",
            "Semiconductor earnings and AI revenue continue to improve.",
            "bullish",
        ),
        (
            "new_bear_01",
            "NVDA valuation risk",
            "NVDA valuation leaves little margin for error.",
            "bearish",
        ),
        (
            "new_bear_02",
            "AI expectations look stretched",
            "AI chip expectations appear too optimistic.",
            "bearish",
        ),
        (
            "new_bear_03",
            "Semiconductor downside",
            "Semiconductor revenue expectations may disappoint.",
            "bearish",
        ),
        (
            "new_bear_04",
            "Semiconductor risk rises",
            "AI chip expectations leave little margin for error.",
            "bearish",
        ),
        (
            "new_bear_05",
            "NVDA downside scenario",
            "NVDA earnings expectations may be too optimistic.",
            "bearish",
        ),
        (
            "new_bear_06",
            "AI capex risk",
            "AI spending may not produce sufficient returns.",
            "bearish",
        ),
        (
            "new_bear_07",
            "Chip cycle concerns",
            "Semiconductor demand could slow from elevated expectations.",
            "bearish",
        ),
    ]

    with news_store.open_db(db_path) as conn:
        for index, (video_id, title, summary, stance) in enumerate(rows, start=1):
            _seed_video(
                conn,
                video_id,
                channel_id="UCcomparative",
                published_at=f"2026-07-{index:02d}T12:00:00+00:00",
            )
            conn.execute(
                "UPDATE videos SET title = ? WHERE video_id = ?",
                (title, video_id),
            )
            news_store.upsert_video_report(
                conn,
                video_id=video_id,
                summary=summary,
                bullets={"status": "ok", "partial": False, "bullets": [summary]},
                overall_stance=stance,
            )
            if video_id not in {"new_bear_04", "new_bear_07"}:
                news_store.upsert_report_ticker(
                    conn,
                    video_id=video_id,
                    ticker="NVDA",
                    stance=stance,
                )

        refreshed = summarize.refresh_analyst_views(conn)
        view = news_store.get_analyst_view(conn, "UCcomparative")

    rolling_summary = view["rolling_summary"]
    assert refreshed == 1
    assert "broadly bearish macro view across the last 10 videos" in rolling_summary
    assert "shifted more bearish" in rolling_summary
    assert "**Stance mix**\n\n7 bearish · 3 bullish" in rolling_summary
    assert "- **AI and semiconductors (10 of 10):**" in rolling_summary
    assert "chip capacity" in rolling_summary
    theme_lines = [line for line in rolling_summary.splitlines() if line.startswith("- ")]
    assert len(theme_lines) <= 3
    assert "The 3 newest reports are consistently bearish" in rolling_summary
    for _, _, summary, _ in rows:
        assert summary not in rolling_summary


@pytest.mark.unit
def test_summarize_pending_refreshes_rolling_view_even_with_nothing_pending(db_path: Path):
    def factory(provider: str, model: str):
        return _StubClient(_StubLLM([]))

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_seen", channel_id="UCstale")
        news_store.upsert_video_report(
            conn,
            video_id="vid_seen",
            summary="Already summarized",
            bullets={"status": "ok", "partial": False, "bullets": ["Already summarized"]},
            overall_stance="neutral",
        )
        news_store.upsert_analyst_view(
            conn,
            channel_id="UCstale",
            rolling_summary='{"videos": [{"stale": "json blob"}]}',
            window_n=10,
        )
        summarize.summarize_pending(conn, _cfg(), llm_factory=factory)

        view = news_store.get_analyst_view(conn, "UCstale")

    assert "json blob" not in view["rolling_summary"]
    assert "**Global view**" in view["rolling_summary"]
    assert "Already summarized" not in view["rolling_summary"]


@pytest.mark.unit
def test_refresh_analyst_views_backfills_stale_rolling_summary_without_an_llm(db_path: Path):
    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_seen", channel_id="UCstale")
        news_store.upsert_video_report(
            conn,
            video_id="vid_seen",
            summary="Already summarized",
            bullets={"status": "ok", "partial": False, "bullets": ["Already summarized"]},
            overall_stance="neutral",
        )
        news_store.upsert_analyst_view(
            conn,
            channel_id="UCstale",
            rolling_summary='{"videos": [{"stale": "json blob"}]}',
            window_n=10,
        )
        refreshed = summarize.refresh_analyst_views(conn)

        view = news_store.get_analyst_view(conn, "UCstale")

    assert refreshed == 1
    assert "json blob" not in view["rolling_summary"]
    assert "**Global view**" in view["rolling_summary"]
    assert "Already summarized" not in view["rolling_summary"]


@pytest.mark.unit
def test_report_payload_truncates_more_than_six_bullets_to_six():
    payload = summarize.ReportPayload.model_validate({
        "headline": "Takeaway",
        "bullets": [f"claim {i}" for i in range(12)],
        "tickers": [],
        "overall_stance": "neutral",
    })
    assert len(payload.bullets) == 6
    assert payload.bullets == [f"claim {i}" for i in range(6)]


@pytest.mark.unit
def test_report_payload_keeps_exactly_six_bullets_unchanged():
    six = [f"claim {i}" for i in range(6)]
    payload = summarize.ReportPayload.model_validate({
        "headline": "Takeaway",
        "bullets": six,
        "tickers": [],
        "overall_stance": "neutral",
    })
    assert payload.bullets == six


@pytest.mark.unit
def test_report_payload_strips_empty_bullets_before_truncating():
    raw = ["  ", "", "one", "   ", "two", "\t", "three"]
    payload = summarize.ReportPayload.model_validate({
        "headline": "Takeaway",
        "bullets": raw,
        "tickers": [],
        "overall_stance": "neutral",
    })
    assert payload.bullets == ["one", "two", "three"]


@pytest.mark.unit
def test_report_payload_rejects_zero_bullets():
    with pytest.raises(ValidationError) as exc_info:
        summarize.ReportPayload.model_validate({
            "headline": "Takeaway",
            "bullets": [],
            "tickers": [],
            "overall_stance": "neutral",
        })
    assert "no bullets extracted" in str(exc_info.value)


@pytest.mark.unit
def test_report_payload_rejects_whitespace_only_bullets():
    with pytest.raises(ValidationError) as exc_info:
        summarize.ReportPayload.model_validate({
            "headline": "Takeaway",
            "bullets": ["   ", "\t", ""],
            "tickers": [],
            "overall_stance": "neutral",
        })
    assert "no bullets extracted" in str(exc_info.value)


@pytest.mark.unit
def test_report_payload_rejects_empty_headline():
    with pytest.raises(ValidationError) as exc_info:
        summarize.ReportPayload.model_validate({
            "headline": "",
            "bullets": ["one"],
            "tickers": [],
            "overall_stance": "neutral",
        })
    assert "no headline extracted" in str(exc_info.value)


@pytest.mark.unit
def test_report_payload_rejects_whitespace_only_headline():
    with pytest.raises(ValidationError) as exc_info:
        summarize.ReportPayload.model_validate({
            "headline": "   \t",
            "bullets": ["one"],
            "tickers": [],
            "overall_stance": "neutral",
        })
    assert "no headline extracted" in str(exc_info.value)


@pytest.mark.unit
def test_report_payload_rejects_missing_headline():
    with pytest.raises(ValidationError) as exc_info:
        summarize.ReportPayload.model_validate({
            "bullets": ["one"],
            "tickers": [],
            "overall_stance": "neutral",
        })
    assert "headline" in str(exc_info.value).lower()


@pytest.mark.unit
def test_report_payload_strips_headline_whitespace():
    payload = summarize.ReportPayload.model_validate({
        "headline": "  Main takeaway  ",
        "bullets": ["one"],
        "tickers": [],
        "overall_stance": "neutral",
    })
    assert payload.headline == "Main takeaway"


@pytest.mark.unit
def test_system_message_demands_three_to_six_bullets_and_a_headline():
    messages = summarize._messages_for_video(
        {"video_id": "vid1", "title": "Macro Outlook"}, "transcript body"
    )
    system = messages[0]
    assert system["role"] == "system"
    content = system["content"]
    assert "3" in content
    assert "6" in content
    assert "bullet" in content.lower()
    assert "headline" in content.lower()
    assert "**bold**" in content


@pytest.mark.unit
def test_twelve_bullet_response_persists_exactly_six_bullets(db_path: Path):
    twelve = [f"claim number {i}" for i in range(12)]
    llm = _StubLLM([
        _Message(
            content=_summary_json(twelve, [], "bullish"),
            usage_metadata={"input_tokens": 100, "output_tokens": 60},
        )
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_twelve")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)

        report = news_store.get_video_report(conn, "vid_twelve")

    payload = json.loads(report["bullets_json"])
    assert result["summarized"] == 1
    assert result["errors"] == 0
    assert len(llm.calls) == 1
    assert payload["bullets"] == twelve[:6]
    assert len(payload["bullets"]) == 6
    assert set(payload.keys()) == {"status", "partial", "headline", "bullets"}
    assert payload["status"] == "ok"
    assert payload["partial"] is False


@pytest.mark.unit
def test_zero_bullet_response_is_flagged_not_persisted_as_empty_success(db_path: Path):
    llm = _StubLLM([
        _Message(content=_summary_json([], [], "neutral")),
        _Message(content=_summary_json([], [], "neutral")),
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_zero")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)

        report = news_store.get_video_report(conn, "vid_zero")
        tickers = news_store.list_report_tickers(conn, "vid_zero")

    payload = json.loads(report["bullets_json"])
    assert result["errors"] == 1
    assert result["summarized"] == 0
    assert len(llm.calls) == 2
    assert report["overall_stance"] == "error"
    assert payload["status"] == "error"
    assert payload["bullets"] == []
    assert "no bullets extracted" in payload["error"]
    assert tickers == []


@pytest.mark.unit
def test_select_provider_model_defaults_to_bedrock_haiku_when_config_empty():
    provider, model = summarize._select_provider_model({})
    assert provider == "bedrock"
    assert model == "global.anthropic.claude-haiku-4-5-20251001-v1:0"


@pytest.mark.unit
def test_openai_provider_without_key_records_named_error_without_calling_factory(
    db_path: Path, monkeypatch
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    calls: list[tuple[str, str]] = []

    def factory(provider: str, model: str):
        calls.append((provider, model))
        raise AssertionError("llm_factory must not run when the API key is absent")

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_nokey")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)

        report = news_store.get_video_report(conn, "vid_nokey")
        tickers = news_store.list_report_tickers(conn, "vid_nokey")

    assert calls == []
    assert result["errors"] == 1
    assert result["summarized"] == 0
    assert report["overall_stance"] == "error"
    assert report["summary_provider"] == "openai"
    payload = json.loads(report["bullets_json"])
    assert payload["status"] == "error"
    assert "openai" in payload["error"]
    assert "OPENAI_API_KEY" in payload["error"]
    assert tickers == []


@pytest.mark.unit
def test_bedrock_summariser_path_constructs_client_with_bearer_token(
    db_path: Path, monkeypatch
):
    import tradingagents.llm_clients.bedrock_client as bedrock_client

    captured: dict[str, object] = {}

    class _FakeChat:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def invoke(self, messages, config=None, **kwargs):
            return _Message(
                content=_summary_json(["Bedrock bearer path works"], [], "neutral"),
                usage_metadata={"input_tokens": 10, "output_tokens": 5},
            )

    monkeypatch.setattr(bedrock_client, "_bedrock_class", lambda: _FakeChat)
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "bt-secret")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_REGION", raising=False)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_bearer")
        result = summarize.summarize_pending(
            conn,
            _cfg(
                news_summary_provider="bedrock",
                news_summary_model="global.anthropic.claude-haiku-4-5-20251001-v1:0",
            ),
        )
        report = news_store.get_video_report(conn, "vid_bearer")

    assert result["summarized"] == 1
    assert captured["api_key"] == "bt-secret"
    assert captured["region_name"] == "us-east-1"
    payload = json.loads(report["bullets_json"])
    assert payload["status"] == "ok"
    assert payload["bullets"] == ["Bedrock bearer path works"]


@pytest.mark.unit
def test_no_bearer_token_summariser_path_omits_api_key(db_path: Path, monkeypatch):
    import tradingagents.llm_clients.bedrock_client as bedrock_client

    captured: dict[str, object] = {}

    class _FakeChat:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def invoke(self, messages, config=None, **kwargs):
            return _Message(content=_summary_json(["fallback chain works"], [], "neutral"))

    monkeypatch.setattr(bedrock_client, "_bedrock_class", lambda: _FakeChat)
    monkeypatch.delenv("AWS_BEARER_TOKEN_BEDROCK", raising=False)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_fallback")
        result = summarize.summarize_pending(
            conn,
            _cfg(
                news_summary_provider="bedrock",
                news_summary_model="global.anthropic.claude-haiku-4-5-20251001-v1:0",
            ),
        )

    assert result["summarized"] == 1
    assert "api_key" not in captured, "no bearer token -> fall back to AWS credential chain"


@pytest.mark.unit
def test_bedrock_expired_credentials_records_credentials_error(db_path: Path):
    from botocore.exceptions import ClientError

    class _ExpiredCredsLLM:
        def __init__(self):
            self.calls: list[list[dict[str, str]]] = []

        def invoke(self, messages):
            self.calls.append(messages)
            raise ClientError(
                {
                    "Error": {
                        "Code": "ExpiredTokenException",
                        "Message": "The security token included in the request is expired",
                    }
                },
                "Converse",
            )

    llm = _ExpiredCredsLLM()

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_expired_1")
        _seed_video(conn, "vid_expired_2")
        result = summarize.summarize_pending(
            conn,
            _cfg(
                news_summary_provider="bedrock",
                news_summary_model="global.anthropic.claude-haiku-4-5-20251001-v1:0",
            ),
            llm_factory=factory,
        )
        report_1 = news_store.get_video_report(conn, "vid_expired_1")
        report_2 = news_store.get_video_report(conn, "vid_expired_2")

    assert result["errors"] == 2
    assert result["summarized"] == 0
    assert len(llm.calls) == 1, "credential failure should latch: second video not re-invoked"
    for report in (report_1, report_2):
        assert report["overall_stance"] == "error"
        assert report["summary"] == "Bedrock credentials unavailable or expired"
        payload = json.loads(report["bullets_json"])
        assert payload["status"] == "error"
        assert payload["error_type"] == "credentials_error"
        assert payload["bullets"] == []


@pytest.mark.unit
def test_parse_error_is_labeled_summary_error_not_credentials(db_path: Path):
    llm = _StubLLM([
        _Message(content="not json"),
        _Message(content="still not json"),
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_parse_type")
        result = summarize.summarize_pending(
            conn,
            _cfg(
                news_summary_provider="bedrock",
                news_summary_model="global.anthropic.claude-haiku-4-5-20251001-v1:0",
            ),
            llm_factory=factory,
        )
        report = news_store.get_video_report(conn, "vid_parse_type")

    assert result["errors"] == 1
    payload = json.loads(report["bullets_json"])
    assert payload["status"] == "error"
    assert payload["error_type"] == "summary_error"
    assert payload["error_type"] != "credentials_error"
    assert report["summary"].startswith("Summary failed")


@pytest.mark.unit
def test_summarize_pending_video_ids_targets_only_the_named_video(db_path: Path):
    llm = _StubLLM([
        _Message(content=_summary_json(
            ["Recovered insight"], [{"ticker": "AAPL", "stance": "bullish"}], "bullish"
        )),
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_target")
        _seed_video(conn, "vid_other")
        result = summarize.summarize_pending(
            conn, _cfg(), llm_factory=factory, force=True, video_ids=["vid_target"]
        )
        target = news_store.get_video_report(conn, "vid_target")
        other = news_store.get_video_report(conn, "vid_other")

    assert result["total"] == 1
    assert result["summarized"] == 1
    assert len(llm.calls) == 1
    assert json.loads(target["bullets_json"])["bullets"] == ["Recovered insight"]
    assert other is None


@pytest.mark.unit
def test_summarize_pending_video_ids_force_overwrites_existing_error_report(db_path: Path):
    llm = _StubLLM([_Message(content=_summary_json(["Now it works"], [], "neutral"))])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_fix")
        news_store.upsert_video_report(
            conn,
            video_id="vid_fix",
            summary="Summary failed: boom",
            bullets={
                "status": "error",
                "partial": False,
                "bullets": [],
                "error": "boom",
                "error_type": "summary_error",
            },
            overall_stance="error",
        )
        result = summarize.summarize_pending(
            conn, _cfg(), llm_factory=factory, force=True, video_ids=["vid_fix"]
        )
        report = news_store.get_video_report(conn, "vid_fix")

    assert result["summarized"] == 1
    assert result["skipped_existing"] == 0
    payload = json.loads(report["bullets_json"])
    assert payload["status"] == "ok"
    assert payload["bullets"] == ["Now it works"]
    assert report["overall_stance"] == "neutral"


class _TokenizerRaisesImportError:
    """Stub LLM whose get_num_tokens mirrors the real-world failure: LangChain's
    default tokenizer falls back to the optional `transformers` package and
    raises ImportError when it is not installed."""

    def __init__(self, responses: list[_Message]):
        self._responses = responses
        self.calls: list[list[dict[str, str]]] = []

    def get_num_tokens(self, text: str) -> int:
        raise ImportError(
            "Could not import transformers python package. This is needed "
            "in order to calculate get_num_tokens. "
            "Please install it with `pip install transformers`."
        )

    def invoke(self, messages: list[dict[str, str]]) -> _Message:
        self.calls.append(messages)
        return self._responses.pop(0)


@pytest.mark.unit
def test_token_count_falls_back_to_heuristic_on_import_error():
    llm = _TokenizerRaisesImportError([])
    assert summarize._token_count("hello world", llm) == max(1, len("hello world") // 4)


@pytest.mark.unit
def test_summarize_pending_survives_tokenizer_import_error(db_path: Path):
    """Regression for the real bug: a raising get_num_tokens must not abort
    the whole batch before any video is persisted (previously: zero reports
    written, every 'Pull now' and retry failed instantly with no error row)."""
    llm = _TokenizerRaisesImportError([
        _Message(
            content=_summary_json(["It still works"], [], "neutral"),
            usage_metadata={"input_tokens": 10, "output_tokens": 5},
        )
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_tokenizer_crash")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)
        report = news_store.get_video_report(conn, "vid_tokenizer_crash")

    assert result["errors"] == 0
    assert result["summarized"] == 1
    assert report is not None
    payload = json.loads(report["bullets_json"])
    assert payload["status"] == "ok"
    assert payload["bullets"] == ["It still works"]


@pytest.mark.unit
def test_strip_markdown_fence_removes_json_fence():
    fenced = '```json\n{"bullets": ["a"], "tickers": [], "overall_stance": "neutral"}\n```'
    assert summarize._strip_markdown_fence(fenced) == '{"bullets": ["a"], "tickers": [], "overall_stance": "neutral"}'


@pytest.mark.unit
def test_strip_markdown_fence_removes_bare_fence():
    fenced = '```\n{"bullets": ["a"], "tickers": [], "overall_stance": "neutral"}\n```'
    assert summarize._strip_markdown_fence(fenced) == '{"bullets": ["a"], "tickers": [], "overall_stance": "neutral"}'


@pytest.mark.unit
def test_strip_markdown_fence_leaves_unfenced_content_unchanged():
    raw = '{"bullets": ["a"], "tickers": [], "overall_stance": "neutral"}'
    assert summarize._strip_markdown_fence(raw) == raw


@pytest.mark.unit
def test_summarize_pending_recovers_fenced_json_response(db_path: Path):
    """Regression for the real bug: two real videos failed with 'Invalid JSON:
    expected value at line 1 column 1' because Claude/Bedrock wrapped its
    otherwise-valid JSON in a ```json fence."""
    fenced_content = (
        '```json\n' + _summary_json(["Fenced but valid"], [], "bullish") + '\n```'
    )
    llm = _StubLLM([
        _Message(
            content=fenced_content,
            usage_metadata={"input_tokens": 10, "output_tokens": 5},
        )
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_fenced")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)
        report = news_store.get_video_report(conn, "vid_fenced")

    assert result["errors"] == 0
    assert result["summarized"] == 1
    assert len(llm.calls) == 1
    payload = json.loads(report["bullets_json"])
    assert payload["status"] == "ok"
    assert payload["bullets"] == ["Fenced but valid"]


@pytest.mark.unit
def test_report_payload_coerces_bare_string_tickers_to_objects():
    payload = summarize.ReportPayload.model_validate({
        "headline": "Takeaway",
        "bullets": ["one"],
        "tickers": ["NFLX", "GOLD"],
        "overall_stance": "bullish",
    })
    assert [(t.ticker, t.stance) for t in payload.tickers] == [("NFLX", "bullish"), ("GOLD", "bullish")]


@pytest.mark.unit
def test_report_payload_leaves_object_tickers_unchanged():
    payload = summarize.ReportPayload.model_validate({
        "headline": "Takeaway",
        "bullets": ["one"],
        "tickers": [{"ticker": "AAPL", "stance": "bearish"}],
        "overall_stance": "bullish",
    })
    assert [(t.ticker, t.stance) for t in payload.tickers] == [("AAPL", "bearish")]


@pytest.mark.unit
def test_report_payload_coerces_mixed_string_and_object_tickers():
    payload = summarize.ReportPayload.model_validate({
        "headline": "Takeaway",
        "bullets": ["one"],
        "tickers": ["NFLX", {"ticker": "AAPL", "stance": "bearish"}],
        "overall_stance": "neutral",
    })
    assert [(t.ticker, t.stance) for t in payload.tickers] == [("NFLX", "neutral"), ("AAPL", "bearish")]


@pytest.mark.unit
def test_summarize_pending_recovers_bare_string_tickers(db_path: Path):
    """Regression for the real bug: multiple real videos failed with
    'tickers.0 Input should be an object [type=model_type, input_value=...]'
    because the model returned a flat string list instead of ticker objects."""
    content = json.dumps({
        "headline": "Bare string tickers still parse",
        "bullets": ["Bare string tickers still parse"],
        "tickers": ["NFLX", "GOLD"],
        "overall_stance": "bullish",
    })
    llm = _StubLLM([
        _Message(content=content, usage_metadata={"input_tokens": 10, "output_tokens": 5}),
    ])

    def factory(provider: str, model: str):
        return _StubClient(llm)

    with news_store.open_db(db_path) as conn:
        _seed_video(conn, "vid_bare_tickers")
        result = summarize.summarize_pending(conn, _cfg(), llm_factory=factory)
        tickers = news_store.list_report_tickers(conn, "vid_bare_tickers")

    assert result["errors"] == 0
    assert result["summarized"] == 1
    assert {t["ticker"] for t in tickers} == {"NFLX", "GOLD"}
