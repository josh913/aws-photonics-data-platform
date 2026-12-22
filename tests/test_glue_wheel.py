"""Glue Python Shell wheel packaging tests (D-009)."""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = REPO_ROOT / "scripts" / "build_glue_wheel.py"
DIST_INFO = "photonics_platform-0.5.2.dist-info"


def test_build_glue_wheel_creates_pep427_archive(tmp_path: Path) -> None:
    completed = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--output-dir", str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    result = json.loads(completed.stdout)
    wheel_path = Path(result["path"])

    assert wheel_path.is_file()
    assert wheel_path.name == "photonics_platform-0.5.2-py3-none-any.whl"
    assert result["md5"]
    assert result["sha256"]

    with zipfile.ZipFile(wheel_path) as archive:
        names = set(archive.namelist())
        metadata = archive.read(f"{DIST_INFO}/METADATA").decode("utf-8")
        wheel = archive.read(f"{DIST_INFO}/WHEEL").decode("utf-8")
        record = archive.read(f"{DIST_INFO}/RECORD").decode("utf-8")

    assert "photonics_platform/__init__.py" in names
    assert f"{DIST_INFO}/METADATA" in names
    assert f"{DIST_INFO}/WHEEL" in names
    assert f"{DIST_INFO}/RECORD" in names
    assert "Name: photonics-platform" in metadata
    assert "Version: 0.5.2" in metadata
    assert "Tag: py3-none-any" in wheel
    assert "Root-Is-Purelib: true" in wheel
    assert f"{DIST_INFO}/RECORD,," in record
    assert "photonics_platform/__init__.py,sha256=" in record


def test_build_glue_wheel_is_reproducible(tmp_path: Path) -> None:
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--output-dir", str(first_dir)],
        check=True,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    second = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--output-dir", str(second_dir)],
        check=True,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )

    assert json.loads(first.stdout)["sha256"] == json.loads(second.stdout)["sha256"]
