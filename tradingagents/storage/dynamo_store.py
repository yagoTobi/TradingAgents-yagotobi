"""DynamoDB implementation of AnalysisStoreBackend.

Single-table design:
    PK: run_id
    GSI gsi-ticker-started:    PK ticker,           SK started_at  (Number)
    GSI gsi-bucket-tradedate:  PK decision_bucket,  SK trade_date  (String)

Item shape mirrors the SQLite schema 1:1 so reports router payload code is
identical between backends. ``analysts`` stored as JSON string (matches
``analysts_json`` in SQLite).
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError


def _to_dynamo(value: Any) -> Any:
    """Coerce floats → Decimal recursively; DynamoDB rejects native floats."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_to_dynamo(v) for v in value]
    return value


def _from_dynamo(item: dict | None) -> dict | None:
    """Coerce Decimal → int/float for JSON serialization downstream."""
    if item is None:
        return None
    out: dict = {}
    for k, v in item.items():
        if isinstance(v, Decimal):
            out[k] = int(v) if v % 1 == 0 else float(v)
        elif isinstance(v, list):
            out[k] = [
                int(x) if isinstance(x, Decimal) and x % 1 == 0
                else float(x) if isinstance(x, Decimal)
                else x
                for x in v
            ]
        else:
            out[k] = v
    return out


