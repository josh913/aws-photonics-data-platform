"""Tests for the synthetic optical-test generator and path convention."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from photonics_platform.data_gen.cli import main
from photonics_platform.data_gen.generator import (
    CORE_FIELDS,
    generate_optical_tests,
    write_optical_tests,
)
from photonics_platform.lake_paths import raw_run_key


def test_generated_rows_include_required_core_fields() -> None:
    grouped = generate_optical_tests(lots=1, wafers_per_lot=1, dies_x=2, dies_y=2, seed=1)
    rows = grouped["LOT-001"]

    assert len(rows) == 4
    for row in rows:
        for field in CORE_FIELDS:
            assert field in row
        assert row["wafer_lot"] == "LOT-001"
        assert row["pass_fail"] in {"PASS", "FAIL"}
        assert row["measured_at"].endswith("Z")


def test_optional_extra_fields_are_emitted() -> None:
    grouped = generate_optical_tests(
        lots=1,
        wafers_per_lot=1,
        dies_x=1,
        dies_y=1,
        extra_fields={"chamber_id": "C-7"},
    )
    assert grouped["LOT-001"][0]["chamber_id"] == "C-7"


def test_write_optical_tests_uses_raw_path_convention(
    tmp_path: Path, measured_at: datetime
) -> None:
    runs = write_optical_tests(
        str(tmp_path),
        ingest_date="2026-12-22",
        lots=1,
        wafers_per_lot=1,
        dies_x=2,
        dies_y=1,
        measured_at=measured_at,
        run_ts="20261222T160000Z",
        short_id="abcd1234",
    )

    expected_key = raw_run_key(
        ingest_date="2026-12-22",
        wafer_lot="LOT-001",
        run_ts="20261222T160000Z",
        short_id="abcd1234",
    )
    assert runs[0].key == expected_key
    path = tmp_path / expected_key
    assert path.is_file()
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    payload = json.loads(lines[0])
    assert payload["measured_at"] == "2026-12-22T16:00:00Z"


def test_cli_writes_local_jsonl(tmp_path: Path) -> None:
    exit_code = main(
        [
            "--output",
            str(tmp_path),
            "--lots",
            "1",
            "--wafers-per-lot",
            "1",
            "--dies-x",
            "1",
            "--dies-y",
            "1",
            "--ingest-date",
            "2026-12-22",
            "--extra-field",
            "tool_id=T9",
        ]
    )
    assert exit_code == 0
    files = list(
        tmp_path.glob("raw/optical_tests/ingest_date=2026-12-22/wafer_lot=LOT-001/*.jsonl")
    )
    assert len(files) == 1
    row = json.loads(files[0].read_text(encoding="utf-8").splitlines()[0])
    assert row["tool_id"] == "T9"


def test_invalid_row_fraction_drops_insertion_loss() -> None:
    grouped = generate_optical_tests(
        lots=1,
        wafers_per_lot=1,
        dies_x=2,
        dies_y=2,
        invalid_row_fraction=0.5,
        seed=3,
    )
    missing = [row for row in grouped["LOT-001"] if "insertion_loss_db" not in row]
    assert missing
