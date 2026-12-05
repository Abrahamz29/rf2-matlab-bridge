"""Verify the C reduction against retained Sport225 source results."""

import argparse
import ctypes as ct
import hashlib
import itertools
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_compliance import invert_compliance
from tyres.reconstruction.qsa_volume import fit_patch_volume
from tyres.reconstruction.tgm_input import load_tgm
from audit_r1_lookup_volume_blend import AXES, R1, R1_SHA256, inspect, parse_qsa_axes, parse_sections


class Observation(ct.Structure):
    _fields_ = [("center", ct.c_double * 3), ("rotation", ct.c_double * 3)]


class Reduction(ct.Structure):
    _fields_ = [("compliance", ct.c_double * 36), ("inverse", ct.c_double * 36),
                ("packed_inverse", ct.c_double * 12)]


def read_json(path):
    return json.loads(path.read_text())


def pack64(values):
    values = tuple(values)
    return struct.pack(f"<{len(values)}d", *values)


def require_equal(actual, expected, label):
    if actual != expected:
        for i, (a, b) in enumerate(zip(actual, expected)):
            if a != b:
                raise AssertionError(f"{label} differs at byte {i}")
        raise AssertionError(f"{label} length differs: {len(actual)} vs {len(expected)}")


def verify(dll, reference_root, matlab_fixture=None):
    core = ct.CDLL(str(dll.resolve()))
    double_ptr = ct.POINTER(ct.c_double)
    core.rf2_qsa_reduce_structure.argtypes = [
        ct.c_double, ct.POINTER(Observation), ct.POINTER(Reduction)]
    core.rf2_qsa_fit_volume.argtypes = [double_ptr, double_ptr, ct.POINTER(ct.c_int)]
    core.rf2_qsa_blend_volume.argtypes = [double_ptr, double_ptr, ct.c_double, double_ptr]
    core.rf2_qsa_reduce_patch_d.argtypes = [double_ptr, ct.c_double, ct.POINTER(ct.c_float)]
    core.rf2_qsa_reduce_patch_case.argtypes = [
        ct.c_int, ct.c_int, double_ptr, double_ptr, double_ptr, double_ptr, ct.c_double,
        double_ptr, double_ptr, double_ptr, ct.POINTER(ct.c_float)]

    report = read_json(reference_root / "sport225-source-full6x6-matrix-20261205-v3.json")
    mass = read_json(reference_root / "sport225-onepoint-native-matrix-20261130/before.json")["total_mass"]
    vector = ct.c_double * 3
    tests = (Observation * 5)(*(Observation(vector(*row["center"]), vector(*row["rotation"]))
                                for row in report["rings"]))
    result = Reduction()
    assert core.rf2_qsa_reduce_structure(mass, tests, ct.byref(result)) == 0
    expected_matrix = pack64(value for row in report["source_compliance"] for value in row)
    expected_packed = pack64(report["source_inverse_header12"])
    expected_inverse = pack64(value for row in invert_compliance(report["source_compliance"])["inverse"]
                              for value in row)
    require_equal(bytes(result.compliance), expected_matrix, "compliance")
    require_equal(bytes(result.inverse), expected_inverse, "inverse")
    require_equal(bytes(result.packed_inverse), expected_packed, "packed inverse")
    assert core.rf2_qsa_reduce_structure(mass, (Observation * 5)(), ct.byref(result)) == 2
    assert core.rf2_qsa_reduce_structure(float("inf"), tests, ct.byref(result)) == 1

    folder = reference_root / "sport225-case0-source-patch-rd-warm-v7-20261205"
    patch = read_json(folder / "report.json")
    processed = (folder / "processed-10x49x13x4.f64le").read_bytes()
    expected_d = (folder / "patch-d49x12x13.f32le").read_bytes()
    assert hashlib.sha256(processed).hexdigest() == patch["processed_record_sha256"]
    assert hashlib.sha256(expected_d).hexdigest() == patch["patch_d_sha256"]
    pairs = [row["load_volume"] for row in patch["test_records"]]
    samples = (ct.c_double * 20)(*(value for pair in pairs for value in pair))
    coefficients = (ct.c_double * 4)()
    fallback = ct.c_int()
    assert core.rf2_qsa_fit_volume(samples, coefficients, ct.byref(fallback)) == 0
    assert fallback.value == 0
    expected_volume = pack64(patch["patch_r16"][10:14])
    require_equal(bytes(coefficients), expected_volume, "volume fit")

    fallback_pairs = [(float(i == 9), 2.0 + float(i == 9)) for i in range(10)]
    fallback_samples = (ct.c_double * 20)(*(value for pair in fallback_pairs for value in pair))
    assert core.rf2_qsa_fit_volume(fallback_samples, coefficients, ct.byref(fallback)) == 0
    assert fallback.value == 1
    require_equal(bytes(coefficients), pack64(fit_patch_volume(fallback_pairs)["patch_r10_13"]),
                  "volume fallback")

    step = patch["deflection_step_m"]
    station_count = patch["patch_d_shape"][0]
    input_d = bytearray()
    c_d = bytearray()
    for station in range(station_count):
        samples_d = []
        for test in range(10):
            for angle in range(13):
                offset = ((test * station_count + station) * 13 + angle) * 32
                position, _, _, density = struct.unpack_from("<4d", processed, offset)
                samples_d.extend((position, density))
        station_input = (ct.c_double * 260)(*samples_d)
        station_output = (ct.c_float * 156)()
        assert core.rf2_qsa_reduce_patch_d(station_input, step, station_output) == 0
        input_d.extend(bytes(station_input))
        c_d.extend(bytes(station_output))
    require_equal(c_d, expected_d, "PatchD payload")

    source_tgm = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
    model = load_tgm(source_tgm).require_valid()
    sections = int(next(field.raw_value for section in model.sections
                        if section.name == "QuasiStaticAnalysis" for field in section.assignments
                        if field.key == "NumSections"))
    combined_patch_words = 0
    singleton_cases = []
    for case in range(11):
        release = "warm-v7" if case < 2 else "warm-actual-v8"
        case_dir = reference_root / f"sport225-case{case}-source-patch-rd-{release}-20261205"
        case_report = read_json(case_dir / "report.json")
        raw_bytes = (case_dir / "raw-source-records.f64le").read_bytes()
        r_bytes = (case_dir / "patch-r16.f64le").read_bytes()
        d_bytes = (case_dir / "patch-d49x12x13.f32le").read_bytes()
        assert case_report["complete"] and case_report["tgm_sha256"] == model.sha256
        for data, key in ((raw_bytes, "raw_record_sha256"), (r_bytes, "patch_r_sha256"),
                          (d_bytes, "patch_d_sha256")):
            assert hashlib.sha256(data).hexdigest() == case_report[key]
        nodes = case_report["patch_d_shape"][0]
        profile = (ct.c_double * (nodes * 2))(*(
            v for row in case_report["load_density_reference_profile_xy_m"] for v in row))
        raw = (ct.c_double * (nodes * 520)).from_buffer_copy(raw_bytes)
        processed_case = (ct.c_double * len(raw))()
        areas = (ct.c_double * nodes)()
        rows = case_report["test_records"]
        headers = (ct.c_double * 32)(*(rows[0]["header_first16"] + rows[-1]["header_first16"]))
        volume = (ct.c_double * 20)(*(v for row in rows for v in row["load_volume"]))
        patch_r = (ct.c_double * 16)()
        patch_d = (ct.c_float * (nodes * 156))()
        assert core.rf2_qsa_reduce_patch_case(
            nodes, sections, profile, raw, headers, volume, case_report["deflection_step_m"],
            areas, processed_case, patch_r, patch_d) == 0
        require_equal(bytes(patch_r), r_bytes, f"PatchR case {case}")
        require_equal(bytes(patch_d), d_bytes, f"PatchD case {case}")
        combined_patch_words += len(patch_r) + len(patch_d)
        if case < 7:
            singleton_cases.extend(patch_r[2:5] + patch_r[10:14])
        if case == 0:
            matlab_case = struct.pack("<I", sections) + bytes(profile) + raw_bytes + bytes(headers) + r_bytes

    if matlab_fixture:
        with matlab_fixture.open("xb") as stream:
            stream.write(pack64((mass, step)))
            stream.write(bytes(tests))
            stream.write(expected_matrix + expected_inverse + expected_packed)
            stream.write(bytes(samples) + expected_volume)
            stream.write(struct.pack("<I", station_count))
            stream.write(input_d)
            stream.write(expected_d)
            stream.write(matlab_case)
    original_r1 = R1.read_bytes()
    assert hashlib.sha256(original_r1).hexdigest() == R1_SHA256
    decoded_r1 = inspect(R1)
    cases = (ct.c_double * 49)(*(v for case in decoded_r1["patch_cases"][:7]
                                 for v in case["r_f64"][2:5] + case["r_f64"][10:14]))
    axes = parse_qsa_axes(parse_sections(original_r1.decode())["QuasiStaticAnalysis"])
    volume_header = (ct.c_double * 4)()
    exact_volume_words = 0
    for query, record in zip(itertools.product(*(axes[key] for key in AXES)),
                             decoded_r1["lookup"]["records"], strict=True):
        stored = record["header_f64"][8:12]
        assert core.rf2_qsa_blend_volume(cases, vector(*query), stored[0], volume_header) == 0
        require_equal(bytes(volume_header), pack64(stored), f"R1 volume blend at {query}")
        exact_volume_words += 4
    singleton_header = (reference_root /
        "sport225-source-actual110-lookup-v5-20261205/lookup-record220.f64le").read_bytes()[64:96]
    unloaded = struct.unpack_from("<d", singleton_header)[0]
    assert core.rf2_qsa_blend_volume((ct.c_double * 49)(*singleton_cases),
        vector(*singleton_cases[:3]), unloaded, volume_header) == 4
    require_equal(bytes(volume_header), singleton_header, "Sport225 diagnostic volume blend")
    return {"compliance_words": 36, "inverse_words": 36, "packed_words": 12,
            "volume_words": 4, "patch_d_words": len(expected_d) // 4,
            "combined_patch_cases": 11, "combined_patch_words": combined_patch_words,
            "native_volume_words": exact_volume_words, "diagnostic_volume_words": 4}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, default=ROOT / "tyres/output/reconstruction")
    parser.add_argument("--matlab-fixture", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.dll, args.reference_root, args.matlab_fixture)))


if __name__ == "__main__":
    main()
