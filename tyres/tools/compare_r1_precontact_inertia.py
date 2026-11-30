"""Replay the 9ac770 inertia updates before R1 collision from source Runtime52.

The same-invocation caller/collision barriers supply rigid state. The source
table supplies the updated lookup. Idle cached inertia is an explicit,
non-atomic input and is never silently treated as a same-call packet.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools"), str(ROOT / "tyres/reconstruction")]

from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from capture_runtime_force_phase import EpochMemory
from capture_runtime_linked_phases import validate_directory
from lookup_query import query_lookup
from tgm_input import load_tgm
from tyres.reconstruction.runtime_inertia_update import force_phase_angular_velocity


def _raw_epoch(directory: Path, ordinal: int, runtime: int):
    stem = f"{ordinal:03d}"
    meta = json.loads((directory / f"{stem}-ranges.json").read_text(encoding="utf-8"))
    raw = (directory / f"{stem}.bin").read_bytes()
    memory = EpochMemory(meta, raw)
    def doubles(offset: int, count: int = 1):
        return struct.unpack("<" + str(count) + "d",
                             memory.read(runtime + offset, count * 8, "precontact field"))
    orientation = doubles(0xea0, 9)
    state = dict(position=doubles(0xe50, 3), velocity=doubles(0xe38, 3),
                 orientation=orientation, momentum=doubles(0xf20, 3),
                 angular_velocity=doubles(0xef0, 3), inverse_mass=doubles(0xe68)[0],
                 principal_inertia=doubles(0xf50, 3),
                 inverse_principal_inertia=doubles(0xf08, 3),
                 inverse_world_inertia=doubles(0xe70, 6),
                 force=doubles(0xe20, 3), torque=doubles(0xf38, 3),
                 enabled=memory.read(runtime + 0x13d2, 1, "integration flag")[0],
                 rotation_counter=struct.unpack("<I", memory.read(runtime + 0xee8, 4,
                                                                   "rotation counter"))[0])
    return state, doubles


def _equal(a, b) -> bool:
    return struct.pack("<d", float(a)) == struct.pack("<d", float(b))


def _compare(predicted, native):
    if len(predicted) != len(native):
        raise ValueError("Comparison length mismatch")
    return dict(exact=sum(_equal(a, b) for a, b in zip(predicted, native)),
                total=len(native), max_abs=max((abs(a - b) for a, b in zip(predicted, native)),
                                           default=0.0))


def _momentum(orientation, omega, principal):
    o = orientation
    wx, wy, wz = omega
    local = ((wx * o[0] + wy * o[3]) + wz * o[6],
             (wy * o[4] + o[1] * wx) + wz * o[7],
             (wy * o[5] + o[2] * wx) + wz * o[8])
    u, v, w = (local[i] * principal[i] for i in range(3))
    return ((o[1] * v + o[0] * u) + o[2] * w,
            (v * o[4] + u * o[3]) + w * o[5],
            (v * o[7] + u * o[6]) + w * o[8])


def compare(directory: Path, tgm: Path, table_path: Path) -> dict:
    directory, tgm, table_path = Path(directory), Path(tgm), Path(table_path)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    before = json.loads((directory / "before.json").read_text(encoding="utf-8"))
    table_bytes = table_path.read_bytes()
    table = json.loads(table_bytes)
    model = load_tgm(tgm).require_valid()
    if (model.sha256 != table["source_sha256"] or
            manifest["tgm_sha256"] != model.sha256 or
            before["tgm_sha256"] != model.sha256 or
            manifest["source_sha256"] != EXPECTED_SOURCE or
            before["source_sha256"] != EXPECTED_SOURCE):
        raise ValueError("Source/TGM/lookup identity mismatch")
    runtime = int(manifest["configuration"]["runtime"], 16)
    records, thread = validate_directory(directory, hex(runtime))
    if records != manifest["records"] or thread != manifest["thread"]:
        raise ValueError("Linked barrier identity mismatch")
    if ((records[0]["phase"], records[0]["edge"]),
            (records[1]["phase"], records[1]["edge"])) != (("caller", "enter"),
                                                            ("collision", "enter")):
        raise ValueError("Selected same-invocation boundaries changed")
    caller, _ = _raw_epoch(directory, 0, runtime)
    collision, _ = _raw_epoch(directory, 1, runtime)
    if caller["enabled"] != 1 or collision["enabled"] != 1:
        raise ValueError("Enabled 9ac770 preparation branch required")
    contact_dir = directory / "force-phase"
    contact_manifest = json.loads((contact_dir / "manifest.json").read_text(encoding="utf-8"))
    if (contact_manifest["source_sha256"] != EXPECTED_SOURCE or
            contact_manifest["tgm_sha256"] != model.sha256 or
            contact_manifest["runtime"] != hex(runtime) or
            contact_manifest["thread"] != thread or
            Path(contact_manifest["parent_directory"]).resolve() != directory.resolve()):
        raise ValueError("Contact packet not bound to selected linked invocation")
    native_meta = json.loads((contact_dir / "989870_enter-ranges.json").read_text(encoding="utf-8"))
    native_raw = (contact_dir / "989870_enter.bin").read_bytes()
    if (hashlib.sha256(native_raw).hexdigest() != native_meta["sha256"] or
            native_meta["runtime"] != hex(runtime) or
            native_meta["thread"] != thread or
            contact_manifest["records"][0]["phase"] != "989870_enter" or
            contact_manifest["records"][0]["sha256"] != native_meta["sha256"]):
        raise ValueError("Current lookup packet hash/runtime mismatch")
    row = next(row for row in native_meta["ranges"] if row["label"] == "runtime")
    native_runtime = native_raw[row["offset"]:row["offset"] + row["size"]]
    if len(native_runtime) < 0x1034 + 12:
        raise ValueError("Current Runtime52 unavailable")
    native_lookup = struct.unpack_from("<52f", native_runtime, 0x1020)
    cached_after = struct.unpack_from("<3d", native_runtime, 0xf70)
    idle = before["runtime_contacts"]
    spring = idle["spring_inputs"]
    old_omega = tuple(spring["angular_velocity"])
    old_momentum = tuple(idle["normal_load_inputs"]["angular_momentum"])
    old_cached = tuple(idle["normal_load_inputs"]["cached_inertia"])
    if (not all(_equal(a, b) for a, b in zip(old_omega, caller["angular_velocity"])) or
            not all(_equal(a, b) for a, b in zip(old_momentum, caller["momentum"]))):
        raise ValueError("Idle incoming omega/momentum differ from same-call entry")
    query = (spring["absolute_pressure"] - 101325.0,
             spring["stored_carcass_temperature"],
             (old_omega[0] * old_omega[0] + old_omega[1] * old_omega[1]) +
             old_omega[2] * old_omega[2])
    lookup = query_lookup(table, query, boundary_policy="r1-native-clamp-20261129")
    source52 = tuple(lookup["runtime52"])
    orientation = caller["orientation"]
    axes = tuple(tuple(orientation[3 * i + j] for i in range(3)) for j in range(3))
    first = force_phase_angular_velocity(runtime52=source52,
                                         old_material_inertia=old_cached,
                                         axis_a=axes[0], axis_b=axes[1], axis_c=axes[2],
                                         angular_momentum=caller["momentum"])
    # ab4180 keeps omega from ab41f0, rebuilds inertia after sector terms,
    # then ab4330 derives a new momentum with the updated inertia.
    second = force_phase_angular_velocity(runtime52=source52,
                                          old_material_inertia=cached_after,
                                          axis_a=axes[0], axis_b=axes[1], axis_c=axes[2],
                                          angular_momentum=caller["momentum"])
    final_inverse = second["inverse_world_inertia"]
    predicted_momentum = _momentum(orientation, first["angular_velocity"],
                                   second["principal_inertia"])
    invariant_fields = ("position", "velocity", "orientation", "inverse_mass")
    unchanged = [_equal(a, b) for field in invariant_fields
                 for a, b in zip(caller[field] if isinstance(caller[field], tuple) else (caller[field],),
                                 collision[field] if isinstance(collision[field], tuple) else (collision[field],))]
    unchanged.append(caller["rotation_counter"] == collision["rotation_counter"])
    return dict(
        identity=dict(source_sha256=EXPECTED_SOURCE, tgm_sha256=model.sha256,
                      linked_manifest_sha256=hashlib.sha256((directory / "manifest.json").read_bytes()).hexdigest(),
                      lookup_table_sha256=hashlib.sha256(table_bytes).hexdigest(),
                      current_lookup_packet_sha256=native_meta["sha256"]),
        query=dict(gauge_pressure_pa=query[0], carcass_temperature_k=query[1],
                   angular_speed_squared=query[2]),
        comparisons=dict(
            source_runtime52=_compare(source52, native_lookup),
            collision_principal_inertia=_compare(second["principal_inertia"],
                                                 collision["principal_inertia"]),
            collision_inverse_principal_inertia=_compare(second["reciprocal_inertia"],
                                                         collision["inverse_principal_inertia"]),
            collision_inverse_world_inertia=_compare(
                tuple(final_inverse[r][s] for r, s in ((0, 0), (0, 1), (1, 1),
                                                        (0, 2), (1, 2), (2, 2))),
                collision["inverse_world_inertia"]),
            collision_angular_velocity=_compare(first["angular_velocity"],
                                                collision["angular_velocity"]),
            collision_momentum=_compare(predicted_momentum, collision["momentum"]),
            unchanged_pose_velocity_mass_counter=dict(exact=sum(unchanged), total=len(unchanged)),
            reset_force_torque=_compare((0.0,) * 6,
                                        collision["force"] + collision["torque"])),
        observations=dict(old_cached_inertia_from_idle=old_cached,
                          new_cached_inertia_from_contact_epoch=cached_after,
                          unchanged_pose_and_velocity=all(
                              _equal(a, b) for field in ("position", "velocity", "orientation")
                              for a, b in zip(caller[field], collision[field]))),
        limitations=["Idle cached inertia and pressure/temperature are not same-call entry packets",
                     "Current Runtime52 packet is after collision, with no direct after-lookup barrier",
                     "This comparison covers inertia preparation, not contact, force or earlier state generation"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("runtime_table", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture, args.tgm, args.runtime_table)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps(result["comparisons"], indent=2))


if __name__ == "__main__":
    main()
