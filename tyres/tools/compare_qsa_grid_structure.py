"""Compare converged source structure to an evidenced native QSA grid snapshot."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from compare_calculated_grid_native import _compare
from tyre_build_grid_patch import admit_structure
from tyre_build_backend import source_controls
from tyres.reconstruction.qsa_compliance import (
    PACKED_INVERSE_INDICES, RingObservation, compliance_from_tests,
    initial_compliance, invert_compliance,
)


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def read_native_prefix(native_snapshot, model, expected_points):
    path = Path(native_snapshot)
    identity_path = path.with_name("identity.json")
    meta = _read(path)
    native = _read(identity_path)
    expected_axes = {key: list(values) for key, values in model.axes.items()}
    if (native["sourceTgmSha256"] != model.sha256 or native["axes"] != expected_axes
            or meta["identitySha256"] != _sha(identity_path.read_bytes())
            or meta["lookupDoubleReadExact"] is not True or meta["scheduleStable"] is not True):
        raise ValueError("Source/native axes, raw snapshot identity or double-read evidence differs")
    bound = meta["completedLowerBound"]
    if type(bound) is not int or not 5 <= bound <= 150:
        raise ValueError("Native snapshot has no completed structural point")
    if any(meta[edge]["completedTests"] < bound for edge in ("before", "after")):
        raise ValueError("Native schedule witnesses do not support the stated completion bound")
    payload = path.with_suffix(".bin").read_bytes()
    if len(payload) != meta["bytes"] or _sha(payload) != meta["sha256"]:
        raise ValueError("Native snapshot hash or size differs")
    region, = (row for row in meta["ranges"] if row["label"] == "lookup8_compact_f64")
    compact = payload[region["offset"]:region["offset"] + region["size"]]
    stride = 8 * (24 + 4 * len(model.nodes))
    expected = stride * expected_points
    if len(compact) != expected or _sha(compact) != region["sha256"]:
        raise ValueError("Native lookup region has different size or hash")
    return tuple(struct.iter_unpack("<" + str(stride // 8) + "d", compact)), bound, meta, region


def compare(structural_result, native_snapshot, library):
    source = admit_structure(structural_result, library)
    model = source.grid.model
    records, bound, meta, region = read_native_prefix(native_snapshot, model, len(source.grid.points))
    _, mass = source_controls(model)
    rows = []
    diagonal = [i for i, index in enumerate(PACKED_INVERSE_INDICES) if index // 6 == index % 6]
    cross = [i for i, index in enumerate(PACKED_INVERSE_INDICES) if index // 6 != index % 6]
    for index, point in enumerate(source.grid.points[:bound // 5]):
        baseline = point.baseline
        observations = [RingObservation(center, rotation) for center, rotation in point.observations]
        compliance = compliance_from_tests(initial_compliance(), mass, *observations)["matrix"]
        inverse = invert_compliance(compliance)["header12_23"]
        if inverse is None:
            raise ValueError("Source structural compliance did not yield an inverse")
        reference = records[index]
        measured_profile = reference[24:]
        coordinates = [i for i in range(len(measured_profile)) if i % 4 < 2]
        directions = [i for i in range(len(measured_profile)) if i % 4 >= 2]

        def compare_entries(candidate, observed, indices):
            return _compare([candidate[i] for i in indices], [observed[i] for i in indices], "d")

        parts = dict(baseline=_compare(baseline, reference[:9], "d"),
                     inverse=_compare(inverse, reference[12:24], "d"),
                     inverseDiagonal=compare_entries(inverse, reference[12:24], diagonal),
                     inverseCrossTerms=compare_entries(inverse, reference[12:24], cross),
                     profileMeters=compare_entries(point.profile, measured_profile, coordinates),
                     profileDirection=compare_entries(point.profile, measured_profile, directions))
        rows.append(dict(index=index, condition=point.condition, parts=parts))
    return dict(schema=1, kind="sport225_qsa_structure_comparison",
        sourceTgmSha256=model.sha256, sourceReportSha256=_sha(Path(structural_result).read_bytes()),
        nativeSnapshot=str(Path(native_snapshot).resolve()), nativeSnapshotSha256=meta["sha256"],
        nativeLookupSha256=region["sha256"], nativeCompletedTestLowerBound=bound,
        comparedPoints=len(rows), rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("structural-result", "native-snapshot", "library", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.structural_result, args.native_snapshot, args.library)
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    print(json.dumps({key: result[key] for key in ("nativeCompletedTestLowerBound", "comparedPoints")}))


if __name__ == "__main__":
    main()
