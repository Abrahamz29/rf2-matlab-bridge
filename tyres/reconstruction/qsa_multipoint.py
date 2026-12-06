"""Bind completed QSA observations to one finite pressure/temperature/speed grid."""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
import hashlib
from itertools import product
import math
from pathlib import Path
import struct

from .native_calculated_output import DOUBLE_PTR, Completed, SolvedPatch, SolvedPoint, array
from .qsa_convergence import native_total_mass
from .qsa_geometry import geometry_from_tgm
from .qsa_patch_case_producer import SolvedPatchTest
from .qsa_patch_force_defaults_v2 import patch_test_forces_v2
from .qsa_patch_source_setup import _axis_value
from .qsa_patch_structural_grid import case_grid_coordinate, prepare_patch_from_profiles
from .qsa_preparation import _field
from .qsa_source_init import initialize_source


AXES = ("GaugePressure", "CarcassTemperature", "RotationSquared")
PLANE_NORMAL = (0., 1., 0.)
OUTER_PRESSURE_PA = 101325.


@dataclass(frozen=True)
class CompletedPatchCase:
    case: int
    tests: tuple[SolvedPatchTest, ...]
    completion: tuple[Completed, ...]


def _words(values):
    return struct.pack(f"<{len(values)}d", *values)


def _completed(value, block, threshold=None):
    return (isinstance(value, Completed) and type(value.steps) is int
            and 0 < value.steps <= 0xffffffff and value.steps % block == 0
            and math.isfinite(value.residual) and math.isfinite(value.threshold)
            and 0. <= value.residual <= value.threshold and value.threshold > 0.
            and (threshold is None or value.threshold == threshold))


def _reduce_case(dll, index, tests, completion, reference, sections, mid_step):
    nodes = len(reference)
    samples = 10 * nodes * 13
    raw_samples = dll.rf2_patch_raw_samples
    raw_samples.argtypes = [ct.c_int, *([DOUBLE_PTR] * 6)]
    raw_samples.restype = ct.c_int
    reduce_case = dll.rf2_qsa_reduce_patch_case
    reduce_case.argtypes = [ct.c_int, ct.c_int, *([DOUBLE_PTR] * 4), ct.c_double,
                            *([DOUBLE_PTR] * 3), ct.POINTER(ct.c_float)]
    reduce_case.restype = ct.c_int
    values = tuple(tuple(test.load_volume) for test in tests)
    prepared = array(ct.c_double, samples, (x for test in tests for row in test.prepared_coordinate for x in row))
    xyz = array(ct.c_double, samples * 3, (v for test in tests for row in test.solved_positions
                                        for point in row for v in point))
    loads = array(ct.c_double, samples, (x for test in tests for row in test.contact_loads for x in row))
    heights = array(ct.c_double, 10, (test.plane_height for test in tests))
    normals = array(ct.c_double, 30, (x for test in tests for x in test.plane_normal))
    raw = (ct.c_double * (samples * 4))()
    status = raw_samples(nodes, prepared, xyz, loads, heights, normals, raw)
    if status:
        raise ValueError(f"Native Patch case {index} sample preparation failed ({status})")
    profile = array(ct.c_double, nodes * 2, (x for row in reference for x in row))
    headers = array(ct.c_double, 32, (*tests[0].header_first16, *tests[-1].header_first16))
    volume = array(ct.c_double, 20, (x for pair in values for x in pair))
    areas = (ct.c_double * nodes)()
    processed = (ct.c_double * (samples * 4))()
    r = (ct.c_double * 16)()
    d = (ct.c_float * (nodes * 12 * 13))()
    status = reduce_case(nodes, sections, profile, raw, headers, volume, mid_step, areas, processed, r, d)
    if status:
        raise ValueError(f"Native Patch case {index} reduction failed ({status})")
    return SolvedPatch(index, mid_step, tuple(r), tuple(d), values, tuple(completion))