class DynamoAnalysisStore:
    """boto3-backed implementation. Table name from ``TRADINGAGENTS_DDB_TABLE``."""

    def __init__(self, table_name: str | None = None) -> None:
        name = table_name or os.environ.get("TRADINGAGENTS_DDB_TABLE")
        if not name:
            raise RuntimeError(
                "TRADINGAGENTS_DDB_TABLE env var required for cloud storage mode"
            )
        self._table = boto3.resource("dynamodb").Table(name)

    # ---------- writes ----------

    def record_run_started(
        self,
        *,
        run_id: str,
        ticker: str,
        trade_date: str,
        started_at: float,
        job_id: str | None = None,
        source: str = "web",
        llm_provider: str | None = None,
        deep_think_llm: str | None = None,
        quick_think_llm: str | None = None,
        analysts: list[str] | None = None,
        research_depth: int | None = None,
        output_language: str | None = None,
    ) -> None:
        """Put a new run item in the ``running`` state; floats are coerced to ``Decimal``."""
        item = _to_dynamo({
            "run_id": run_id,
            "job_id": job_id,
            "ticker": ticker.upper(),
            "trade_date": trade_date,
            "started_at": int(started_at),
            "status": "running",
            "source": source,
            "llm_provider": llm_provider,
            "deep_think_llm": deep_think_llm,
            "quick_think_llm": quick_think_llm,
            "analysts_json": json.dumps(analysts or []),
            "research_depth": research_depth,
            "output_language": output_language,
        })
        self._table.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(run_id)",
        )

    def record_run_completed(
        self,
        *,
        run_id: str,
        completed_at: float,
        rating_raw: str | None,
        decision_bucket: str | None,
        price_target: float | None,
        horizon_days_min: int | None,
        horizon_days_max: int | None,
        horizon_raw: str | None,
        llm_calls: int,
        tool_calls: int,
        tokens_in: int,
        tokens_out: int,
        cost_usd: float,
        state_log_path: str | None,
        reports_dir: str | None,
        pretty_report_dir: str | None,
        state_summary: dict | None,
    ) -> None:
        """Update the run item with results, metrics, and computed duration on completion."""
        existing = self._table.get_item(Key={"run_id": run_id}).get("Item") or {}
        if not existing:
            raise LookupError(f"cannot complete unknown analysis run: {run_id}")
        started_at = existing.get("started_at")
        duration = None
        if started_at is not None:
            duration = max(0.0, completed_at - float(started_at))

        sets: dict = {
            "completed_at": int(completed_at),
            "duration_seconds": duration,
            "status": "completed",
            "rating_raw": rating_raw,
            "decision_bucket": (decision_bucket or "").upper() or None,
            "price_target": price_target,
            "horizon_days_min": horizon_days_min,
            "horizon_days_max": horizon_days_max,
            "horizon_raw": horizon_raw,
            "llm_calls": llm_calls,
            "tool_calls": tool_calls,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "cost_usd": cost_usd,
            "state_log_path": state_log_path,
            "reports_dir": reports_dir,
            "pretty_report_dir": pretty_report_dir,
            "state_summary_json": json.dumps(state_summary) if state_summary else None,
        }
        self._update(run_id, sets)

    def record_run_failed(
        self,
        *,
        run_id: str,
        failed_at: float,
        status: str = "error",
    ) -> None:
        """Update the run item to terminal ``error`` or ``cancelled`` status."""
        if status not in ("error", "cancelled"):
            raise ValueError(f"invalid failure status: {status!r}")
        self._update(run_id, {"completed_at": int(failed_at), "status": status})

    def record_run_progress(
        self,
        *,
        run_id: str,
        progress_json: str,
        progress_updated_at: float,
    ) -> None:
        """Update the run item's progress snapshot."""
        self._update(
            run_id,
            {
                "progress_json": progress_json,
                "progress_updated_at": int(progress_updated_at),
            },
        )

    def reconcile_orphaned_runs(self, *, live_job_ids: Iterable[str]) -> int:
        """Flip orphaned running/queued items to ``interrupted``; return count.

        Scans for in-flight items (rare + tiny at startup) and interrupts any
        whose ``job_id`` is not owned by a live in-memory job.
        """
        live = {j for j in (live_job_ids or []) if j}
        count = 0
        scan_kwargs: dict = {
            "FilterExpression": Attr("status").is_in(["running", "queued"])
        }
        while True:
            resp = self._table.scan(**scan_kwargs)
            for item in resp.get("Items", []):
                if item.get("job_id") not in live:
                    self._update(item["run_id"], {"status": "interrupted"})
                    count += 1
            lek = resp.get("LastEvaluatedKey")
            if not lek:
                break
            scan_kwargs["ExclusiveStartKey"] = lek
        return count

    def _update(self, run_id: str, fields: dict) -> None:
        clean = {k: v for k, v in fields.items() if v is not None}
        if not clean:
            return
        names = {f"#{i}": k for i, k in enumerate(clean.keys())}
        values = {f":v{i}": _to_dynamo(v) for i, v in enumerate(clean.values())}
        set_expr = "SET " + ", ".join(f"#{i} = :v{i}" for i in range(len(clean)))
        self._table.update_item(
            Key={"run_id": run_id},
            UpdateExpression=set_expr,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )

    # ---------- reads ----------

    def get_run(self, run_id: str) -> dict | None:
        """Return the run item for ``run_id`` with Decimals decoded, or ``None``."""
        try:
            resp = self._table.get_item(Key={"run_id": run_id})
        except ClientError:
            return None
        return _from_dynamo(resp.get("Item"))

    def get_run_by_key(self, ticker: str, trade_date: str) -> dict | None:
        """Return the most-recent run for ``ticker`` on ``trade_date`` via the ticker GSI, or ``None``."""
        # Most-recent run for ticker+trade_date — query gsi-ticker-started
        # filtered by trade_date, ordered desc.
        resp = self._table.query(
            IndexName="gsi-ticker-started",
            KeyConditionExpression=Key("ticker").eq(ticker.upper()),
            FilterExpression=Key("trade_date").eq(trade_date),
            ScanIndexForward=False,
            Limit=10,
        )
        items = resp.get("Items") or []
        return _from_dynamo(items[0]) if items else None

    def get_run_by_job_id(self, job_id: str) -> dict | None:
        """Return the run for ``job_id`` via a filtered scan (rare fallback path), or ``None``."""
        # No GSI on job_id; a filtered scan is fine on this rare fallback path
        # (backend restart / cross-replica miss), mirroring reconcile_orphaned_runs.
        items: list[dict] = []
        scan_kwargs: dict = {"FilterExpression": Attr("job_id").eq(job_id)}
        while True:
            resp = self._table.scan(**scan_kwargs)
            items.extend(resp.get("Items", []))
            lek = resp.get("LastEvaluatedKey")
            if not lek:
                break
            scan_kwargs["ExclusiveStartKey"] = lek
        if not items:
            return None
        items.sort(key=lambda r: r.get("started_at") or 0, reverse=True)
        return _from_dynamo(items[0])

    def list_runs(
        self,
        *,
        ticker: str | None = None,
        decision_bucket: str | None = None,
        from_date: str | None = None,
        to_date: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """Return runs newest-first via the narrowest matching GSI, filtered and paged."""
        # Pick the narrowest GSI available; fall back to scan when no key
        # filter supplied (rare — UI always supplies at least one).
        items: list[dict] = []
        if ticker:
            resp = self._table.query(
                IndexName="gsi-ticker-started",
                KeyConditionExpression=Key("ticker").eq(ticker.upper()),
                ScanIndexForward=False,
                Limit=limit + offset,
            )
            items = resp.get("Items") or []
            if decision_bucket:
                items = [i for i in items if (i.get("decision_bucket") or "").upper() == decision_bucket.upper()]
            if from_date:
                items = [i for i in items if (i.get("trade_date") or "") >= from_date]
            if to_date:
                items = [i for i in items if (i.get("trade_date") or "") <= to_date]
        elif decision_bucket:
            kc = Key("decision_bucket").eq(decision_bucket.upper())
            if from_date and to_date:
                kc = kc & Key("trade_date").between(from_date, to_date)
            elif from_date:
                kc = kc & Key("trade_date").gte(from_date)
            elif to_date:
                kc = kc & Key("trade_date").lte(to_date)
            resp = self._table.query(
                IndexName="gsi-bucket-tradedate",
                KeyConditionExpression=kc,
                ScanIndexForward=False,
                Limit=limit + offset,
            )
            items = resp.get("Items") or []
        else:
            resp = self._table.scan(Limit=limit + offset)
            items = resp.get("Items") or []
            items.sort(key=lambda r: r.get("started_at") or 0, reverse=True)

        sliced = items[offset : offset + limit]
        return [_from_dynamo(i) or {} for i in sliced]
