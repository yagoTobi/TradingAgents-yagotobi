from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from tradingagents.storage import news_store
from web.backend import router_digest as digest_router_mod
from web.backend.main import app


class CapturingExecutor:
    def __init__(self):
        self.submissions = []

    def submit(self, fn, *args):
        self.submissions.append((fn, args))
        return None


@pytest.fixture
def digest_client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_NEWS_DB_PATH", str(tmp_path / "news.db"))
    monkeypatch.delenv("TRADINGAGENTS_STORAGE", raising=False)
    with news_store.open_db(tmp_path / "news.db"):
        pass
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    app.state.digest_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


def test_digest_videos_returns_empty_page_when_no_videos(digest_client):
    response = digest_client.get("/api/digest/videos")

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"] == []
    assert payload["total"] == 0
    assert payload["generated_at"] is not None


def _seed_video(
    conn,
    video_id: str,
    *,
    published_at: str,
    channel_id: str = "channel-a",
    held: bool = False,
) -> None:
    news_store.upsert_video(
        conn,
        video_id=video_id,
        channel_id=channel_id,
        channel_name=f"Analyst {channel_id}",
        lang="en",
        title=f"Title {video_id}",
        published_at=published_at,
        url=f"https://example.test/{video_id}",
        transcript_status="ok",
        fetched_at=f"{published_at}T12:00:00+00:00",
    )
    news_store.upsert_video_report(
        conn,
        video_id=video_id,
        summary=f"Summary {video_id}",
        bullets={"status": "ok", "partial": False, "bullets": [f"Bullet {video_id}"]},
        overall_stance="bullish",
        summary_model="gpt-test",
        summary_provider="stub",
        summary_cost_usd=0.01,
        cost_estimated=False,
        summarized_at=f"{published_at}T13:00:00+00:00",
    )
    news_store.upsert_report_ticker(
        conn,
        video_id=video_id,
        ticker="AAPL",
        ticker_unverified=False,
        stance="bullish",
        held=held,
        matched_symbol="AAPL",
        cross_ref_status="ok",
    )


