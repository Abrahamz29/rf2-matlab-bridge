"""Predict the first Sport225 Patch integration tail from a verified force call.

The packet ends at 0b82e0 return, before 9a3cd0 drifts positions/velocities.
This emits an oracle-ready prediction, not a native integration parity claim.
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
from compare_sport_patch_first_force import _phase, _vectors
from capture_rf2_sport_patch_step import STATE_COUNT
from tyres.reconstruction.qsa_relaxation import relaxation_step, update_plane_load_control


def predict(folder: Path) -> dict:
    folder = Path(folder)
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    observations = json.loads((folder/"observation.json").read_text(encoding="utf-8"))["phases"]
    phases = {p: _phase(folder, p, before, manifest, next(x for x in observations if x["phase"] == p))[1]
              for p in ("step_entry", "force_entry", "force_exit")}
    entry = phases["force_entry"]["states"]
    exit_ = phases["force_exit"]["states"]
    h0, h1 = phases["step_entry"]["qsa_header"], phases["force_exit"]["qsa_header"]
    if struct.unpack_from("<I", h0, 4)[0] != 0xffffffff or struct.unpack_from("<I", h1, 4)[0] != 0:
        raise ValueError("First wrapped step counter required")
    if _vectors(entry, 0x98) != _vectors(entry, 0):
        raise ValueError("Force history was not copied at step entry")
    if _vectors(entry, 0x30) != _vectors(exit_, 0x30) or _vectors(entry, 0x18) != _vectors(exit_, 0x18):
        raise ValueError("Native drift already occurred before force exit")
    masses = tuple(struct.unpack_from("<d", entry, i*0xb0+0x48)[0] for i in range(STATE_COUNT))
    moved = relaxation_step(
        _vectors(entry, 0x30), _vectors(entry, 0x18), _vectors(entry, 0),
        _vectors(exit_, 0), masses,
        step_factor=struct.unpack_from("<d", h0, 0x10)[0],
        time_scale=struct.unpack_from("<d", h0, 0x08)[0],
        ramp=struct.unpack_from("<d", h0, 0x18)[0],
        damping=struct.unpack_from("<d", h0, 0x28)[0],
        auto_damping=bool(h0[0x20]), axisymmetric=False)
    if moved.ramp != struct.unpack_from("<d", h1, 0x18)[0]:
        raise ValueError("Observed force-exit ramp differs from source integration ramp")
    contact = tuple(struct.unpack_from("<d", exit_, i*0xb0+0x90)[0] for i in range(STATE_COUNT))
    total_contact = 0.0
    for value in contact:
        total_contact += value
    plane = update_plane_load_control(struct.unpack_from("<d", h1, 0x88)[0],
                                      struct.unpack_from("<d", h1, 0x90)[0], total_contact)
    before_pos = _vectors(entry, 0x30)
    displacement = tuple(math.sqrt(sum((a-b)**2 for a, b in zip(p, q)))
                         for p, q in zip(moved.positions, before_pos))
    speed = tuple(math.sqrt(sum(v*v for v in row)) for row in moved.velocities)
    packed = b"".join(struct.pack("<6d", *p, *v)
                      for p, v in zip(moved.positions, moved.velocities))
    return {"identity": {"source_sha256": manifest["source_sha256"],
                          "tgm_sha256": manifest["tgm_sha256"],
                          "force_exit_sha256": manifest["phase_sha256"]["force_exit"]},
            "predicted": {"next_step_counter": 0, "ramp": moved.ramp,
                          "damping": moved.damping, "effective_dt_s": moved.effective_dt,
                          "plane_height_m": plane, "contact_load_n": total_contact,
                          "max_displacement_m": max(displacement),
                          "max_speed_m_s": max(speed),
                          "position_velocity_sha256": hashlib.sha256(packed).hexdigest(),
                          "position_velocity_bytes": len(packed)},
            "comparison_status": "No native 9a3cd0 return/after-drift packet exists in this capture.",
            "required_oracle": ["Same-call 9a3cd0 return state positions/velocities for all 11956 nodes",
                                "QSA ramp/damping/plane and step counter after drift",
                                "Node +0x98 previous-force history and +0x90 contact loads",
                                "Matching thread, caller, test ID and immutable state allocation"]}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error("Fresh report path required")
    report = predict(a.capture)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
