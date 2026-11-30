"""Compare Sport225 first positive-contact force/integration boundaries.

Current native node state and profile are supplied. A late-step bulk replay
without retained native cell rotations is diagnostic, not a force parity oracle.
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
from capture_rf2_sport_patch_first_contact import PHASES, decode_stage
from compare_sport_patch_first_force import _difference, _vectors
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.qsa_preparation import source_bulk_groups
from tyres.reconstruction.qsa_force_assembly import assemble_forces
from tyres.reconstruction.qsa_pressure import plane_penalty
from tyres.reconstruction.qsa_pressure import pressure_quad, anchor_force
from tyres.reconstruction.qsa_links import accumulate_link
from tyres.reconstruction.qsa_relaxation import relaxation_step, update_plane_load_control


def _phase(folder, phase, before, manifest, saved):
    meta = json.loads((folder/f"{phase}-ranges.json").read_text(encoding="utf-8"))
    raw = (folder/f"{phase}.bin").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["phase_sha256"][phase]:
        raise ValueError(f"{phase} manifest hash")
    actual = decode_stage(meta, raw, before, phase, manifest["step"])
    if json.loads(json.dumps(actual)) != saved:
        raise ValueError(f"{phase} saved observation")
    return meta, {row["label"]: raw[row["offset"]:row["offset"]+row["size"]]
                  for row in meta["ranges"]}


def _scalar_rows(data, offset):
    return tuple(struct.unpack_from("<d", data, i*0xb0+offset)[0] for i in range(11956))


def _scalar_difference(a, b):
    if len(a) != len(b):
        raise ValueError("Scalar count")
    errors = [abs(x-y) for x, y in zip(a, b)]
    exact = sum(struct.pack("<d", x) == struct.pack("<d", y) for x, y in zip(a, b))
    worst = max(range(len(errors)), key=errors.__getitem__)
    return {"exact": exact, "count": len(a), "max_abs": errors[worst],
            "worst_index": worst, "native": b[worst], "offline": a[worst]}


def _finish_from_native_bulk(post_bulk_forces, positions, velocities, *,
                             links, inner, outer, anchors, plane, normal,
                             height, inner_pressure, outer_pressure):
    """Replay the existing assembler's additive tail with native bulk seed."""
    forces = list(post_bulk_forces)
    count, layers, sections = 49, 2, 122
    def idx(s, l, n): return ((s % sections)*layers+l)*count+n
    for section in range(sections):
        for node in range(count):
            a = idx(section, 0, node)
            for slot, (ds, dn) in enumerate(((1,0),(1,1),(0,1),(-1,1))):
                if node+dn >= count: continue
                b = idx(section+ds, 0, node+dn)
                coefficients = links[node][slot]
                forces[a], forces[b] = accumulate_link(
                    positions[a], positions[b], velocities[a], velocities[b],
                    forces[a], forces[b], **coefficients)
    for section in range(sections):
        for layer in (0, layers-1):
            pressure = -inner_pressure if layer == 0 else outer_pressure
            for node in range(count-1):
                quad = (idx(section,layer,node),idx(section+1,layer,node),
                        idx(section+1,layer,node+1),idx(section,layer,node+1))
                values = pressure_quad(*(positions[i] for i in quad), pressure,
                                       [forces[i] for i in quad])
                for i, value in zip(quad, values): forces[i] = value
    for section in range(sections):
        for node in range(count):
            stiffness = anchors[node]
            if stiffness != 0.0:
                for layer in range(layers):
                    i = idx(section,layer,node)
                    forces[i] = anchor_force(positions[i],inner[node],outer[node],
                        layer_index=layer,layer_count=layers,section_index=section,
                        section_count=sections,stiffness=stiffness,initial_force=forces[i])
    before_plane = tuple(forces)
    for section in range(sections):
        for node in range(count):
            i = idx(section,layers-1,node)
            forces[i], _ = plane_penalty(positions[i],normal,height,plane[node],forces[i])
    return before_plane, tuple(forces)


