"""Pure parsing helpers shared between the store, backfill, and evaluator.

All functions take strings and return primitives. No I/O. No SQL. Tested in
isolation.
"""

from __future__ import annotations

import re
from typing import Optional, Tuple

from tradingagents.agents.utils.rating import parse_rating, RATINGS_5_TIER


# 5-tier rating → uppercase bucket used for indexed filtering in the DB.
_BUCKET_BY_RATING = {r: r.upper() for r in RATINGS_5_TIER}


def rating_to_bucket(rating: Optional[str]) -> Optional[str]:
    """Map a Title-cased 5-tier rating ('Overweight') to its bucket ('OVERWEIGHT')."""
    if not rating:
        return None
    return _BUCKET_BY_RATING.get(rating.capitalize())


def extract_decision(final_decision_text: str) -> Tuple[Optional[str], Optional[str]]:
    """Return ``(rating_raw, decision_bucket)`` extracted from the PM markdown.

    ``rating_raw`` is the verbatim word as the agent wrote it (preserves
    capitalization for display). ``decision_bucket`` is the upper-case bucket
    used in indexed queries.
    """
    if not final_decision_text:
        return None, None
    rating = parse_rating(final_decision_text, default=None)  # type: ignore[arg-type]
    if rating is None:
        return None, None
    return rating, rating_to_bucket(rating)


_PRICE_TARGET_RE = re.compile(
    r"\*\*Price Target\*\*\s*[:\-]\s*\$?([0-9]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)


def parse_price_target(text: str) -> Optional[float]:
    """Pull a numeric price target from PM markdown like ``**Price Target**: 61.0``."""
    if not text:
        return None
    m = _PRICE_TARGET_RE.search(text)
    if not m:
        return None
    try:
        return float(m.group(1))
    except (TypeError, ValueError):
        return None


_HORIZON_LABEL_RE = re.compile(
    r"\*\*Time Horizon\*\*\s*[:\-]\s*([^\n]+)", re.IGNORECASE
)
# Multilingual unit vocabulary — output_language varies (English / Spanish / etc).
# Maps each surface form to a canonical unit name.
_UNIT_ALIASES = {
    "day": "day", "days": "day", "día": "day", "días": "day", "dia": "day", "dias": "day",
    "week": "week", "weeks": "week", "semana": "week", "semanas": "week",
    "month": "month", "months": "month", "mes": "month", "meses": "month",
    "year": "year", "years": "year", "año": "year", "años": "year", "ano": "year", "anos": "year",
}
_UNIT_PATTERN = "|".join(sorted(_UNIT_ALIASES.keys(), key=len, reverse=True))

# Range like "12-36 months" / "6 to 12 months" / "1–3 years" / "12-24 meses"
_HORIZON_RANGE_RE = re.compile(
    rf"(\d+)\s*(?:[-–]+|to|a)\s*(\d+)\s*({_UNIT_PATTERN})\b",
    re.IGNORECASE,
)
# Single point like "30 days" / "12 months" / "12 meses"
_HORIZON_POINT_RE = re.compile(
    rf"(\d+)\s*({_UNIT_PATTERN})\b",
    re.IGNORECASE,
)

_UNIT_TO_DAYS = {
    "day": 1,
    "week": 7,
    "month": 30,
    "year": 365,
}


def parse_horizon(text: str) -> Tuple[Optional[int], Optional[int], Optional[str]]:
    """Return ``(min_days, max_days, raw_phrase)`` parsed from a PM block.

    Recognises ``**Time Horizon**: 12-36 months`` and similar. Falls back to
    scanning the whole text for the first range/point expression. Returns
    ``(None, None, None)`` if nothing parseable is present.
    """
    if not text:
        return None, None, None

    raw_phrase: Optional[str] = None
    label_match = _HORIZON_LABEL_RE.search(text)
    search_space = text
    if label_match:
        raw_phrase = label_match.group(1).strip()
        search_space = raw_phrase

    range_match = _HORIZON_RANGE_RE.search(search_space)
    if range_match:
        lo, hi, unit = range_match.groups()
        canonical = _UNIT_ALIASES[unit.lower()]
        unit_days = _UNIT_TO_DAYS[canonical]
        return int(lo) * unit_days, int(hi) * unit_days, raw_phrase or range_match.group(0)

    point_match = _HORIZON_POINT_RE.search(search_space)
    if point_match:
        n, unit = point_match.groups()
        canonical = _UNIT_ALIASES[unit.lower()]
        unit_days = _UNIT_TO_DAYS[canonical]
        days = int(n) * unit_days
        return days, days, raw_phrase or point_match.group(0)

    return None, None, raw_phrase
