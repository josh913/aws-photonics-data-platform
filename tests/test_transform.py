"""Curated transform tests: quarantine routing, dedupe, and Parquet partitions."""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow.parquet as pq

from photonics_platform.data_gen.generator import write_optical_tests
from photonics_platform.etl.transform import deduplicate_rows, run_etl
from photonics_platform.lake_paths import curated_object_key, quarantine_run_key


def test_run_etl_writes_partitioned_parquet(tmp_path: Path) -> None:
    write_optical_tests(
        str(tmp_path),
        ingest_date="2026-12-22",
        lots=1,
        wafers_per_lot=1,
        dies_x=2,
        dies_y=2,
        measured_at=None,
        run_ts="20261222T160000Z",
        short_id="abcd1234",
        seed=1,
    )
    # Force a stable measured_at/test_date by rewriting the generated file.
    raw = next(tmp_path.glob("raw/optical_tests/**/*.jsonl"))
    rows = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        row["measured_at"] = "2026-12-22T16:00:00Z"
    raw.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    result = run_etl(str(tmp_path), str(tmp_path), str(tmp_path))

    curated = tmp_path / curated_object_key(test_date="2026-12-22", wafer_lot="LOT-001")
    assert result.accepted_rows == 4
    assert curated.is_file()
    table = pq.read_table(curated)
    assert table.num_rows == 4
    assert "insertion_loss_db" in table.column_names


def test_invalid_row_lands_in_quarantine_with_error_reason(tmp_path: Path) -> None:
    write_optical_tests(
        str(tmp_path),
        ingest_date="2026-12-22",
        lots=1,
        wafers_per_lot=1,
        dies_x=4,
        dies_y=4,
        run_ts="20261222T160000Z",
        short_id="abcd1234",
        seed=1,
    )
    raw = next(tmp_path.glob("raw/optical_tests/**/*.jsonl"))
    rows = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        row["measured_at"] = "2026-12-22T16:00:00Z"
    del rows[0]["insertion_loss_db"]
    raw.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    result = run_etl(str(tmp_path), str(tmp_path), str(tmp_path))

    quarantine = tmp_path / quarantine_run_key(
        ingest_date="2026-12-22",
        wafer_lot="LOT-001",
        run_ts="20261222T160000Z",
        short_id="abcd1234",
    )
    quarantined = [json.loads(line) for line in quarantine.read_text(encoding="utf-8").splitlines()]
    curated = pq.read_table(
        tmp_path / curated_object_key(test_date="2026-12-22", wafer_lot="LOT-001")
    )

    assert result.batch_quarantines == 0
    assert result.accepted_rows == 15
    assert quarantined[0]["error_reason"] == "missing_required_column: insertion_loss_db"
    assert curated.num_rows == 15


def test_batch_threshold_skips_curated_write(tmp_path: Path) -> None:
    write_optical_tests(
        str(tmp_path),
        ingest_date="2026-12-22",
        lots=1,
        wafers_per_lot=1,
        dies_x=2,
        dies_y=2,
        run_ts="20261222T160000Z",
        short_id="abcd1234",
        invalid_row_fraction=0.5,
        seed=1,
    )
    raw = next(tmp_path.glob("raw/optical_tests/**/*.jsonl"))
    rows = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        row["measured_at"] = "2026-12-22T16:00:00Z"
    raw.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    result = run_etl(str(tmp_path), str(tmp_path), str(tmp_path))
    curated = tmp_path / curated_object_key(test_date="2026-12-22", wafer_lot="LOT-001")

    assert result.batch_quarantines == 1
    assert result.accepted_rows == 0
    assert not curated.exists()


def test_additive_optional_columns_survive_parquet(tmp_path: Path) -> None:
    write_optical_tests(
        str(tmp_path),
        ingest_date="2026-12-22",
        lots=1,
        wafers_per_lot=1,
        dies_x=1,
        dies_y=1,
        extra_fields={"chamber_id": "C-7"},
        run_ts="20261222T160000Z",
        short_id="abcd1234",
        seed=1,
    )
    raw = next(tmp_path.glob("raw/optical_tests/**/*.jsonl"))
    rows = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()]
    rows[0]["measured_at"] = "2026-12-22T16:00:00Z"
    raw.write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")

    run_etl(str(tmp_path), str(tmp_path), str(tmp_path))
    curated = tmp_path / curated_object_key(test_date="2026-12-22", wafer_lot="LOT-001")
    table = pq.read_table(curated)
    assert "chamber_id" in table.column_names
    assert table.column("chamber_id")[0].as_py() == "C-7"


def test_deduplicate_rows_is_idempotent(valid_row: dict) -> None:
    first = dict(valid_row)
    first["test_date"] = "2026-12-22"
    duplicate = dict(first)
    duplicate["insertion_loss_db"] = 1.75

    merged = deduplicate_rows([first, duplicate])

    assert len(merged) == 1
    assert merged[0]["insertion_loss_db"] == 1.75


def test_replaying_etl_does_not_duplicate_curated_rows(tmp_path: Path) -> None:
    write_optical_tests(
        str(tmp_path),
        ingest_date="2026-12-22",
        lots=1,
        wafers_per_lot=1,
        dies_x=2,
        dies_y=1,
        run_ts="20261222T160000Z",
        short_id="abcd1234",
        seed=1,
    )
    raw = next(tmp_path.glob("raw/optical_tests/**/*.jsonl"))
    rows = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        row["measured_at"] = "2026-12-22T16:00:00Z"
    raw.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    run_etl(str(tmp_path), str(tmp_path), str(tmp_path))
    run_etl(str(tmp_path), str(tmp_path), str(tmp_path))

    curated = tmp_path / curated_object_key(test_date="2026-12-22", wafer_lot="LOT-001")
    table = pq.read_table(curated)
    assert table.num_rows == 2
