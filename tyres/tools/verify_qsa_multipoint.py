"""Verify distinct grid corners, Patch scheduling and native Lookup volume math."""

import argparse
import ctypes as ct
from dataclasses import replace
from itertools import product
import json
import math
from pathlib import Path
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from audit_r1_lookup_volume_blend import R1, audit
from tgm_container_schema import inspect
from verify_qsa_calculated_output import archived_fixture, finite_fixture, rejects
from tyres.reconstruction.native_calculated_output import CalculatedTgmEncoder, Completed
from tyres.reconstruction.qsa_multipoint import AXES, CompletedPatchCase, MultipointQsaGrid, point_from_completed_tests
from tyres.reconstruction.qsa_patch_case_producer import SolvedPatchTest, produce_patch_case
from tyres.reconstruction.qsa_patch_source_setup import _axis_value
from tyres.reconstruction.qsa_patch_structural_grid import case_grid_coordinate
from tyres.reconstruction.qsa_volume import VolumeCase, fit_patch_volume, lookup_volume_coefficients, sum_contact_normal_force
from tyres.reconstruction.tgm_input import load_tgm


def fixture_point(point, condition, index, corner):
    p, t, w = corner
    change = .001 * p + .002 * t + .004 * w + .0007 * p * t * w
    profile = list(point.profile)
    last = len(profile) // 4 - 1
    for node in range(last + 1):
        profile[4 * node + 1] -= (1. - abs(2. * node / last - 1.)) * change
    baseline = (*point.baseline[:8], point.baseline[8] + .0002 * index)
    tests = []
    for case, ((center, rotation), completed) in enumerate(zip(point.observations, point.completion, strict=True)):
        tests.append(dict(test_index=case, ring=dict(center=center, rotation=rotation),
            completion=dict(complete=True, combined_error=completed.residual, threshold=completed.threshold)))
    tests[0].update(header0_11=(*baseline, 0., 0., 0.), lookup_profile_f64=tuple(profile))
    return point_from_completed_tests(condition, tests, [done.steps for done in point.completion])


def fixture_patch(grid, index):
    sweep = grid.patch_case(index)
    fx, fz = grid.patch_forces
    forces = ((0., 0.),) * 7 + ((-fx, 0.), (fx, 0.), (0., -fz), (0., fz))
    reports = []
    for test, height in enumerate(sweep["plane_heights_m"]):
        depths = sweep["prepared_penetrations_m"][test]
        positions = tuple(tuple((0., height - .7 * depth, 0.) for depth in row) for row in depths)
        loads = tuple(tuple(2. + .11 * n + .08 * j + .09 * index + .7 * test
                            for j in range(13)) for n in range(grid.node_count))
        total = sum_contact_normal_force(value for row in loads for value in row)
        gas = (.034 + index * .00029) - ((1 + index) * 1.8e-9) * total - 1.1e-13 * total * total
        header = (test * .00004, (2. * math.pi) / grid.sections, *sweep["header_condition"],
                  0., test * .0001, *forces[index], *((0.,) * 7))
        reports.append(SolvedPatchTest(depths, positions, loads, height, (0., 1., 0.), header,
                                       (total, gas), True))
    return CompletedPatchCase(index, tuple(reports), (Completed(100, 0., (grid.total_mass + 8.) * .001),) * 10)


