"""Compare a native first case-0 force call with TGM-built source assembly.

The native pre-call force vector is an explicit seed for the post-call replay.
Its independent TGM-built counterpart is reported separately. Neither test
implies a completed structural solve or a generated lookup record.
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

from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA
from capture_rf2_sport_case0_force_bracket import (
    AXES, LAYERS, NODES, PACKET_BYTES, PROBE_SHA, PROLOGUES, SECTIONS,
    STATE_BYTES, STATE_COUNT, digest, probe_record,
    validate_capture,
)
from predict_sport_case0_first4 import _settings
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.tgm_input import load_tgm

STATE_OFFSET = 0x2D0
STRIDE = 0xB0
VECTOR_FIELDS = {"force": 0x00, "velocity": 0x18,
                 "position": 0x30, "previous_force": 0x98}


def _vectors(states: bytes, offset: int) -> tuple[tuple[float, float, float], ...]:
    if len(states) != STATE_BYTES or offset not in VECTOR_FIELDS.values():
        raise ValueError("Case-0 state vector shape")
    return tuple(struct.unpack_from("<3d", states, i * STRIDE + offset)
                 for i in range(STATE_COUNT))


def _scalars(states: bytes, offset: int) -> tuple[float, ...]:
    if len(states) != STATE_BYTES or offset not in (0x48, 0x90):
        raise ValueError("Case-0 state scalar shape")
    return tuple(struct.unpack_from("<d", states, i * STRIDE + offset)[0]
                 for i in range(STATE_COUNT))


def _vector_summary(source, native) -> dict:
    if len(source) != len(native):
        raise ValueError("Case-0 force vector count")
    exact = rows = 0
    maximum = 0.0
    first = None
    for node, (a, b) in enumerate(zip(source, native)):
        if len(a) != 3 or len(b) != 3 or not all(map(math.isfinite, (*a, *b))):
            raise ValueError("Case-0 nonfinite force vector")
        row_exact = True
        for axis, (x, y) in enumerate(zip(a, b)):
            if struct.pack("<d", x) == struct.pack("<d", y):
                exact += 1
            else:
                row_exact = False
                maximum = max(maximum, abs(x - y))
                if first is None:
                    first = {"node": node, "axis": axis,
                             "source": x, "native": y}
        rows += row_exact
    return {"exact_components": exact, "total_components": len(source) * 3,
            "exact_rows": rows, "total_rows": len(source),
            "max_abs": maximum, "first_mismatch": first}


def _scalar_summary(source, native) -> dict:
    if len(source) != len(native) or not all(map(math.isfinite, (*source, *native))):
        raise ValueError("Case-0 nonfinite scalar or count")
    exact = sum(struct.pack("<d", x) == struct.pack("<d", y)
                for x, y in zip(source, native))
    return {"exact": exact, "total": len(source),
            "max_abs": max((abs(x - y) for x, y in zip(source, native)),
                           default=0.)}


def _packet_states(raw: bytes) -> bytes:
    if len(raw) != PACKET_BYTES:
        raise ValueError("Case-0 force packet size")
    return raw[STATE_OFFSET:STATE_OFFSET + STATE_BYTES]


def _source_sha() -> dict:
    names = ("qsa_axisymmetric.py", "qsa_source_state.py", "qsa_bulk.py",
             "qsa_links.py", "qsa_pressure.py", "qsa_feedback.py")
    return {name: digest((ROOT / "tyres/reconstruction" / name).read_bytes())
            for name in names}


def _recorder_script_hash(before: dict, compact: bytes) -> str:
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "sections": SECTIONS, "layers": LAYERS,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "prologues": PROLOGUES}
    template = (ROOT / "tyres/tools/capture_rf2_sport_case0_force_bracket.js").read_text(
        encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("Case-0 recorder template changed")
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    return digest(script.encode())


def compare(folder: Path, tgm: Path) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before_raw = (folder / "before.json").read_bytes()
    manifest_raw = (folder / "manifest.json").read_bytes()
    before, manifest = json.loads(before_raw), json.loads(manifest_raw)
    if (digest(tgm.read_bytes()) != PROBE_SHA or
            before.get("source_sha256") != EXE_SHA or
            before.get("tgm_sha256") != PROBE_SHA or
            manifest.get("source_sha256") != EXE_SHA or
            manifest.get("tgm_sha256") != PROBE_SHA or
            before.get("step_counter") != 0xFFFFFFFF or
            (before.get("nodes"), before.get("layers"), before.get("sections")) !=
            (49, 2, 122) or any(before.get("ui_flags", {}).values())):
        raise ValueError("Sport225 virgin source/fixture identity")
    compact = probe_record(tgm)
    if (manifest.get("compact_lookup_sha256") != digest(compact) or
            manifest.get("script_sha256") != _recorder_script_hash(before, compact)):
        raise ValueError("Case-0 recorder script/compact provenance")
    observed = validate_capture(folder, before)
    saved = json.loads((folder / "observation.json").read_text(encoding="utf-8"))
    if (saved != json.loads(json.dumps(observed, allow_nan=False)) or
            manifest.get("pre_sha256") != observed["phases"][0]["packet_sha256"] or
            manifest.get("post_sha256") != observed["phases"][1]["packet_sha256"]):
        raise ValueError("Case-0 force packet manifest/observation differs")
    pre_raw, post_raw = ((folder / f"{name}.bin").read_bytes()
                         for name in ("pre", "post"))
    pre, post = _packet_states(pre_raw), _packet_states(post_raw)
    pos = _vectors(pre, VECTOR_FIELDS["position"])
    vel = _vectors(pre, VECTOR_FIELDS["velocity"])
    force = _vectors(pre, VECTOR_FIELDS["force"])
    masses = _scalars(pre, 0x48)
    contacts = _scalars(pre, 0x90)
    scheduler = before["automatic_scheduler"]
    zero_history = {"previous_mean": 0., "previous_previous_mean": 0.,
                    "reference_mean": 0., "counter": 0,
                    "stagnant_samples": 0}
    if (not scheduler["adaptive_history_stable"] or
            scheduler["before"]["adaptive_history"] != zero_history or
            scheduler["after"]["adaptive_history"] != zero_history):
        raise ValueError("Sport225 nonvirgin native idle scheduler")
    model = load_tgm(tgm).require_valid()
    settings = _settings(before, before["total_mass"], model.axes)
    prepared = prepare_source_state(model, settings, axisymmetric=True)
    start = {"position": _vector_summary(prepared.state.positions, pos),
             "velocity": _vector_summary(prepared.state.velocities, vel),
             "mass": _scalar_summary(prepared.state.masses, masses),
             "precomputed_force": _vector_summary(prepared.state.forces, force),
             "precomputed_contact": _scalar_summary(prepared.plane_magnitudes,
                                                     contacts)}
    if (start["position"]["exact_components"] != STATE_COUNT * 3 or
            start["velocity"]["exact_components"] != STATE_COUNT * 3 or
            start["mass"]["exact"] != STATE_COUNT):
        raise ValueError("TGM-built case-0 geometry/mass differs before force call")
    h = pre_raw[:0x2A0]
    controls = ((0x88, settings["plane_offset"]),
                (0xB0, settings["width_parameter"]),
                (0xB8, settings["patch_force"][0]),
                (0xC0, settings["patch_force"][1]),
                *zip((0xC8, 0xD0, 0xD8), settings["selected_force"]),
                *zip((0xE0, 0xE8, 0xF0), settings["selected_torque"]))
    if any(h[offset:offset + 8] != struct.pack("<d", value)
           for offset, value in controls):
        raise ValueError("Case-0 native/source force control differs")
    source = assemble_axisymmetric(
        pos, vel, masses,
        bulk_groups=prepared.state.bulk_groups,
        plane_offset=settings["plane_offset"],
        patch_force=tuple(settings["patch_force"]),
        width_parameter=settings["width_parameter"],
        inner_pressure=observed["phases"][0]["pressure_pa"],
        refresh_rotations=True, capture_stages=True,
        existing_forces=force, existing_plane_magnitudes=contacts,
        **prepared.assembly_inputs)
    native_post_force = _vectors(post, VECTOR_FIELDS["force"])
    native_post_contact = _scalars(post, 0x90)
    result_force = _vector_summary(source.forces, native_post_force)
    result_contact = _scalar_summary(source.plane_magnitudes, native_post_contact)
    changed_native = _vector_summary(force, native_post_force)
    changed_source = _vector_summary(force, source.forces)
    return {
        "status": ("native_seeded_post_exact" if
                   result_force["exact_components"] == STATE_COUNT * 3 and
                   result_contact["exact"] == STATE_COUNT else
                   "native_seeded_post_divergent"),
        "identity": {"exe_sha256": EXE_SHA, "tgm_sha256": PROBE_SHA,
                     "before_sha256": digest(before_raw),
                     "manifest_sha256": digest(manifest_raw),
                     "pre_packet_sha256": digest(pre_raw),
                     "post_packet_sha256": digest(post_raw),
                     "comparator_sha256": digest(Path(__file__).read_bytes()),
                     "source_modules_sha256": _source_sha()},
        "start": start,
        "native_seeded_assembly": {
            "post_force": result_force,
            "post_contact": result_contact,
            "native_changed_force": changed_native,
            "source_changed_force": changed_source,
            "native_first_post_force_xyz_n": native_post_force[0],
            "source_first_post_force_xyz_n": source.forces[0],
            "source_stage_first_force_xyz_n":
                {name: values[0] for name, values in source.stages.items()}},
        "scope": "First case-0 axisymmetric force call only; source post uses native pre-force/contact seed and TGM-built prepared bulk/link/material inputs",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps({"status": result["status"],
                      "post_force": result["native_seeded_assembly"]["post_force"],
                      "precomputed_force": result["start"]["precomputed_force"]},
                     indent=2))


if __name__ == "__main__":
    main()
