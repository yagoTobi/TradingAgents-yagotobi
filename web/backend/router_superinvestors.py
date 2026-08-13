from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from tradingagents.storage import ledger_store, news_store
from tradingagents.storage.artifacts import is_cloud_mode
from tradingagents.storage.news_store import RefreshInProgressError

from .digest_models import (
    DigestRefreshCreatedResponse,
    LocalOnlyUnavailable,
    SuperinvestorActivityItem,
    SuperinvestorManagerItem,
    SuperinvestorOpportunity,
    SuperinvestorOverviewResponse,
    SuperinvestorStats,
)
from .router_digest import (
    DIGEST_REFRESH_STALE_AFTER,
    SUPERINVESTOR_REFRESH_SOURCES,
    DigestRefreshRunner,
    _run_blocking,
    reap_stale_jobs,
)

router = APIRouter()

SUPERINVESTOR_LAG_NOTE = (
    "Signals come from quarterly SEC 13F filings and Dataroma filing updates. "
    "They are research leads, not current-position or trade recommendations."
)


def _portfolio_symbols() -> tuple[set[str], set[str]]:
    try:
        with ledger_store.open_db() as conn:
            owned_rows = conn.execute(
                """
                SELECT DISTINCT upper(symbol) AS symbol
                FROM positions_snapshot p
                WHERE symbol IS NOT NULL
                  AND as_of_date = (
                    SELECT MAX(p2.as_of_date)
                    FROM positions_snapshot p2
                    WHERE p2.account_id = p.account_id
                  )
                """
            ).fetchall()
            watch_rows = ledger_store.list_watchlist(conn)
    except Exception:
        return set(), set()
    owned = {row["symbol"] for row in owned_rows if row["symbol"]}
    watched = {
        str(row["symbol"]).upper()
        for row in watch_rows
        if row.get("symbol")
    }
    return owned, watched


def _recency_points(value: str | None) -> int:
    if not value:
        return 0
    try:
        published = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
    except ValueError:
        return 0
    age_days = (datetime.now(timezone.utc) - published.astimezone(timezone.utc)).days
    if age_days <= 60:
        return 10
    if age_days <= 180:
        return 5
    return 0