def verify_distinct_grid(library):
    template, first, archived_patches, *_ = archived_fixture()
    template, _, _, axes = finite_fixture(template, first, archived_patches)
    corners = tuple(product(range(2), repeat=3))
    points = tuple(fixture_point(first, condition, index, corner)
                   for index, (condition, corner) in enumerate(zip(product(*axes), corners, strict=True)))
    with tempfile.TemporaryDirectory(dir=ROOT / "tyres/output") as folder:
        tgm = Path(folder) / "fixture.tgm"
        tgm.write_bytes(template)
        model = load_tgm(tgm)
        rejects(lambda: MultipointQsaGrid(model, points[::-1]), "ordered completed structural point")
        rejects(lambda: MultipointQsaGrid(model, points[:-1]), "Cartesian grid")
        grid = MultipointQsaGrid(model, points)
        mid = grid.patch_case(0)
        low_pressure = grid.patch_case(1)
        middle_node = grid.node_count // 2
        third_lane = middle_node * 4 + 1
        radii = [point.profile[third_lane] for point in points]
        assert len(set(radii)) == 8
        assert math.isclose(mid["outer_profile"][middle_node][1], math.fsum(radii) / 8., rel_tol=0., abs_tol=1e-15)
        low_radius = .75 * math.fsum(radii[:4]) / 4. + .25 * math.fsum(radii[4:]) / 4.
        assert math.isclose(low_pressure["outer_profile"][middle_node][1], low_radius, rel_tol=0., abs_tol=1e-15)
        assert len(set(grid.patch_conditions[:7])) == 7
        assert mid["nominal_deflection_step_m"] != low_pressure["nominal_deflection_step_m"]

        patches = tuple(fixture_patch(grid, case) for case in range(11))
        encoder = CalculatedTgmEncoder(library)
        rejects(lambda: grid.reduce_patches(patches[:-1], encoder), "All eleven")
        wrong_obs = replace(patches[0].tests[0], plane_height=low_pressure["plane_heights_m"][0])
        wrong_case = replace(patches[0], tests=(wrong_obs, *patches[0].tests[1:]))
        rejects(lambda: grid.reduce_patches((wrong_case, *patches[1:]), encoder), "different grid controls")
        output = grid.render(encoder, patches)

    tables = tuple(VolumeCase(*grid.patch_conditions[case],
        fit_patch_volume(tuple(row.load_volume for row in patch.tests))["patch_r10_13"])
        for case, patch in enumerate(patches[:7]))
    assert len({table.coefficients for table in tables}) == 7
    stride = 24 + 4 * grid.node_count
    generated = tuple(struct.unpack_from(f"<{stride}d", output.lookup_f64le, 8 * stride * i)
                      for i in range(len(points)))
    volume_header = tuple(words[8:12] for words in generated)
    assert len(set(volume_header)) == 8
    for point, expected, actual in zip(points, generated, volume_header, strict=True):
        wanted = lookup_volume_coefficients(tables, point.condition, point.baseline[8])["header8_11"]
        assert struct.pack("<4d", *actual) == struct.pack("<4d", *wanted)
        assert expected[24:] == point.profile
    assert output.deflection_step == mid["nominal_deflection_step_m"]
    expected = produce_patch_case(patches[1].tests, grid.reference_outer,
                                   sections=grid.sections, deflection_step=output.deflection_step)
    assert struct.pack("<16d", *expected["patch_r16"]) == output.patch_r_f64le[1]
    assert struct.pack(f"<{len(expected['patch_d13_f32'])}f", *expected["patch_d13_f32"]) == output.patch_d_f32le[1]
    wrong = produce_patch_case(patches[1].tests, grid.reference_outer,
                               sections=grid.sections, deflection_step=low_pressure["nominal_deflection_step_m"])
    incorrect_d = struct.pack(f"<{len(wrong['patch_d13_f32'])}f", *wrong["patch_d13_f32"])
    assert incorrect_d != output.patch_d_f32le[1]
    assert len(output.runtime52_f32le) == 8 * 52 * 4
    return dict(corners=8, distinct_patch_volume_fits=7, paired_lookup_volume_words_exact=32,
                distinct_case_plane_spacing_checked=True, shared_mid_patch_d_checked=True)


def verify_native_r1(library):
    evidence = audit()
    assert evidence["generated_header9_11_exact"] == 180
    stored = inspect(R1)
    model = load_tgm(R1)
    axes = tuple(model.axes[axis] for axis in AXES)
    cases = []
    for index, case in enumerate(stored["patch_cases"]):
        r = case["r_f64"]
        coordinates = case_grid_coordinate(index, tuple(map(len, axes)))
        pressure, temperature, speed2 = (_axis_value(axis, offset)
                                        for axis, offset in zip(axes, coordinates, strict=True))
        speed = math.sqrt(speed2)
        expected = ((pressure + 101325.) - 101325., temperature, speed * speed)
        assert struct.pack("<3d", *r[2:5]) == struct.pack("<3d", *expected)
        if index < 7:
            cases.extend((*r[2:5], *r[10:14]))
    static = (ct.c_double * 49)(*cases)
    function = CalculatedTgmEncoder(library).dll.rf2_qsa_blend_volume
    ptr = ct.POINTER(ct.c_double)
    function.argtypes = [ptr, ptr, ct.c_double, ptr]
    function.restype = ct.c_int
    for query, record in zip(product(*axes), stored["lookup"]["records"], strict=True):
        expect = record["header_f64"][8:12]
        output = (ct.c_double * 4)()
        assert function(static, (ct.c_double * 3)(*query), expect[0], output) == 0
        assert struct.pack("<4d", *output) == struct.pack("<4d", *expect)
    return dict(native_r1_volume_words_exact=180, native_r1_operating_points=60,
                native_r1_patch_coordinates_exact=33, saved_base_volume_words_exact=60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(dict(synthetic_grid=verify_distinct_grid(args.dll), native_r1_oracle=verify_native_r1(args.dll))))
