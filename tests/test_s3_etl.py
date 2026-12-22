"""Mocked S3 generator and ETL round-trip using moto."""

from __future__ import annotations

import json

import boto3
import pyarrow.parquet as pq
from moto import mock_aws

from photonics_platform.data_gen.generator import write_optical_tests
from photonics_platform.etl.io import read_bytes
from photonics_platform.etl.transform import run_etl
from photonics_platform.lake_paths import curated_object_key, join_uri, quarantine_run_key


@mock_aws
def test_generator_and_etl_round_trip_on_mocked_s3() -> None:
    raw_bucket = "photonics-dev-raw"
    curated_bucket = "photonics-dev-curated"
    s3 = boto3.client("s3", region_name="ca-central-1")
    s3.create_bucket(
        Bucket=raw_bucket,
        CreateBucketConfiguration={"LocationConstraint": "ca-central-1"},
    )
    s3.create_bucket(
        Bucket=curated_bucket,
        CreateBucketConfiguration={"LocationConstraint": "ca-central-1"},
    )

    runs = write_optical_tests(
        f"s3://{raw_bucket}",
        ingest_date="2026-12-22",
        lots=1,
        wafers_per_lot=1,
        dies_x=4,
        dies_y=4,
        run_ts="20261222T160000Z",
        short_id="abcd1234",
        extra_fields={"chamber_id": "C-7"},
        seed=1,
    )
    raw_uri = runs[0].uri
    rows = [
        json.loads(line)
        for line in read_bytes(raw_uri).decode("utf-8").splitlines()
        if line.strip()
    ]
    for row in rows:
        row["measured_at"] = "2026-12-22T16:00:00Z"
    del rows[0]["return_loss_db"]
    body = "".join(json.dumps(row) + "\n" for row in rows)
    s3.put_object(Bucket=raw_bucket, Key=runs[0].key, Body=body.encode("utf-8"))

    result = run_etl(
        f"s3://{raw_bucket}",
        f"s3://{curated_bucket}",
        f"s3://{raw_bucket}",
    )

    curated_uri = join_uri(
        f"s3://{curated_bucket}",
        curated_object_key(test_date="2026-12-22", wafer_lot="LOT-001"),
    )
    quarantine_uri = join_uri(
        f"s3://{raw_bucket}",
        quarantine_run_key(
            ingest_date="2026-12-22",
            wafer_lot="LOT-001",
            run_ts="20261222T160000Z",
            short_id="abcd1234",
        ),
    )

    curated_bytes = read_bytes(curated_uri)
    table = pq.read_table(__import__("io").BytesIO(curated_bytes))
    quarantined = [
        json.loads(line)
        for line in read_bytes(quarantine_uri).decode("utf-8").splitlines()
        if line.strip()
    ]

    assert result.accepted_rows == 15
    assert table.num_rows == 15
    assert "chamber_id" in table.column_names
    assert quarantined[0]["error_reason"] == "missing_required_column: return_loss_db"
