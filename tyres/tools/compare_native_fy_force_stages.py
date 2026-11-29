"""Compare one native R1 Fy force-entry/bulk/final capture to same-entry replay.

The virgin trajectory supplies the prepared bulk rotation history up to the
selected step. At that step only, captured native dynamic state is supplied to
the source-reconstructed force assembly. This is not a native prepared-cell
comparison or a finished QSA equilibrium.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]
from capture_rf2_fy_force_stages import validate_directory
from compare_native_fy_trajectory import PHASE_BY_STEP, read_phase, replay_steps, vector_difference
from tyres.reconstruction.qsa_force_assembly import assemble_forces

PHASES = ("entry", "post_bulk", "final")
PROFILE_STRIDE = 0x2d0
STATE_STRIDE = 0xb0
COUNT = 69 * 2 * 210


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def used_profile_fields_match(virgin: bytes, stage: bytes) -> bool:
    """Ignore runtime pointers but require every profile value used by replay."""
    if len(virgin) != len(stage) or len(stage) != 69 * PROFILE_STRIDE:
        return False
    doubles = (0, 8, 0xc8, 0x2c8) + tuple(
        0xf8 + direction * 0x38 + field
        for direction in range(4) for field in (0, 8, 16, 0x20))
    flags = tuple(0xf8 + direction * 0x38 + 0x18 for direction in range(4))
    return all(
        all(virgin[base + off:base + off + 8] == stage[base + off:base + off + 8]
            for off in doubles)
        and all(virgin[base + off] == stage[base + off] for off in flags)
        for base in range(0, len(stage), PROFILE_STRIDE)
    )


def vector_rows(rows, start: int, end: int) -> tuple:
    return tuple(tuple(row[start:end]) for row in rows)


def detailed_difference(predicted: tuple, actual: tuple) -> dict:
    summary = vector_difference(predicted, actual)
    errors = []
    for i, (p, a) in enumerate(zip(predicted, actual)):
        delta = tuple(x - y for x, y in zip(p, a))
        errors.append((math.sqrt(sum(x*x for x in delta)), i, delta, p, a))
    summary["worst"] = [
        {"norm_n": norm, "index": i, "sector": i // 138,
         "layer": (i % 138) // 69, "profile": i % 69,
         "error_xyz_n": delta, "offline_xyz_n": p, "native_xyz_n": a}
        for norm, i, delta, p, a in sorted(errors, reverse=True)[:12]
    ]
    summary["edge_errors_xyz_n"] = {
        f"{sector}:{layer}:{profile}": tuple(predicted[i][j] - actual[i][j] for j in range(3))
        for sector in range(25, 33) for layer in (0, 1) for profile in (0, 1, 67, 68)
        for i in [((sector * 2 + layer) * 69 + profile)]
    }
    return summary


def compare(stage_dir: Path, virgin_dir: Path, tgm: Path) -> dict:
    stage_dir, virgin_dir, tgm = map(Path, (stage_dir, virgin_dir, tgm))
    before = json.loads((stage_dir / "before.json").read_text(encoding="utf-8"))
    observation = json.loads((stage_dir / "observation.json").read_text(encoding="utf-8"))
    manifest = json.loads((stage_dir / "manifest.json").read_text(encoding="utf-8"))
    target = observation["target_step"]
    if target not in PHASE_BY_STEP or target == 1:
        raise ValueError("Stage target must be a saved, nonrefresh virgin trajectory endpoint")
    if manifest.get("observation") != observation or manifest.get("source_sha256") != before.get("source_sha256") or manifest.get("tgm_sha256") != before.get("tgm_sha256"):
        raise ValueError("Stage manifest/source identity mismatch")
    if sha(tgm) != manifest["tgm_sha256"]:
        raise ValueError("Stage TGM hash differs from file")
    virgin_manifest = json.loads((virgin_dir / "manifest.json").read_text(encoding="utf-8"))
    if (virgin_manifest.get("source_sha256") != manifest["source_sha256"] or
            virgin_manifest.get("tgm_sha256") != manifest["tgm_sha256"]):
        raise ValueError("Virgin trajectory and stage source identities differ")
    if json.loads(json.dumps(validate_directory(stage_dir, before, target))) != observation:
        raise ValueError("Stage packet decoder differs from saved observation")
    packets = {phase: read_phase(stage_dir, phase) for phase in PHASES}
    entry_meta, header, entry_rows, _, entry_ranges = packets["entry"]
    if len(entry_rows) != COUNT or struct.unpack_from("<I", header, 4)[0] != target - 1:
        raise ValueError("Stage entry counter/dimensions")
    if any(any(a[3:10] != b[3:10] for a, b in zip(entry_rows, packets[phase][2]))
           for phase in ("post_bulk", "final")):
        raise ValueError("Position, velocity or mass changed during force assembly")

    virgin_start = read_phase(virgin_dir, "start")
    virgin_header, virgin_ranges = virgin_start[1], virgin_start[4]
    if not used_profile_fields_match(virgin_ranges["profile"], entry_ranges["profile"]):
        raise ValueError("Prepared profile coefficients differ between captures")
    fixed_doubles = (0x8, 0x10, 0x38, 0x48, 0x60, 0x68, 0x70, 0x78, 0x80,
                     0x90, 0x98, 0xa0, 0xc8, 0xd0, 0xd8, 0xe0, 0xe8, 0xf0,
                     0x130, 0x138, 0x140, 0x268)
    if any(virgin_header[o:o + 8] != header[o:o + 8] for o in fixed_doubles) or any(
            virgin_header[o] != header[o] for o in (0x20, 0x40, 0xf8)):
        raise ValueError("Virgin and stage assembly controls differ")

    native_positions = vector_rows(entry_rows, 6, 9)
    native_velocities = vector_rows(entry_rows, 3, 6)
    native_masses = tuple(row[9] for row in entry_rows)
    native_prior_forces = vector_rows(entry_rows, 0, 3)
    result: dict = {}
    calls = 0

    def before_step(ordinal, state, assembly_inputs, gas):
        nonlocal calls
        calls += 1
        if ordinal != target:
            return
        if state.step_counter != target - 2 or ((state.step_counter + 1) & 31) == 0:
            raise ValueError("Only nonrefresh target step is currently supported")
        if not gas.fixed_pressure or gas.pressure_pa != struct.unpack_from("<d", header, 0x48)[0]:
            raise ValueError("Stage pressure differs from virgin replay")
        assembly = assemble_forces(
            native_positions, native_velocities, native_masses,
            bulk_groups=state.bulk_groups,
            plane_offset=struct.unpack_from("<d", header, 0x88)[0],
            patch_force=struct.unpack_from("<2d", header, 0xb8),
            width_parameter=struct.unpack_from("<d", header, 0xb0)[0],
            inner_pressure=gas.pressure_pa,
            refresh_rotations=False,
            capture_stages=True,
            **assembly_inputs,
        )
        result["prior_force"] = vector_difference(state.forces, native_prior_forces)
        result["prior_position"] = vector_difference(state.positions, native_positions)
        result["prior_velocity"] = vector_difference(state.velocities, native_velocities)
        for phase, predicted in (("post_bulk", assembly.stages["bulk_color_7"]),
                                 ("final", assembly.forces)):
            actual = vector_rows(packets[phase][2], 0, 3)
            result[phase] = detailed_difference(predicted, actual)

    continuation = replay_steps(virgin_dir, tgm, target, before_step=before_step)
    if calls != target or "final" not in result:
        raise ValueError("Stage callback did not observe requested step")
    stage_final = vector_rows(packets["final"][2], 0, 3)
    virgin_final = vector_rows(read_phase(virgin_dir, PHASE_BY_STEP[target])[2], 0, 3)
    result["stage_final_vs_virgin_endpoint"] = vector_difference(stage_final, virgin_final)
    result["ordinary_trajectory_final"] = continuation["assembled_forces_n"]
    result["identity"] = {
        "target_step": target, "source_sha256": manifest["source_sha256"],
        "tgm_sha256": manifest["tgm_sha256"],
        "stage_manifest_sha256": sha(stage_dir / "manifest.json"),
        "stage_observation_sha256": sha(stage_dir / "observation.json"),
        "virgin_manifest_sha256": sha(virgin_dir / "manifest.json"),
    }
    result["limitations"] = [
        "Bulk prepared cells and rotation history reconstructed from TGM and preceding offline steps.",
        "Same-entry native positions, velocities, masses, profile and controls supplied.",
        "No independent native prepared-cell record parity or QSA equilibrium established.",
    ]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage_capture", type=Path)
    parser.add_argument("virgin_trajectory", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    report = compare(args.stage_capture, args.virgin_trajectory, args.tgm)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("identity", "prior_force", "post_bulk", "final", "stage_final_vs_virgin_endpoint") if k not in ("post_bulk", "final")}
                     | {"post_bulk": {k: v for k, v in report["post_bulk"].items() if k not in ("worst", "edge_errors_xyz_n")},
                        "final": {k: v for k, v in report["final"].items() if k not in ("worst", "edge_errors_xyz_n")}}, indent=2))


if __name__ == "__main__":
    main()
