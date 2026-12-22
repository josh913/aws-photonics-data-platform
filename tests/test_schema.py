"""Schema contract tests: required columns, bounds, and additive evolution."""

from __future__ import annotations

from photonics_platform.etl.schema import REQUIRED_COLUMNS, validate_row


def test_valid_row_is_cleaned(valid_row: dict) -> None:
    result = validate_row(valid_row)
    assert result.ok is True
    assert result.error_reason is None
    assert result.cleaned is not None
    assert result.cleaned["test_date"] == "2026-12-22"
    assert result.cleaned["insertion_loss_db"] == 1.25


def test_missing_required_column_reports_error_reason(valid_row: dict) -> None:
    del valid_row["insertion_loss_db"]
    result = validate_row(valid_row)
    assert result.ok is False
    assert result.error_reason == "missing_required_column: insertion_loss_db"


def test_out_of_range_insertion_loss(valid_row: dict) -> None:
    valid_row["insertion_loss_db"] = 99.0
    result = validate_row(valid_row)
    assert result.error_reason == "out_of_range: insertion_loss_db"


def test_invalid_timestamp_requires_timezone(valid_row: dict) -> None:
    valid_row["measured_at"] = "2026-12-22T16:00:00"
    result = validate_row(valid_row)
    assert result.error_reason == "invalid_timestamp: measured_at"


def test_additive_optional_columns_are_preserved(valid_row: dict) -> None:
    valid_row["chamber_id"] = "C-7"
    valid_row["tool_id"] = "T9"
    result = validate_row(valid_row)
    assert result.ok is True
    assert result.cleaned is not None
    assert result.cleaned["chamber_id"] == "C-7"
    assert result.cleaned["tool_id"] == "T9"
    for column in REQUIRED_COLUMNS:
        assert column in result.cleaned
