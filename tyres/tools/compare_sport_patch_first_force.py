"""Replay the first Sport225 Patch force call from one verified native entry state.

Native dynamic state and profile coefficients are inputs. Bulk reference cells
are regenerated from the exact source TGM; the first call refreshes rotations.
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
from capture_rf2_sport_patch_step import PHASES, STATE_COUNT, decode_stage
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.qsa_preparation import source_bulk_groups
from tyres.reconstruction.qsa_force_assembly import assemble_forces


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _phase(folder: Path, phase: str, before: dict, manifest: dict, observation: dict):
    meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
    raw = (folder / f"{phase}.bin").read_bytes()
    if manifest["phase_sha256"].get(phase) != _sha(raw):
        raise ValueError(f"{phase} manifest hash mismatch")
    decoded = decode_stage(meta, raw, before, phase)
    spans = {r["label"]: raw[r["offset"]:r["offset"]+r["size"]] for r in meta["ranges"]}
    # Original saved observation read the adjacent 32-bit global as the high
    # half of a uint64 step counter. The current decoder correctly reads U32.
    saved = json.loads(json.dumps(observation))
    if saved["scheduler"]["step_counter"] == struct.unpack_from("<Q", spans["scheduler_globals"], 0x18)[0]:
        saved["scheduler"]["step_counter"] = decoded["scheduler"]["step_counter"]
    if json.loads(json.dumps(decoded)) != saved:
        raise ValueError(f"{phase} saved observation mismatch")
    return meta, spans


def _vectors(states: bytes, offset: int, count: int = 3) -> tuple:
    return tuple(struct.unpack_from(f"<{count}d", states, i*0xb0+offset)
                 for i in range(STATE_COUNT))


def _difference(predicted, native, *, profile_count=49) -> dict:
    if len(predicted) != len(native):
        raise ValueError("Vector count mismatch")
    exact = 0
    sq = 0.0
    worst = (-1.0, -1, None)
    first = None
    for i, (p, n) in enumerate(zip(predicted, native)):
        if len(p) != 3 or len(n) != 3:
            raise ValueError("Expected force triples")
        delta = tuple(a-b for a, b in zip(p, n))
        exact += sum(struct.pack('<d', a) == struct.pack('<d', b) for a, b in zip(p, n))
        norm = math.sqrt(sum(d*d for d in delta))
        sq += norm*norm
        if first is None and norm != 0:
            first = {"index": i, "delta_n": delta, "offline_n": p, "native_n": n}
        if norm > worst[0]:
            worst = (norm, i, (delta, p, n))
    norm, i, detail = worst
    return {"max_vector_error_n": norm, "rms_vector_error_n": math.sqrt(sq/len(predicted)),
            "exact_components": exact, "components": len(predicted)*3,
            "first_nonexact": first,
            "worst": {"index": i, "section": i//(2*profile_count),
                      "layer": (i//profile_count)%2, "profile": i%profile_count,
                      "delta_n": detail[0], "offline_n": detail[1], "native_n": detail[2]}}


def compare(folder: Path, tgm: Path) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    observations = json.loads((folder/"observation.json").read_text(encoding="utf-8"))["phases"]
    if len(observations) != len(PHASES) or manifest["source_sha256"] != before["source_sha256"] or _sha(tgm.read_bytes()) != manifest["tgm_sha256"]:
        raise ValueError("Sport source/capture identity mismatch")
    phases = {name: _phase(folder, name, before, manifest, obs)
              for name, obs in zip(PHASES, observations)}
    metas = [phases[name][0] for name in PHASES]
    if len({(m["thread"], m["state_begin"], m["profile_begin"], m["qsa"], m["controller"]) for m in metas}) != 1:
        raise ValueError("Sport same-call thread/allocation mismatch")
    spans = {name: phases[name][1] for name in PHASES}
    if spans["step_entry"]["states"] != spans["force_entry"]["states"]:
        raise ValueError("State changed between step and force entry")
    entry = spans["force_entry"]["states"]
    for name in ("post_bulk", "force_exit"):
        later = spans[name]["states"]
        for i in range(STATE_COUNT):
            a, b = entry[i*0xb0:(i+1)*0xb0], later[i*0xb0:(i+1)*0xb0]
            if a[0x18:] != b[0x18:]:
                raise ValueError(f"Nonforce state changed during {name}")
    h = spans["force_entry"]["qsa_header"]
    profile = spans["step_entry"]["profile"]
    layers, sections = struct.unpack_from("<II", h, 0x118)
    if (sections, layers) != (122, 2) or struct.unpack_from("<I", h, 4)[0] != 0:
        raise ValueError("First full-mode refresh call required")
    model = load_tgm(tgm).require_valid()
    temperature = struct.unpack_from("<d", h, 0x60)[0]
    reference = initialize_source(model, temperature=temperature)
    bulk, _ = source_bulk_groups(model, reference["positions"], temperature=temperature,
                                 sections=sections, layers=layers)
    positions, velocities = _vectors(entry, 0x30), _vectors(entry, 0x18)
    masses = tuple(struct.unpack_from("<d", entry, i*0xb0+0x48)[0] for i in range(STATE_COUNT))
    inner = tuple(tuple(row["inner"]) for row in before["profile"])
    outer, anchors, plane, links = [], [], [], []
    tension, compression, blend = (struct.unpack_from("<d", h, off)[0] for off in (0x130, 0x138, 0x140))
    for j in range(49):
        base = j*0x2d0
        outer.append(struct.unpack_from("<2d", profile, base))
        anchors.append(struct.unpack_from("<d", profile, base+0xc8)[0])
        plane.append(struct.unpack_from("<d", profile, base+0x2c8)[0])
        row = []
        for direction in range(4):
            slot = base+0xf8+direction*0x38
            rest, kt, kc = struct.unpack_from("<3d", profile, slot)
            row.append(dict(rest_length=rest, tension_stiffness=kt,
                            compression_stiffness=kc,
                            damping=struct.unpack_from("<d", profile, slot+0x20)[0],
                            bypass_transition=bool(profile[slot+0x18]),
                            tension_fraction=tension, compression_fraction=compression,
                            blend=blend))
        links.append(tuple(row))
    result = assemble_forces(
        positions, velocities, masses, inner, tuple(outer), layers=layers, sections=sections,
        bulk_groups=bulk, link_coefficients=tuple(links), anchor_stiffness=tuple(anchors),
        plane_stiffness=tuple(plane),
        plane_normal=struct.unpack_from("<3d", h, 0x70),
        plane_offset=struct.unpack_from("<d", h, 0x88)[0],
        inner_pressure=struct.unpack_from("<d", h, 0x48)[0],
        outer_pressure=struct.unpack_from("<d", h, 0x38)[0],
        target_x=struct.unpack_from("<d", h, 0x98)[0],
        target_z=struct.unpack_from("<d", h, 0xa0)[0],
        patch_force=struct.unpack_from("<2d", h, 0xb8),
        width_parameter=struct.unpack_from("<d", h, 0xb0)[0],
        angular_speed=struct.unpack_from("<d", h, 0x68)[0],
        rotational_blend=struct.unpack_from("<d", h, 0x268)[0],
        selected_force=struct.unpack_from("<3d", h, 0xc8),
        selected_torque=struct.unpack_from("<3d", h, 0xe0),
        reference_geometry=bool(h[0xf8]), refresh_rotations=True,
        capture_stages=True)
    native_contact = tuple(struct.unpack_from("<d", spans["force_exit"]["states"], i*0xb0+0x90)[0]
                           for i in range(STATE_COUNT))
    contact_exact = sum(struct.pack("<d", a) == struct.pack("<d", b)
                        for a, b in zip(result.plane_magnitudes, native_contact))
    return {"identity": {"source_sha256": manifest["source_sha256"],
                          "tgm_sha256": manifest["tgm_sha256"],
                          "manifest_sha256": _sha((folder/"manifest.json").read_bytes()),
                          "packet_sha256": manifest["phase_sha256"]},
            "entry_force": _difference(_vectors(entry, 0), _vectors(spans["step_entry"]["states"], 0)),
            "post_bulk": _difference(result.stages["bulk_color_7"],
                                     _vectors(spans["post_bulk"]["states"], 0)),
            "force_exit": _difference(result.forces,
                                      _vectors(spans["force_exit"]["states"], 0)),
            "contact_load": {"exact_nodes": contact_exact, "nodes": STATE_COUNT,
                             "positive_native_nodes": sum(x > 0 for x in native_contact),
                             "native_sum_n": sum(native_contact),
                             "offline_sum_n": sum(result.plane_magnitudes)},
            "limits": ["Native current state and profile supplied; source bulk references rebuilt from TGM.",
                       "No native prepared-cell payload or intermediate link/pressure/anchor boundary in this packet."]}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path)
    p.add_argument("tgm", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error("Fresh report path required")
    report = compare(a.capture, a.tgm)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({k: {x: v for x, v in report[k].items() if x not in ("first_nonexact", "worst")}
                      for k in ("post_bulk", "force_exit")}, indent=2))


if __name__ == "__main__":
    main()
