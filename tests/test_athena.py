"""Athena SQL builder and mocked query-start tests."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from photonics_platform.athena.client import start_query
from photonics_platform.athena.queries import (
    defect_summary_sql,
    insertion_loss_outliers_sql,
    wafer_yield_by_lot_sql,
)


def test_wafer_yield_by_lot_sql_includes_partition_filters() -> None:
    sql = wafer_yield_by_lot_sql(
        "photonics_dev_catalog",
        wafer_lot="LOT-001",
        test_date="2026-12-22",
    )
    assert "FROM photonics_dev_catalog.optical_tests" in sql
    assert "wafer_lot = 'LOT-001'" in sql
    assert "test_date = '2026-12-22'" in sql
    assert "yield_pct" in sql


def test_defect_summary_sql_filters_failing_dies() -> None:
    sql = defect_summary_sql("photonics_dev_catalog", wafer_lot="LOT-002")
    assert "pass_fail = 'FAIL'" in sql
    assert "defect_class" in sql
    assert "wafer_lot = 'LOT-002'" in sql


def test_insertion_loss_outliers_sql_uses_threshold() -> None:
    sql = insertion_loss_outliers_sql("photonics_dev_catalog", threshold_db=2.5)
    assert "insertion_loss_db > 2.5" in sql
    assert "ORDER BY insertion_loss_db DESC" in sql


def test_query_builders_reject_unsafe_identifiers() -> None:
    with pytest.raises(ValueError, match="invalid SQL identifier"):
        wafer_yield_by_lot_sql("photonics_dev_catalog;drop")
    with pytest.raises(ValueError, match="wafer_lot must look like"):
        defect_summary_sql("photonics_dev_catalog", wafer_lot="LOT-001' OR '1'='1")


def test_start_query_uses_workgroup_and_output_location() -> None:
    client = Mock()
    client.start_query_execution.return_value = {"QueryExecutionId": "qid-1"}

    execution_id = start_query(
        "SELECT 1",
        database="photonics_dev_catalog",
        workgroup="photonics-dev-athena",
        output_location="s3://photonics-dev-athena-results/queries/",
        client=client,
    )

    assert execution_id == "qid-1"
    client.start_query_execution.assert_called_once()
    kwargs = client.start_query_execution.call_args.kwargs
    assert kwargs["WorkGroup"] == "photonics-dev-athena"
    assert kwargs["QueryExecutionContext"]["Database"] == "photonics_dev_catalog"
