"""CLI for the synthetic optical-test generator.

Examples:
    python -m photonics_platform.data_gen --output ./lake --lots 2
    python -m photonics_platform.data_gen --output s3://photonics-dev-raw --lots 1
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime

try:
    from datetime import UTC
except ImportError:  # Glue Python Shell 3.9 (D-009)
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017
from typing import Any

from photonics_platform.data_gen.generator import write_optical_tests


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m photonics_platform.data_gen",
        description="Generate synthetic photonic wafer optical-test JSONL runs.",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Local directory or s3://bucket root that will receive raw/optical_tests/...",
    )
    parser.add_argument("--lots", type=int, default=1, help="Number of wafer lots to generate.")
    parser.add_argument("--wafers-per-lot", type=int, default=2)
    parser.add_argument("--dies-x", type=int, default=4)
    parser.add_argument("--dies-y", type=int, default=4)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument(
        "--ingest-date",
        default=None,
        help="Partition date YYYY-MM-DD. Defaults to today's UTC date.",
    )
    parser.add_argument(
        "--measured-at",
        default=None,
        help="UTC ISO-8601 timestamp applied to every row. Defaults to now.",
    )
    parser.add_argument(
        "--extra-field",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Additive optional column for schema-evolution tests. Repeatable.",
    )
    parser.add_argument(
        "--invalid-row-fraction",
        type=float,
        default=0.0,
        help="Fraction of rows that drop insertion_loss_db, for quarantine drills.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    extra_fields = _parse_extra_fields(args.extra_field)
    measured_at = _parse_measured_at(args.measured_at)
    runs = write_optical_tests(
        args.output,
        ingest_date=args.ingest_date,
        lots=args.lots,
        wafers_per_lot=args.wafers_per_lot,
        dies_x=args.dies_x,
        dies_y=args.dies_y,
        seed=args.seed,
        extra_fields=extra_fields or None,
        invalid_row_fraction=args.invalid_row_fraction,
        measured_at=measured_at,
    )
    print(json.dumps([run.__dict__ for run in runs], indent=2))
    return 0


def _parse_extra_fields(pairs: list[str]) -> dict[str, Any]:
    extra: dict[str, Any] = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"extra field must be KEY=VALUE, got {pair!r}")
        key, value = pair.split("=", 1)
        extra[key] = value
    return extra


def _parse_measured_at(value: str | None) -> datetime | None:
    if value is None:
        return None
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
