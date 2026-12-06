"""Compare two finite calculated TGMs with the same physical declarations."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

from runtime_calculated_model import admit_finite_payload, _canonical_value
from tyres.reconstruction.patch_legacy_expand import expand_payload
from tyres.reconstruction.tgm_input import AXIS_KEYS, strict_numbers


GENERATED_QSA = {"TotalMass", "TotalInertiaStandard", "RingMass", "RingInertiaStandard"}
SAVED_QSA_DEFAULTS = {"UserDTMultiplier": "1", "CalcPointAccel": "0",
                      "LateralTestForce": "2500", "LongitudinalTestForce": "2500"}
LOOKUP_GROUPS = {"header0_8": (0, 9), "volume_header9_11": (9, 12),
                 "inverse_header12_23": (12, 24), "profile": (24, None)}


def _physics(model):
    sections = []
    for section in model.sections:
        if section.name in ("LookupV2", "PatchV1"):
            continue
        values = [(field.key, _canonical_value(field.raw_value)) for field in section.assignments]
        if section.name == "QuasiStaticAnalysis":
            defaults = {key: _canonical_value(value) for key, value in SAVED_QSA_DEFAULTS.items()}
            for key in defaults:
                entries = [value for field, value in values if field == key]
                if len(entries) > 1:
                    raise ValueError(f"Repeated QSA declaration {key}")
                if entries:
                    defaults[key] = entries[0]
            values = [row for row in values if row[0] not in GENERATED_QSA | SAVED_QSA_DEFAULTS.keys()]
            values.extend(defaults.items())
        sections.append((section.name, tuple(values)))
    return tuple(sections)


def _saved_angle_roundings(actual, native):
    a, n = _physics(actual), _physics(native)
    if len(a) != len(n):
        raise ValueError("The calculated TGMs differ in their source physics declarations")
    roundings = []
    for section, ((a_name, a_fields), (n_name, n_fields)) in enumerate(zip(a, n, strict=True)):
        if a_name != n_name or len(a_fields) != len(n_fields):
            raise ValueError("The calculated TGMs differ in their source physics declarations")
        for field, ((a_key, a_value), (n_key, n_value)) in enumerate(zip(a_fields, n_fields, strict=True)):
            if (a_key, a_value) == (n_key, n_value):
                continue
            if a_name == "Node" and a_key == n_key == "PlyParams" and a_value[0] == n_value[0] == "numbers":
                a_angle, *a_rest = struct.unpack("<3d", bytes.fromhex(a_value[1]))
                n_angle, *n_rest = struct.unpack("<3d", bytes.fromhex(n_value[1]))
                if a_rest == n_rest and abs(a_angle - n_angle) <= max(math.ulp(a_angle), math.ulp(n_angle)):
                    roundings.append(dict(section=section, field=field, actualDeg=a_angle, nativeDeg=n_angle))
                    continue
            raise ValueError("The calculated TGMs differ in their source physics declarations")
    return roundings


def _numbers(data, code):
    return tuple(value for value, in struct.iter_unpack("<" + code, data))


def _compare(actual, expected, code):
    if len(actual) != len(expected) or not actual:
        raise ValueError("Both numerical sequences must have the same nonempty shape")
    pair_format = struct.Struct("<" + code)
    exact = 0
    largest = None
    largest_relative = 0.
    for index, (candidate, native) in enumerate(zip(actual, expected, strict=True)):
        exact += pair_format.pack(candidate) == pair_format.pack(native)
        error = abs(candidate - native)
        if not math.isfinite(error):
            raise ValueError("Difference overflows binary64")
        if largest is None or error > largest["absError"]:
            largest = dict(index=index, actual=candidate, native=native, absError=error)
        if native != 0:
            relative = error / abs(native)
            if math.isfinite(relative):
                largest_relative = max(largest_relative, relative)
    return dict(words=len(actual), bitwiseExact=exact, maxAbsError=largest["absError"],
                maxFiniteRelativeError=largest_relative, maxAbsErrorAt=largest)


def _properties(model):
    return {entry.key: strict_numbers(entry.raw_value, None if entry.key.endswith("Mass") else 3)
            for section in model.sections if section.name == "QuasiStaticAnalysis"
            for entry in section.assignments if entry.key in GENERATED_QSA}


def _patch(payload, index, nodes):
    case, r, d = payload.patch_bytes[index]
    samples = payload.schema["patch_cases"][index]["d_samples_per_row"]
    if samples == 7:
        d = expand_payload(d, nodes=nodes)
    return case, _numbers(r, "d"), _numbers(d, "f")


def compare(actual_tgm, native_tgm):
    actual, native = (admit_finite_payload(path) for path in (actual_tgm, native_tgm))
    roundings = _saved_angle_roundings(actual.model, native.model)
    if actual.model.axes != native.model.axes or len(actual.model.nodes) != len(native.model.nodes):
        raise ValueError("The calculated grids differ in axes or node count")
    properties, native_properties = _properties(actual.model), _properties(native.model)
    if set(properties) != GENERATED_QSA or set(native_properties) != GENERATED_QSA:
        raise ValueError("Both calculated TGMs require all four standard mass/inertia entries")
    nodes = len(actual.model.nodes)
    stride = 24 + 4 * nodes
    a, n = (_numbers(p.lookup_bytes, "d") for p in (actual, native))
    lookup = []
    for i, record in enumerate(actual.schema["lookup"]["records"]):
        stop = (i + 1) * stride
        current, reference = a[i * stride:stop], n[i * stride:stop]
        lookup.append(dict(recordIndex=record["record_index"],
            parts={label: _compare(current[start:end], reference[start:end], "d")
                   for label, (start, end) in LOOKUP_GROUPS.items()}))
    patch = []
    for i in range(len(actual.patch_bytes)):
        case, r, d = _patch(actual, i, nodes)
        expected_case, expected_r, expected_d = _patch(native, i, nodes)
        if case != expected_case:
            raise ValueError("Patch case ordering differs")
        patch.append(dict(case=case, r=_compare(r, expected_r, "d"), d=_compare(d, expected_d, "f")))
    bitwise = all(part["bitwiseExact"] == part["words"]
                  for record in lookup for part in record["parts"].values()) and all(
                  case[key]["bitwiseExact"] == case[key]["words"] for case in patch for key in ("r", "d"))
    properties = {key: _compare(properties[key], native_properties[key], "d")
                  for key in sorted(GENERATED_QSA)}
    return dict(schema=1, actualTgm=str(actual.source_path), candidateSha256=actual.source_sha256,
        nativeTgm=str(native.source_path), nativeSha256=native.source_sha256,
        axes={key: actual.model.axes[key] for key in AXIS_KEYS}, nodes=nodes,
        calculatedPayloadBitwiseExact=bitwise, savedPlyAngleRoundings=roundings,
        lookup=lookup, patch=patch, properties=properties,
        observerSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actual", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.actual, args.native)
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write("\n")
    print(json.dumps({key: report[key] for key in ("nodes", "calculatedPayloadBitwiseExact")}))


if __name__ == "__main__":
    main()
