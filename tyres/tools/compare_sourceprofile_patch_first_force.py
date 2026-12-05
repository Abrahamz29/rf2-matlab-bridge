"""Compare source-Case0-profile Patch first force with native Case5."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import digest  # noqa: E402
from compare_sport_patch_first_force import _phase, _vectors  # noqa: E402

CHECKPOINT = ROOT / "tyres/output/reconstruction/sport225-patch-sourceprofile-step1-20261205.checkpoint"
FIRST = ROOT / "tyres/output/reconstruction/sport225-patch-step-20261130-41896"
PROFILE = ROOT / "tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le"


def compare() -> dict:
    manifest = json.loads((CHECKPOINT / "manifest.json").read_text())
    if (manifest["provenance"]["grid_sha256"] != digest(PROFILE.read_bytes()) or
            manifest["provenance"]["grid_origin"] != "source_native_seeded" or
            manifest["provenance"]["controls_origin"] != "native" or
            manifest["provenance"]["history_origin"] != "native" or
            (manifest["provenance"]["case"], manifest["provenance"]["test"]) != (0, 0)):
        raise ValueError("Source profile / controller provenance mismatch")
    path = CHECKPOINT / "state.json.gz"
    if digest(path.read_bytes()) != manifest["state_sha256"]:
        raise ValueError("Source checkpoint digest differs")
    source = json.loads(gzip.open(path, "rt").read())
    if source["iteration"] != 1 or source["step_counter"] != 0:
        raise ValueError("One source contact step required")
    before = json.loads((FIRST / "before.json").read_text())
    native_manifest = json.loads((FIRST / "manifest.json").read_text())
    phases = json.loads((FIRST / "observation.json").read_text())["phases"]
    native = _vectors(_phase(FIRST, "force_exit", before, native_manifest,
                             phases[3])[1]["states"], 0)
    actual = source["forces"]
    exact = sum(struct.pack("<d", x) == struct.pack("<d", y)
                for row_a, row_b in zip(actual, native, strict=True)
                for x, y in zip(row_a, row_b, strict=True))
    max_error = max(abs(x - y) for row_a, row_b in zip(actual, native)
                    for x, y in zip(row_a, row_b))
    return {"input_provenance": "TGM-built source Case0 outer profile with native-seeded Case0 controls; native inherited Case4 contact controls/history; native Case5 force comparison only",
            "source_checkpoint_manifest_sha256": digest((CHECKPOINT / "manifest.json").read_bytes()),
            "source_profile_sha256": digest(PROFILE.read_bytes()),
            "force_components_bitwise_equal": exact,
            "force_components_total": len(native) * 3,
            "maximum_force_abs_error_n": max_error,
            "source_only": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
