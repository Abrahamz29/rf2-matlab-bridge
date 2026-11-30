"""Compare corrected source Case-0 completion with a fresh native return.

The native and source runs are distinct processes. The source state is loaded
from its hash-bound checkpoint; no native return node is used to solve it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_combined_firststeps import decode_early
from compare_sport_case0_firststeps import _compare_vectors, _masses
from predict_sport_case0_first4 import COUNT, _settings
from sport_case0_checkpoint import load as load_checkpoint, provenance as current_provenance
from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_automated import prepare_structural_test
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.qsa_observers import observe_ring, ring_inertia, total_inertia
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm


def _double(source: float, native: float) -> dict:
    return {"source": source, "native": native,
            "exact": struct.pack("<d", source) == struct.pack("<d", native),
            "abs_error": abs(source - native)}


def compare(checkpoint: Path, source_report: Path, native_dir: Path, tgm: Path) -> dict:
    report = json.loads(source_report.read_bytes())
    source_manifest = json.loads((checkpoint / "manifest.json").read_bytes())
    provenance = source_manifest["provenance"]
    model = load_tgm(tgm).require_valid()
    before_path = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/before.json"
    before_raw = before_path.read_bytes()
    before = json.loads(before_raw)
    if (report["steps"] != 20000 or not report["complete"] or
            report["latest"]["combined_error"] > report["latest"]["threshold"] or
            provenance["native_snapshot"] != hashlib.sha256(before_raw).hexdigest() or
            provenance["tgm"] != model.sha256 or
            provenance != current_provenance(ROOT, provenance["native_snapshot"],
                                             model.sha256, provenance["executable"]) or
            report["identity"] != {"snapshot_sha256": provenance["native_snapshot"],
                                   "tgm_sha256": model.sha256,
                                   "executable_sha256": provenance["executable"]}):
        raise ValueError("Source completed report/provenance mismatch")
    settings = _settings(before, before["total_mass"], model.axes)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state, contact, history, steps, display_counter, trend = load_checkpoint(
        checkpoint, prepared.state, expected_source=provenance, count=COUNT)
    if steps != 20000 or state.step_counter != 19999 or trend[-1]["step"] != 20000:
        raise ValueError("Source checkpoint step mismatch")
    source_error = completion_metric(state.forces[:98],
                                     total_mass=before["total_mass"],
                                     full_state_count=COUNT,
                                     section_count=122, axisymmetric=True).combined_error
    if source_error != report["latest"]["combined_error"]:
        raise ValueError("Source report does not describe checkpoint forces")

    native_before = json.loads((native_dir / "before.json").read_bytes())
    native_manifest = json.loads((native_dir / "manifest.json").read_bytes())
    meta = json.loads((native_dir / "early-0-ranges.json").read_bytes())
    raw = (native_dir / "early-0.bin").read_bytes()
    native = decode_early(meta, raw, native_before, 0)
    if (native_manifest["early_sha256"]["0"] != native["packet_sha256"] or
            native_before["source_sha256"] != provenance["executable"] or
            native_before["tgm_sha256"] != model.sha256 or
            native["step"] != 19999 or native["total_mass_kg"] != before["total_mass"]):
        raise ValueError("Native return identity/condition mismatch")
    states_row = next(r for r in meta["ranges"] if r["label"] == "states")
    native_states = raw[states_row["offset"]:states_row["offset"] + states_row["size"]]
    positions = _compare_vectors(state.positions, native_states, 0x30)
    velocities = _compare_vectors(state.velocities, native_states, 0x18)
    forces = _compare_vectors(state.forces, native_states, 0)
    active_positions = _compare_vectors(state.positions, native_states, 0x30, limit=98)
    active_velocities = _compare_vectors(state.velocities, native_states, 0x18, limit=98)
    active_forces = _compare_vectors(state.forces, native_states, 0, limit=98)
    masses = _masses(state.masses, native_states)
    native_positions = tuple(struct.unpack_from("<3d", native_states, i * 0xb0 + 0x30)
                             for i in range(COUNT))
    native_masses = tuple(struct.unpack_from("<d", native_states, i * 0xb0 + 0x48)[0]
                          for i in range(COUNT))
    native_active_forces = tuple(struct.unpack_from("<3d", native_states, i * 0xb0)
                                 for i in range(98))
    native_error = completion_metric(native_active_forces,
                                     total_mass=native["total_mass_kg"],
                                     full_state_count=COUNT,
                                     section_count=122, axisymmetric=True).combined_error
    factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
    assembly = prepared.assembly_inputs
    ring = observe_ring(state.positions, state.masses, factors,
                        assembly["inner_geometry"], assembly["outer_geometry"],
                        section_count=122, layer_count=2)
    native_state_ring = observe_ring(native_positions, native_masses, factors,
                                     assembly["inner_geometry"], assembly["outer_geometry"],
                                     section_count=122, layer_count=2)
    inertia = total_inertia(state.positions, state.masses)
    ring_i = ring_inertia(state.positions, state.masses, factors,
                          section_count=122, layer_count=2)
    volume = air_volume(state.positions,
                        [v[0] for v in assembly["inner_geometry"]],
                        section_count=122, layer_count=2,
                        rim_volume=prepared.gas.rim_volume, axisymmetric=True).volume
    header_source = (*inertia, ring.center[0], ring.rotation[0], *ring_i, volume)
    header = tuple(_double(a, b) for a, b in zip(header_source, native["baseline_header0_8"]))
    scheduler = {key: _double(getattr(history, key), native["scheduler"][key])
                 for key in ("previous_mean", "previous_previous_mean", "reference_mean")}
    scheduler.update({key: {"source": getattr(history, key),
                             "native": native["scheduler"][key],
                             "exact": getattr(history, key) == native["scheduler"][key]}
                      for key in ("counter", "stagnant_samples")})
    return {"source_report_sha256": hashlib.sha256(source_report.read_bytes()).hexdigest(),
            "source_manifest_sha256": hashlib.sha256((checkpoint / "manifest.json").read_bytes()).hexdigest(),
            "native_packet_sha256": native["packet_sha256"],
            "native_manifest_sha256": hashlib.sha256((native_dir / "manifest.json").read_bytes()).hexdigest(),
            "steps": steps, "native_step": native["step"],
            "source_error": source_error,
            "native_error_recomputed": native_error,
            "positions": positions, "velocities": velocities,
            "forces": forces, "masses": masses,
            "active_positions": active_positions,
            "active_velocities": active_velocities,
            "active_forces": active_forces,
            "header0_8": header,
            "header_exact_words": sum(x["exact"] for x in header),
            "header_max_abs_error": max(x["abs_error"] for x in header),
            "ring_center": ring.center, "ring_rotation": ring.rotation,
            "ring_from_native_state": {
                "center": tuple(_double(a, b) for a, b in zip(ring.center, native_state_ring.center)),
                "rotation": tuple(_double(a, b) for a, b in zip(ring.rotation, native_state_ring.rotation)),
                "scope": "Same source observer applied to both states; only native header X/Rx are direct native observer results."},
            "ramp": _double(state.ramp, native["ramp"]),
            "damping": _double(state.damping, native["damping"]),
            "scheduler": scheduler,
            "source_display_counter": display_counter,
            "source_contact_nonzero": sum(x != 0.0 for x in contact),
            "scope": "Independent source relaxation; cross-process native case-0 return comparison before display expansion."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("source_report", type=Path)
    parser.add_argument("native_dir", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = compare(args.checkpoint, args.source_report, args.native_dir, args.tgm)
    if args.out:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"steps": result["steps"],
                      "position_exact": result["positions"]["exact"],
                      "velocity_exact": result["velocities"]["exact"],
                      "force_exact": result["forces"]["exact"],
                      "mass_exact": result["masses"]["exact"],
                      "header_exact": result["header_exact_words"]}))


if __name__ == "__main__":
    main()
