from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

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


def _summary_json(bullets, tickers, overall_stance="neutral") -> str:
    return json.dumps({
        "bullets": bullets,
        "tickers": tickers,
        "overall_stance": overall_stance,
    })


@pytest.mark.unit
def test_valid_json_persists_report_and_ticker_rows(db_path: Path):
    response = _Message(
        content=json.dumps({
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
def test_rolling_view_is_bounded_to_latest_ten_videos(db_path: Path):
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

    payload = json.loads(view["rolling_summary"])
    video_ids = [item["video_id"] for item in payload["videos"]]
    assert view["window_n"] == 10
    assert len(video_ids) == 10
    assert video_ids == [f"vid{i:02d}" for i in range(11, 1, -1)]
