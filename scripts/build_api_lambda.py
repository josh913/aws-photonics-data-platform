#!/usr/bin/env python3
"""Build the Lambda zip for the FastAPI query service (python3.12, Linux x86_64).

The archive lands at ``infra/modules/query-api/.build/photonics_api_lambda.zip``
and is uploaded to ``photonics-{env}-artifacts`` (D-009, D-010).

``--stub`` writes a tiny placeholder zip with the standard library only so
credential-free ``terraform validate`` can run without pip network downloads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
_SKIP_DIR_NAMES = {"__pycache__", ".pytest_cache", ".ruff_cache"}
_SKIP_SUFFIXES = {".pyc", ".pyo"}
_LAMBDA_PACKAGES = ("fastapi", "mangum", "pydantic")
_PYTHON_VERSION = "3.12"
_PLATFORM = "manylinux2014_x86_64"


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_output_path(root: Path) -> Path:
    return (
        root
        / "infra"
        / "modules"
        / "query-api"
        / ".build"
        / "photonics_api_lambda.zip"
    )


def _write_zip_member(archive: zipfile.ZipFile, arcname: str, data: bytes) -> None:
    info = zipfile.ZipInfo(filename=arcname, date_time=_ZIP_TIMESTAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, data)


def _iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.suffix in _SKIP_SUFFIXES:
            continue
        files.append(path)
    return files


def write_zip(source_dir: Path, zip_path: Path) -> Path:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w") as archive:
        for path in _iter_files(source_dir):
            arcname = path.relative_to(source_dir).as_posix()
            _write_zip_member(archive, arcname, path.read_bytes())
    return zip_path


def build_stub_zip(zip_path: Path) -> Path:
    """Write a placeholder archive that satisfies Terraform file hashes."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w") as archive:
        _write_zip_member(
            archive,
            "photonics_platform/api/lambda_handler.py",
            b'handler = None  # stub package for terraform validate (D-010)\n',
        )
    return zip_path


def _pip_install(target: Path) -> None:
    command = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--upgrade",
        "--target",
        str(target),
        "--platform",
        _PLATFORM,
        "--implementation",
        "cp",
        "--python-version",
        _PYTHON_VERSION,
        "--only-binary=:all:",
        *_LAMBDA_PACKAGES,
    ]
    subprocess.run(command, check=True)


def _copy_package(root: Path, target: Path) -> None:
    source = root / "src" / "photonics_platform"
    destination = target / "photonics_platform"
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )


def build_lambda_zip(zip_path: Path, *, root: Path | None = None) -> Path:
    root = root or repo_root()
    build_dir = zip_path.parent / "package"
    if build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    _pip_install(build_dir)
    _copy_package(root, build_dir)
    return write_zip(build_dir, zip_path)


def terraform_result(zip_path: Path) -> dict[str, str]:
    payload = zip_path.read_bytes()
    return {
        "path": str(zip_path.resolve()),
        "filename": zip_path.name,
        "md5": hashlib.md5(payload).hexdigest(),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Zip path (default: infra/modules/query-api/.build/photonics_api_lambda.zip)",
    )
    parser.add_argument(
        "--stub",
        action="store_true",
        help="Write a stdlib-only placeholder zip for terraform validate.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = repo_root()
    zip_path = args.output or default_output_path(root)
    if args.stub:
        build_stub_zip(zip_path)
    else:
        build_lambda_zip(zip_path, root=root)
    json.dump(terraform_result(zip_path), sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
