"""Synthetic photonic wafer and optical-test data generator."""

from photonics_platform.data_gen.generator import (
    OpticalTestRecord,
    generate_optical_tests,
    write_optical_tests,
)

__all__ = [
    "OpticalTestRecord",
    "generate_optical_tests",
    "write_optical_tests",
]
