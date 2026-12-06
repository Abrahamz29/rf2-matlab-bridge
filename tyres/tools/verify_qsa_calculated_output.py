"""Verify the native calculated writer using a retained diagnostic and a finite fixture."""

import argparse
from dataclasses import replace
from itertools import product
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.native_calculated_output import (
    CalculatedTgmEncoder, Completed, SolvedPatch, SolvedPoint, sha)
from tyres.reconstruction.qsa_convergence import native_total_mass
from tyres.reconstruction.qsa_observers import ring_center, ring_inertia, total_inertia
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.tgm_input import load_tgm, strict_numbers

FIXTURES = ROOT / "tyres/output/reconstruction"
BUNDLE = FIXTURES / "sport225-source-actual110-diagnostic-bundle-20261205"


def load_json(path, expected=None):
    if expected is not None and sha(path) != expected:
        raise ValueError(f"Hash mismatch for {path}")
    return json.loads(path.read_text())


def rejects(action, message):
    try:
        action()
    except ValueError as error:
        if message in str(error):
            return
        raise
    raise AssertionError(f"Expected rejection for {message}")


def archived_fixture():
    spec = load_json(FIXTURES / "sport225-source-actual110-export-input-20261205.json")
    template = ROOT / spec["tgm"]
    model = load_tgm(template)
    assert model.sha256 == spec["tgm_sha256"]
    diagnostic_manifest = load_json(BUNDLE / "manifest.json")
    assert diagnostic_manifest["diagnostic_only"]
    assert diagnostic_manifest["all_110_actual_tests_complete"]
    grid = load_json(FIXTURES / "sport225-source-full6x6-matrix-20261205-v3.json")
    assert grid["tgm_sha256"] == model.sha256
    lookup = (BUNDLE / "lookup.f64le").read_bytes()
    words = struct.unpack("<220d", lookup)
    conditions = tuple(model.axes[name][0] for name in ("GaugePressure", "CarcassTemperature", "RotationSquared"))
    rings = tuple((tuple(row["center"]), tuple(row["rotation"])) for row in grid["rings"])
    completion = tuple(Completed(row["steps"], row["residual_n"], row["threshold_n"]) for row in grid["lineage"])
    # The old Lookup precursor and 6x6 reports used different rotation
    # observations for Case 0. Use the same observed value in both fields.
    baseline = (*words[:4], rings[0][1][0], *words[5:9])
    point = SolvedPoint(conditions, baseline, words[24:], rings, completion)
    actual = load_json(ROOT / spec["actual_manifest"], spec["actual_manifest_sha256"])
    assert actual["actual_integrated_fit_tests"] == 110
    reports = {(row["case"], row["test"]): row for row in actual["entries"]}
    patches = []
    for row in spec["cases"]:
        folder = ROOT / row["folder"]
        case = row["case"]
        wrapper = load_json(folder / "report.json", row["report_sha256"])
        rd = load_json(Path(wrapper["source_rd_dir"]) / "report.json", wrapper["source_rd_report_sha256"])
        assert rd["complete"] and rd["case"] == case and rd["tgm_sha256"] == model.sha256
        r_path, d_path = folder / "patch-r16.f64le", folder / "patch-d49x12x13.f32le"
        assert sha(r_path) == wrapper["patch_r_sha256"] and sha(d_path) == wrapper["patch_d_sha256"]
        r = struct.unpack("<16d", r_path.read_bytes())
        d = struct.unpack("<7644f", d_path.read_bytes())
        samples, done = [], []
        for test, record in enumerate(rd["test_records"]):
            owner = reports[(case, test)]
            report = load_json(ROOT / owner["report"], owner["report_sha256"])
            assert report["complete"] and report["stopped"] == "converged_block"
            assert (record["test"], record["steps"], record["residual_n"], record["report_sha256"]) == (
                test, report["steps"], report["combined_error_n"], owner["report_sha256"])
            samples.append(tuple(record["load_volume"]))
            done.append(Completed(record["steps"], record["residual_n"], report["threshold_n"]))
        patches.append(SolvedPatch(case, rd["deflection_step_m"], r, d, tuple(samples), tuple(done)))

    reference = initialize_source(model)
    positions, masses = reference["positions"], reference["masses"]
    factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
    mesh = dict(reference_positions=positions, masses=masses, ring_factors=factors)
    dimensions = dict(section_count=reference["sections"], layer_count=reference["layers"])
    properties = dict(TotalMass=native_total_mass(masses), TotalInertiaStandard=total_inertia(positions, masses),
                      RingMass=ring_center(positions, masses, factors, **dimensions).total_weight,
                      RingInertiaStandard=ring_inertia(positions, masses, factors, **dimensions))
    for section in model.sections:
        if section.name == "QuasiStaticAnalysis":
            saved = {field.key: strict_numbers(field.raw_value, 3 if field.key.endswith("Standard") else None)
                     for field in section.assignments
                     if field.key in properties}
            actual = {name: val if isinstance(val, tuple) else (val,) for name, val in properties.items()}
            assert actual == saved
            break
    expected_lookup = bytearray(lookup)
    struct.pack_into("<d", expected_lookup, 4 * 8, baseline[4])
    return template.read_bytes(), point, patches, mesh, properties, bytes(expected_lookup)


