"""IBKR Flex Web Service HTTP client.

Two-step protocol per IBKR's spec:
1. ``SendRequest``  → server returns a ``ReferenceCode`` and ``Status=Success``.
2. ``GetStatement`` (with the ReferenceCode) → server returns the statement
   XML. May respond with ``Status=Warn`` and an instruction to retry; we poll
   with backoff until success or timeout.

Token + queryId go in URL query params over HTTPS. Token is logged redacted.
Raw XML is persisted to disk for audit/replay before parsing.
"""

from __future__ import annotations

import hashlib
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

import requests

logger = logging.getLogger(__name__)


SEND_REQUEST_URL = "https://gdcdyn.interactivebrokers.com/Universal/servlet/FlexStatementService.SendRequest"
GET_STATEMENT_URL = "https://gdcdyn.interactivebrokers.com/Universal/servlet/FlexStatementService.GetStatement"
DEFAULT_VERSION = "3"
DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_POLL_INTERVAL_SECONDS = 5
DEFAULT_MAX_POLL_ATTEMPTS = 12  # ~1 minute


class FlexError(Exception):
    """Raised when IBKR returns a non-recoverable error."""


class FlexTokenMissing(FlexError):
    pass


class FlexStatementNotReady(FlexError):
    """Server says retry. Caller may poll again."""


@dataclass
class FlexFetchResult:
    run_id: str
    query_id: int
    pulled_at: float
    xml_path: str
    xml_sha256: str
    xml_bytes: bytes


def _redact(token: str) -> str:
    if not token or len(token) < 8:
        return "***"
    return f"{token[:4]}…{token[-4:]}"


def _xml_dir() -> Path:
    override = os.environ.get("TRADINGAGENTS_LEDGER_XML_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".tradingagents" / "ledger" / "flex_xml"


def _send_request(token: str, query_id: int, version: str = DEFAULT_VERSION) -> str:
    """Step 1: ask IBKR to prepare the statement. Returns ReferenceCode."""
    params = {"t": token, "q": str(query_id), "v": version}
    logger.info("Flex SendRequest token=%s query_id=%s", _redact(token), query_id)
    try:
        resp = requests.get(
            SEND_REQUEST_URL,
            params=params,
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        # requests' exception string can include the prepared URL and therefore
        # the Flex token. Keep the original only as a chained exception.
        raise FlexError("Flex SendRequest network request failed") from exc
    root = ET.fromstring(resp.content)
    status = (root.findtext("Status") or "").strip()
    if status != "Success":
        code = (root.findtext("ErrorCode") or "").strip()
        msg = (root.findtext("ErrorMessage") or "").strip()
        raise FlexError(f"SendRequest failed: status={status} code={code} message={msg}")
    ref = (root.findtext("ReferenceCode") or "").strip()
    if not ref:
        raise FlexError("SendRequest response missing ReferenceCode")
    return ref


def _get_statement(token: str, reference_code: str, version: str = DEFAULT_VERSION) -> bytes:
    """Step 2: fetch the prepared statement. Raises FlexStatementNotReady on retry hint."""
    params = {"t": token, "q": reference_code, "v": version}
    try:
        resp = requests.get(
            GET_STATEMENT_URL,
            params=params,
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise FlexError("Flex GetStatement network request failed") from exc
    body = resp.content

    # IBKR returns a tiny FlexStatementResponse XML on warn/error, and the
    # actual statement (FlexQueryResponse) on success. Distinguish by root tag.
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise FlexError(f"GetStatement returned non-XML body: {e}") from e

    if root.tag == "FlexStatementResponse":
        status = (root.findtext("Status") or "").strip()
        code = (root.findtext("ErrorCode") or "").strip()
        msg = (root.findtext("ErrorMessage") or "").strip()
        if status == "Warn" and code == "1019":
            # 1019 = "Statement generation in progress. Try again shortly."
            raise FlexStatementNotReady(msg or "Statement not ready")
        raise FlexError(f"GetStatement failed: status={status} code={code} message={msg}")
    return body


def fetch_xml(
    *,
    token: str,
    query_id: int,
    poll_interval_seconds: float = DEFAULT_POLL_INTERVAL_SECONDS,
    max_poll_attempts: int = DEFAULT_MAX_POLL_ATTEMPTS,
    version: str = DEFAULT_VERSION,
    xml_dir: Path | None = None,
) -> FlexFetchResult:
    """End-to-end Flex pull: SendRequest -> poll GetStatement -> persist XML.

    Persists the raw XML to ``xml_dir/{run_id}.xml`` and returns the path
    plus sha256 alongside the in-memory bytes for parsing.
    """
    if not token:
        raise FlexTokenMissing("IBKR_FLEX_TOKEN is empty")

    started_at = time.time()
    reference_code = _send_request(token, query_id, version=version)

    last_err: Exception | None = None
    xml_bytes: bytes | None = None
    for attempt in range(1, max_poll_attempts + 1):
        try:
            xml_bytes = _get_statement(token, reference_code, version=version)
            break
        except FlexStatementNotReady as e:
            last_err = e
            logger.info(
                "Flex statement not ready (attempt %d/%d): %s",
                attempt, max_poll_attempts, e,
            )
            time.sleep(poll_interval_seconds)
    if xml_bytes is None:
        raise FlexError(f"Statement not ready after {max_poll_attempts} attempts: {last_err}")

    sha = hashlib.sha256(xml_bytes).hexdigest()
    run_id = f"flex_{query_id}_{int(started_at)}_{sha[:8]}"

    xml_dir = xml_dir or _xml_dir()
    xml_dir.mkdir(parents=True, exist_ok=True)
    xml_path = xml_dir / f"{run_id}.xml"
    xml_path.write_bytes(xml_bytes)

    return FlexFetchResult(
        run_id=run_id,
        query_id=query_id,
        pulled_at=started_at,
        xml_path=str(xml_path),
        xml_sha256=sha,
        xml_bytes=xml_bytes,
    )
