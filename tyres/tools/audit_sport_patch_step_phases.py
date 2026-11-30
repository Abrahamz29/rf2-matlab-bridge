"""Validate one native Sport225 first PatchV1 force-step phase capture."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import digest, save_json
from capture_rf2_sport_patch_step import PHASES, STATE_COUNT, decode_stage


def _spans(meta: dict, raw: bytes) -> dict[str, bytes]:
    return {row["label"]: raw[row["offset"]:row["offset"] + row["size"]]
            for row in meta["ranges"]}


def _state_rows(raw: bytes):
    rows = tuple(struct.iter_unpack("<22d", raw))
    if len(rows) != STATE_COUNT:
        raise ValueError("Sport step node count")
    return rows


def _field_difference(before, after, indices: tuple[int, ...]) -> dict:
    changed = 0
    max_abs = 0.0
    max_norm = 0.0
    for a, b in zip(before, after):
        delta = [b[i] - a[i] for i in indices]
        if any(struct.pack("<d", a[i]) != struct.pack("<d", b[i]) for i in indices):
            changed += 1
        max_abs = max(max_abs, *(abs(x) for x in delta))
        max_norm = max(max_norm, math.sqrt(sum(x*x for x in delta)))
    return {"changed_nodes": changed, "nodes": len(before),
            "max_component_abs": max_abs, "max_node_norm": max_norm}


def audit(folder: Path) -> dict:
    folder = Path(folder)
    manifest_raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    if (manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != before["tgm_sha256"]):
        raise ValueError("Sport step source identity")
    observations = []
    rows = {}
    thread = state_begin = profile_begin = None
    for phase in PHASES:
        meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        raw = (folder / f"{phase}.bin").read_bytes()
        observation = decode_stage(meta, raw, before, phase)
        if manifest["phase_sha256"].get(phase) != observation["raw_sha256"]:
            raise ValueError("Sport step manifest phase digest")
        identity = (meta["thread"], meta["state_begin"], meta["profile_begin"])
        if thread is None:
            thread, state_begin, profile_begin = identity
        if identity != (thread, state_begin, profile_begin):
            raise ValueError("Sport step phase allocation/thread")
        if phase == "step_entry":
            # Profile bytes are process-address independent except for
            # implementation pointers; retain their SHA, do not equate to TGM.
            pass
        observations.append(observation)
        rows[phase] = _state_rows(_spans(meta, raw)["states"])
    static_indices = (3, 4, 5, 6, 7, 8, 9)
    static = {phase: _field_difference(rows["force_entry"], rows[phase], static_indices)
              for phase in ("post_bulk", "force_exit")}
    return {"manifest_sha256": digest(manifest_raw),
            "source_sha256": manifest["source_sha256"],
            "tgm_sha256": manifest["tgm_sha256"],
            "phase_observations": observations,
            "state_entry_equal": observations[0]["state_sha256"] ==
                                 observations[1]["state_sha256"],
            "static_position_velocity_mass_differences": static,
            "force": {"entry_to_bulk": _field_difference(rows["force_entry"],
                                                         rows["post_bulk"], (0, 1, 2)),
                      "bulk_to_exit": _field_difference(rows["post_bulk"],
                                                        rows["force_exit"], (0, 1, 2)),
                      "entry_to_exit": _field_difference(rows["force_entry"],
                                                         rows["force_exit"], (0, 1, 2))},
            "contact_scalar": {"entry_to_exit": _field_difference(rows["force_entry"],
                                                                   rows["force_exit"], (18,)),
                               "positive_nodes_at_exit": sum(row[18] > 0.0
                                                             for row in rows["force_exit"])},
            "limitation": "One native step, full state observed; no independent bulk cell/profile-to-force solver replay."}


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
    print(json.dumps({"state_entry_equal": result["state_entry_equal"],
                      "static": result["static_position_velocity_mass_differences"],
                      "force": result["force"],
                      "contact_scalar": result["contact_scalar"]}, indent=2))


if __name__ == "__main__":
    main()
