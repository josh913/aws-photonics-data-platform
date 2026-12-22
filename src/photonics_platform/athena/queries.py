"""Parameterized Athena SQL builders for curated optical tests.

Queries target the Glue table created by the data-lake module. Partition
projection on ``test_date`` and ``wafer_lot`` means callers should pass those
predicates whenever they can, which keeps bytes scanned under the workgroup
cutoff.
"""

from __future__ import annotations

import re

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# Injected wafer_lot projection requires a bounded token (D-005, D-010).
LOT_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
_LOT = re.compile(LOT_ID_PATTERN)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_WAFER = re.compile(r"^[A-Za-z0-9_-]+$")

DEFAULT_TABLE = "optical_tests"


def wafer_yield_by_lot_sql(
    database: str,
    *,
    wafer_lot: str | None = None,
    test_date: str | None = None,
    table: str = DEFAULT_TABLE,
) -> str:
    """Return pass yield aggregated by wafer lot (and wafer when filtered)."""
    qualified = _qualified_table(database, table)
    where = _partition_filters(wafer_lot=wafer_lot, test_date=test_date)
    return f"""
SELECT
  wafer_lot,
  COUNT(*) AS die_count,
  SUM(CASE WHEN pass_fail = 'PASS' THEN 1 ELSE 0 END) AS pass_count,
  SUM(CASE WHEN pass_fail = 'FAIL' THEN 1 ELSE 0 END) AS fail_count,
  ROUND(
    100.0 * SUM(CASE WHEN pass_fail = 'PASS' THEN 1 ELSE 0 END) / COUNT(*),
    2
  ) AS yield_pct
FROM {qualified}
{where}
GROUP BY wafer_lot
ORDER BY wafer_lot
""".strip()


def defect_summary_sql(
    database: str,
    *,
    wafer_lot: str | None = None,
    test_date: str | None = None,
    table: str = DEFAULT_TABLE,
) -> str:
    """Return defect-class counts for failing dies."""
    qualified = _qualified_table(database, table)
    filters = _filter_clauses(wafer_lot=wafer_lot, test_date=test_date)
    filters.append("pass_fail = 'FAIL'")
    where = "WHERE " + " AND ".join(filters)
    return f"""
SELECT
  wafer_lot,
  defect_class,
  COUNT(*) AS defect_count
FROM {qualified}
{where}
GROUP BY wafer_lot, defect_class
ORDER BY wafer_lot, defect_count DESC, defect_class
""".strip()


def insertion_loss_outliers_sql(
    database: str,
    *,
    threshold_db: float = 3.0,
    wafer_lot: str | None = None,
    test_date: str | None = None,
    table: str = DEFAULT_TABLE,
) -> str:
    """Return dies whose insertion loss exceeds ``threshold_db``."""
    if threshold_db <= 0:
        raise ValueError("threshold_db must be positive")
    qualified = _qualified_table(database, table)
    filters = _filter_clauses(wafer_lot=wafer_lot, test_date=test_date)
    filters.append(f"insertion_loss_db > {float(threshold_db)}")
    where = "WHERE " + " AND ".join(filters)
    return f"""
SELECT
  wafer_lot,
  wafer_id,
  die_x,
  die_y,
  insertion_loss_db,
  return_loss_db,
  wavelength_nm,
  pass_fail,
  defect_class,
  measured_at,
  test_date
FROM {qualified}
{where}
ORDER BY insertion_loss_db DESC, wafer_lot, wafer_id, die_x, die_y
""".strip()


def _qualified_table(database: str, table: str) -> str:
    return f"{_ident(database)}.{_ident(table)}"


def _ident(value: str) -> str:
    if not _IDENT.match(value):
        raise ValueError(f"invalid SQL identifier: {value!r}")
    return value


def _partition_filters(*, wafer_lot: str | None, test_date: str | None) -> str:
    clauses = _filter_clauses(wafer_lot=wafer_lot, test_date=test_date)
    if not clauses:
        return ""
    return "WHERE " + " AND ".join(clauses)


def _filter_clauses(*, wafer_lot: str | None, test_date: str | None) -> list[str]:
    clauses: list[str] = []
    if test_date is not None:
        if not _DATE.match(test_date):
            raise ValueError(f"test_date must be YYYY-MM-DD, got {test_date!r}")
        clauses.append(f"test_date = '{test_date}'")
    if wafer_lot is not None:
        if not _LOT.match(wafer_lot):
            raise ValueError(
                f"wafer_lot must match {LOT_ID_PATTERN}, got {wafer_lot!r}"
            )
        clauses.append(f"wafer_lot = '{wafer_lot}'")
    return clauses


def validate_wafer_id(wafer_id: str) -> str:
    if not _WAFER.match(wafer_id):
        raise ValueError(f"invalid wafer_id: {wafer_id!r}")
    return wafer_id
