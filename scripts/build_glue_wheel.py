#!/usr/bin/env python3
"""Build a reproducible, zero-dependency Glue Python Shell wheel.

Glue Python Shell ``--extra-py-files`` installs ``.whl`` or ``.egg`` packages.
A ``.zip`` is downloaded and left off ``sys.path`` (D-009).

This script uses only the Python standard library so local Terraform,
CloudShell, and GitHub Actions can build the wheel without extra pip packages.
It prints a JSON object for Terraform ``data "external"``.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import zipfile
from pathlib import Path

# PEP 427 / ZIP epoch keeps the archive bytes stable across rebuilds.
_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
_SKIP_DIR_NAMES = {"__pycache__", ".pytest_cache", ".ruff_cache"}
_SKIP_SUFFIXES = {".pyc", ".pyo"}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def read_project_version(root: Path) -> str:
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    in_project = False
    for raw_line in pyproject.splitlines():
        line = raw_line.strip()
        if line == "[project]":
            in_project = True
            continue
        if in_project and line.startswith("["):
            break
        if in_project and line.startswith("version"):
            _, _, value = line.partition("=")
            return value.strip().strip('"').strip("'")
    raise SystemExit("pyproject.toml is missing [project] version")


def default_output_dir(root: Path) -> Path:
    return root / "infra" / "modules" / "data-lake" / ".build"


def wheel_filename(version: str) -> str:
    return f"photonics_platform-{version}-py3-none-any.whl"


def dist_info_dir(version: str) -> str:
    return f"photonics_platform-{version}.dist-info"


def _record_hash(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _iter_package_files(package_root: Path) -> list[tuple[str, bytes]]:
    files: list[tuple[str, bytes]] = []
    for path in sorted(package_root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.suffix in _SKIP_SUFFIXES:
            continue
        relative = path.relative_to(package_root.parent).as_posix()
        files.append((relative, path.read_bytes()))
    return files


def _metadata(version: str) -> bytes:
    # Glue Python Shell 3.9 must be able to install this wheel (D-009).
    text = (
        "Metadata-Version: 2.1\n"
        "Name: photonics-platform\n"
        f"Version: {version}\n"
        "Summary: AWS Photonics Data & ML Platform Glue ETL library\n"
        "Requires-Python: >=3.9\n"
    )
    return text.encode("utf-8")


def _wheel_metadata() -> bytes:
    text = (
        "Wheel-Version: 1.0\n"
        "Generator: photonics-platform build_glue_wheel\n"
        "Root-Is-Purelib: true\n"
        "Tag: py3-none-any\n"
    )
    return text.encode("utf-8")


def _write_zip_member(archive: zipfile.ZipFile, arcname: str, data: bytes) -> None:
    info = zipfile.ZipInfo(filename=arcname, date_time=_ZIP_TIMESTAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, data)


def build_wheel(output_dir: Path, *, root: Path | None = None) -> Path:
    root = root or repo_root()
    version = read_project_version(root)
    package_root = root / "src" / "photonics_platform"
    if not (package_root / "__init__.py").is_file():
        raise SystemExit(f"missing package sources at {package_root}")

    members = _iter_package_files(package_root)
    dist_info = dist_info_dir(version)
    members.extend(
        [
            (f"{dist_info}/METADATA", _metadata(version)),
            (f"{dist_info}/WHEEL", _wheel_metadata()),
        ]
    )

    record_lines = [
        f"{name},sha256={_record_hash(data)},{len(data)}" for name, data in members
    ]
    record_name = f"{dist_info}/RECORD"
    record_lines.append(f"{record_name},,")
    record_bytes = ("\n".join(record_lines) + "\n").encode("utf-8")
    members.append((record_name, record_bytes))

    output_dir.mkdir(parents=True, exist_ok=True)
    wheel_path = output_dir / wheel_filename(version)
    with zipfile.ZipFile(wheel_path, "w") as archive:
        for name, data in members:
            _write_zip_member(archive, name, data)
    return wheel_path


def terraform_result(wheel_path: Path) -> dict[str, str]:
    payload = wheel_path.read_bytes()
    return {
        "path": str(wheel_path.resolve()),
        "filename": wheel_path.name,
        "md5": hashlib.md5(payload).hexdigest(),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for the built wheel (default: infra/modules/data-lake/.build)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = repo_root()
    output_dir = args.output_dir or default_output_dir(root)
    wheel_path = build_wheel(output_dir, root=root)
    json.dump(terraform_result(wheel_path), sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
