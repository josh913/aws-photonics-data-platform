"""Local ETL runner: ``python -m photonics_platform.etl``."""

from photonics_platform.etl.glue_job import main

if __name__ == "__main__":
    raise SystemExit(main())
