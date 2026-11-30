"""Pack source-produced LookupV2 doubles in native record and grid order.

This is a serialization boundary. It does not solve QSA or supply missing
structural and Patch observations.
"""
from __future__ import annotations

import math
import struct
from collections.abc import Sequence


def assemble_lookup_header(baseline_0_8: Sequence[float],
                           volume_9_11: Sequence[float],
                           inverse_12_23: Sequence[float]) -> tuple[float, ...]:
    """Join the three native 24-double header blocks without filling gaps.

    Inputs may come from an independent source solve or from captured native
    boundaries. Their provenance remains the caller's responsibility.
    """
    if tuple(map(len, (baseline_0_8, volume_9_11, inverse_12_23))) != (9, 3, 12):
        raise ValueError("LookupV2 header blocks must have widths 9, 3 and 12")
    header = tuple(baseline_0_8) + tuple(volume_9_11) + tuple(inverse_12_23)
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in header):
        raise ValueError("Finite numeric header words required")
    return header


def lookup_record_bytes(header: Sequence[float],
                        profile: Sequence[float], *,
                        nodes: int) -> bytes:
    """Pack 24 header doubles followed by N flat X/Y/direction-X/Y quartets."""
    if type(nodes) is not int or nodes < 2 or len(header) != 24 or len(profile) != 4 * nodes:
        raise ValueError("24 header doubles and exactly 4*N profile doubles required")
    words = tuple(header) + tuple(profile)
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in words):
        raise ValueError("Finite numeric LookupV2 words required")
    return struct.pack(f"<{len(words)}d", *words)


def lookup_payload(records: Sequence[tuple[Sequence[float], Sequence[float]]],
                   *, nodes: int, axis_counts: tuple[int, int, int]) -> bytes:
    """Pack records with pressure slowest and rotation-squared fastest.

    The caller provides rows in grid order. This function checks the declared
    P×T×R count and does not silently transpose or interpolate records.
    """
    if len(axis_counts) != 3 or any(type(n) is not int or n < 1 for n in axis_counts):
        raise ValueError("Three positive integer axis counts required")
    if len(records) != math.prod(axis_counts):
        raise ValueError("One LookupV2 record per declared grid point required")
    return b"".join(lookup_record_bytes(header, profile, nodes=nodes)
                    for header, profile in records)
