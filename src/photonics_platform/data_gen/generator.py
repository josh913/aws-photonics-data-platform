"""Generate realistic wafer/die optical test runs.

Each record is one die measurement. Required core fields match the schema
contract in ``photonics_platform.etl.schema``. Optional extra fields can be
emitted so schema-evolution tests have additive columns to preserve.
"""

from __future__ import annotations

import json
import random
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

try:
    from datetime import UTC
except ImportError:  # Glue Python Shell 3.9 (D-009)
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017
from pathlib import Path
from typing import Any

from photonics_platform.lake_paths import join_uri, raw_run_key, utc_today

CORE_FIELDS = (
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

DEFECT_CLASSES = ("scratch", "void", "particle", "contamination", "coating")
WAVELENGTHS_NM = (1310.0, 1550.0)
INSERTION_LOSS_FAIL_DB = 3.0
RETURN_LOSS_FAIL_DB = 40.0


@dataclass(frozen=True)
class OpticalTestRecord:
    """One die-level optical measurement."""

    wafer_lot: str
    wafer_id: str
    die_x: int
    die_y: int
    insertion_loss_db: float
    return_loss_db: float
    wavelength_nm: float
    pass_fail: str
    defect_class: str
    measured_at: str
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        extra = payload.pop("extra")
        payload.update(extra)
        return payload


@dataclass(frozen=True)
class GeneratedRun:
    """One JSONL file produced for a wafer lot."""

    wafer_lot: str
    ingest_date: str
    key: str
    uri: str
    row_count: int


def generate_optical_tests(
    *,
    lots: int = 1,
    wafers_per_lot: int = 2,
    dies_x: int = 4,
    dies_y: int = 4,
    lot_prefix: str = "LOT",
    start_lot: int = 1,
    measured_at: datetime | None = None,
    seed: int | None = 7,
    extra_fields: dict[str, Any] | None = None,
    invalid_row_fraction: float = 0.0,
) -> dict[str, list[dict[str, Any]]]:
    """Return optical-test rows grouped by wafer lot.

    ``invalid_row_fraction`` deliberately corrupts that share of rows so
    quarantine behavior can be exercised without hand-editing files.
    """
    if lots < 1 or wafers_per_lot < 1 or dies_x < 1 or dies_y < 1:
        raise ValueError("lots, wafers_per_lot, dies_x, and dies_y must be >= 1")
    if not 0.0 <= invalid_row_fraction <= 1.0:
        raise ValueError("invalid_row_fraction must be between 0 and 1")

    rng = random.Random(seed)
    timestamp = measured_at or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    measured_at_iso = timestamp.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    grouped: dict[str, list[dict[str, Any]]] = {}
    for lot_offset in range(lots):
        wafer_lot = f"{lot_prefix}-{start_lot + lot_offset:03d}"
        rows: list[dict[str, Any]] = []
        for wafer_index in range(1, wafers_per_lot + 1):
            wafer_id = f"W{wafer_index:02d}"
            wavelength = WAVELENGTHS_NM[(wafer_index - 1) % len(WAVELENGTHS_NM)]
            for die_x in range(dies_x):
                for die_y in range(dies_y):
                    rows.append(
                        _measure_die(
                            rng=rng,
                            wafer_lot=wafer_lot,
                            wafer_id=wafer_id,
                            die_x=die_x,
                            die_y=die_y,
                            dies_x=dies_x,
                            dies_y=dies_y,
                            wavelength_nm=wavelength,
                            measured_at=measured_at_iso,
                            extra_fields=extra_fields,
                        ).to_dict()
                    )
        _corrupt_rows(rows, invalid_row_fraction, rng)
        grouped[wafer_lot] = rows
    return grouped


def write_optical_tests(
    output_root: str,
    *,
    ingest_date: date | str | None = None,
    lots: int = 1,
    wafers_per_lot: int = 2,
    dies_x: int = 4,
    dies_y: int = 4,
    seed: int | None = 7,
    extra_fields: dict[str, Any] | None = None,
    invalid_row_fraction: float = 0.0,
    measured_at: datetime | None = None,
    run_ts: str | None = None,
    short_id: str | None = None,
) -> list[GeneratedRun]:
    """Generate rows and write one JSONL object per wafer lot.

    ``output_root`` may be a local directory or an ``s3://bucket`` URI.
    Objects follow D-005:
    ``raw/optical_tests/ingest_date=YYYY-MM-DD/wafer_lot=LOT-XXX/run_<utc_ts>_<short_id>.jsonl``
    """
    ingest = ingest_date or utc_today()
    ingest_str = ingest.isoformat() if isinstance(ingest, date) else ingest
    stamp = run_ts or datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = short_id or uuid.uuid4().hex[:8]
    grouped = generate_optical_tests(
        lots=lots,
        wafers_per_lot=wafers_per_lot,
        dies_x=dies_x,
        dies_y=dies_y,
        seed=seed,
        extra_fields=extra_fields,
        invalid_row_fraction=invalid_row_fraction,
        measured_at=measured_at,
    )

    written: list[GeneratedRun] = []
    for wafer_lot, rows in grouped.items():
        key = raw_run_key(
            ingest_date=ingest_str,
            wafer_lot=wafer_lot,
            run_ts=stamp,
            short_id=run_id,
        )
        uri = join_uri(output_root, key)
        _write_jsonl(uri, rows)
        written.append(
            GeneratedRun(
                wafer_lot=wafer_lot,
                ingest_date=ingest_str,
                key=key,
                uri=uri,
                row_count=len(rows),
            )
        )
    return written


def _measure_die(
    *,
    rng: random.Random,
    wafer_lot: str,
    wafer_id: str,
    die_x: int,
    die_y: int,
    dies_x: int,
    dies_y: int,
    wavelength_nm: float,
    measured_at: str,
    extra_fields: dict[str, Any] | None,
) -> OpticalTestRecord:
    # Edge dies pick up slightly more insertion loss, which is typical of
    # photonic wafer maps and gives the yield queries a realistic gradient.
    edge = die_x in {0, dies_x - 1} or die_y in {0, dies_y - 1}
    insertion = round(rng.uniform(0.8, 2.2) + (0.6 if edge else 0.0), 3)
    return_loss = round(rng.uniform(42.0, 55.0) - (3.0 if edge else 0.0), 3)
    failed = insertion > INSERTION_LOSS_FAIL_DB or return_loss < RETURN_LOSS_FAIL_DB
    defect = rng.choice(DEFECT_CLASSES) if failed else "none"
    extra = dict(extra_fields or {})
    return OpticalTestRecord(
        wafer_lot=wafer_lot,
        wafer_id=wafer_id,
        die_x=die_x,
        die_y=die_y,
        insertion_loss_db=insertion,
        return_loss_db=return_loss,
        wavelength_nm=wavelength_nm,
        pass_fail="FAIL" if failed else "PASS",
        defect_class=defect,
        measured_at=measured_at,
        extra=extra,
    )


def _corrupt_rows(
    rows: list[dict[str, Any]],
    fraction: float,
    rng: random.Random,
) -> None:
    if fraction <= 0 or not rows:
        return
    count = max(1, int(round(len(rows) * fraction)))
    for row in rng.sample(rows, k=min(count, len(rows))):
        # Drop a required measurement so quarantine records
        # error_reason=missing_required_column: insertion_loss_db.
        row.pop("insertion_loss_db", None)


def _write_jsonl(uri: str, rows: list[dict[str, Any]]) -> None:
    body = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows)
    if uri.startswith("s3://"):
        from photonics_platform.etl.io import write_bytes

        write_bytes(uri, body.encode("utf-8"), content_type="application/x-ndjson")
        return
    path = Path(uri)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
