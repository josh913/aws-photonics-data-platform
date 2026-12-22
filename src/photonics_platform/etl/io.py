"""Local-directory and S3 IO helpers for raw, curated, and quarantine zones."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import boto3
import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import ClientError

from photonics_platform.lake_paths import join_uri


def is_s3_uri(uri: str) -> bool:
    return uri.startswith("s3://")


def parse_s3_uri(uri: str) -> tuple[str, str]:
    parsed = urlparse(uri)
    if parsed.scheme != "s3" or not parsed.netloc:
        raise ValueError(f"expected s3://bucket/key URI, got {uri!r}")
    return parsed.netloc, parsed.path.lstrip("/")


def read_bytes(uri: str) -> bytes:
    if is_s3_uri(uri):
        bucket, key = parse_s3_uri(uri)
        response = boto3.client("s3").get_object(Bucket=bucket, Key=key)
        return response["Body"].read()
    return Path(uri).read_bytes()


def write_bytes(uri: str, body: bytes, *, content_type: str | None = None) -> None:
    if is_s3_uri(uri):
        bucket, key = parse_s3_uri(uri)
        extra: dict[str, Any] = {}
        if content_type:
            extra["ContentType"] = content_type
        boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=body, **extra)
        return
    path = Path(uri)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)


def join_root(root: str, key: str) -> str:
    """Join a lake root with a relative object key."""
    return join_uri(root, key)


def exists(uri: str) -> bool:
    if is_s3_uri(uri):
        bucket, key = parse_s3_uri(uri)
        client = boto3.client("s3")
        try:
            client.head_object(Bucket=bucket, Key=key)
            return True
        except ClientError:
            return False
    return Path(uri).exists()


def list_keys(root: str, prefix: str) -> list[str]:
    """List object keys under ``root/prefix``. Keys are relative to ``root``."""
    normalized = prefix.lstrip("/")
    if is_s3_uri(root):
        bucket, root_key = parse_s3_uri(root if root.endswith("/") else root + "/")
        full_prefix = f"{root_key}{normalized}"
        client = boto3.client("s3")
        keys: list[str] = []
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=full_prefix):
            for item in page.get("Contents", []):
                key = item["Key"]
                relative = key[len(root_key) :] if key.startswith(root_key) else key
                keys.append(relative)
        return sorted(keys)

    base = Path(root)
    target = base / normalized if normalized else base
    if not target.exists():
        return []
    if target.is_file():
        return [str(target.relative_to(base))]
    keys = [
        str(path.relative_to(base)).replace("\\", "/")
        for path in target.rglob("*")
        if path.is_file()
    ]
    return sorted(keys)


def read_jsonl(uri: str) -> list[dict[str, Any] | None]:
    """Parse JSONL. A bad line becomes ``None`` so it can be quarantined."""
    text = read_bytes(uri).decode("utf-8")
    rows: list[dict[str, Any] | None] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            rows.append(None)
            continue
        rows.append(parsed if isinstance(parsed, dict) else None)
    return rows


def write_jsonl(uri: str, rows: list[dict[str, Any]]) -> None:
    body = "".join(json.dumps(row, default=str) + "\n" for row in rows)
    write_bytes(uri, body.encode("utf-8"), content_type="application/x-ndjson")


def read_parquet_rows(uri: str) -> list[dict[str, Any]]:
    if not exists(uri):
        return []
    table = pq.read_table(BytesIO(read_bytes(uri)))
    return table.to_pylist()


def write_parquet_rows(uri: str, rows: list[dict[str, Any]]) -> None:
    table = _rows_to_table(rows)
    sink = BytesIO()
    pq.write_table(table, sink)
    write_bytes(uri, sink.getvalue(), content_type="application/vnd.apache.parquet")


def _rows_to_table(rows: list[dict[str, Any]]) -> pa.Table:
    """Build a Parquet table with APIs available in Glue pyarrow 7.0.0 (D-009)."""
    if not rows:
        return pa.Table.from_pydict({}, schema=pa.schema([]))

    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)

    data = {column: [row.get(column) for row in rows] for column in columns}
    schema = pa.schema([pa.field(column, _arrow_type(data[column])) for column in columns])
    return pa.Table.from_pydict(data, schema=schema)


def _arrow_type(values: list[Any]) -> pa.DataType:
    non_null = [value for value in values if value is not None]
    if not non_null:
        return pa.string()
    if all(isinstance(value, bool) for value in non_null):
        return pa.bool_()
    if all(isinstance(value, int) and not isinstance(value, bool) for value in non_null):
        return pa.int64()
    if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in non_null):
        return pa.float64()
    return pa.string()
