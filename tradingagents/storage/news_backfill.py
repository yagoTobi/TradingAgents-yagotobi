"""One-shot guarded backfill: re-summarise the OpenAI-fallback error reports.

Targets ONLY the ``video_reports`` rows carrying the precise signature of the
now-fixed OpenAI-fallback bug -- ``overall_stance = 'error'`` AND
``summary_provider = 'openai'`` -- and re-runs each through the fixed Bedrock
summariser path (:func:`tradingagents.dataflows.summarize.summarize_pending`).

Guard rails:

- Dry-run is the DEFAULT. Without ``--apply`` it lists the exact rows it would
  touch (video_id, title, channel) plus an estimated cost, and writes NOTHING.
- ``--apply`` re-summarises one row at a time, isolating per-row failures so a
  single bad row never aborts the batch, and prints a final tally with a reason
  for every row that is still failing.
- Idempotent by construction: the ``summary_provider = 'openai'`` predicate is
  part of the SQL, so a row already fixed to ``'bedrock'`` no longer matches --
  a second ``--apply`` run targets zero rows.
- Forced Bedrock: plain ``DEFAULT_CONFIG`` selects ``llm_provider`` (``openai``)
  for news summaries -- the exact fall-through that stamped these rows. This
  script pins the fixed Bedrock tier so the re-run cannot re-trigger the bug.

This is a standalone operator script -- NOT a route, and it never runs on
startup or in CI.

Usage::

    python -m tradingagents.storage.news_backfill              # dry-run (default)
    python -m tradingagents.storage.news_backfill --apply      # actually write
    python -m tradingagents.storage.news_backfill --db /path/to/news.db
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tradingagents.dataflows import summarize
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.llm_clients import create_llm_client
from tradingagents.llm_clients.pricing import compute_cost
from tradingagents.storage import news_store

# Nominal per-video output-token estimate for the dry-run cost preview only. The
# real cost is computed from live usage metadata at write time; this just sizes
# the preview so an operator can gauge spend before committing to --apply.
_EST_OUTPUT_TOKENS = 256

# The idempotency guard lives in the WHERE clause: filtering on
# summary_provider='openai' means a row re-summarised to 'bedrock' drops out of
# the target set, so a second --apply run finds zero rows.
_TARGET_SQL = """
SELECT v.video_id, v.title, v.channel_name, v.channel_id, v.transcript
FROM video_reports r
JOIN videos v ON v.video_id = r.video_id
WHERE r.overall_stance = 'error' AND r.summary_provider = 'openai'
ORDER BY v.published_at DESC, v.video_id
"""


@dataclass(frozen=True, slots=True)
class BackfillResult:
    """Outcome of a run. ``applied`` is False for a dry-run (nothing written)."""

    targeted: list[dict]
    applied: bool
    fixed: int
    still_failing: int
    failures: list[tuple[str, str]]
    estimated_cost_usd: float


def _forced_bedrock_cfg(base) -> dict:
    """Pin the Bedrock summariser tier unless an explicit override is present.

    Honours an operator's explicit ``NEWS_SUMMARY_PROVIDER``/``NEWS_SUMMARY_MODEL``
    (already merged into the config), but when those are unset it forces the
    cheap Bedrock tier instead of letting the run inherit ``llm_provider`` --
    which is ``openai`` in ``DEFAULT_CONFIG`` and would re-stamp the same error.
    """
    cfg = dict(base)
    cfg["news_summary_provider"] = cfg.get("news_summary_provider") or summarize._CHEAP_PROVIDER
    cfg["news_summary_model"] = cfg.get("news_summary_model") or summarize._CHEAP_MODEL
    return cfg


def find_target_videos(conn) -> list[dict]:
    """Rows matching the OpenAI-fallback error signature (idempotent filter)."""
    return [dict(row) for row in conn.execute(_TARGET_SQL).fetchall()]


def _estimate_cost_usd(transcript: str, provider: str, model: str) -> float:
    """Preview cost for one video: ~len/4 input tokens at the run's rates."""
    tokens_in = max(1, len(transcript) // 4)
    cost = compute_cost(provider, model, tokens_in, _EST_OUTPUT_TOKENS)
    if cost > 0.0:
        return cost
    return (
        (tokens_in / 1_000_000.0) * summarize._FALLBACK_INPUT_PER_1M
        + (_EST_OUTPUT_TOKENS / 1_000_000.0) * summarize._FALLBACK_OUTPUT_PER_1M
    )


def _channel(row) -> str:
    return row.get("channel_name") or row.get("channel_id") or "unknown"


def _project(row) -> dict:
    return {
        "video_id": row["video_id"],
        "title": row.get("title") or row["video_id"],
        "channel": _channel(row),
    }


def _failure_reason(conn, video_id: str) -> str:
    """Human-readable reason a still-failing row did not recover."""
    report = news_store.get_video_report(conn, video_id)
    if report is None:
        return "no report row after run"
    raw = report.get("bullets_json")
    if raw:
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            payload = {}
        error = payload.get("error")
        if error:
            return f"{payload.get('error_type') or 'error'}: {error[:200]}"
    return report.get("summary") or "unknown failure"


def _dry_run(targets: list[dict], provider: str, model: str) -> BackfillResult:
    total = 0.0
    print(
        f"[dry-run] {len(targets)} row(s) match overall_stance='error' AND "
        f"summary_provider='openai' -> would re-summarise via {provider} / {model}:"
    )
    for row in targets:
        est = _estimate_cost_usd(row.get("transcript") or "", provider, model)
        total += est
        print(f"  {row['video_id']}  {row.get('title') or row['video_id']}  ({_channel(row)})  ~${est:.4f}")
    print(
        f"[dry-run] estimated total cost: ~${total:.4f}. "
        "No rows written (pass --apply to write)."
    )
    return BackfillResult(
        targeted=[_project(r) for r in targets],
        applied=False,
        fixed=0,
        still_failing=0,
        failures=[],
        estimated_cost_usd=total,
    )


def _apply(conn, targets, cfg, provider, model, llm_factory) -> BackfillResult:
    print(f"[apply] re-summarising {len(targets)} row(s) via {provider} / {model}, one at a time ...")
    fixed = 0
    failures: list[tuple[str, str]] = []
    for row in targets:
        video_id = row["video_id"]
        try:
            stats = summarize.summarize_pending(
                conn, cfg, llm_factory=llm_factory, force=True, video_ids=[video_id]
            )
        except Exception as exc:  # per-row isolation: one bad row must not abort the batch
            reason = f"{type(exc).__name__}: {str(exc)[:200]}"
            failures.append((video_id, reason))
            print(f"  FAIL  {video_id}: {reason}")
            continue
        if stats.get("summarized") == 1:
            fixed += 1
            report = news_store.get_video_report(conn, video_id)
            stance = report["overall_stance"] if report else "?"
            prov = report["summary_provider"] if report else "?"
            print(f"  FIXED {video_id}: stance={stance} provider={prov}")
            continue
        if stats.get("skipped_empty") == 1:
            reason = "empty transcript (nothing to summarise)"
        else:
            reason = _failure_reason(conn, video_id)
        failures.append((video_id, reason))
        print(f"  FAIL  {video_id}: {reason}")
    print(f"[apply] done. fixed={fixed} still_failing={len(failures)}")
    if failures:
        print("  FAILURES:")
        for video_id, reason in failures:
            print(f"    {video_id}: {reason}")
    return BackfillResult(
        targeted=[_project(r) for r in targets],
        applied=True,
        fixed=fixed,
        still_failing=len(failures),
        failures=failures,
        estimated_cost_usd=0.0,
    )


def run_backfill(
    conn,
    *,
    apply: bool,
    cfg=None,
    llm_factory: Callable = create_llm_client,
) -> BackfillResult:
    """Preview (default) or re-summarise the OpenAI-fallback error rows.

    With ``apply=False`` this only reads: it lists the matched rows and an
    estimated cost, writing nothing. With ``apply=True`` it re-summarises each
    matched row one at a time via the forced-Bedrock path, isolating per-row
    failures, and returns a tally.
    """
    run_cfg = _forced_bedrock_cfg(cfg or DEFAULT_CONFIG)
    provider, model = summarize._select_provider_model(run_cfg)
    targets = find_target_videos(conn)
    if not apply:
        return _dry_run(targets, provider, model)
    return _apply(conn, targets, run_cfg, provider, model, llm_factory)


def main() -> int:
    """Re-summarise the OpenAI-fallback error reports via the fixed Bedrock path; return a shell exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually re-summarise and write (default: dry-run, writes nothing).",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="news.db path (default: $TRADINGAGENTS_NEWS_DB_PATH or ~/.tradingagents/db/news.db).",
    )
    args = parser.parse_args()

    db_path = Path(args.db).expanduser() if args.db else None
    with news_store.open_db(db_path) as conn:
        result = run_backfill(conn, apply=args.apply)
    return 0 if result.still_failing == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