def test_digest_videos_paginates_filters_and_surfaces_report_contract(digest_client, tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        _seed_video(conn, "vid-old", published_at="2026-01-01", channel_id="channel-b")
        _seed_video(conn, "vid-mid", published_at="2026-01-02", held=True)
        _seed_video(conn, "vid-new", published_at="2026-01-03")

    response = digest_client.get("/api/digest/videos?limit=1&offset=1")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 3
    assert payload["limit"] == 1
    assert payload["offset"] == 1
    item = payload["items"][0]
    assert item["video_id"] == "vid-mid"
    assert item["report"]["bullets"] == {
        "status": "ok",
        "partial": False,
        "headline": None,
        "bullets": ["Bullet vid-mid"],
    }
    assert item["report"]["overall_stance"] == "bullish"
    assert item["tickers"][0]["held"] is True
    assert item["wallet_relevant"] is True
    assert item["freshness"]["fetched_at"] == "2026-01-02T12:00:00+00:00"
    assert item["freshness"]["summarized_at"] == "2026-01-02T13:00:00+00:00"

    wallet_response = digest_client.get("/api/digest/videos?wallet_relevant=true")
    assert wallet_response.status_code == 200
    assert [row["video_id"] for row in wallet_response.json()["items"]] == ["vid-mid"]

    channel_response = digest_client.get("/api/digest/videos?channel_id=channel-b")
    assert channel_response.status_code == 200
    assert [row["video_id"] for row in channel_response.json()["items"]] == ["vid-old"]


@pytest.mark.parametrize("query", ["limit=0", "limit=201", "offset=-1"])
def test_digest_videos_rejects_invalid_pagination_bounds(digest_client, query):
    response = digest_client.get(f"/api/digest/videos?{query}")

    assert response.status_code == 422


def test_digest_analysts_returns_rolling_views(digest_client, tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        news_store.upsert_analyst_view(
            conn,
            channel_id="channel-a",
            rolling_summary="Mostly bullish on semis",
            window_n=10,
            updated_at="2026-01-04T00:00:00+00:00",
        )

    response = digest_client.get("/api/digest/analysts")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0] == {
        "channel_id": "channel-a",
        "channel_name": None,
        "rolling_summary": "Mostly bullish on semis",
        "window_n": 10,
        "updated_at": "2026-01-04T00:00:00+00:00",
    }
    assert payload["generated_at"] is not None


def test_digest_analysts_resolves_channel_name_from_latest_video(digest_client, tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        news_store.upsert_video(
            conn,
            video_id="vid-1",
            channel_id="channel-a",
            channel_name="Old Channel Name",
            published_at="2026-01-01T00:00:00+00:00",
        )
        news_store.upsert_video(
            conn,
            video_id="vid-2",
            channel_id="channel-a",
            channel_name="Sven Carlin Research",
            published_at="2026-01-03T00:00:00+00:00",
        )
        news_store.upsert_analyst_view(
            conn,
            channel_id="channel-a",
            rolling_summary="Mostly bullish on semis",
            window_n=10,
            updated_at="2026-01-04T00:00:00+00:00",
        )

    response = digest_client.get("/api/digest/analysts")

    assert response.status_code == 200
    assert response.json()["items"][0]["channel_name"] == "Sven Carlin Research"


def test_digest_dataroma_returns_lag_note_and_citations(digest_client, tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        news_store.upsert_dataroma_snapshot(
            conn,
            kind="most_bought",
            investor_code=news_store.AGG_INVESTOR_CODE,
            derived_summary="Most-bought this quarter: 12 names.",
            source_url="https://www.dataroma.com/m/g/portfolio.php",
            as_of="2026Q1",
            last_checked_at="2026-04-15T00:00:00+00:00",
        )

    response = digest_client.get("/api/digest/dataroma")

    assert response.status_code == 200
    payload = response.json()
    assert payload["as_of"] == "2026Q1"
    assert "13F" in payload["lag_note"]
    assert payload["items"][0]["source_url"] == "https://www.dataroma.com/m/g/portfolio.php"
    assert payload["items"][0]["as_of"] == "2026Q1"
    assert payload["items"][0]["lag_note"] == payload["lag_note"]


def test_digest_refresh_submits_runner_and_returns_job_id(digest_client):
    executor = CapturingExecutor()
    app.state.digest_executor = executor

    response = digest_client.post("/api/digest/refresh")

    assert response.status_code == 200
    payload = response.json()
    assert payload["job_id"]
    assert payload["status"] == "queued"
    assert payload["available"] is True
    assert len(executor.submissions) == 1


def test_digest_refresh_status_404_for_unknown_id(digest_client):
    response = digest_client.get("/api/digest/refresh/missing")

    assert response.status_code == 404


def test_digest_refresh_rejects_concurrent_run(digest_client, tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        news_store.create_refresh_job(conn, ["youtube"])

    response = digest_client.post("/api/digest/refresh")

    assert response.status_code == 409


def test_cloud_mode_short_circuits_all_digest_routes_without_work(digest_client, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_STORAGE", "cloud")
    executor = CapturingExecutor()
    app.state.digest_executor = executor
    calls = {"open_db": 0, "youtube": 0, "transcripts": 0, "dataroma": 0, "summarize": 0, "cross_ref": 0}
    original_open_db = news_store.open_db

    def open_db_spy(*args, **kwargs):
        calls["open_db"] += 1
        return original_open_db(*args, **kwargs)

    def worker_spy(name):
        def _spy(*args, **kwargs):
            calls[name] += 1
            return {}

        return _spy

    from tradingagents.dataflows import dataroma, summarize, transcripts, wallet_crossref, youtube

    monkeypatch.setattr(digest_router_mod.news_store, "open_db", open_db_spy)
    monkeypatch.setattr(youtube, "ingest_channels", worker_spy("youtube"))
    monkeypatch.setattr(transcripts, "fetch_pending_transcripts", worker_spy("transcripts"))
    monkeypatch.setattr(dataroma, "refresh_dataroma", worker_spy("dataroma"))
    monkeypatch.setattr(summarize, "summarize_pending", worker_spy("summarize"))
    monkeypatch.setattr(wallet_crossref, "rerun_cross_reference", worker_spy("cross_ref"))

    responses = [
        digest_client.get("/api/digest/videos"),
        digest_client.get("/api/digest/analysts"),
        digest_client.get("/api/digest/dataroma"),
        digest_client.post("/api/digest/refresh"),
        digest_client.get("/api/digest/refresh/job-1"),
    ]

    assert [response.status_code for response in responses] == [200, 200, 200, 200, 200]
    assert [response.json() for response in responses] == [
        {"available": False, "reason": "local-only"},
        {"available": False, "reason": "local-only"},
        {"available": False, "reason": "local-only"},
        {"available": False, "reason": "local-only"},
        {"available": False, "reason": "local-only"},
    ]
    assert calls == {"open_db": 0, "youtube": 0, "transcripts": 0, "dataroma": 0, "summarize": 0, "cross_ref": 0}
    assert executor.submissions == []


def test_digest_runner_continues_past_single_source_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_NEWS_DB_PATH", str(tmp_path / "news.db"))
    with news_store.open_db(tmp_path / "news.db") as conn:
        job_id = news_store.create_refresh_job(conn, digest_router_mod.DEFAULT_REFRESH_SOURCES)

    from tradingagents.dataflows import dataroma, summarize, transcripts, wallet_crossref, youtube

    monkeypatch.setattr(youtube, "ingest_channels", lambda conn: {"added": 2})
    monkeypatch.setattr(transcripts, "fetch_pending_transcripts", lambda conn: {"attempted": 1, "ok": 1})
    monkeypatch.setattr(dataroma, "refresh_dataroma", lambda conn: (_ for _ in ()).throw(RuntimeError("dataroma down")))
    monkeypatch.setattr(
        summarize,
        "summarize_pending",
        lambda conn: {"total": 1, "summarized": 1, "skipped_existing": 0, "skipped_empty": 0, "errors": 0},
    )
    monkeypatch.setattr(
        wallet_crossref,
        "rerun_cross_reference",
        lambda conn: {"vid-1": {"total": 1, "held": 1, "statuses": {"ok": 1}}},
    )

    digest_router_mod.DigestRefreshRunner(job_id).run()

    with news_store.open_db(tmp_path / "news.db") as conn:
        job = news_store.get_refresh_job(conn, job_id)

    assert job["status"] == "done"
    counts = json.loads(job["counts_json"])
    errors = json.loads(job["errors_json"])
    assert counts["youtube"]["added"] == 2
    assert counts["transcripts"]["ok"] == 1
    assert counts["summarize"]["summarized"] == 1
    assert counts["cross_ref"]["vid-1"]["held"] == 1
    assert errors == {"dataroma": "dataroma down"}


def test_digest_runner_aborts_when_atomic_claim_loses(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_NEWS_DB_PATH", str(tmp_path / "news.db"))
    with news_store.open_db(tmp_path / "news.db") as conn:
        job_id = news_store.create_refresh_job(conn, digest_router_mod.DEFAULT_REFRESH_SOURCES)
        assert news_store.claim_refresh_job(conn, job_id) is True
        assert news_store.claim_refresh_job(conn, job_id) is False

    from tradingagents.dataflows import youtube

    calls = {"youtube": 0}

    def ingest_spy(conn):
        calls["youtube"] += 1
        return {"added": 1}

    monkeypatch.setattr(youtube, "ingest_channels", ingest_spy)

    digest_router_mod.DigestRefreshRunner(job_id).run()

    assert calls == {"youtube": 0}


def test_reap_stale_jobs_transitions_stuck_running_to_error(tmp_path):
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    stale_started_at = (now - timedelta(hours=2)).isoformat()
    with news_store.open_db(tmp_path / "news.db") as conn:
        job_id = news_store.create_refresh_job(conn, digest_router_mod.DEFAULT_REFRESH_SOURCES)
        assert news_store.claim_refresh_job(conn, job_id) is True
        conn.execute(
            "UPDATE digest_refresh_jobs SET started_at = ? WHERE job_id = ?",
            (stale_started_at, job_id),
        )

        reaped = digest_router_mod.reap_stale_jobs(
            conn,
            now=now,
            stale_after=timedelta(hours=1),
        )
        job = news_store.get_refresh_job(conn, job_id)

    assert reaped == [job_id]
    assert job["status"] == "error"
    assert json.loads(job["errors_json"]) == {"superseded_stale": "running job exceeded stale window"}


def _seed_failed_video(conn, video_id: str, *, channel_id: str = "channel-a") -> None:
    news_store.upsert_video(
        conn,
        video_id=video_id,
        channel_id=channel_id,
        channel_name=f"Analyst {channel_id}",
        lang="en",
        title=f"Title {video_id}",
        published_at="2026-01-05",
        url=f"https://example.test/{video_id}",
        transcript_status="ok",
        fetched_at="2026-01-05T12:00:00+00:00",
    )
    news_store.upsert_video_report(
        conn,
        video_id=video_id,
        summary="Summary failed: boom",
        bullets={
            "status": "error",
            "partial": False,
            "bullets": [],
            "error": "boom",
            "error_type": "summary_error",
        },
        overall_stance="error",
        summary_model="stub",
        summary_provider="bedrock",
        summary_cost_usd=0.0,
        cost_estimated=True,
        summarized_at="2026-01-05T13:00:00+00:00",
    )


def test_resummarize_returns_refreshed_report(digest_client, tmp_path, monkeypatch):
    with news_store.open_db(tmp_path / "news.db") as conn:
        _seed_failed_video(conn, "vid-x")

    from tradingagents.dataflows import summarize

    captured = {}

    def fake_summarize(conn, *args, **kwargs):
        captured["force"] = kwargs.get("force")
        captured["video_ids"] = (
            list(kwargs["video_ids"]) if kwargs.get("video_ids") is not None else None
        )
        news_store.upsert_video_report(
            conn,
            video_id="vid-x",
            summary="Recovered",
            bullets={"status": "ok", "partial": False, "bullets": ["Recovered bullet"]},
            overall_stance="bullish",
            summary_model="stub",
            summary_provider="bedrock",
            summary_cost_usd=0.0,
            cost_estimated=True,
            summarized_at="2026-01-05T14:00:00+00:00",
        )
        return {"total": 1, "summarized": 1, "skipped_existing": 0, "skipped_empty": 0, "errors": 0}

    monkeypatch.setattr(summarize, "summarize_pending", fake_summarize)

    response = digest_client.post("/api/digest/videos/vid-x/resummarize")

    assert response.status_code == 200
    payload = response.json()
    assert payload["video_id"] == "vid-x"
    assert payload["report"]["overall_stance"] == "bullish"
    assert payload["report"]["bullets"] == {
        "status": "ok",
        "partial": False,
        "headline": None,
        "bullets": ["Recovered bullet"],
    }
    assert captured["force"] is True
    assert captured["video_ids"] == ["vid-x"]


def test_resummarize_404_for_unknown_video(digest_client, monkeypatch):
    from tradingagents.dataflows import summarize

    def must_not_run(*args, **kwargs):
        raise AssertionError("summarize_pending must not run for an unknown video")

    monkeypatch.setattr(summarize, "summarize_pending", must_not_run)

    response = digest_client.post("/api/digest/videos/does-not-exist/resummarize")

    assert response.status_code == 404


def test_resummarize_rejects_concurrent_resummarize_for_same_video(digest_client, tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        _seed_failed_video(conn, "vid-x")

    digest_router_mod._INFLIGHT_RESUMMARIZE.add("vid-x")
    try:
        response = digest_client.post("/api/digest/videos/vid-x/resummarize")
    finally:
        digest_router_mod._INFLIGHT_RESUMMARIZE.discard("vid-x")

    assert response.status_code == 409


def test_resummarize_unavailable_in_cloud_mode(digest_client, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_STORAGE", "cloud")

    from tradingagents.dataflows import summarize

    def must_not_run(*args, **kwargs):
        raise AssertionError("must not summarize in cloud mode")

    monkeypatch.setattr(summarize, "summarize_pending", must_not_run)

    response = digest_client.post("/api/digest/videos/vid-x/resummarize")

    assert response.status_code == 200
    assert response.json() == {"available": False, "reason": "local-only"}
