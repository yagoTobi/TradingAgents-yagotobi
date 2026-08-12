"""Closed-position reconstruction helper for GET /api/portfolio/closed-positions (T27).

Wraps T26's ``reconstruct_from_ledger`` + ``enrich_since_exit`` and attaches
subcategory info from the ``instrument_subcategory`` table so the frontend can
group by bucket without a second API call.  Only READ operations — never mutates
the ledger (append-only).
"""

from __future__ import annotations

import logging

from tradingagents.storage import ledger_store

logger = logging.getLogger(__name__)

_EMPTY: dict = {
    "matching_rule": "FIFO",
    "view": "management",
    "closed_positions": [],
    "unmatched_count": 0,
    "available": True,
    "reason": None,
}


def empty_closed_positions_payload() -> dict:
    """Return the zero-state payload (no account / error fallback)."""
    return {**_EMPTY, "closed_positions": []}


def build_closed_positions_payload(
    account_id: str | None,
    *,
    enrich: bool = True,
) -> dict:
    """Reconstruct closed positions for *account_id* and return the API payload.

    Returns an empty payload (never raises) when *account_id* is ``None``, the
    ledger is absent, or reconstruction fails — matching the never-500 contract
    of the portfolio router.

    Subcategory info is read from ``instrument_subcategory`` in the same
    connection and embedded on each closed-position dict so the frontend can
    group by bucket without a separate call.

    ``enrich=False`` is the fast path used by the canonical portfolio response:
    it performs only local ledger work, so closed rows arrive with holdings.
    ``enrich=True`` preserves the legacy endpoint's best-effort since-exit
    lookup. Any enrichment failure leaves ``since_exit`` absent from the source
    dict and the response model normalises it to ``null``.
    """
    if account_id is None:
        return empty_closed_positions_payload()

    from tradingagents.cycle.closed_positions import (
        enrich_since_exit,
        reconstruct_from_ledger,
    )

    try:
        with ledger_store.open_db() as conn:
            result = reconstruct_from_ledger(conn, account_id=account_id, enrich=False)
            subcat_map = ledger_store.get_instrument_subcategories(conn)
            buckets: dict[int, dict] = {
                b["id"]: b for b in ledger_store.list_subcategories(conn)
            }
            _con_ids = [cp.con_id for cp in result.closed_positions if cp.con_id is not None]
            names: dict[int, str] = {}
            if _con_ids:
                _ph = ",".join("?" for _ in _con_ids)
                try:
                    _rows = conn.execute(
                        f"SELECT con_id, description FROM instruments WHERE con_id IN ({_ph})",
                        _con_ids,
                    ).fetchall()
                    names = {r["con_id"]: r["description"] for r in _rows if r["description"]}
                except Exception as _exc:
                    logger.warning("instrument name lookup failed: %s", _exc)
    except Exception as exc:
        logger.warning("closed-positions reconstruction error: %s", exc)
        return empty_closed_positions_payload()

    if enrich:
        # Best-effort compatibility enrichment for the legacy endpoint.
        try:
            enrich_since_exit(result)
        except Exception as exc:
            logger.warning("closed-positions enrich error: %s", exc)

    positions: list[dict] = []
    for cp in result.closed_positions:
        instrument_key = ledger_store.make_instrument_key(cp.isin, cp.symbol)
        mapping = subcat_map.get(instrument_key)
        subcat: dict | None = None
        if mapping:
            bucket = buckets.get(mapping["subcategory_id"])
            if bucket:
                subcat = {
                    "id": bucket["id"],
                    "label": bucket["label"],
                    "color_hex": bucket["color_hex"],
                }
        d = cp.to_dict()
        d["subcategory"] = subcat
        d["name"] = names.get(cp.con_id) or None
        positions.append(d)

    return {
        "matching_rule": result.matching_rule,
        "view": result.view,
        "closed_positions": positions,
        "unmatched_count": result.unmatched_count,
        "available": True,
        "reason": None,
    }
