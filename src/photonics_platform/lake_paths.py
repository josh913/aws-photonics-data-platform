"""S3 and local path conventions for the optical-test data lake.

D-005: raw JSONL, curated Parquet, and quarantine objects share one layout so
replays land on the same prefixes and stay idempotent.
"""

from __future__ import annotations

from datetime import date, datetime

try:
    from datetime import UTC
except ImportError:  # Glue Python Shell 3.9 (D-009)
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017

RAW_PREFIX = "raw/optical_tests"
CURATED_PREFIX = "curated/optical_tests"
QUARANTINE_PREFIX = "quarantine/optical_tests"


def utc_today() -> date:
    return datetime.now(UTC).date()


def raw_run_key(
    *,
    ingest_date: date | str,
    wafer_lot: str,
    run_ts: str,
    short_id: str,
) -> str:
    """Return the raw JSONL object key for one generator run.

    Convention:
    raw/optical_tests/ingest_date=YYYY-MM-DD/wafer_lot=LOT-XXX/run_<utc_ts>_<short_id>.jsonl
    """
    ingest = _as_date_str(ingest_date)
    return (
        f"{RAW_PREFIX}/ingest_date={ingest}/wafer_lot={wafer_lot}/"
        f"run_{run_ts}_{short_id}.jsonl"
    )


def curated_partition_prefix(*, test_date: date | str, wafer_lot: str) -> str:
    """Return the curated Parquet partition prefix.

    Convention:
    curated/optical_tests/test_date=YYYY-MM-DD/wafer_lot=LOT-XXX/
    """
    return (
        f"{CURATED_PREFIX}/test_date={_as_date_str(test_date)}/wafer_lot={wafer_lot}/"
    )


def curated_object_key(*, test_date: date | str, wafer_lot: str) -> str:
    """One deterministic Parquet object per curated partition (D-005)."""
    return f"{curated_partition_prefix(test_date=test_date, wafer_lot=wafer_lot)}part-000.parquet"


def quarantine_run_key(
    *,
    ingest_date: date | str,
    wafer_lot: str,
    run_ts: str,
    short_id: str,
) -> str:
    """Return the quarantine JSONL object key for one ETL batch."""
    ingest = _as_date_str(ingest_date)
    return (
        f"{QUARANTINE_PREFIX}/ingest_date={ingest}/wafer_lot={wafer_lot}/"
        f"run_{run_ts}_{short_id}.jsonl"
    )


def join_uri(root: str, key: str) -> str:
    """Join a local directory or s3:// root with an object key."""
    return f"{root.rstrip('/')}/{key.lstrip('/')}"


def _as_date_str(value: date | str) -> str:
    if isinstance(value, date):
        return value.isoformat()
    return value
