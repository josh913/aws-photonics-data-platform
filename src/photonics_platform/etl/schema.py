"""Schema contract for photonic optical-test rows.

Study this module first when reviewing ingest quality (D-006).

The contract has two layers:

1. Required core columns. Every curated row must carry these fields with the
   types and bounds below. A missing or illegal core value fails *that row*.
2. Additive optional columns. Extra keys (for example ``chamber_id``) are
   preserved and never cause a failure. That is the schema-evolution rule:
   producers may add columns without a coordinated consumer release.

Row-level vs file-level quarantine
---------------------------------
Validation is per row. One corrupted sensor reading, such as a missing
``insertion_loss_db``, is tagged with an ``error_reason`` and sent to
quarantine. Sibling rows from the same wafer lot stay eligible for Curated.
File-level rejection is reserved for the batch fail-fast rule in
``quarantine.py``: if more than 20% of rows in a batch fail, the whole batch
is quarantined so Curated never receives a silently truncated lot.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

try:
    from datetime import UTC
except ImportError:  # Glue Python Shell 3.9 (D-009)
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017
from typing import Any

# Required core columns, in the order validation walks them. The first failure
# becomes the row's error_reason so quarantine files stay easy to scan.
REQUIRED_COLUMNS: tuple[str, ...] = (
    "wafer_lot",
    "wafer_id",
    "die_x",
    "die_y",
    "insertion_loss_db",
    "return_loss_db",
    "wavelength_nm",
    "pass_fail",
    "defect_class",
    "measured_at",
)

PASS_FAIL_VALUES = frozenset({"PASS", "FAIL"})

# Physical-ish bounds for telecom photonic dies. Values outside these ranges
# are treated as sensor or transcription errors, not as process outliers.
INSERTION_LOSS_DB_RANGE = (0.0, 40.0)
RETURN_LOSS_DB_RANGE = (0.0, 80.0)
WAVELENGTH_NM_RANGE = (1200.0, 1700.0)
DIE_INDEX_MIN = 0


@dataclass(frozen=True)
class RowValidation:
    """Result of checking one raw row against the contract."""

    ok: bool
    error_reason: str | None
    cleaned: dict[str, Any] | None


def validate_row(row: dict[str, Any] | None) -> RowValidation:
    """Validate one optical-test row.

    Returns a cleaned row on success, including any additive optional columns.
    On failure, ``error_reason`` is a stable machine-readable token such as
    ``missing_required_column: insertion_loss_db``.
    """
    if not isinstance(row, dict):
        return RowValidation(False, "invalid_row: expected_object", None)

    for column in REQUIRED_COLUMNS:
        if column not in row or row[column] is None or row[column] == "":
            return RowValidation(False, f"missing_required_column: {column}", None)

    wafer_lot = row["wafer_lot"]
    if not isinstance(wafer_lot, str) or not wafer_lot.startswith("LOT-"):
        return RowValidation(False, "invalid_value: wafer_lot", None)

    wafer_id = row["wafer_id"]
    if not isinstance(wafer_id, str):
        return RowValidation(False, "invalid_type: wafer_id", None)

    die_x = _as_int(row["die_x"])
    if die_x is None:
        return RowValidation(False, "invalid_type: die_x", None)
    if die_x < DIE_INDEX_MIN:
        return RowValidation(False, "out_of_range: die_x", None)

    die_y = _as_int(row["die_y"])
    if die_y is None:
        return RowValidation(False, "invalid_type: die_y", None)
    if die_y < DIE_INDEX_MIN:
        return RowValidation(False, "out_of_range: die_y", None)

    insertion = _as_float(row["insertion_loss_db"])
    if insertion is None:
        return RowValidation(False, "invalid_type: insertion_loss_db", None)
    if not _in_range(insertion, INSERTION_LOSS_DB_RANGE):
        return RowValidation(False, "out_of_range: insertion_loss_db", None)

    return_loss = _as_float(row["return_loss_db"])
    if return_loss is None:
        return RowValidation(False, "invalid_type: return_loss_db", None)
    if not _in_range(return_loss, RETURN_LOSS_DB_RANGE):
        return RowValidation(False, "out_of_range: return_loss_db", None)

    wavelength = _as_float(row["wavelength_nm"])
    if wavelength is None:
        return RowValidation(False, "invalid_type: wavelength_nm", None)
    if not _in_range(wavelength, WAVELENGTH_NM_RANGE):
        return RowValidation(False, "out_of_range: wavelength_nm", None)

    pass_fail = row["pass_fail"]
    if not isinstance(pass_fail, str) or pass_fail not in PASS_FAIL_VALUES:
        return RowValidation(False, "invalid_value: pass_fail", None)

    defect_class = row["defect_class"]
    if not isinstance(defect_class, str):
        return RowValidation(False, "invalid_type: defect_class", None)

    measured_at = _parse_utc_timestamp(row["measured_at"])
    if measured_at is None:
        return RowValidation(False, "invalid_timestamp: measured_at", None)

    cleaned = dict(row)  # preserve additive optional columns (D-006)
    cleaned.update(
        {
            "wafer_lot": wafer_lot,
            "wafer_id": wafer_id,
            "die_x": die_x,
            "die_y": die_y,
            "insertion_loss_db": insertion,
            "return_loss_db": return_loss,
            "wavelength_nm": wavelength,
            "pass_fail": pass_fail,
            "defect_class": defect_class,
            "measured_at": measured_at,
            "test_date": measured_at[:10],
        }
    )
    return RowValidation(True, None, cleaned)


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _in_range(value: float, bounds: tuple[float, float]) -> bool:
    low, high = bounds
    return low <= value <= high


def _parse_utc_timestamp(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
