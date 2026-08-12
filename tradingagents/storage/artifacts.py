"""Report artifact store — local FS vs S3 upload.

Worker writes card.json + state log to a local working dir (cloud Fargate
uses ``/tmp``), then this module mirrors them to S3. ``reports_dir`` in the
analyses table becomes either an absolute filesystem path (local mode) or
``s3://bucket/runs/{run_id}/`` (cloud mode).

The reports router uses ``presign_artifact`` to hand the frontend a
short-lived URL when the artifact lives on S3.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from tradingagents.dataflows.utils import safe_ticker_component


@dataclass(frozen=True)
class RunArtifactPaths:
    """Canonical local artifact layout owned by one analysis run."""

    root: Path
    state_log: Path
    reports: Path
    message_log: Path


def run_artifact_paths(
    results_dir: str | Path,
    *,
    ticker: str,
    trade_date: str,
    run_id: str,
) -> RunArtifactPaths:
    """Return the run-scoped local paths shared by CLI and web."""
    root = (
        Path(results_dir).expanduser()
        / safe_ticker_component(ticker)
        / trade_date
        / "runs"
        / safe_ticker_component(run_id, max_len=160)
    )
    return RunArtifactPaths(
        root=root,
        state_log=root / "state.json",
        reports=root / "reports",
        message_log=root / "message_tool.log",
    )

def is_cloud_mode() -> bool:
    """Return ``True`` when ``TRADINGAGENTS_STORAGE`` selects the cloud (S3/DynamoDB) backend."""
    return os.environ.get("TRADINGAGENTS_STORAGE", "local").lower() == "cloud"


def _bucket() -> str:
    name = os.environ.get("TRADINGAGENTS_S3_BUCKET")
    if not name:
        raise RuntimeError(
            "TRADINGAGENTS_S3_BUCKET env var required for cloud artifact uploads"
        )
    return name


def upload_run_directory(
    local_dir: Path, run_id: str, key_prefix: str = ""
) -> str | None:
    """Upload everything under ``local_dir`` to
    ``s3://bucket/runs/{run_id}/{key_prefix}``.

    Returns the resulting ``s3://`` URI, or ``None`` if not in cloud mode (no-op).
    """
    if not is_cloud_mode():
        return None
    if not local_dir.exists():
        return None

    import boto3
    s3 = boto3.client("s3")
    bucket = _bucket()
    prefix = f"runs/{run_id}/{key_prefix}"

    for f in local_dir.rglob("*"):
        if not f.is_file():
            continue
        key = prefix + str(f.relative_to(local_dir)).replace(os.sep, "/")
        s3.upload_file(str(f), bucket, key)

    return f"s3://{bucket}/{prefix}"


def upload_file(local_path: Path, run_id: str, key_suffix: str) -> str | None:
    """Upload a single file under ``runs/{run_id}/{key_suffix}``."""
    if not is_cloud_mode():
        return None
    if not local_path.exists():
        return None

    import boto3
    s3 = boto3.client("s3")
    bucket = _bucket()
    key = f"runs/{run_id}/{key_suffix}"
    s3.upload_file(str(local_path), bucket, key)
    return f"s3://{bucket}/{key}"


def presign_artifact(s3_uri: str, expires_seconds: int = 600) -> str:
    """Issue a presigned GET URL for an ``s3://bucket/key`` URI."""
    if not s3_uri.startswith("s3://"):
        raise ValueError(f"not an s3 URI: {s3_uri!r}")
    rest = s3_uri[len("s3://"):]
    bucket, _, key = rest.partition("/")
    if not key:
        raise ValueError(f"s3 URI missing key: {s3_uri!r}")

    import boto3
    s3 = boto3.client("s3")
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expires_seconds,
    )


def working_root() -> Path:
    """Where the worker should land files before upload.

    Local mode: the configured ``results_dir`` (caller passes Path directly).
    Cloud mode: ``/tmp/tradingagents`` (Fargate ephemeral). Caller still
    composes ticker/date subpaths.
    """
    if is_cloud_mode():
        root = Path("/tmp/tradingagents")
        root.mkdir(parents=True, exist_ok=True)
        return root
    return Path.home() / ".tradingagents"
