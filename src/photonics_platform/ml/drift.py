"""Pure-Python wafer-batch drift detector (D-013).

Compares incoming optical metrics against a baseline profile using mean
insertion-loss shift (z-score), defect-rate delta, and Population Stability
Index. Returns a structured report with ``drift_detected`` and a
``recommended_action`` of ``retrain`` or ``monitor``.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

DEFAULT_Z_THRESHOLD = 3.0
DEFAULT_PSI_THRESHOLD = 0.2
DEFAULT_DEFECT_RATE_DELTA = 0.05
DEFAULT_INSERTION_LOSS_SHIFT_DB = 0.25
_PSI_EPSILON = 1e-6


@dataclass(frozen=True)
class MetricScore:
    """Score for one monitored metric."""

    name: str
    value: float
    baseline: float
    score: float
    threshold: float
    drifted: bool
    method: str


@dataclass(frozen=True)
class DriftReport:
    """Structured drift result returned by the monitor and the API."""

    drift_detected: bool
    recommended_action: str
    metrics: dict[str, dict[str, Any]] = field(default_factory=dict)
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def population_stability_index(
    baseline_hist: list[float],
    current_hist: list[float],
) -> float:
    """Compute PSI between two aligned histograms of proportions or counts."""
    if len(baseline_hist) != len(current_hist):
        raise ValueError("histograms must have the same number of bins")
    if not baseline_hist:
        return 0.0

    baseline = _normalize(baseline_hist)
    current = _normalize(current_hist)
    psi = 0.0
    for expected, actual in zip(baseline, current, strict=True):
        expected = max(expected, _PSI_EPSILON)
        actual = max(actual, _PSI_EPSILON)
        psi += (actual - expected) * math.log(actual / expected)
    return psi


def check_drift(
    batch: dict[str, Any],
    baseline: dict[str, Any],
    *,
    z_threshold: float = DEFAULT_Z_THRESHOLD,
    psi_threshold: float = DEFAULT_PSI_THRESHOLD,
    defect_rate_delta_threshold: float = DEFAULT_DEFECT_RATE_DELTA,
    insertion_loss_shift_threshold: float = DEFAULT_INSERTION_LOSS_SHIFT_DB,
) -> DriftReport:
    """Compare a batch summary against baseline optical stats."""
    batch_mean = _require_float(batch, "insertion_loss_mean")
    baseline_mean = _require_float(baseline, "insertion_loss_mean")
    baseline_std = max(_optional_float(baseline, "insertion_loss_std", 0.1), 1e-6)
    batch_defect_rate = _require_float(batch, "defect_rate")
    baseline_defect_rate = _require_float(baseline, "defect_rate")

    insertion_shift = abs(batch_mean - baseline_mean)
    z_score = (batch_mean - baseline_mean) / baseline_std
    defect_delta = abs(batch_defect_rate - baseline_defect_rate)

    baseline_hist = _optional_hist(baseline, "insertion_loss_histogram")
    batch_hist = _optional_hist(batch, "insertion_loss_histogram")
    if baseline_hist is not None and batch_hist is not None:
        psi = population_stability_index(baseline_hist, batch_hist)
        psi_method = "psi"
    else:
        psi = _approx_psi_from_shift(insertion_shift, baseline_std)
        psi_method = "psi_approx"

    scores = {
        "insertion_loss_shift": MetricScore(
            name="insertion_loss_shift",
            value=batch_mean,
            baseline=baseline_mean,
            score=insertion_shift,
            threshold=insertion_loss_shift_threshold,
            drifted=insertion_shift >= insertion_loss_shift_threshold,
            method="absolute_shift_db",
        ),
        "insertion_loss_zscore": MetricScore(
            name="insertion_loss_zscore",
            value=batch_mean,
            baseline=baseline_mean,
            score=abs(z_score),
            threshold=z_threshold,
            drifted=abs(z_score) >= z_threshold,
            method="zscore",
        ),
        "defect_rate_delta": MetricScore(
            name="defect_rate_delta",
            value=batch_defect_rate,
            baseline=baseline_defect_rate,
            score=defect_delta,
            threshold=defect_rate_delta_threshold,
            drifted=defect_delta >= defect_rate_delta_threshold,
            method="absolute_delta",
        ),
        "insertion_loss_psi": MetricScore(
            name="insertion_loss_psi",
            value=batch_mean,
            baseline=baseline_mean,
            score=psi,
            threshold=psi_threshold,
            drifted=psi >= psi_threshold,
            method=psi_method,
        ),
    }

    drifted = any(item.drifted for item in scores.values())
    action = "retrain" if drifted else "monitor"
    drifted_names = [name for name, item in scores.items() if item.drifted]
    if drifted:
        summary = "Drift detected on: " + ", ".join(drifted_names)
    else:
        summary = "No metric crossed its drift threshold."

    return DriftReport(
        drift_detected=drifted,
        recommended_action=action,
        metrics={name: asdict(item) for name, item in scores.items()},
        summary=summary,
    )


def _normalize(values: list[float]) -> list[float]:
    total = sum(max(value, 0.0) for value in values)
    if total <= 0:
        even = 1.0 / len(values)
        return [even] * len(values)
    return [max(value, 0.0) / total for value in values]


def _approx_psi_from_shift(shift: float, std: float) -> float:
    """Map a mean shift onto a coarse PSI-like score when histograms are absent."""
    return (shift / max(std, 1e-6)) ** 2 * 0.05


def _require_float(payload: dict[str, Any], key: str) -> float:
    if key not in payload or payload[key] is None:
        raise ValueError(f"missing required metric: {key}")
    try:
        return float(payload[key])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid metric: {key}") from exc


def _optional_float(payload: dict[str, Any], key: str, default: float) -> float:
    if key not in payload or payload[key] is None:
        return default
    return float(payload[key])


def _optional_hist(payload: dict[str, Any], key: str) -> list[float] | None:
    raw = payload.get(key)
    if raw is None:
        return None
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"invalid histogram: {key}")
    return [float(value) for value in raw]
