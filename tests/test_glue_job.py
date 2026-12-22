"""Glue job wrapper argument parsing and local invocation."""

from __future__ import annotations

import json
from pathlib import Path

from photonics_platform.data_gen.generator import write_optical_tests
from photonics_platform.etl.glue_job import main, resolve_args
from photonics_platform.lake_paths import curated_object_key


def test_resolve_args_local_fallback() -> None:
    args = resolve_args(
        [
            "glue_job.py",
            "--RAW_URI",
            "/tmp/raw",
            "--CURATED_URI",
            "/tmp/curated",
            "--QUARANTINE_URI",
            "/tmp/raw",
            "--INGEST_DATE",
            "2026-12-22",
        ]
    )
    assert args["RAW_URI"] == "/tmp/raw"
    assert args["INGEST_DATE"] == "2026-12-22"


def test_glue_job_main_runs_local_etl(tmp_path: Path) -> None:
    write_optical_tests(
        str(tmp_path),
        ingest_date="2026-12-22",
        lots=1,
        wafers_per_lot=1,
        dies_x=1,
        dies_y=1,
        run_ts="20261222T160000Z",
        short_id="abcd1234",
        seed=1,
    )
    raw = next(tmp_path.glob("raw/optical_tests/**/*.jsonl"))
    row = json.loads(raw.read_text(encoding="utf-8").splitlines()[0])
    row["measured_at"] = "2026-12-22T16:00:00Z"
    raw.write_text(json.dumps(row) + "\n", encoding="utf-8")

    exit_code = main(
        [
            "glue_job.py",
            "--RAW_URI",
            str(tmp_path),
            "--CURATED_URI",
            str(tmp_path),
            "--QUARANTINE_URI",
            str(tmp_path),
        ]
    )
    assert exit_code == 0
    assert (tmp_path / curated_object_key(test_date="2026-12-22", wafer_lot="LOT-001")).is_file()
