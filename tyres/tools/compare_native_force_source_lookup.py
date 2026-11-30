"""Check a native force-phase epoch with Runtime52 rebuilt from its source TGM.

This substitutes only the 52 prepared lookup values. Collision topology,
contact kinematics, thermal state and all other dynamic inputs remain captured.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reconstruction"))

from lookup_query import query_lookup
from capture_runtime_force_phase import decode_epoch
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_force_phase import compare_force_phase


def compare(source: Path, table_path: Path, directory: Path, sse_dll: Path) -> dict:
    model = load_tgm(source).require_valid()
    table_raw = table_path.read_bytes()
    table = json.loads(table_raw)
    before = json.loads((directory / "before.json").read_bytes())
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if not (model.sha256 == table["source_sha256"] == before["tgm_sha256"] == manifest["tgm_sha256"]):
        raise ValueError("Source TGM, table and native capture identities differ")
    if before["source_sha256"] != manifest["source_sha256"] or before["source_sha256"] != EXPECTED_SOURCE:
        raise ValueError("Native executable identity differs")
    epochs = []
    hashes = {}
    for phase in ("989870_enter", "989870_leave"):
        raw = (directory / (phase + ".bin")).read_bytes()
        metadata = json.loads((directory / (phase + "-ranges.json")).read_bytes())
        digest = hashlib.sha256(raw).hexdigest()
        if (metadata["sha256"] != digest or metadata["phase"] != phase or
                metadata["runtime"] != manifest["runtime"]):
            raise ValueError("Native phase raw bytes or label differ")
        hashes[phase] = digest
        epochs.append(decode_epoch(metadata, raw, extra_pool_indices=() if not epochs else epochs[0]["active_pool_indices"]))
    enter, leave = epochs
    records = {c["pool_index"]: c for c in leave["all_pool_records"]}
    leave["runtime_contacts"]["contacts"] = [records[p] for p in enter["active_pool_indices"]]
    # 9ac770 queries the lookup before ab41f0 changes inertia and recomputes
    # angular velocity. The force-entry omega belongs to the later epoch.
    spring = before["runtime_contacts"]["spring_inputs"]
    omega = spring["angular_velocity"]
    query = (spring["absolute_pressure"] - 101325.0,
             spring["stored_carcass_temperature"],
             (omega[0] * omega[0] + omega[1] * omega[1]) + omega[2] * omega[2])
    lookup = query_lookup(table, query, boundary_policy="r1-native-clamp-20261129")
    native52 = enter["runtime_contacts"]["runtime52"]
    errors = tuple(a - b for a, b in zip(lookup["runtime52"], native52))
    substituted = deepcopy(enter)
    substituted["runtime_contacts"]["runtime52"] = lookup["runtime52"]
    controller = before["realtime_controller"]
    dt = controller["single_step_dt"]
    if controller["test_mode"] > -2 or dt is None or controller["pending_single_step"] != 0:
        raise ValueError("Captured idle single-step controller required")
    result = compare_force_phase(model, before["runtime_contacts"], substituted, leave,
                                 dt=dt, rsqrtss=load_rsqrtss(sse_dll))
    persistent_errors = [abs(error) for c in result["contacts"]
                         for key in ("anchor_errors", "history_velocity_errors",
                                     "micro_history_errors", "temperature_errors", "coupling_errors")
                         for error in c[key]]
    persistent_errors.extend(abs(c[key]) for c in result["contacts"]
                             for key in ("thickness_error", "reciprocal_error",
                                         "remaining_time_error", "wear_grip_error"))
    return {
        "source_tgm_sha256": model.sha256,
        "native_executable_sha256": manifest["source_sha256"],
        "table_sha256": hashlib.sha256(table_raw).hexdigest(),
        "phase_sha256": hashes,
        "query": lookup["inputs"],
        "query_epoch": "idle before 9ac770; pre-inertia angular velocity",
        "runtime52_exact": sum(error == 0 for error in errors),
        "runtime52_max_abs_error": max(map(abs, errors)),
        "runtime52_errors": errors,
        "force_errors_n": result["force_errors"],
        "torque_errors_nm": result["torque_comparison"]["errors"],
        "contact_count": len(result["contacts"]),
        "active_list_equal": result["active_list_equal"],
        "persistent_max_abs_error": max(persistent_errors, default=0.0),
        "persistent_state_equal": all(
            c["packed_states_equal"] and c["active_index_equal"] and
            all(error == 0 for key in ("anchor_errors", "history_velocity_errors",
                                    "micro_history_errors", "temperature_errors", "coupling_errors")
                for error in c[key]) and
            all(c[key] == 0 for key in ("thickness_error", "reciprocal_error",
                                        "remaining_time_error", "wear_grip_error"))
            for c in result["contacts"]),
        "scope": "Source TGM to Runtime52 to prepared native contact force phase; collision and dynamic state remain captured",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("source", "table", "capture", "sse_dll"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new report path")
    report = compare(args.source, args.table, args.capture, args.sse_dll)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
