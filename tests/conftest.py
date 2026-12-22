"""Shared fixtures for offline data-lake tests."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest


@pytest.fixture
def measured_at() -> datetime:
    return datetime(2026, 12, 22, 16, 0, tzinfo=UTC)


@pytest.fixture
def valid_row() -> dict:
    return {
        "wafer_lot": "LOT-001",
        "wafer_id": "W01",
        "die_x": 1,
        "die_y": 2,
        "insertion_loss_db": 1.25,
        "return_loss_db": 48.0,
        "wavelength_nm": 1550.0,
        "pass_fail": "PASS",
        "defect_class": "none",
        "measured_at": "2026-12-22T16:00:00Z",
    }
