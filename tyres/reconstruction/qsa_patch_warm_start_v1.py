"""Pure native-order PatchV1 start-position selector.

Static route: ModMode 0x14099f260.c:2343-2501. The native reset rebuilds
mass/reference mesh, zeros node dynamics, and only then restores/predicts
positions for Patch tests 1..9. This module selects positions only; callers
must build the reset state and carry global controller history separately.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import struct
from typing import Sequence

Position = tuple[float, float, float]


def patch_auto_id(case: int, test: int, *, structural_test_count: int) -> int:
    """Outer QSA automated ID, distinct from internal 1_000_000+case*10+test."""
    if type(case) is not int or case not in range(11):
        raise ValueError("Patch case must be 0..10")
    if type(test) is not int or test not in range(10):
        raise ValueError("Patch test must be 0..9")
    if (type(structural_test_count) is not int or structural_test_count < 5 or
            structural_test_count % 5):
        raise ValueError("Structural test count must be 5 times gridpoint count")
    return structural_test_count + case * 10 + test


def _positions(value: Sequence[Sequence[float]], *, name: str) -> tuple[Position, ...]:
    if not isinstance(value, (tuple, list)) or not value:
        raise ValueError(f"{name} must be a nonempty position sequence")
    result: list[Position] = []
    for row in value:
        if (not isinstance(row, (tuple, list)) or len(row) != 3 or
                any(type(x) is not float or not math.isfinite(x) for x in row)):
            raise ValueError(f"{name} needs finite binary64 XYZ triples")
        result.append((row[0], row[1], row[2]))
    return tuple(result)


def positions_sha256(value: Sequence[Sequence[float]]) -> str:
    """SHA-256 of row-major little-endian binary64 XYZ, without JSON rounding."""
    rows = _positions(value, name="positions")
    digest = hashlib.sha256()
    for row in rows:
        digest.update(struct.pack("<ddd", *row))
    return digest.hexdigest()


@dataclass(frozen=True)
class PatchPositionCache:
    """Terminal snapshots corresponding to native current QSA and +0x2a0.

    ``latest_auto_id`` is the QSA +0x258 ID at the predecessor's completion.
    ``previous_auto_id`` models QSA +0x298. No snapshot is synthesized.
    """

    latest_auto_id: int
    latest_positions: tuple[Position, ...]
    previous_auto_id: int | None = None
    previous_positions: tuple[Position, ...] | None = None


@dataclass(frozen=True)
class PatchWarmStart:
    positions: tuple[Position, ...]
    branch: str
    proof: dict[str, object]


def select_patch_start_positions(*, case: int, test: int,
                                 structural_test_count: int,
                                 fresh_positions: Sequence[Sequence[float]],
                                 cache: PatchPositionCache | None) -> PatchWarmStart:
    """Select native Patch start coordinates after a separately built reset.

    Test0 is fresh. Test1 restores the preceding solved positions. Tests2..9
    use ``2*latest-previous`` iff +0x298 matches old +0x258 minus one and
    the previous cache has the full mesh length; otherwise they restore latest.
    Multiplication and subtraction are separate binary64 operations.
    """
    requested_id = patch_auto_id(case, test,
                                 structural_test_count=structural_test_count)
    fresh = _positions(fresh_positions, name="fresh_positions")
    common: dict[str, object] = {
        "case": case, "test": test, "requested_auto_id": requested_id,
        "structural_test_count": structural_test_count,
        "node_count": len(fresh), "fresh_sha256": positions_sha256(fresh),
        "native_route": "0x14099f260.c:2343-2501",
    }
    if test == 0:
        return PatchWarmStart(fresh, "fresh_test0", {
            **common, "branch": "fresh_test0", "selected_sha256": positions_sha256(fresh),
            "cache_used": False,
        })
    if not isinstance(cache, PatchPositionCache):
        raise ValueError("Patch successor needs an explicit terminal cache")
    if type(cache.latest_auto_id) is not int or cache.latest_auto_id != requested_id - 1:
        raise ValueError("Latest terminal ID must be the immediate predecessor")
    latest = _positions(cache.latest_positions, name="latest_positions")
    if len(latest) != len(fresh):
        raise ValueError("Latest terminal position count differs from reset mesh")
    cache_id_valid = (type(cache.previous_auto_id) is int and
                      cache.previous_auto_id == cache.latest_auto_id - 1)
    previous: tuple[Position, ...] | None = None
    cache_shape_valid = False
    if test >= 2 and cache.previous_positions is not None:
        previous = _positions(cache.previous_positions, name="previous_positions")
        cache_shape_valid = len(previous) == len(fresh)
    if test >= 2 and cache_id_valid and cache_shape_valid:
        assert previous is not None
        selected = tuple((2.0 * a[0] - b[0],
                          2.0 * a[1] - b[1],
                          2.0 * a[2] - b[2])
                         for a, b in zip(latest, previous))
        if any(not math.isfinite(x) for row in selected for x in row):
            raise ValueError("Extrapolated Patch position is nonfinite")
        branch = "extrapolated_two_terminal"
    else:
        selected = latest
        branch = "restored_latest_test1" if test == 1 else "restored_latest_cache_fallback"
    proof = {**common, "branch": branch, "cache_used": True,
             "latest_auto_id": cache.latest_auto_id,
             "latest_sha256": positions_sha256(latest),
             "previous_auto_id": cache.previous_auto_id,
             "previous_sha256": positions_sha256(previous) if previous is not None else None,
             "cache_index_valid": cache_id_valid,
             "cache_shape_valid": cache_shape_valid,
             "selected_sha256": positions_sha256(selected)}
    return PatchWarmStart(selected, branch, proof)
