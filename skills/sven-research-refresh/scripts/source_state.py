#!/usr/bin/env python3
"""Deterministic private source ledger for the Sven refresh skill.

This script performs no AI analysis and never edits website data. It only:
1. discovers supported private source files by SHA-256; and
2. marks hashes complete after the skill has validated the website diff.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SUPPORTED_SUFFIXES = {".pdf", ".xlsx"}
LEDGER_VERSION = 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[3],
        help="TradingAgents repository root.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("scan", help="Discover files and print pending ledger entries as JSON.")
    complete = subparsers.add_parser(
        "complete",
        help="Mark one or more hashes complete after the website update validates.",
    )
    complete.add_argument("--run-id", required=True)
    complete.add_argument("--sha", action="append", required=True, dest="hashes")
    complete.add_argument("--changed-file", action="append", default=[])
    args = parser.parse_args()

    repo_root = args.repo_root.expanduser().resolve()
    inbox = repo_root / "sven_research_platform" / "private" / "inbox"
    ledger_path = repo_root / "sven_research_platform" / "private" / "state" / "source-ledger.json"
    inbox.mkdir(parents=True, exist_ok=True)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger = load_ledger(ledger_path)

    if args.command == "scan":
        payload = scan_sources(repo_root, inbox, ledger)
        write_ledger(ledger_path, ledger)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    payload = complete_sources(
        ledger,
        hashes=args.hashes,
        run_id=args.run_id,
        changed_files=args.changed_file,
    )
    write_ledger(ledger_path, ledger)
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def load_ledger(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schemaVersion": LEDGER_VERSION, "documents": {}}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(payload, dict)
        or payload.get("schemaVersion") != LEDGER_VERSION
        or not isinstance(payload.get("documents"), dict)
    ):
        raise ValueError(f"Invalid Sven source ledger: {path}")
    return payload


def scan_sources(repo_root: Path, inbox: Path, ledger: dict[str, Any]) -> dict[str, Any]:
    documents = ledger["documents"]
    discovered_by_hash: dict[str, dict[str, Any]] = {}
    seen_hashes: set[str] = set()
    for path in sorted(inbox.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        content_hash = sha256(path)
        seen_hashes.add(content_hash)
        relative_path = str(path.relative_to(repo_root))
        record = documents.get(content_hash)
        if record is None:
            record = {
                "sha256": content_hash,
                "filename": path.name,
                "relativePath": relative_path,
                "sizeBytes": path.stat().st_size,
                "modifiedAt": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
                "firstSeenAt": datetime.now(UTC).isoformat(),
                "status": "pending",
                "completedAt": None,
                "runId": None,
                "changedFiles": [],
            }
            documents[content_hash] = record
        else:
            record["filename"] = path.name
            record["relativePath"] = relative_path
            record["sizeBytes"] = path.stat().st_size
            record["modifiedAt"] = datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()
        discovered_by_hash[content_hash] = record

    discovered = list(discovered_by_hash.values())
    pending = [record for record in discovered if record["status"] != "complete"]
    missing = [
        record
        for content_hash, record in documents.items()
        if content_hash not in seen_hashes and record["status"] != "complete"
    ]
    return {
        "inbox": str(inbox),
        "ledger": str(
            repo_root / "sven_research_platform" / "private" / "state" / "source-ledger.json"
        ),
        "discoveredCount": len(discovered),
        "pendingCount": len(pending),
        "pending": pending,
        "missingPending": missing,
    }


def complete_sources(
    ledger: dict[str, Any],
    *,
    hashes: list[str],
    run_id: str,
    changed_files: list[str],
) -> dict[str, Any]:
    documents = ledger["documents"]
    unknown = [content_hash for content_hash in hashes if content_hash not in documents]
    if unknown:
        raise ValueError(f"Cannot complete unknown source hashes: {', '.join(unknown)}")
    completed_at = datetime.now(UTC).isoformat()
    completed: list[dict[str, Any]] = []
    for content_hash in dict.fromkeys(hashes):
        record = documents[content_hash]
        record["status"] = "complete"
        record["completedAt"] = completed_at
        record["runId"] = run_id
        record["changedFiles"] = sorted(set(changed_files))
        completed.append(record)
    return {"runId": run_id, "completedCount": len(completed), "completed": completed}


def write_ledger(path: Path, ledger: dict[str, Any]) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(ledger, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
