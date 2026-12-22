"""Glue-callable transform: validate, quarantine, dedupe, write Parquet.

``run_etl`` is the function the Glue job invokes. It is also the offline
entry point used by unit tests, so the same rules run with or without AWS.

D-005: curated writes are partitioned by ``test_date`` and ``wafer_lot`` and
deduplicated on ``(wafer_lot, wafer_id, die_x, die_y, measured_at)``.
D-006: row-level quarantine plus the >20% batch fail-fast threshold.
D-009: Parquet IO uses pyarrow APIs available in Glue Python Shell 7.0.0.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from photonics_platform.etl.io import (
    list_keys,
    read_jsonl,
    read_parquet_rows,
    write_jsonl,
    write_parquet_rows,
)
from photonics_platform.etl.quarantine import evaluate_batch
from photonics_platform.lake_paths import (
    CURATED_PREFIX,
    RAW_PREFIX,
    curated_object_key,
    join_uri,
    quarantine_run_key,
)

DEDUPE_KEYS = ("wafer_lot", "wafer_id", "die_x", "die_y", "measured_at")


@dataclass
class TransformResult:
    """Summary of one ETL execution, useful for tests and Glue logs."""

    raw_files: int = 0
    accepted_rows: int = 0
    quarantined_rows: int = 0
    batch_quarantines: int = 0
    curated_partitions: list[str] = field(default_factory=list)
    quarantine_uris: list[str] = field(default_factory=list)


def run_etl(
    raw_root: str,
    curated_root: str,
    quarantine_root: str,
    *,
    ingest_date: str | None = None,
) -> TransformResult:
    """Process raw JSONL runs into curated Parquet and quarantine JSONL.

    ``raw_root``, ``curated_root``, and ``quarantine_root`` may be local
    directories or ``s3://bucket`` URIs. They may be the same lake root.
    """
    result = TransformResult()
    raw_keys = [
        key
        for key in list_keys(raw_root, RAW_PREFIX)
        if key.endswith(".jsonl") and (ingest_date is None or f"ingest_date={ingest_date}/" in key)
    ]
    result.raw_files = len(raw_keys)

    pending_curated: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for key in raw_keys:
        raw_uri = join_uri(raw_root, key)
        rows = read_jsonl(raw_uri)
        decision = evaluate_batch(rows)
        ingest, wafer_lot, run_ts, short_id = _parse_raw_key(key)

        if decision.quarantined:
            quarantine_key = quarantine_run_key(
                ingest_date=ingest,
                wafer_lot=wafer_lot,
                run_ts=run_ts,
                short_id=short_id,
            )
            quarantine_uri = join_uri(quarantine_root, quarantine_key)
            write_jsonl(quarantine_uri, [item.to_dict() for item in decision.quarantined])
            result.quarantine_uris.append(quarantine_uri)
            result.quarantined_rows += len(decision.quarantined)

        if decision.batch_quarantined:
            result.batch_quarantines += 1
            continue

        result.accepted_rows += len(decision.accepted)
        for row in decision.accepted:
            pending_curated[(row["test_date"], row["wafer_lot"])].append(row)

    for (test_date, wafer_lot), new_rows in sorted(pending_curated.items()):
        object_key = curated_object_key(test_date=test_date, wafer_lot=wafer_lot)
        curated_uri = join_uri(curated_root, object_key)
        existing = read_parquet_rows(curated_uri)
        merged = deduplicate_rows([*existing, *new_rows])
        write_parquet_rows(curated_uri, merged)
        result.curated_partitions.append(
            f"{CURATED_PREFIX}/test_date={test_date}/wafer_lot={wafer_lot}"
        )

    return result


def deduplicate_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the last row for each idempotency key (D-005).

    Replaying the same raw file therefore converges on one curated row per
    ``(wafer_lot, wafer_id, die_x, die_y, measured_at)``.
    """
    latest: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in rows:
        key = tuple(row[column] for column in DEDUPE_KEYS)
        latest[key] = row
    return [latest[key] for key in sorted(latest)]


def _parse_raw_key(key: str) -> tuple[str, str, str, str]:
    """Extract ingest_date, wafer_lot, run timestamp, and short id from a raw key."""
    parts = Path(key).parts
    ingest = _partition_value(parts, "ingest_date")
    wafer_lot = _partition_value(parts, "wafer_lot")
    filename = parts[-1]
    # run_<utc_ts>_<short_id>.jsonl
    stem = filename.removesuffix(".jsonl")
    _, run_ts, short_id = stem.split("_", 2)
    return ingest, wafer_lot, run_ts, short_id


def _partition_value(parts: tuple[str, ...], name: str) -> str:
    prefix = f"{name}="
    for part in parts:
        if part.startswith(prefix):
            return part[len(prefix) :]
    raise ValueError(f"raw key is missing {name}= partition: {parts}")
