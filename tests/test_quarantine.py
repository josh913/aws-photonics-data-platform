"""Row-level quarantine, error_reason tagging, and the >20% batch rule."""

from __future__ import annotations

from photonics_platform.etl.quarantine import (
    BATCH_FAILURE_REASON,
    BATCH_FAILURE_THRESHOLD,
    evaluate_batch,
)


def _rows(valid_row: dict, count: int) -> list[dict]:
    rows = []
    for index in range(count):
        row = dict(valid_row)
        row["die_x"] = index
        rows.append(row)
    return rows


def test_one_bad_row_does_not_hold_up_the_lot(valid_row: dict) -> None:
    rows = _rows(valid_row, 10)
    del rows[3]["insertion_loss_db"]

    decision = evaluate_batch(rows)

    assert decision.batch_quarantined is False
    assert len(decision.accepted) == 9
    assert len(decision.quarantined) == 1
    assert decision.quarantined[0].error_reason == "missing_required_column: insertion_loss_db"


def test_exactly_twenty_percent_invalid_stays_row_level(valid_row: dict) -> None:
    rows = _rows(valid_row, 10)
    rows[0]["pass_fail"] = "MAYBE"
    rows[1]["die_y"] = -1

    decision = evaluate_batch(rows)

    assert decision.invalid_fraction == BATCH_FAILURE_THRESHOLD
    assert decision.batch_quarantined is False
    assert len(decision.accepted) == 8
    assert {item.error_reason for item in decision.quarantined} == {
        "invalid_value: pass_fail",
        "out_of_range: die_y",
    }


def test_more_than_twenty_percent_quarantines_entire_batch(valid_row: dict) -> None:
    rows = _rows(valid_row, 10)
    for index in range(3):
        del rows[index]["insertion_loss_db"]

    decision = evaluate_batch(rows)

    assert decision.invalid_fraction > BATCH_FAILURE_THRESHOLD
    assert decision.batch_quarantined is True
    assert decision.accepted == []
    assert len(decision.quarantined) == 10
    reasons = [item.error_reason for item in decision.quarantined]
    assert reasons.count("missing_required_column: insertion_loss_db") == 3
    assert reasons.count(BATCH_FAILURE_REASON) == 7
