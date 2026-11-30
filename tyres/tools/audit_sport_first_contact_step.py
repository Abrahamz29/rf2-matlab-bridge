"""Audit the first positive Sport225 PatchV1 node contact and caller step."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import digest, save_json
from capture_rf2_sport_patch_first_contact import PHASES, decode_stage
from capture_rf2_sport_patch_step import NODES, SECTIONS, STATE_COUNT
from audit_sport_patch_step_phases import _field_difference, _spans, _state_rows


def _positive(rows):
    return tuple((index, row[18]) for index, row in enumerate(rows) if row[18] > 0.0)


def audit(folder: Path) -> dict:
    folder = Path(folder)
    manifest_raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    if (manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != before["tgm_sha256"]):
        raise ValueError("First-contact source identity")
    step = manifest["step"]
    if not isinstance(step, int) or not 0 <= step < 100000:
        raise ValueError("First-contact step")
    observations = []
    rows = {}
    thread = state_begin = profile_begin = contact = None
    profile = None
    for phase in PHASES:
        meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        raw = (folder / f"{phase}.bin").read_bytes()
        observation = decode_stage(meta, raw, before, phase, step)
        if manifest["phase_sha256"].get(phase) != observation["raw_sha256"]:
            raise ValueError("First-contact manifest phase digest")
        identity = (meta["thread"], meta["state_begin"],
                    meta["profile_begin"], meta["contact"])
        if thread is None:
            thread, state_begin, profile_begin, contact = identity
        if identity != (thread, state_begin, profile_begin, contact):
            raise ValueError("First-contact phase allocation/thread/trigger")
        spans = _spans(meta, raw)
        if phase == "force_entry":
            profile = spans["profile"]
        rows[phase] = _state_rows(spans["states"])
        observations.append(observation)
    positive = {phase: _positive(rows[phase]) for phase in PHASES}
    if positive["force_entry"] or positive["post_bulk"]:
        raise ValueError("Contact scalar activated before the plane force stage")
    if len(positive["force_exit"]) != contact["positive"] or (
            max(value for _, value in positive["force_exit"]) != contact["maximum"]):
        raise ValueError("Native contact trigger differs from full state")
    if positive["step_exit"] != positive["force_exit"]:
        raise ValueError("Contact scalar changed during caller integration")
    if profile is None:
        raise ValueError("Missing prepared profile")
    details = []
    header = observations[0]
    nx, ny, nz = header["plane_normal"]
    plane = header["plane_height_m"]
    for index, scalar in positive["force_exit"]:
        sector, residue = divmod(index, 2 * NODES)
        layer, profile_index = divmod(residue, NODES)
        x, y, z = rows["force_entry"][index][6:9]
        penetration = plane - ((y * ny + nx * x) + z * nz)
        stiffness = struct.unpack_from("<d", profile,
                                       profile_index * 0x2d0 + 0x2c8)[0]
        predicted = penetration * stiffness if penetration > 0 else 0.0
        details.append({"node_index": index, "sector": sector, "layer": layer,
                        "profile": profile_index, "penetration_m": penetration,
                        "profile_plane_stiffness": stiffness,
                        "predicted_scalar": predicted, "native_scalar": scalar,
                        "bitwise_equal": struct.pack("<d", predicted) ==
                                         struct.pack("<d", scalar)})
    static = {phase: _field_difference(rows["force_entry"], rows[phase],
                                       (3, 4, 5, 6, 7, 8, 9))
              for phase in ("post_bulk", "force_exit")}
    integration = {"velocity": _field_difference(rows["force_exit"],
                                                 rows["step_exit"], (3, 4, 5)),
                   "position": _field_difference(rows["force_exit"],
                                                 rows["step_exit"], (6, 7, 8)),
                   "force": _field_difference(rows["force_exit"],
                                              rows["step_exit"], (0, 1, 2))}
    return {"manifest_sha256": digest(manifest_raw), "source_sha256": manifest["source_sha256"],
            "tgm_sha256": manifest["tgm_sha256"], "step": step,
            "scanned_steps": step + 1, "trigger": contact,
            "phase_observations": observations,
            "positive_scalar_count": {phase: len(positive[phase]) for phase in PHASES},
            "positive_details": details,
            "force_static_state_differences": static,
            "force": {"entry_to_bulk": _field_difference(rows["force_entry"],
                                                         rows["post_bulk"], (0, 1, 2)),
                      "bulk_to_exit": _field_difference(rows["post_bulk"],
                                                        rows["force_exit"], (0, 1, 2))},
            "caller_integration": integration,
            "limitation": "First positive scalar observed by bounded recorder; earlier steps were scanned, not retained as raw phase files."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = audit(args.capture)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save_json(args.out, result)
    print(json.dumps({"step": result["step"], "trigger": result["trigger"],
                      "positive": result["positive_details"],
                      "force_static": result["force_static_state_differences"],
                      "force": result["force"],
                      "integration": result["caller_integration"]}, indent=2))


if __name__ == "__main__":
    main()
