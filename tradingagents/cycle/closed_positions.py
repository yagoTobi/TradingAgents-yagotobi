"""Reconstruct CLOSED positions from the append-only ``ledger_trades`` table.

Why this module exists
----------------------
``positions_snapshot`` materializes only the OPEN book (see
:mod:`tradingagents.storage.positions`). There is no closed-position history
anywhere in the ledger: once a round-trip fully exits, the snapshot simply drops
the row. This module replays the trade ledger to reconstruct the *episodes* that
have fully closed — "you bought X, later sold all of X, here's the round-trip".

Matching rule: FIFO (documented, explicit, management view)
-----------------------------------------------------------
Lots are matched **First-In-First-Out**: the oldest open buy lot is consumed
first on a sell. FIFO is chosen deliberately for SIMPLICITY and CONSISTENCY, not
tax accuracy.

    THIS IS A MANAGEMENT VIEW, NOT TAX-LOT REPORTING.

Tax-lot accounting frequently uses specific-identification or LIFO/HIFO to
optimize a tax bill; a broker's official tax report is the source of truth for
that. Everything here is for portfolio management insight only. The chosen rule
is surfaced in the returned data (``matching_rule="FIFO"``, ``view="management"``)
so the UI (task T27) can carry the same disclaimer verbatim.

State machine (per instrument, chronological)
---------------------------------------------
Trades are replayed per ``(account_id, con_id)`` in ``trade_dt`` order, keeping
an open-lot FIFO queue:

- BUY (``quantity_signed > 0``): append a new lot. If no episode is currently
  open, a NEW episode begins (this is how a re-entry after a full exit becomes a
  separate closed-position record, never merged with the prior one).
- SELL (``quantity_signed < 0``): consume lots from the front of the queue,
  accruing realized P&L on the closed portion. When the running quantity reaches
  zero the episode is a FULL EXIT and one :class:`ClosedPosition` is emitted.
- PARTIAL EXIT (quantity reduced but still non-zero): realized P&L on the closed
  portion is accumulated on the still-open episode; NO closed record is emitted
  (see :class:`OpenEpisode`).
- CORPORATE ACTIONS (``ledger_corporate_actions``): a SPLIT / reverse-split
  rescales the open-lot queue (quantity and price move inversely so cost basis
  is preserved) BEFORE any later trade is processed, so a split is never misread
  as a buy or a sell.

Flags we deliberately do NOT trust
-----------------------------------
``open_close`` and ``lot_id`` are both nullable in the schema and frequently
absent. Matching is therefore ALWAYS driven by ``trade_dt`` ordering + the sign
of ``quantity_signed`` — the FIFO fallback is the only path, so a missing flag
changes nothing. We never rely on ``open_close``/``lot_id`` to decide matching.

Currency
--------
Every native amount is converted to the account base currency using each
trade's own ``fx_rate_to_base`` captured at trade time (never re-applied later),
mirroring :mod:`tradingagents.storage.positions` so base-currency figures do not
drift when FX moves.

Data-quality
------------
A sell that cannot be matched against a prior buy (an oversell / short with no
opening long) is COUNTED and REPORTED as an :class:`UnmatchedTrade` anomaly —
never silently dropped, never a crash.

This module is READ-ONLY: it never mutates ``ledger_trades`` (append-only).
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger(__name__)

__all__ = [
    "MATCHING_RULE",
    "VIEW",
    "ClosedPosition",
    "OpenEpisode",
    "UnmatchedTrade",
    "ReconstructionResult",
    "reconstruct_closed_positions",
    "enrich_since_exit",
    "reconstruct_from_ledger",
]

MATCHING_RULE = "FIFO"
VIEW = "management"  # NOT tax reporting — see module docstring.

_EPS = 1e-9  # quantity tolerance: treat |qty| below this as zero.

# ``Callable`` signature that mirrors ``web.backend.portfolio.fetch_price_history``:
# (analyst_ticker, from_date "YYYY-MM-DD", isin | None) -> [{"date", "close"}, ...]
PriceFetcher = Callable[[str, str, str | None], list[dict]]
# (symbol, listing_exchange | None) -> (analyst_ticker, ticker_unverified)
TickerMapper = Callable[[str, str | None], "tuple[str, bool]"]


# ─────────────────────────── returned data shapes ────────────────────────────


@dataclass
class ClosedPosition:
    """One fully-closed round-trip episode (quantity returned to zero).

    All ``*_base`` figures are in ``base_currency``. ``matching_rule`` is
    embedded on every record so a consumer can label it without external
    context. Split-adjusted quantities/prices are reported (post-split terms).
    """

    account_id: str
    con_id: int
    symbol: str
    isin: str | None
    listing_exchange: str | None
    asset_class: str
    currency: str
    base_currency: str | None
    matching_rule: str  # always "FIFO"
    view: str  # always "management" — not tax reporting
    episode_index: int  # 1-based, per instrument (1st round-trip, 2nd, ...)
    quantity: float  # closed quantity, split-adjusted
    entry_date: str  # first buy in the episode (YYYY-MM-DD)
    entry_avg_price_native: float  # VWAP of buys, split-adjusted
    entry_avg_price_base: float
    exit_date: str  # last sell that brought quantity to zero (YYYY-MM-DD)
    exit_avg_price_native: float  # VWAP of sells, split-adjusted
    exit_avg_price_base: float
    cost_basis_base: float  # total invested incl. all buy fees
    proceeds_base: float  # total received net of all sell fees
    fees_base: float  # buy + sell fees (ib_commission + taxes + other_fees)
    realized_pnl_base: float  # proceeds - cost basis; net of ALL fees
    holding_period_days: int
    since_exit: dict | None = None  # filled by enrich_since_exit; else None

    def to_dict(self) -> dict:
        """Serialise the closed round-trip to a JSON-ready dict, including ``since_exit`` when enriched."""
        d = {
            "account_id": self.account_id,
            "con_id": self.con_id,
            "symbol": self.symbol,
            "isin": self.isin,
            "listing_exchange": self.listing_exchange,
            "asset_class": self.asset_class,
            "currency": self.currency,
            "base_currency": self.base_currency,
            "matching_rule": self.matching_rule,
            "view": self.view,
            "episode_index": self.episode_index,
            "quantity": self.quantity,
            "entry_date": self.entry_date,
            "entry_avg_price_native": self.entry_avg_price_native,
            "entry_avg_price_base": self.entry_avg_price_base,
            "exit_date": self.exit_date,
            "exit_avg_price_native": self.exit_avg_price_native,
            "exit_avg_price_base": self.exit_avg_price_base,
            "cost_basis_base": self.cost_basis_base,
            "proceeds_base": self.proceeds_base,
            "fees_base": self.fees_base,
            "realized_pnl_base": self.realized_pnl_base,
            "holding_period_days": self.holding_period_days,
        }
        if self.since_exit is not None:
            d["since_exit"] = self.since_exit
        return d


@dataclass
class OpenEpisode:
    """A still-open episode. Carries realized P&L accrued on PARTIAL exits.

    A partial exit does not emit a :class:`ClosedPosition`; the realized amount
    on the closed portion is tracked here so callers can see it without a
    premature "closed" record.
    """

    account_id: str
    con_id: int
    symbol: str
    isin: str | None
    listing_exchange: str | None
    asset_class: str
    currency: str
    base_currency: str | None
    matching_rule: str
    view: str
    episode_index: int
    quantity_open: float  # remaining open quantity, split-adjusted
    entry_date: str
    realized_pnl_base: float  # accrued on partial exits so far (net of fees)

    def to_dict(self) -> dict:
        """Serialise the open episode to a JSON-ready dict."""
        return {
            "account_id": self.account_id,
            "con_id": self.con_id,
            "symbol": self.symbol,
            "isin": self.isin,
            "listing_exchange": self.listing_exchange,
            "asset_class": self.asset_class,
            "currency": self.currency,
            "base_currency": self.base_currency,
            "matching_rule": self.matching_rule,
            "view": self.view,
            "episode_index": self.episode_index,
            "quantity_open": self.quantity_open,
            "entry_date": self.entry_date,
            "realized_pnl_base": self.realized_pnl_base,
        }


@dataclass
class UnmatchedTrade:
    """A sell (or portion of one) with no prior open buy to match against.

    Reported, never dropped. ``quantity_unmatched`` is the magnitude that could
    not be matched (a whole sell when there was no open episode, or the residual
    of an oversell).
    """

    account_id: str
    con_id: int
    symbol: str
    trade_ref: str  # ib_exec_id / trade_id, for traceability
    trade_dt: str
    quantity_unmatched: float
    trade_price: float
    currency: str
    reason: str

    def to_dict(self) -> dict:
        """Serialise the unmatched-trade anomaly to a JSON-ready dict."""
        return {
            "account_id": self.account_id,
            "con_id": self.con_id,
            "symbol": self.symbol,
            "trade_ref": self.trade_ref,
            "trade_dt": self.trade_dt,
            "quantity_unmatched": self.quantity_unmatched,
            "trade_price": self.trade_price,
            "currency": self.currency,
            "reason": self.reason,
        }


@dataclass
class ReconstructionResult:
    """Everything the reconstruction produced.

    ``matching_rule``/``view`` are stated at the top level (and echoed on every
    :class:`ClosedPosition`) so the UI can label the whole view "FIFO,
    management view, not tax reporting".
    """

    matching_rule: str = MATCHING_RULE
    view: str = VIEW
    closed_positions: list[ClosedPosition] = field(default_factory=list)
    open_episodes: list[OpenEpisode] = field(default_factory=list)
    unmatched_trades: list[UnmatchedTrade] = field(default_factory=list)

    @property
    def unmatched_count(self) -> int:
        """Number of sells that could not be matched to a prior open buy."""
        return len(self.unmatched_trades)

    def to_dict(self) -> dict:
        """Serialise the full reconstruction (closed, open, unmatched, count) to a JSON-ready dict."""
        return {
            "matching_rule": self.matching_rule,
            "view": self.view,
            "closed_positions": [c.to_dict() for c in self.closed_positions],
            "open_episodes": [o.to_dict() for o in self.open_episodes],
            "unmatched_trades": [u.to_dict() for u in self.unmatched_trades],
            "unmatched_count": self.unmatched_count,
        }


# ─────────────────────────── internal replay state ───────────────────────────


@dataclass
class _Lot:
    """One open FIFO buy lot, native currency. Fees are a positive magnitude."""

    qty_remaining: float
    price_native: float
    fx_rate_to_base: float
    fees_native: float
    trade_dt: str
    trade_ref: str


@dataclass
class _Episode:
    """Accumulating state for the current open episode of one instrument."""

    account_id: str
    con_id: int
    symbol: str
    isin: str | None
    listing_exchange: str | None
    asset_class: str
    currency: str
    base_currency: str | None
    episode_index: int
    lots: list[_Lot] = field(default_factory=list)
    entry_dt: str = ""
    last_exit_dt: str = ""
    # Buy aggregates (gross = price*qty, no fees). Split rescales buy_qty_total
    # but leaves the gross totals unchanged, so avg prices become split-adjusted.
    buy_qty_total: float = 0.0
    buy_gross_native_total: float = 0.0
    buy_gross_base_total: float = 0.0
    buy_fees_base_total: float = 0.0
    # Sell aggregates (only the MATCHED portion is counted here).
    sell_qty_total: float = 0.0
    sell_gross_native_total: float = 0.0
    sell_gross_base_total: float = 0.0
    sell_fees_base_total: float = 0.0
    realized_pnl_base: float = 0.0

    def open_qty(self) -> float:
        return sum(l.qty_remaining for l in self.lots)  # noqa: E741  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md


# ─────────────────────────────── helpers ─────────────────────────────────────


def _to_float(v) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _fees_native(trade: dict) -> float:
    """Total round-trip-side fee magnitude: |commission| + |taxes| + |other|.

    Mirrors ``positions.py``'s ``abs(ib_commission)`` convention (IBKR stores
    costs as negatives) but extends it to taxes and other_fees as the task
    requires realized P&L net of ALL three.
    """
    fee = 0.0
    for key in ("ib_commission", "taxes", "other_fees"):
        v = _to_float(trade.get(key))
        if v is not None:
            fee += abs(v)
    return fee


def _date10(s: str | None) -> str:
    """First 10 chars (YYYY-MM-DD) of a possibly ``YYYY-MM-DD HH:MM:SS`` value."""
    return (s or "")[:10]


def _holding_days(entry_dt: str, exit_dt: str) -> int:
    a, b = _date10(entry_dt), _date10(exit_dt)
    try:
        d0 = datetime.strptime(a, "%Y-%m-%d").date()
        d1 = datetime.strptime(b, "%Y-%m-%d").date()
    except ValueError:
        return 0
    return (d1 - d0).days


def _split_factor(ca: dict, current_qty: float) -> float | None:
    """Multiplicative share-count factor for a SPLIT / reverse-split.

    Prefers an explicit ``ratio`` (2:1 forward -> 2.0; 1:2 reverse -> 0.5).
    Falls back to deriving it from ``quantity_delta`` against the currently-held
    quantity (buy 100 then +100 delta -> 200/100 = 2.0). Returns ``None`` when
    neither field yields a usable, position-changing factor (then the action is
    skipped, never treated as a trade).
    """
    ratio = _to_float(ca.get("ratio"))
    if ratio is not None and ratio > 0:
        return ratio
    qd = _to_float(ca.get("quantity_delta"))
    if qd is not None and abs(current_qty) > _EPS:
        factor = (current_qty + qd) / current_qty
        if factor > 0:
            return factor
    return None


def _consume_fifo(
    ep: _Episode,
    matched_qty: float,
    sell_price: float,
    sell_fx: float,
    sell_fees_native: float,
    sell_qty_total: float,
    trade_dt: str,
) -> None:
    """Consume ``matched_qty`` (<= open qty) FIFO; accrue realized + sell totals.

    ``sell_fees_native`` are the whole sell's fees; only the fraction attributed
    to ``matched_qty`` reduces proceeds (the unmatched remainder is an anomaly,
    not part of this episode's P&L). Buy-side fees ride on each lot and are
    prorated as lots are partially consumed.
    """
    matched_frac = matched_qty / sell_qty_total if sell_qty_total else 0.0
    sell_fees_matched_native = sell_fees_native * matched_frac
    proceeds_native = matched_qty * sell_price - sell_fees_matched_native
    proceeds_base = proceeds_native * sell_fx

    remaining = matched_qty
    consumed_cost_base = 0.0
    while remaining > _EPS and ep.lots:
        lot = ep.lots[0]
        take = min(lot.qty_remaining, remaining)
        frac = take / lot.qty_remaining if lot.qty_remaining > 0 else 0.0
        cost_native = take * lot.price_native + lot.fees_native * frac
        consumed_cost_base += cost_native * lot.fx_rate_to_base
        lot.qty_remaining -= take
        lot.fees_native -= lot.fees_native * frac
        if lot.qty_remaining <= _EPS:
            ep.lots.pop(0)
        remaining -= take

    ep.realized_pnl_base += proceeds_base - consumed_cost_base
    ep.sell_qty_total += matched_qty
    ep.sell_gross_native_total += matched_qty * sell_price
    ep.sell_gross_base_total += matched_qty * sell_price * sell_fx
    ep.sell_fees_base_total += sell_fees_matched_native * sell_fx
    ep.last_exit_dt = trade_dt


def _close_episode(ep: _Episode) -> ClosedPosition:
    """Materialize a fully-closed episode into a :class:`ClosedPosition`."""
    buy_qty = ep.buy_qty_total or 1.0  # guard; episodes always start with a buy
    sell_qty = ep.sell_qty_total or 1.0
    cost_basis_base = ep.buy_gross_base_total + ep.buy_fees_base_total
    proceeds_base = ep.sell_gross_base_total - ep.sell_fees_base_total
    return ClosedPosition(
        account_id=ep.account_id,
        con_id=ep.con_id,
        symbol=ep.symbol,
        isin=ep.isin,
        listing_exchange=ep.listing_exchange,
        asset_class=ep.asset_class,
        currency=ep.currency,
        base_currency=ep.base_currency,
        matching_rule=MATCHING_RULE,
        view=VIEW,
        episode_index=ep.episode_index,
        quantity=ep.sell_qty_total,
        entry_date=_date10(ep.entry_dt),
        entry_avg_price_native=ep.buy_gross_native_total / buy_qty,
        entry_avg_price_base=ep.buy_gross_base_total / buy_qty,
        exit_date=_date10(ep.last_exit_dt),
        exit_avg_price_native=ep.sell_gross_native_total / sell_qty,
        exit_avg_price_base=ep.sell_gross_base_total / sell_qty,
        cost_basis_base=cost_basis_base,
        proceeds_base=proceeds_base,
        fees_base=ep.buy_fees_base_total + ep.sell_fees_base_total,
        realized_pnl_base=ep.realized_pnl_base,
        holding_period_days=_holding_days(ep.entry_dt, ep.last_exit_dt),
    )


def _open_episode_view(ep: _Episode) -> OpenEpisode:
    return OpenEpisode(
        account_id=ep.account_id,
        con_id=ep.con_id,
        symbol=ep.symbol,
        isin=ep.isin,
        listing_exchange=ep.listing_exchange,
        asset_class=ep.asset_class,
        currency=ep.currency,
        base_currency=ep.base_currency,
        matching_rule=MATCHING_RULE,
        view=VIEW,
        episode_index=ep.episode_index,
        quantity_open=ep.open_qty(),
        entry_date=_date10(ep.entry_dt),
        realized_pnl_base=ep.realized_pnl_base,
    )


# ──────────────────────────── core reconstruction ────────────────────────────


def reconstruct_closed_positions(
    trades: Iterable[dict],
    corporate_actions: Iterable[dict] | None = None,
    *,
    matching_rule: str = MATCHING_RULE,
) -> ReconstructionResult:
    """Replay trades (+ corporate actions) into closed / open episodes via FIFO.

    ``trades`` rows are in the shape returned by ``ledger_store.list_trades``
    (a ``sqlite3.Row`` converted to ``dict``). ``corporate_actions`` rows follow
    the ``ledger_corporate_actions`` columns (``action_type``, ``ex_date``,
    ``ratio``, ``quantity_delta`` at minimum). Pure and side-effect-free — it
    reads its inputs and returns a :class:`ReconstructionResult`; it never
    touches a database and never mutates the ledger.

    FIFO is the only matching rule; ``matching_rule`` exists to make that
    explicit in the output, not to switch algorithms.
    """
    result = ReconstructionResult(matching_rule=matching_rule, view=VIEW)

    # Merge trades and corporate actions into one chronological event stream.
    # Sort key: (date, kind, full-timestamp, tiebreak-id) where kind places a
    # corporate action BEFORE same-day trades (a split is effective at the open,
    # ahead of that day's executions). Trades keep a stable FIFO order via
    # (trade_dt, ib_exec_id) — matching positions.py's defensive sort.
    events: list[tuple] = []
    for t in trades:
        dt = t.get("trade_dt") or ""
        events.append((_date10(dt), 1, dt, str(t.get("ib_exec_id") or t.get("trade_id") or ""), "trade", t))
    for ca in corporate_actions or []:
        ex = ca.get("ex_date") or ""
        events.append((_date10(ex), 0, ex, "", "ca", ca))
    events.sort(key=lambda e: (e[0], e[1], e[2], e[3]))

    current: dict[tuple[str, int], _Episode] = {}
    episode_counter: dict[tuple[str, int], int] = {}

    for _d, _k, _ts, _id, kind, row in events:
        account_id = row.get("account_id") or ""
        con_id_raw = row.get("con_id")
        if con_id_raw is None:
            continue  # con_id is NOT NULL in schema; skip defensively if absent
        con_id = int(con_id_raw)
        key = (account_id, con_id)

        if kind == "ca":
            _apply_corporate_action(row, current.get(key))
            continue

        qty = _to_float(row.get("quantity_signed"))
        price = _to_float(row.get("trade_price"))
        if qty is None or price is None or abs(qty) <= _EPS:
            continue  # a zero / malformed row is a no-op, not a trade
        fx = _to_float(row.get("fx_rate_to_base"))
        if fx is None:
            fx = 1.0
        fees = _fees_native(row)
        trade_dt = row.get("trade_dt") or ""
        ref = str(row.get("ib_exec_id") or row.get("trade_id") or "")

        if qty > 0:
            _apply_buy(current, episode_counter, key, row, qty, price, fx, fees, trade_dt, ref)
        else:
            _apply_sell(result, current, key, row, -qty, price, fx, fees, trade_dt, ref)

    # Whatever is still open becomes an OpenEpisode (carries partial realized).
    for ep in current.values():
        if ep.open_qty() > _EPS:
            result.open_episodes.append(_open_episode_view(ep))

    return result


def _apply_corporate_action(ca: dict, ep: _Episode | None) -> None:
    """Rescale the open-lot queue for a SPLIT; skip anything else.

    Cost basis is preserved: quantity scales by ``factor`` and price by
    ``1/factor``. Buy quantity aggregate scales too so the reported entry avg
    price is stated in post-split terms. A split is NEVER emitted as a trade,
    never accrues realized P&L, never closes or opens an episode.
    """
    if ep is None or not ep.lots:
        return  # nothing held -> nothing to split
    action_type = (ca.get("action_type") or "").upper()
    if action_type != "SPLIT":
        return  # dividends / name changes / etc. do not change share count here
    factor = _split_factor(ca, ep.open_qty())
    if factor is None or factor <= 0 or abs(factor - 1.0) <= _EPS:
        return
    for lot in ep.lots:
        lot.qty_remaining *= factor
        lot.price_native /= factor
    ep.buy_qty_total *= factor  # gross totals unchanged -> avg price /= factor


def _apply_buy(
    current: dict,
    episode_counter: dict,
    key: tuple,
    row: dict,
    qty: float,
    price: float,
    fx: float,
    fees: float,
    trade_dt: str,
    ref: str,
) -> None:
    ep = current.get(key)
    if ep is None:
        # Quantity was flat (or this instrument is new) -> a NEW episode begins.
        # This is what keeps a re-entry after a full exit a SEPARATE record.
        episode_counter[key] = episode_counter.get(key, 0) + 1
        ep = _Episode(
            account_id=row.get("account_id") or "",
            con_id=int(row["con_id"]),
            symbol=row.get("symbol") or "",
            isin=row.get("isin"),
            listing_exchange=row.get("listing_exchange"),
            asset_class=row.get("asset_class") or "",
            currency=row.get("currency") or "",
            base_currency=row.get("base_currency"),
            episode_index=episode_counter[key],
        )
        current[key] = ep
    # Refresh display attributes from the latest row (symbol renames, etc.).
    ep.symbol = row.get("symbol") or ep.symbol
    ep.isin = row.get("isin") or ep.isin
    ep.listing_exchange = row.get("listing_exchange") or ep.listing_exchange
    ep.base_currency = row.get("base_currency") or ep.base_currency

    ep.lots.append(
        _Lot(
            qty_remaining=qty,
            price_native=price,
            fx_rate_to_base=fx,
            fees_native=fees,
            trade_dt=trade_dt,
            trade_ref=ref,
        )
    )
    if not ep.entry_dt:
        ep.entry_dt = trade_dt
    ep.buy_qty_total += qty
    ep.buy_gross_native_total += qty * price
    ep.buy_gross_base_total += qty * price * fx
    ep.buy_fees_base_total += fees * fx


def _apply_sell(
    result: ReconstructionResult,
    current: dict,
    key: tuple,
    row: dict,
    sell_qty: float,
    price: float,
    fx: float,
    fees: float,
    trade_dt: str,
    ref: str,
) -> None:
    ep = current.get(key)
    open_qty = ep.open_qty() if ep is not None else 0.0
    matched = min(sell_qty, open_qty)
    unmatched = sell_qty - matched

    if matched > _EPS and ep is not None:
        _consume_fifo(ep, matched, price, fx, fees, sell_qty, trade_dt)
        if ep.open_qty() <= _EPS:
            # FULL EXIT: emit the closed round-trip and clear the slot so the
            # next buy opens a fresh episode.
            result.closed_positions.append(_close_episode(ep))
            del current[key]

    if unmatched > _EPS:
        # A sell (or its residual) with no open long to match — reported, never
        # dropped. reason distinguishes "nothing open at all" from an oversell.
        reason = "sell_without_prior_buy" if matched <= _EPS else "oversell_residual"
        result.unmatched_trades.append(
            UnmatchedTrade(
                account_id=row.get("account_id") or "",
                con_id=int(row["con_id"]),
                symbol=row.get("symbol") or "",
                trade_ref=ref,
                trade_dt=trade_dt,
                quantity_unmatched=unmatched,
                trade_price=price,
                currency=row.get("currency") or "",
                reason=reason,
            )
        )


# ──────────────────────── "how's it doing since you sold" ─────────────────────


def enrich_since_exit(
    result: ReconstructionResult,
    *,
    price_fetcher: PriceFetcher | None = None,
    ticker_mapper: TickerMapper | None = None,
) -> ReconstructionResult:
    """Populate each closed position's ``since_exit`` block, in place.

    Compares the episode's exit price to the instrument's CURRENT price using
    the EXISTING price cache/fetch in ``web.backend.portfolio`` — injected here
    for testability and lazily imported by default so this module carries no
    import-time dependency on the web layer (and no circular import).

    ``price_fetcher`` mirrors ``fetch_price_history(analyst_ticker, from_date,
    isin)``; ``ticker_mapper`` mirrors ``map_analyst_ticker(symbol,
    listing_exchange)``. Web-safe: any failure leaves ``since_exit`` as ``None``.
    """
    if price_fetcher is None or ticker_mapper is None:
        # Lazy import keeps tradingagents.cycle free of a web.backend dependency
        # until enrichment is actually requested with the defaults.
        from web.backend.portfolio import fetch_price_history, map_analyst_ticker

        price_fetcher = price_fetcher or fetch_price_history
        ticker_mapper = ticker_mapper or map_analyst_ticker

    for cp in result.closed_positions:
        try:
            analyst_ticker, ticker_unverified = ticker_mapper(cp.symbol, cp.listing_exchange)
            points = price_fetcher(analyst_ticker, cp.exit_date, cp.isin) or []
            if not points:
                continue
            latest = points[-1]
            current_price = _to_float(latest.get("close"))
            if current_price is None:
                continue
            exit_price = cp.exit_avg_price_native
            pct_change = (
                (current_price - exit_price) / exit_price * 100.0
                if exit_price
                else None
            )
            cp.since_exit = {
                "analyst_ticker": analyst_ticker,
                "ticker_unverified": ticker_unverified,
                "as_of": latest.get("date"),
                "exit_price": exit_price,
                "current_price": current_price,
                "pct_change": pct_change,
            }
        except Exception as exc:  # noqa: BLE001 — web-safe: degrade, never raise
            logger.warning("since-exit enrichment failed for %s: %s", cp.symbol, exc)
            cp.since_exit = None
    return result


# ─────────────────────────── DB convenience reader ───────────────────────────


def _read_corporate_actions(conn: sqlite3.Connection, account_id: str) -> list[dict]:
    """Read-only fetch of corporate actions for an account (oldest first)."""
    rows = conn.execute(
        "SELECT account_id, con_id, symbol, isin, action_type, ex_date, "
        "ratio, quantity_delta, cash_delta "
        "FROM ledger_corporate_actions WHERE account_id = ? "
        "ORDER BY ex_date ASC",
        (account_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def reconstruct_from_ledger(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    enrich: bool = False,
) -> ReconstructionResult:
    """Read trades + corporate actions from the ledger and reconstruct.

    READ-ONLY: issues only SELECTs (via ``ledger_store.list_trades`` and a local
    corporate-actions query); it never writes to or mutates ``ledger_trades``
    (append-only) or any other table. When ``enrich`` is True, the "since exit"
    comparison is layered on using the default (web) price fetch.
    """
    from tradingagents.storage import ledger_store

    trades = ledger_store.list_trades(conn, account_id=account_id)
    corporate_actions = _read_corporate_actions(conn, account_id)
    result = reconstruct_closed_positions(trades, corporate_actions)
    if enrich:
        enrich_since_exit(result)
    return result
