"""AWS Glue Python Shell job for optical-test raw-to-curated ETL.

The job is a thin wrapper around ``run_etl`` so the schema contract and
quarantine rules stay in the library modules that unit tests already cover
(D-005, D-006). Glue supplies the lake URIs as job arguments.

Required job arguments:
    --RAW_URI           s3://photonics-{env}-raw
    --CURATED_URI       s3://photonics-{env}-curated
    --QUARANTINE_URI    s3://photonics-{env}-raw

Optional:
    --INGEST_DATE       YYYY-MM-DD filter; omit to process every raw run.
"""

from __future__ import annotations

import sys

from photonics_platform.etl.transform import run_etl


def resolve_args(argv: list[str] | None = None) -> dict[str, str]:
    """Read Glue job arguments, with a local argparse fallback for dry runs."""
    argv = list(sys.argv if argv is None else argv)
    try:
        from awsglue.utils import getResolvedOptions
    except ImportError:
        return _local_args(argv)

    required = ["RAW_URI", "CURATED_URI", "QUARANTINE_URI"]
    optional = ["INGEST_DATE"]
    present_optional = [name for name in optional if f"--{name}" in argv]
    resolved = getResolvedOptions(argv, required + present_optional)
    return {key: resolved[key] for key in required + present_optional}


def main(argv: list[str] | None = None) -> int:
    args = resolve_args(argv)
    result = run_etl(
        raw_root=args["RAW_URI"],
        curated_root=args["CURATED_URI"],
        quarantine_root=args["QUARANTINE_URI"],
        ingest_date=args.get("INGEST_DATE") or None,
    )
    print(
        "optical ETL complete: "
        f"raw_files={result.raw_files} "
        f"accepted_rows={result.accepted_rows} "
        f"quarantined_rows={result.quarantined_rows} "
        f"batch_quarantines={result.batch_quarantines}"
    )
    return 0


def _local_args(argv: list[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    index = 1
    while index < len(argv):
        token = argv[index]
        if token.startswith("--") and index + 1 < len(argv):
            parsed[token[2:]] = argv[index + 1]
            index += 2
            continue
        index += 1
    missing = [name for name in ("RAW_URI", "CURATED_URI", "QUARANTINE_URI") if name not in parsed]
    if missing:
        raise SystemExit(f"missing required arguments: {', '.join(missing)}")
    return parsed


if __name__ == "__main__":
    raise SystemExit(main())
