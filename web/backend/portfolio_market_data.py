"""Deterministic, versioned market-data inputs for portfolio backcasts."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

import pandas as pd
import yfinance as yf

from tradingagents.storage import ledger_store

IDENTIFIER_CONFIG_PATH = Path(__file__).with_name("portfolio_market_identifiers.json")
DEFAULT_CACHE_MAX_AGE_SECONDS = 24 * 60 * 60

SeriesLoader = Callable[[dict, str, str], list[dict]]


def load_identifier_config(path: Path = IDENTIFIER_CONFIG_PATH) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("Unsupported portfolio market identifier schema")
    return payload


def seed_identifier_mappings(
    conn,
    *,
    path: Path = IDENTIFIER_CONFIG_PATH,
    verified_at: float | None = None,
) -> list[dict]:
    """Upsert the reviewed identifier file into the private ledger database."""
    payload = load_identifier_config(path)
    timestamp = float(verified_at if verified_at is not None else time.time())
    effective_from = str(payload["effective_from"])
    mappings = [
        {
            **mapping,
            "mapping_version": int(mapping.get("mapping_version", 1)),
            "effective_from": str(mapping.get("effective_from", effective_from)),
            "verified_at": timestamp,
        }
        for mapping in payload["mappings"]
    ]
    ledger_store.upsert_market_data_mappings(conn, mappings)
    return mappings


def _normalise_download_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["Date", "AdjustedClose"])
    data = frame.copy()
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = [
            column[0] if isinstance(column, tuple) else column
            for column in data.columns
        ]
    data = data.reset_index()
    date_column = next(
        (name for name in ("Date", "Datetime", "index") if name in data.columns),
        None,
    )
    adjusted_column = "Adj Close" if "Adj Close" in data.columns else "Close"
    if date_column is None or adjusted_column not in data.columns:
        return pd.DataFrame(columns=["Date", "AdjustedClose"])
    result = data[[date_column, adjusted_column]].rename(
        columns={date_column: "Date", adjusted_column: "AdjustedClose"}
    )
    result["Date"] = pd.to_datetime(result["Date"], errors="coerce")
    result["AdjustedClose"] = pd.to_numeric(
        result["AdjustedClose"], errors="coerce"
    )
    return (
        result.dropna(subset=["Date", "AdjustedClose"])
        .drop_duplicates(subset=["Date"], keep="last")
        .sort_values("Date")
    )


def download_adjusted_series(mapping: dict, from_date: str, to_date: str) -> list[dict]:
    """Download adjusted closes for one explicit reviewed ticker.

    ``auto_adjust=False`` keeps Yahoo's ``Adj Close`` explicit. That column
    incorporates distributions, splits and other vendor-supported corporate
    actions. ``to_date`` is inclusive at this boundary.
    """
    inclusive_end = date.fromisoformat(to_date) + timedelta(days=1)
    frame = yf.download(
        str(mapping["ticker"]),
        start=from_date,
        end=inclusive_end.isoformat(),
        auto_adjust=False,
        actions=True,
        progress=False,
        multi_level_index=False,
        threads=False,
    )
    normalised = _normalise_download_frame(frame)
    return [
        {
            "date": row.Date.strftime("%Y-%m-%d"),
            "adjusted_close": float(row.AdjustedClose),
        }
        for row in normalised.itertuples(index=False)
        if from_date <= row.Date.strftime("%Y-%m-%d") <= to_date
    ]


def _snapshot_digest(mapping: dict, observations: list[dict]) -> str:
    canonical = json.dumps(
        {
            "mapping_key": mapping["mapping_key"],
            "ticker": mapping["ticker"],
            "price_currency": mapping["price_currency"],
            "adjusted": True,
            "observations": observations,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def get_or_refresh_series(
    conn,
    *,
    mapping_key: str,
    from_date: str,
    to_date: str,
    loader: SeriesLoader = download_adjusted_series,
    force_refresh: bool = False,
    max_age_seconds: int = DEFAULT_CACHE_MAX_AGE_SECONDS,
    now: float | None = None,
) -> tuple[dict, list[dict], dict]:
    """Return a versioned adjusted series, refreshing only when required."""
    mapping = ledger_store.get_market_data_mapping(conn, mapping_key=mapping_key)
    if mapping is None:
        raise KeyError(f"No reviewed market-data mapping for {mapping_key}")
    current_time = float(now if now is not None else time.time())
    snapshot = ledger_store.get_latest_market_data_snapshot(
        conn, mapping_key=mapping_key
    )
    reusable = (
        not force_refresh
        and snapshot is not None
        and snapshot["status"] == "ok"
        and snapshot["from_date"] is not None
        and snapshot["to_date"] is not None
        and str(snapshot["from_date"]) <= from_date
        and (
            date.fromisoformat(to_date)
            - date.fromisoformat(str(snapshot["to_date"]))
        ).days
        <= 7
        and current_time - float(snapshot["fetched_at"]) <= max_age_seconds
    )
    if reusable:
        return (
            mapping,
            ledger_store.get_market_data_observations(
                conn,
                mapping_key=mapping_key,
                snapshot_version=str(snapshot["snapshot_version"]),
            ),
            snapshot,
        )

    try:
        observations = loader(mapping, from_date, to_date)
        if not observations:
            raise ValueError(
                f"No adjusted-price observations returned for {mapping['ticker']}"
            )
        digest = _snapshot_digest(mapping, observations)
        snapshot_version = f"sha256:{digest}"
        ledger_store.write_market_data_snapshot(
            conn,
            mapping_key=mapping_key,
            snapshot_version=snapshot_version,
            ticker=str(mapping["ticker"]),
            source=str(mapping["source"]),
            price_currency=str(mapping["price_currency"]),
            adjusted=True,
            fetched_at=current_time,
            observations=observations,
            content_sha256=digest,
            status="ok",
        )
    except Exception as exc:
        digest = hashlib.sha256(
            f"{mapping_key}|{mapping['ticker']}|{type(exc).__name__}|{exc}".encode()
        ).hexdigest()
        snapshot_version = f"error:{digest}"
        ledger_store.write_market_data_snapshot(
            conn,
            mapping_key=mapping_key,
            snapshot_version=snapshot_version,
            ticker=str(mapping["ticker"]),
            source=str(mapping["source"]),
            price_currency=str(mapping["price_currency"]),
            adjusted=True,
            fetched_at=current_time,
            observations=[],
            content_sha256=digest,
            status="error",
            error_message=f"{type(exc).__name__}: {exc}",
        )
        observations = []
        previous_ok = ledger_store.get_latest_market_data_snapshot(
            conn,
            mapping_key=mapping_key,
            status="ok",
        )
        if previous_ok is not None:
            previous_observations = ledger_store.get_market_data_observations(
                conn,
                mapping_key=mapping_key,
                snapshot_version=str(previous_ok["snapshot_version"]),
            )
            if previous_observations:
                return mapping, previous_observations, {
                    **previous_ok,
                    "refresh_error": f"{type(exc).__name__}: {exc}",
                }
    stored = ledger_store.get_latest_market_data_snapshot(
        conn, mapping_key=mapping_key
    )
    return mapping, observations, stored or {}
