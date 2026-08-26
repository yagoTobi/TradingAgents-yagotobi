"""Cross-stack contract test for the digest per-video ``report.bullets`` payload.

This is a *cross-stack* contract: the backend (``_video_item`` in
``web/backend/router_digest.py``) is the producer, the frontend
(``DigestVideoSection.tsx`` + ``digestTypes.ts``) is the consumer, and
``tests/fixtures/digest_video_item.json`` is the single shared source of truth
that both suites read.

Why this file exists
--------------------
Both the backend suite (``test_digest_endpoints.py``) and the frontend suite
(``DigestPage.test.tsx``) were green while the feature was broken end-to-end,
because *each side hand-mocked its own disagreeing shape*:

- the backend serialises ``report.bullets`` (a ``{status, partial, bullets}``
  object), and
- the frontend reads ``report.bullets_json.bullets`` -> always ``undefined``,
  so every bullet is silently dropped.

The two tests below lock that contract against a **real** payload captured from
``_video_item()`` (never a hand-authored mock):

1. ``test_video_item_serialises_bullets_payload_and_channel_name`` captures the
   real serialised payload, writes it to the shared fixture, and asserts the
   backend truth (``report.bullets`` + item-level ``channel_name``). This PASSES
   on the current codebase - the backend is the correct side - and its job is to
   generate/lock the source of truth.
2. ``test_frontend_consumer_reads_the_bullets_field_the_backend_emits`` asserts
   the frontend consumer reads the field the backend actually emits. It FAILS on
   the current codebase (the consumer reads the non-existent ``bullets_json``)
   and PASSES once the frontend is aligned to ``report.bullets`` (todo 1). A
   frontend-only fix cannot change the backend payload, so the *producer* test
   is invariant across the fix - the *consumer* contract is the one that flips
   red -> green, which is exactly the mismatch this task must prove.

No live network calls, no HTTP server: the backend payload is produced by
calling ``_video_item()`` directly against a seeded SQLite ``news.db``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tradingagents.storage import news_store
from web.backend.router_digest import _video_item

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "digest_video_item.json"
DIGEST_DIR = REPO_ROOT / "web" / "frontend" / "src" / "components" / "digest"
SECTION_TSX = DIGEST_DIR / "DigestVideoSection.tsx"
TYPES_TS = DIGEST_DIR / "digestTypes.ts"

VIDEO_ID = "vid-contract"
CHANNEL_ID = "channel-sven"
CHANNEL_NAME = "Sven Carlin Research"
BULLETS = [
    "US interest payments on debt exceed $1 trillion",
    "25% of government spending is financed by new debt",
    "Total US debt approaching $40 trillion at ~4% interest",
]
HEADLINE = "The US debt trajectory makes long-dated Treasuries a poor holding."


def _capture_video_item_payload(tmp_path) -> dict[str, Any]:
    """Seed a real ``news.db`` and return the serialised ``_video_item()`` payload.

    This is the actual production path (``news_store`` writes -> ``_video_item``
    read -> Pydantic ``model_dump``), so the shape it returns is the shape the
    ``/api/digest/videos`` endpoint sends over the wire.
    """
    db_path = tmp_path / "news.db"
    with news_store.open_db(db_path) as conn:
        news_store.upsert_video(
            conn,
            video_id=VIDEO_ID,
            channel_id=CHANNEL_ID,
            channel_name=CHANNEL_NAME,
            lang="en",
            title="US Debt Spiral and Value Investing",
            published_at="2026-07-17T10:00:00+00:00",
            url="https://www.youtube.com/watch?v=vid-contract",
            transcript_status="ok",
            fetched_at="2026-07-17T12:00:00+00:00",
        )
        news_store.upsert_video_report(
            conn,
            video_id=VIDEO_ID,
            summary="US debt spiral summary",
            bullets={"status": "ok", "partial": False, "headline": HEADLINE, "bullets": BULLETS},
            overall_stance="bearish",
            summary_model="gpt-test",
            summary_provider="stub",
            summary_cost_usd=0.02,
            cost_estimated=False,
            summarized_at="2026-07-17T13:00:00+00:00",
        )
        news_store.upsert_report_ticker(
            conn,
            video_id=VIDEO_ID,
            ticker="TLT",
            ticker_unverified=False,
            stance="bearish",
            held=True,
            matched_symbol="TLT",
            cross_ref_status="ok",
        )
        report = news_store.get_video_report(conn, VIDEO_ID)
        tickers = news_store.list_report_tickers(conn, VIDEO_ID)
        row = dict(
            conn.execute(
                "SELECT v.* FROM videos v WHERE v.video_id = ?", (VIDEO_ID,)
            ).fetchone()
        )
        row.update(
            {
                "report_summary": report.get("summary") if report else None,
                "report_bullets_json": report.get("bullets_json") if report else None,
                "report_overall_stance": (
                    report.get("overall_stance") if report else None
                ),
                "report_summary_model": report.get("summary_model") if report else None,
                "report_summary_provider": (
                    report.get("summary_provider") if report else None
                ),
                "report_summary_cost_usd": (
                    report.get("summary_cost_usd") if report else None
                ),
                "report_cost_estimated": (
                    report.get("cost_estimated") if report else None
                ),
                "report_summarized_at": (
                    report.get("summarized_at") if report else None
                ),
            }
        )
        item = _video_item(row, {}, tickers)
    return item.model_dump(mode="json")


def test_video_item_serialises_bullets_payload_and_channel_name(tmp_path):
    """Producer side: capture the real payload, lock it as the shared fixture.

    Passes on the current codebase - the backend already emits the correct
    ``report.bullets`` object and an item-level ``channel_name``. Its purpose is
    to (a) regenerate the committed golden fixture from the REAL ``_video_item()``
    output so the frontend suite consumes the exact same bytes, and (b) fail loudly
    if a future change ever renames the backend field to ``bullets_json``.
    """
    payload = _capture_video_item_payload(tmp_path)

    # Persist the real serialised payload as the single shared source of truth
    # BEFORE asserting, so the fixture is always the genuine captured shape.
    FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    report = payload["report"]
    assert report is not None
    # The backend emits report.bullets ...
    assert "bullets" in report, "backend must serialise the report under key 'bullets'"
    # ... and NOT report.bullets_json (the key the frontend wrongly reads).
    assert "bullets_json" not in report, (
        "backend must not emit 'bullets_json' - that non-existent key is the bug"
    )
    assert set(report["bullets"].keys()) == {"status", "partial", "headline", "bullets"}
    assert report["bullets"]["status"] == "ok"
    assert report["bullets"]["partial"] is False
    assert report["bullets"]["headline"] == HEADLINE
    assert report["bullets"]["bullets"] == BULLETS

    # channel_name resolves at the item level.
    assert payload["channel_name"] == CHANNEL_NAME

    # freshness is a nested object, not the scalar the frontend type declares.
    assert isinstance(payload["freshness"], dict)
    assert set(payload["freshness"].keys()) == {"fetched_at", "summarized_at"}


def test_frontend_consumer_reads_the_bullets_field_the_backend_emits(tmp_path):
    """Consumer side: the frontend must read the field the backend actually sends.

    The backend emits ``report.bullets``; the frontend consumer therefore must
    read ``report.bullets`` - not the non-existent ``report.bullets_json``.

    FAILS on the current codebase: ``DigestVideoSection.tsx`` reads
    ``video.report?.bullets_json?.bullets`` and ``digestTypes.ts`` declares
    ``VideoReport.bullets_json``, so the rendered bullet list is always empty.
    PASSES once the frontend is aligned to ``report.bullets`` (todo 1).
    """
    payload = _capture_video_item_payload(tmp_path)
    # Anchor the contract to the real producer shape, not an assumption.
    assert "bullets" in payload["report"] and "bullets_json" not in payload["report"]

    section_src = SECTION_TSX.read_text(encoding="utf-8")
    types_src = TYPES_TS.read_text(encoding="utf-8")

    assert "bullets_json" not in section_src, (
        "DigestVideoSection.tsx reads report.bullets_json, but the backend emits "
        "report.bullets - this field-name mismatch drops every bullet. "
        "Align the consumer to report.bullets (todo 1)."
    )
    assert "bullets_json" not in types_src, (
        "digestTypes.ts declares VideoReport.bullets_json, but the backend emits "
        "report.bullets. Align the VideoReport type to report.bullets (todo 1)."
    )