def point_from_completed_tests(condition, completed_tests, step_counts):
    """Convert measured solver observations after the caller validates lineage.

    The five case-local step counts come from the corresponding completion
    events. The prescribed condition is in Pa gauge, K, and (rad/s)^2.
    """
    completed_tests, steps = tuple(completed_tests), tuple(step_counts)
    if len(completed_tests) != 5 or len(steps) != 5:
        raise ValueError("Five structural observations with their step counts are required")
    observations, convergence = [], []
    for case, (observed, count) in enumerate(zip(completed_tests, steps, strict=True)):
        metric = observed["completion"]
        row = Completed(count, metric["combined_error"], metric["threshold"])
        if (observed["test_index"] != case or metric.get("complete") is not True
                or not _completed(row, 1000 if case < 3 else 100)):
            raise ValueError(f"Structural case {case} did not complete on its solver boundary")
        center = tuple(observed["ring"]["center"])
        rotation = tuple(observed["ring"]["rotation"])
        observations.append((center, rotation))
        convergence.append(row)
    baseline = tuple(completed_tests[0]["header0_11"][:9])
    profile = tuple(completed_tests[0]["lookup_profile_f64"])
    return SolvedPoint(tuple(condition), baseline, profile, tuple(observations), tuple(convergence))


class MultipointQsaGrid:
    """A complete source grid, before running and reducing its Patch cases.

    Pass `profiles` to the existing Patch source preparation routines. The
    caller is responsible for admitting checked source checkpoints and for
    carrying the native solver history across points and contact tests.
    """

    def __init__(self, model, points):
        self.model = model.require_valid()
        self.axes = tuple(tuple(model.axes[name]) for name in AXES)
        self.axis_counts = tuple(map(len, self.axes))
        if min(self.axis_counts) < 2:
            raise ValueError("Finite multipoint export requires at least two values on each QSA axis")
        if self.axes[0][0] <= -OUTER_PRESSURE_PA or self.axes[1][0] <= 0 or self.axes[2][0] < 0:
            raise ValueError("Positive absolute pressure and temperature and nonnegative squared speed required")
        rows = tuple(points)
        if len(rows) != math.prod(self.axis_counts):
            raise ValueError("One completed structural point per full Cartesian grid node required")
        self.node_count = len(model.nodes)
        self.reference = initialize_source(model)
        self.sections = self.reference["sections"]
        if self.reference["layers"] < 2 or self.sections < 13:
            raise ValueError("PatchV1 requires separate inner and outer layers and at least thirteen sections")
        self.total_mass = native_total_mass(self.reference["masses"])
        self.ring_factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
        self.reference_outer = tuple(tuple(node.outer[:2]) for node in geometry_from_tgm(model))
        self.patch_forces = patch_test_forces_v2(model)
        self.points = tuple(self._admit_point(point, condition)
                            for point, condition in zip(rows, product(*self.axes), strict=True))
        self.profiles = tuple(point.profile for point in self.points)
        self.patch_conditions = tuple(self._patch_condition(case) for case in range(11))
        for axis in range(3):
            low, high = self.patch_conditions[2 * axis + 1:2 * axis + 3]
            if not low[axis] < self.patch_conditions[0][axis] < high[axis]:
                raise ValueError(f"{AXES[axis]} collapses native Patch quarter conditions")

    def _admit_point(self, point, condition):
        if not isinstance(point, SolvedPoint) or _words(point.condition) != _words(condition):
            raise ValueError(f"Expected ordered completed structural point {condition}")
        baseline, profile = tuple(point.baseline), tuple(point.profile)
        observations = tuple((tuple(center), tuple(rotation)) for center, rotation in point.observations)
        completion = tuple(point.completion)
        if (len(baseline) != 9 or baseline[8] <= 0. or len(profile) != 4 * self.node_count
                or len(observations) != 5 or len(completion) != 5
                or any(len(center) != 3 or len(rotation) != 3 for center, rotation in observations)):
            raise ValueError(f"Incomplete structural baseline, profile or ring observations at {condition}")
        if (not all(math.isfinite(value) for value in (*baseline, *profile))
                or not all(math.isfinite(value) for pair in observations for row in pair for value in row)
                or _words(baseline[3:5]) != _words((observations[0][0][0], observations[0][1][0]))):
            raise ValueError(f"Invalid structural Case0 geometry, volume or ring observation at {condition}")
        for index, value in enumerate(completion):
            axisymmetric = index < 3
            threshold = (self.total_mass + 8.0) * (1e-5 if axisymmetric else .001)
            if not _completed(value, 1000 if axisymmetric else 100, threshold):
                raise ValueError(f"Incomplete structural case {index} at {condition}")
        return SolvedPoint(condition, baseline, profile, observations, completion)

    def _patch_condition(self, case):
        position = case_grid_coordinate(case, self.axis_counts)
        pressure, temperature, speed2 = (_axis_value(axis, offset)
                                        for axis, offset in zip(self.axes, position, strict=True))
        speed = math.sqrt(speed2)
        return (pressure + OUTER_PRESSURE_PA) - OUTER_PRESSURE_PA, temperature, speed * speed

    def patch_case(self, case):
        """Return the case's exact prepared plane sweep and PatchR condition."""
        sweep = prepare_patch_from_profiles(self.profiles, axis_counts=self.axis_counts,
            nodes=self.node_count, case=case, sections=self.sections, normal=PLANE_NORMAL)
        return {**sweep, "header_condition": self.patch_conditions[case]}

    def reduce_patches(self, raw_cases, encoder):
        """Reduce 11 ordered, converged ten-test cases against this same grid."""
        raw_cases = tuple(raw_cases)
        if len(raw_cases) != 11:
            raise ValueError("All eleven completed Patch cases are required")
        mid_sweep = self.patch_case(0)
        mid_step = mid_sweep["nominal_deflection_step_m"]
        threshold = (self.total_mass + 8.0) * .001
        x_force, z_force = self.patch_forces
        signed_forces = ((0., 0.),) * 7 + ((-x_force, 0.), (x_force, 0.), (0., -z_force), (0., z_force))
        result = []
        for index, case in enumerate(raw_cases):
            if (not isinstance(case, CompletedPatchCase) or case.case != index
                    or len(case.tests) != 10 or len(case.completion) != 10):
                raise ValueError(f"Expected ten ordered completed tests for Patch case {index}")
            sweep = mid_sweep if index == 0 else self.patch_case(index)
            for test, (obs, status) in enumerate(zip(case.tests, case.completion, strict=True)):
                block = 100
                if (index and getattr(encoder, "short_patch_confirmation", False)
                        and isinstance(status, Completed) and status.steps in (20, 40)):
                    block = status.steps
                if (not isinstance(obs, SolvedPatchTest) or obs.completed is not True
                        or not _completed(status, block, threshold)):
                    raise ValueError(f"Incomplete Patch case {index}, test {test}")
                if (len(obs.header_first16) != 16 or len(obs.load_volume) != 2
                        or len(obs.solved_positions) != self.node_count
                        or len(obs.contact_loads) != self.node_count
                        or any(len(row) != 13 for row in obs.contact_loads)
                        or any(len(row) != 13 or any(len(position) != 3 for position in row)
                               for row in obs.solved_positions)):
                    raise ValueError(f"Invalid Patch sample dimensions for case {index}, test {test}")
                if (tuple(obs.plane_normal) != PLANE_NORMAL
                        or obs.plane_height != sweep["plane_heights_m"][test]
                        or tuple(map(tuple, obs.prepared_coordinate)) != sweep["prepared_penetrations_m"][test]
                        or _words(obs.header_first16[2:5]) != _words(sweep["header_condition"])
                        or tuple(obs.header_first16[7:9]) != signed_forces[index]):
                    raise ValueError(f"Patch case {index}, test {test} was prepared from different grid controls")
            result.append(_reduce_case(encoder.dll, index, case.tests, case.completion,
                                       self.reference_outer, self.sections, mid_step))
        return tuple(result)

    def render(self, encoder, raw_cases):
        template = Path(self.model.source).read_bytes()
        if hashlib.sha256(template).hexdigest() != self.model.sha256:
            raise ValueError("The source TGM changed after the structural grid was admitted")
        patches = self.reduce_patches(raw_cases, encoder)
        return encoder.render(template, self.points, patches,
                              reference_positions=self.reference["positions"],
                              masses=self.reference["masses"], ring_factors=self.ring_factors)