def compare(folder: Path, tgm: Path) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    obs = json.loads((folder/"observation.json").read_text(encoding="utf-8"))
    if (obs["step"] != manifest["step"] or len(obs["phases"]) != 4 or
            manifest["source_sha256"] != before["source_sha256"] or
            hashlib.sha256(tgm.read_bytes()).hexdigest() != manifest["tgm_sha256"]):
        raise ValueError("Capture/TGM identity")
    phases = {p: _phase(folder, p, before, manifest, saved)
              for p, saved in zip(PHASES, obs["phases"])}
    meta = [phases[p][0] for p in PHASES]
    if len({(m["thread"], m["qsa"], m["controller"], m["state_begin"], m["profile_begin"], m["step"])
            for m in meta}) != 1:
        raise ValueError("Phase identity changed")
    spans = {p: phases[p][1] for p in PHASES}
    entry, post_bulk, force_exit, step_exit = (spans[p]["states"] for p in PHASES)
    h, h_end = spans["force_entry"]["qsa_header"], spans["step_exit"]["qsa_header"]
    if struct.unpack_from("<I", h, 4)[0] != manifest["step"] or manifest["step"] & 31 == 0:
        raise ValueError("Expected late nonrefresh first-contact step")
    for phase, data in (("post_bulk", post_bulk), ("force_exit", force_exit)):
        if _vectors(entry, 0x30) != _vectors(data, 0x30) or _vectors(entry, 0x18) != _vectors(data, 0x18):
            raise ValueError(f"Native {phase} drifted before force return")
    model = load_tgm(tgm).require_valid()
    temperature = struct.unpack_from("<d", h, 0x60)[0]
    reference = initialize_source(model, temperature=temperature)
    bulk, _ = source_bulk_groups(model, reference["positions"], temperature=temperature,
                                 sections=122, layers=2)
    positions, velocities, masses = _vectors(entry, 0x30), _vectors(entry, 0x18), _scalar_rows(entry, 0x48)
    profile = spans["force_entry"]["profile"]
    inner = tuple(tuple(row["inner"]) for row in before["profile"])
    outer, anchors, plane, links = [], [], [], []
    tension, compression, blend = (struct.unpack_from("<d", h, off)[0] for off in (0x130,0x138,0x140))
    for j in range(49):
        base = j*0x2d0
        outer.append(struct.unpack_from("<2d", profile, base))
        anchors.append(struct.unpack_from("<d", profile, base+0xc8)[0])
        plane.append(struct.unpack_from("<d", profile, base+0x2c8)[0])
        row = []
        for direction in range(4):
            slot = base+0xf8+direction*0x38
            rest, kt, kc = struct.unpack_from("<3d", profile, slot)
            row.append(dict(rest_length=rest, tension_stiffness=kt, compression_stiffness=kc,
                            damping=struct.unpack_from("<d",profile,slot+0x20)[0],
                            bypass_transition=bool(profile[slot+0x18]),
                            tension_fraction=tension, compression_fraction=compression,blend=blend))
        links.append(tuple(row))
    normal = struct.unpack_from("<3d", h, 0x70)
    force_entry_forces = _vectors(entry, 0)
    source = assemble_forces(
        positions, velocities, masses, inner, tuple(outer), layers=2, sections=122,
        bulk_groups=bulk, link_coefficients=tuple(links), anchor_stiffness=tuple(anchors),
        plane_stiffness=tuple(plane), plane_normal=normal,
        plane_offset=struct.unpack_from("<d", h, 0x88)[0],
        inner_pressure=struct.unpack_from("<d", h, 0x48)[0],
        outer_pressure=struct.unpack_from("<d", h, 0x38)[0],
        target_x=struct.unpack_from("<d", h, 0x98)[0],target_z=struct.unpack_from("<d", h, 0xa0)[0],
        patch_force=struct.unpack_from("<2d", h, 0xb8),width_parameter=struct.unpack_from("<d", h, 0xb0)[0],
        angular_speed=struct.unpack_from("<d", h, 0x68)[0],rotational_blend=struct.unpack_from("<d", h, 0x268)[0],
        selected_force=struct.unpack_from("<3d", h, 0xc8),selected_torque=struct.unpack_from("<3d", h, 0xe0),
        reference_geometry=bool(h[0xf8]),refresh_rotations=False,capture_stages=True)
    native_bulk = _vectors(post_bulk, 0)
    native_seed_pre_plane, native_seed_final = _finish_from_native_bulk(
        native_bulk, positions, velocities, links=links, inner=inner, outer=tuple(outer),
        anchors=anchors, plane=plane, normal=normal,
        height=struct.unpack_from("<d", h, 0x88)[0],
        inner_pressure=struct.unpack_from("<d", h, 0x48)[0],
        outer_pressure=struct.unpack_from("<d", h, 0x38)[0])
    native_contact = _scalar_rows(force_exit, 0x90)
    contact_offline = [0.0]*11956
    positive = []
    for section in range(122):
        for node in range(49):
            i=(section*2+1)*49+node
            _, magnitude = plane_penalty(positions[i], normal, struct.unpack_from("<d", h, 0x88)[0], plane[node],
                                         (0.0,0.0,0.0))
            contact_offline[i] = magnitude
            if magnitude > 0:
                positive.append({"index": i, "section": section, "profile": node,
                                 "offline_n": magnitude, "native_n": native_contact[i]})
    moved = relaxation_step(
        positions, velocities, force_entry_forces, _vectors(force_exit, 0), masses,
        step_factor=struct.unpack_from("<d", h, 0x10)[0],time_scale=struct.unpack_from("<d", h, 0x08)[0],
        ramp=struct.unpack_from("<d", h, 0x18)[0],damping=struct.unpack_from("<d", h, 0x28)[0],
        auto_damping=bool(h[0x20]),axisymmetric=False)
    total_contact = 0.0
    for v in native_contact: total_contact += v
    predicted_plane = update_plane_load_control(struct.unpack_from("<d", h, 0x88)[0],
                                                  struct.unpack_from("<d", h, 0x90)[0],total_contact)
    return {"identity": {"step": manifest["step"],"source_sha256": manifest["source_sha256"],
                          "tgm_sha256":manifest["tgm_sha256"],
                          "manifest_sha256":hashlib.sha256((folder/"manifest.json").read_bytes()).hexdigest()},
            "source_force_diagnostic": {"bulk": _difference(source.stages["bulk_color_7"],_vectors(post_bulk,0)),
                                        "final": _difference(source.forces,_vectors(force_exit,0)),
                                        "rotation_history": "Native prepared-cell rotations absent; source cells remain at initialization rotation."},
            "native_bulk_seed_tail": {"final": _difference(native_seed_final,_vectors(force_exit,0)),
                                      "positive_node_pre_plane_force_n": native_seed_pre_plane[positive[0]["index"]] if positive else None},
            "contact_penalty_same_entry": {"loads":_scalar_difference(tuple(contact_offline),native_contact),
                                           "positive_nodes":positive},
            "integration_from_native_forces": {"position":_difference(moved.positions,_vectors(step_exit,0x30)),
                                               "velocity":_difference(moved.velocities,_vectors(step_exit,0x18)),
                                               "ramp":{"offline":moved.ramp,"native":struct.unpack_from("<d",h_end,0x18)[0]},
                                               "damping":{"offline":moved.damping,"native":struct.unpack_from("<d",h_end,0x28)[0]},
                                               "plane":{"offline":predicted_plane,"native":struct.unpack_from("<d",h_end,0x88)[0]},
                                               "effective_dt_s":moved.effective_dt},
            "limits":["Same-entry native dynamic state/profile and force-exit forces supplied.",
                      "Late-step bulk rotations not captured; full source force replay is a diagnostic.",
                      "Integration replay uses native, not source-replayed, current forces."]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture",type=Path);p.add_argument("tgm",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():p.error("Fresh output path required")
    report=compare(a.capture,a.tgm)
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"force": {k:{x:v for x,v in d.items() if x not in ("worst","first_nonexact")}
                                for k,d in report["source_force_diagnostic"].items() if isinstance(d,dict)},
                      "contact": report["contact_penalty_same_entry"],
                      "integration": {k:{x:v for x,v in d.items() if x not in ("worst","first_nonexact")}
                                     if isinstance(d,dict) else d
                                     for k,d in report["integration_from_native_forces"].items()}},indent=2))


if __name__=="__main__":main()
