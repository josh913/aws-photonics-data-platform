"""Lambda zip packaging tests for the query API (D-010)."""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = REPO_ROOT / "scripts" / "build_api_lambda.py"


def test_stub_lambda_zip_needs_no_pip(tmp_path: Path) -> None:
    zip_path = tmp_path / "photonics_api_lambda.zip"
    completed = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--stub", "--output", str(zip_path)],
        check=True,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    result = json.loads(completed.stdout)
    assert Path(result["path"]) == zip_path.resolve()
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path) as archive:
        assert "photonics_platform/api/lambda_handler.py" in archive.namelist()
