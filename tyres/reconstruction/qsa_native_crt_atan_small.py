"""Compatibility imports for the bounded ModMode CRT atan2 reconstruction.

The implementation now lives in :mod:`qsa_native_crt_atan` so the table,
small-ratio, and axis paths share one public module.
"""
from tyres.reconstruction.qsa_native_crt_atan import (
    atan2_non_nan_corner,
    atan2_observed,
    atan2_small_ratio,
    atan2_tiny_normal_ratio,
)

__all__ = (
    "atan2_non_nan_corner",
    "atan2_observed",
    "atan2_small_ratio",
    "atan2_tiny_normal_ratio",
)