def finite_fixture(template, point, patches):
    axes = ((234100., 245100.), (353.15, 373.15), (0., 1600.))
    lines = (b"GaugePressure=234100", b"CarcassTemperature=353.15", b"RotationSquared=0")
    for line, (_, upper) in zip(lines, axes):
        upper_line = line.split(b"=")[0] + b"=" + repr(upper).encode("ascii")
        template = template.replace(line + b"\n", line + b"\n" + upper_line + b"\n", 1)
    points = [replace(point, condition=query) for query in product(*axes)]
    cases = []
    for case, patch in enumerate(patches):
        values = []
        for axis, (low, high) in enumerate(axes):
            fraction = {1 + 2 * axis: .25, 2 + 2 * axis: .75}.get(case, .5)
            values.append((high - low) * fraction + low)
        values[0] = (values[0] + 101325) - 101325
        speed = math.sqrt(values[2])
        values[2] = speed * speed
        cases.append(replace(patch, r=(*patch.r[:2], *values, *patch.r[5:])))
    return template, points, cases, axes


def verify_force_admission(encoder, template, points, patches, mesh):
    qsa = b"[QuasiStaticAnalysis]"

    def declared(fields):
        return template.replace(qsa, qsa + b"\n" + fields, 1)

    def loaded(force_x, force_z):
        cases = list(patches)
        for i, fx, fz in ((7, -force_x, 0.), (8, force_x, 0.),
                          (9, 0., -force_z), (10, 0., force_z)):
            r = cases[i].r
            cases[i] = replace(cases[i], r=(*r[:7], fx, fz, *r[9:]))
        return cases

    for fields, fx, fz in (
        (b"LateralTestForce=0.0\nLongitudinalTestForce=-0.0", 0., -0.),
        (b"LateralTestForce=-0.0 // no lateral load", -0., 2500.),
        (b"LongitudinalTestForce=0", 2500., 0.),
        (b"LateralTestForce=5000\nLongitudinalTestForce=125.5", 5000., 125.5),
    ):
        cases = loaded(fx, fz)
        encoded = encoder.render(declared(fields), points, cases, **mesh)
        for i in range(7, 11):
            assert encoded.patch_r_f64le[i][56:72] == struct.pack("<dd", *cases[i].r[7:9])
        rejects(lambda: encoder.render(declared(fields), points, patches, **mesh), "lookup assembly failed (1)")
    for fields in (b"LateralTestForce=-1", b"LateralTestForce=nan",
                   b"LateralTestForce=0\nLateralTestForce=2500", b"LongitudinalTestForce=1,5"):
        rejects(lambda: encoder.render(declared(fields), points, patches, **mesh), "lookup assembly failed (1)")
    rejects(lambda: encoder.render(template, points, loaded(0., 0.), **mesh), "lookup assembly failed (1)")


def verify(library):
    encoder = CalculatedTgmEncoder(library)
    template, point, patches, mesh, properties, expected_lookup = archived_fixture()
    rejects(lambda: encoder.render(template, [point], patches[:-1], **mesh), "eleven Patch cases")
    incomplete = replace(point, completion=(replace(point.completion[0], steps=5), *point.completion[1:]))
    rejects(lambda: encoder.render(template, [incomplete], patches, **mesh), "lookup assembly failed (2)")
    mismatched_step = [*patches[:-1], replace(patches[-1], deflection_step=0.1)]
    rejects(lambda: encoder.render(template, [point], mismatched_step, **mesh), "lookup assembly failed (1)")
    rejects(lambda: encoder.render(template, [point], patches, **mesh), "lookup assembly failed (3)")
    diagnostic = encoder.render(template, [point], patches, **mesh, allow_singleton_diagnostic=True)
    assert diagnostic.diagnostic_only and diagnostic.runtime52_f32le is None
    assert diagnostic.standard_properties == properties
    assert diagnostic.lookup_f64le == expected_lookup
    assert b"".join(diagnostic.patch_r_f64le) == (BUNDLE / "patch-r11x16.f64le").read_bytes()
    assert b"".join(diagnostic.patch_d_f32le) == (BUNDLE / "patch-d11x49x12x13.f32le").read_bytes()
    assert b"Diagnostic singleton." in diagnostic.tgm

    template, points, patches, axes = finite_fixture(template, point, patches)
    finite = encoder.render(template, points, patches, **mesh)
    assert not finite.diagnostic_only and finite.axes == axes
    assert len(finite.lookup_f64le) == 8 * 220 * 8
    assert len(finite.runtime52_f32le) == 8 * 52 * 4
    assert all(map(math.isfinite, struct.unpack("<416f", finite.runtime52_f32le)))
    verify_force_admission(encoder, template, points, patches, mesh)
    print(json.dumps(dict(archived_singleton_patch_r_exact=11, archived_singleton_patch_d_exact=11,
                          archived_lookup_exact_except_observer_alignment=219,
                          standard_mass_and_inertia_exact=8, synthetic_runtime52_rows=8,
                          source_force_configurations=4, force_rejections=9)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    verify(parser.parse_args().dll)
