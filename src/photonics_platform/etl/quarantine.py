"""Row-level quarantine and the >20% batch fail-fast rule (D-006).

Study this module second, after ``schema.py``.

Decision flow for one ingest batch (one JSONL run file):

1. Validate every row independently with ``schema.validate_row``.
2. Invalid rows receive an explicit ``error_reason``, for example
   ``missing_required_column: insertion_loss_db``.
3. If the invalid share is **greater than** 20%, quarantine the *entire*
   batch and write nothing from that batch to Curated. A lot that is mostly
   corrupt is treated as a bad file, not as a partial success.
4. Otherwise keep the good rows for Curated and send only the bad rows to
   ``quarantine/optical_tests/...``.

Exactly 20% invalid is still a row-level quarantine: the threshold is
strictly greater than 20%.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from photonics_platform.etl.schema import validate_row

# D-006: fail the batch when more than 20% of rows fail the schema contract.
BATCH_FAILURE_THRESHOLD = 0.20
BATCH_FAILURE_REASON = "batch_failure_threshold_exceeded"


@dataclass
class QuarantineRow:
    """A raw row plus the reason it was withheld from Curated."""

    payload: dict[str, Any]
    error_reason: str

    def to_dict(self) -> dict[str, Any]:
        record = dict(self.payload)
        record["error_reason"] = self.error_reason
        return record


@dataclass
class BatchDecision:
    """Outcome of validating one ingest batch."""

    accepted: list[dict[str, Any]] = field(default_factory=list)
    quarantined: list[QuarantineRow] = field(default_factory=list)
    total_rows: int = 0
    invalid_rows: int = 0
    batch_quarantined: bool = False

    @property
    def invalid_fraction(self) -> float:
        if self.total_rows == 0:
            return 0.0
        return self.invalid_rows / self.total_rows


def evaluate_batch(rows: list[dict[str, Any] | None]) -> BatchDecision:
    """Validate rows and decide row-level vs batch-level quarantine.

    ``rows`` is the parsed contents of one raw JSONL object. Unparseable
    lines should already be represented as ``None`` or a non-dict so they
    count as invalid rows.
    """
    validated = [_validate_for_quarantine(row) for row in rows]
    invalid_rows = sum(1 for item in validated if item.error_reason is not None)
    decision = BatchDecision(total_rows=len(rows), invalid_rows=invalid_rows)

    if decision.total_rows > 0 and decision.invalid_fraction > BATCH_FAILURE_THRESHOLD:
        # Fail-fast: do not publish a partial curated lot from a mostly-bad file.
        decision.batch_quarantined = True
        decision.quarantined = [
            QuarantineRow(
                payload=item.payload,
                error_reason=item.error_reason or BATCH_FAILURE_REASON,
            )
            for item in validated
        ]
        return decision

    for item in validated:
        if item.error_reason is None and item.cleaned is not None:
            decision.accepted.append(item.cleaned)
        else:
            decision.quarantined.append(
                QuarantineRow(
                    payload=item.payload,
                    error_reason=item.error_reason or "invalid_row: expected_object",
                )
            )
    return decision


@dataclass(frozen=True)
class _ValidatedRow:
    payload: dict[str, Any]
    cleaned: dict[str, Any] | None
    error_reason: str | None


def _validate_for_quarantine(row: dict[str, Any] | None) -> _ValidatedRow:
    payload = dict(row) if isinstance(row, dict) else {"raw_row": row}
    result = validate_row(row if isinstance(row, dict) else None)
    if result.ok:
        return _ValidatedRow(payload=payload, cleaned=result.cleaned, error_reason=None)
    return _ValidatedRow(
        payload=payload,
        cleaned=None,
        error_reason=result.error_reason or "invalid_row: expected_object",
    )
