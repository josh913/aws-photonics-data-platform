"""Thin Athena query runner used by tests and later API work."""

from __future__ import annotations

from typing import Any

import boto3


def start_query(
    sql: str,
    *,
    database: str,
    workgroup: str,
    output_location: str,
    client: Any | None = None,
) -> str:
    """Start an Athena query and return the execution id."""
    athena = client or boto3.client("athena")
    response = athena.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": database},
        WorkGroup=workgroup,
        ResultConfiguration={"OutputLocation": output_location},
    )
    return response["QueryExecutionId"]
