"""Produce one PatchV1 R/D case from ten explicitly solved contact tests.

This composes native-order raw sample projection, area/fallback/cross-profile
processing, R reduction and 13-sample D generation. It deliberately does not
solve the nonlinear contact tests or invent the prepared plane coordinates.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from .qsa_patch_cross_fill import fill_patch_contact_records
from .qsa_patch_d import patch_d_case
from .qsa_patch_test_area import patch_node_load_density_with_fallback, patch_profile_area
from .qsa_volume import patch_r_from_test_records


@dataclass(frozen=True)
class SolvedPatchTest:
    """One converged test's prepared coordinates and solved outer nodes.

    The producer does not treat ``completed`` as a proof; the caller must
    validate the solver's completion gate and document provenance separately.
    """

    prepared_coordinate: tuple[tuple[float, ...], ...]
    solved_positions: tuple[tuple[tuple[float, float, float], ...], ...]
    contact_loads: tuple[tuple[float, ...], ...]
    plane_height: float
    plane_normal: tuple[float, float, float]
    header_first16: tuple[float, ...]
    load_volume: tuple[float, float]
    completed: bool


def _raw_samples(test: SolvedPatchTest, nodes: int):
    if (type(test.completed) is not bool or not test.completed or
            len(test.prepared_coordinate) != nodes or
            len(test.solved_positions) != nodes or
            len(test.contact_loads) != nodes or
            len(test.plane_normal) != 3 or len(test.header_first16) != 16 or
            len(test.load_volume) != 2 or
            any(len(row) != 13 for row in test.prepared_coordinate) or
            any(len(row) != 13 for row in test.solved_positions) or
            any(len(row) != 13 for row in test.contact_loads) or
            any(len(position) != 3 for row in test.solved_positions
                for position in row)):
        raise ValueError("Ten completed tests need explicit 13-position outer states")
    values = (test.plane_height, *test.plane_normal, *test.header_first16,
              *test.load_volume)
    if not all(map(math.isfinite, values)):
        raise ValueError("Finite contact-test controls and summary required")
    nx, ny, nz = test.plane_normal
    result = []
    for node in range(nodes):
        row = []
        for circ in range(13):
            coordinate = float(test.prepared_coordinate[node][circ])
            position = test.solved_positions[node][circ]
            load = float(test.contact_loads[node][circ])
            if not all(map(math.isfinite, (coordinate, *position, load))):
                raise ValueError("Finite prepared and solved node samples required")
            x, y, z = position
            penetration = test.plane_height - ((y * ny + nx * x) + z * nz)
            row.append((coordinate, penetration, load, 0.0))
        result.append(tuple(row))
    return tuple(result)


def produce_patch_case(tests: Sequence[SolvedPatchTest],
                       profile: Sequence[tuple[float, float]],
                       *, sections: int, deflection_step: float) -> dict:
    """Return raw/processed records and native-order R16/D float32 payload.

    ``profile`` is one outer axial-X/radial-Y cross-section. The caller must
    provide ten tests in increasing load-step order and one completed solver
    state per test. No native packet is read by this pure function.
    """
    tests = tuple(tests)
    profile = tuple(profile)
    if (len(tests) != 10 or len(profile) < 3 or
            not isinstance(sections, int) or sections < 13 or
            not math.isfinite(deflection_step) or deflection_step <= 0):
        raise ValueError("Ten tests, profile, sections and positive step required")
    raw = tuple(_raw_samples(test, len(profile)) for test in tests)
    areas = patch_profile_area(profile, sections)
    processed = [[[list(sample) for sample in node] for node in test]
                 for test in raw]
    for node in range(len(profile)):
        positions = tuple(tuple(raw[test][node][circ][0] for circ in range(13))
                          for test in range(10))
        loads = tuple(tuple(raw[test][node][circ][2] for circ in range(13))
                      for test in range(10))
        densities = patch_node_load_density_with_fallback(
            positions, loads, areas[node])
        for test in range(10):
            for circ in range(13):
                processed[test][node][circ][3] = densities[test][circ]
    processed = fill_patch_contact_records(processed)
    materials = tuple(tuple(tuple((processed[test][node][circ][0],
                                   processed[test][node][circ][3])
                                  for circ in range(13))
                            for test in range(10))
                      for node in range(len(profile)))
    d = patch_d_case(materials, deflection_step)
    r = patch_r_from_test_records(
        tests[0].header_first16, tests[9].header_first16,
        tuple(raw[0][node][6][0] for node in range(len(profile))),
        tuple(raw[9][node][6][0] for node in range(len(profile))),
        tuple(test.load_volume for test in tests))
    return {"raw_records": raw, "processed_records": processed,
            "profile_areas_m2": areas, "patch_r16": r["patch_r16"],
            "patch_d13_f32": d,
            "volume_fit_status": r["volume_fit"]["solve"].status,
            "center_pair_indices": r["center_pair_indices"],
            "source_scope": "ten supplied completed test states; nonlinear solve and prepared coordinates are caller inputs"}
