"""Check TGM/grid-derived Patch test-5 initial state against native entry.

Only inherited controller scalars are copied from the native capture in this
diagnostic. A full source run must supply them from the preceding source test.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from build_sport225_onepoint_legacy import AXES  # noqa: E402
from capture_rf2_qsa_matrix import digest  # noqa: E402
from compare_sport_patch_first_force import _phase, _vectors  # noqa: E402
from compare_sport_patch_raw_to_processed import _spans  # noqa: E402
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402

MATRIX = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130"
FIRST = ROOT / "tyres/output/reconstruction/sport225-patch-step-20261130-41896"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"


def _vector_match(left, right) -> dict:
    exact = 0
    maximum = 0.0
    for a, b in zip(left, right, strict=True):
        for x, y in zip(a, b, strict=True):
            exact += struct.pack("<d", x) == struct.pack("<d", y)
            maximum = max(maximum, abs(x - y))
    return {"bitwise_equal": exact, "total": len(left) * 3,
            "max_abs_error": maximum}


def replay(matrix_dir: Path = MATRIX, first_dir: Path = FIRST, tgm: Path = TGM) -> dict:
    matrix_manifest = json.loads((matrix_dir / "manifest.json").read_text())
    first_manifest = json.loads((first_dir / "manifest.json").read_text())
    if any(matrix_manifest[k] != first_manifest[k] for k in
           ("source_sha256", "tgm_sha256", "compact_lookup_sha256")):
        raise ValueError("Structural grid / first contact identity differs")
    if digest(tgm.read_bytes()) != first_manifest["tgm_sha256"]:
        raise ValueError("TGM bytes differ")
    meta = json.loads((matrix_dir / "matrix-ranges.json").read_text())
    record = struct.unpack("<220d", _spans(
        meta, (matrix_dir / "matrix.bin").read_bytes())["lookup_record"])
    before = json.loads((first_dir / "before.json").read_text())
    observations = json.loads((first_dir / "observation.json").read_text())["phases"]
    native = _phase(first_dir, "step_entry", before, first_manifest, observations[0])[1]
    # This retained diagnostic report has the exact inherited Case4 state
    # controls. The setup function overwrites pressure, temperature, plane,
    # selected forces and solver reset from the TGM and structural grid.
    inherited = json.loads((first_dir / "source-start-first-force.json").read_text())[
        "controls"]
    prepared, settings, sweep = prepare_patch_source_test(
        load_tgm(tgm).require_valid(), inherited,
        axes=tuple((AXES[key],) for key in
                   ("GaugePressure", "CarcassTemperature", "RotationSquared")),
        structural_records=(record,), case=0, test=0, normal=(0.0, 1.0, 0.0))
    state = prepared.state
    raw = native["states"]
    n = len(state.positions)
    expected_mass = tuple((struct.unpack_from("<d", raw, i * 0xb0 + 0x48)[0],)
                          for i in range(n))
    actual_mass = tuple((value,) for value in state.masses)
    return {"input_provenance": "TGM and native solved structural record; inherited Case4 controller scalars from native diagnostic report",
            "matrix_manifest_sha256": digest((matrix_dir / "manifest.json").read_bytes()),
            "firststep_manifest_sha256": digest((first_dir / "manifest.json").read_bytes()),
            "positions": _vector_match(state.positions, _vectors(raw, 0x30)),
            "velocities": _vector_match(state.velocities, _vectors(raw, 0x18)),
            "forces": _vector_match(state.forces, _vectors(raw, 0)),
            "masses": {"bitwise_equal": sum(
                struct.pack("<d", a[0]) == struct.pack("<d", b[0])
                for a, b in zip(actual_mass, expected_mass)), "total": n},
            "plane_offset_m": settings["plane_offset"],
            "nominal_deflection_step_m": sweep["nominal_deflection_step_m"],
            "structural_grid_source_generated": False,
            "inherited_controller_source_generated": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = replay()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in
                      ("positions", "velocities", "forces", "masses")}, indent=2))


if __name__ == "__main__":
    main()