def _build_overview() -> SuperinvestorOverviewResponse:
    with news_store.open_db() as conn:
        activity_rows = news_store.list_dataroma_activity(conn, limit=500)
        manager_rows = news_store.list_dataroma_managers(conn)
        holding_rows = news_store.list_sec13f_holdings(conn)

    owned, watched = _portfolio_symbols()
    priorities = {row["manager_code"]: int(row["priority"]) for row in manager_rows}
    evidence: dict[str, dict[str, Any]] = {}

    def signal(symbol: str) -> dict[str, Any]:
        normalized = symbol.upper()
        return evidence.setdefault(
            normalized,
            {
                "symbol": normalized,
                "company_name": None,
                "managers": set(),
                "actions": defaultdict(int),
                "action_managers": defaultdict(set),
                "latest_at": None,
                "filing_quarter": None,
                "sec_managers": set(),
            },
        )

    for row in activity_rows:
        for action, symbols in row["actions"].items():
            if action not in {"bought", "added"}:
                continue
            for symbol in symbols:
                item = signal(symbol)
                item["managers"].add(row["manager_code"])
                if row["manager_code"] not in item["action_managers"][action]:
                    item["action_managers"][action].add(row["manager_code"])
                    item["actions"][action] += 1
                if not item["latest_at"] or (row.get("published_at") or "") > item["latest_at"]:
                    item["latest_at"] = row.get("published_at")
                    item["filing_quarter"] = row.get("filing_quarter")

    by_manager: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in holding_rows:
        by_manager[row["manager_code"]].append(row)
    for manager_code, rows in by_manager.items():
        quarters = sorted({row["filing_quarter"] for row in rows}, reverse=True)
        if not quarters:
            continue
        current_quarter = quarters[0]
        previous_quarter = quarters[1] if len(quarters) > 1 else None
        previous = {
            row["cusip"]: row
            for row in rows
            if previous_quarter and row["filing_quarter"] == previous_quarter
        }
        for row in rows:
            if row["filing_quarter"] != current_quarter or not row.get("ticker"):
                continue
            prior = previous.get(row["cusip"])
            current_shares = row.get("shares")
            prior_shares = prior.get("shares") if prior else None
            is_new = prior is None
            is_added = (
                prior is not None
                and current_shares is not None
                and prior_shares is not None
                and current_shares > prior_shares
            )
            if not is_new and not is_added:
                continue
            item = signal(row["ticker"])
            item["company_name"] = row.get("company_name")
            item["managers"].add(manager_code)
            item["sec_managers"].add(manager_code)
            action = "bought" if is_new else "added"
            if manager_code not in item["action_managers"][action]:
                item["action_managers"][action].add(manager_code)
                item["actions"][action] += 1
            item["filing_quarter"] = current_quarter

    opportunities: list[SuperinvestorOpportunity] = []
    for item in evidence.values():
        managers = sorted(item["managers"])
        actions = dict(item["actions"])
        sec_manager_count = len(item["sec_managers"])
        symbol = item["symbol"]
        is_owned = symbol in owned
        is_watched = symbol in watched
        score = actions.get("bought", 0) * 30 + actions.get("added", 0) * 18
        score += min(max(len(managers) - 1, 0) * 12, 24)
        score += min(sec_manager_count * 8, 16)
        score += _recency_points(item["latest_at"])
        score += min(sum(priorities.get(code, 50) for code in managers) // 50, 10)
        if is_watched:
            score += 8
        if is_owned:
            score += 5

        rationale = []
        if actions.get("bought"):
            rationale.append(f"{actions['bought']} new-buy signal(s)")
        if actions.get("added"):
            rationale.append(f"{actions['added']} add signal(s)")
        if len(managers) > 1:
            rationale.append(f"{len(managers)} managers agree")
        if sec_manager_count:
            rationale.append(f"SEC holdings confirm {sec_manager_count} manager(s)")
        if is_owned:
            rationale.append("Already owned")
        elif is_watched:
            rationale.append("On watchlist")
        opportunities.append(
            SuperinvestorOpportunity(
                symbol=symbol,
                company_name=item["company_name"],
                score=min(score, 100),
                manager_count=len(managers),
                managers=managers,
                action_counts=actions,
                latest_at=item["latest_at"],
                filing_quarter=item["filing_quarter"],
                owned=is_owned,
                watchlisted=is_watched,
                sec_manager_count=sec_manager_count,
                rationale=rationale,
            )
        )
    opportunities.sort(
        key=lambda row: (row.score, row.manager_count, row.latest_at or ""),
        reverse=True,
    )

    activity = [
        SuperinvestorActivityItem(
            guid=row["guid"],
            manager_code=row["manager_code"],
            manager_name=row["manager_name"],
            filing_quarter=row.get("filing_quarter"),
            published_at=row.get("published_at"),
            source_url=row.get("source_url"),
            actions=row["actions"],
        )
        for row in activity_rows[:100]
    ]
    last_activity: dict[str, tuple[str | None, str | None]] = {}
    for row in activity_rows:
        last_activity.setdefault(
            row["manager_code"],
            (row.get("published_at"), row.get("filing_quarter")),
        )
    managers = [
        SuperinvestorManagerItem(
            manager_code=row["manager_code"],
            display_name=row["display_name"],
            cik_configured=bool(row.get("sec_cik")),
            enabled=bool(row["enabled"]),
            priority=int(row["priority"]),
            source_url=row.get("source_url"),
            last_activity_at=last_activity.get(row["manager_code"], (None, None))[0],
            latest_quarter=last_activity.get(row["manager_code"], (None, None))[1],
        )
        for row in manager_rows
    ]
    portfolio_signals = [
        row for row in opportunities if row.owned or row.watchlisted
    ]
    latest_quarter = max(
        (row.filing_quarter for row in opportunities if row.filing_quarter),
        default=None,
    )
    return SuperinvestorOverviewResponse(
        opportunities=opportunities,
        portfolio_signals=portfolio_signals,
        recent_activity=activity,
        managers=managers,
        stats=SuperinvestorStats(
            candidate_count=sum(1 for row in opportunities if not row.owned),
            portfolio_signal_count=len(portfolio_signals),
            active_manager_count=sum(1 for row in managers if row.enabled),
            latest_quarter=latest_quarter,
            sec_manager_count=sum(1 for row in managers if row.cik_configured),
        ),
        lag_note=SUPERINVESTOR_LAG_NOTE,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


@router.get(
    "/superinvestors/overview",
    response_model=SuperinvestorOverviewResponse | LocalOnlyUnavailable,
)
async def get_superinvestor_overview(
    request: Request,
) -> SuperinvestorOverviewResponse | LocalOnlyUnavailable:
    if is_cloud_mode():
        return LocalOnlyUnavailable()
    return await _run_blocking(request, _build_overview)


@router.post(
    "/superinvestors/refresh",
    response_model=DigestRefreshCreatedResponse | LocalOnlyUnavailable,
)
async def create_superinvestor_refresh(
    request: Request,
) -> DigestRefreshCreatedResponse | LocalOnlyUnavailable:
    if is_cloud_mode():
        return LocalOnlyUnavailable()
    with news_store.open_db() as conn:
        reap_stale_jobs(
            conn,
            now=datetime.now(timezone.utc),
            stale_after=DIGEST_REFRESH_STALE_AFTER,
        )
        try:
            job_id = news_store.create_refresh_job(
                conn,
                list(SUPERINVESTOR_REFRESH_SOURCES),
                pipeline="superinvestors",
            )
        except RefreshInProgressError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    executor = getattr(request.app.state, "digest_executor", None)
    if executor is None:
        from .main import _digest_executor as default_executor

        executor = default_executor
    executor.submit(DigestRefreshRunner(job_id).run)
    return DigestRefreshCreatedResponse(job_id=job_id, status="queued")
