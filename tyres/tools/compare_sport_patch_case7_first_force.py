"""Compare Case7 first native force call with a TGM-built source assembly.

Native first-entry positions/velocities/masses and QSA controls are isolated
boundary inputs. Reference cells, links, anchor and plane coefficients are
source-built from the TGM; this is not an independent Case7 trajectory.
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

from capture_rf2_sport_patch_case7_first import PHASES, STATE_COUNT, decode_stage
from compare_sport_patch_first_force import _difference, _vectors
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.qsa_force_assembly import assemble_forces
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import patch_source_settings
from tyres.reconstruction.qsa_patch_force_defaults_v2 import patch_test_forces_v2
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.solve_patch_contact_bounded import _records

PROFILE = ROOT / "tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le"
CONTROLS = ROOT / "tyres/output/reconstruction/sport225-patch-case0-test1-entry-20261205/controls.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scalars(source, native) -> dict:
    if len(source) != len(native):
        raise ValueError("Scalar vector length differs")
    exact = sum(struct.pack("<d", a) == struct.pack("<d", b)
                for a, b in zip(source, native))
    return {"bitwise_equal": exact, "total": len(source),
            "max_absolute_error": max((abs(a - b) for a, b in zip(source, native)),
                                      default=0.0),
            "source_sum": sum(source), "native_sum": sum(native)}


def _phase(folder: Path, phase: str, before: dict, manifest: dict, saved: dict):
    path = folder / f"{phase}.bin"
    meta = json.loads((folder / f"{phase}-ranges.json").read_text())
    raw = path.read_bytes()
    if manifest["phase_sha256"].get(phase) != sha(path):
        raise ValueError(f"{phase} packet/manifest digest differs")
    decoded = decode_stage(meta, raw, before, phase)
    if json.loads(json.dumps(decoded)) != saved:
        raise ValueError(f"{phase} saved observation differs")
    spans = {row["label"]: raw[row["offset"]:row["offset"] + row["size"]]
             for row in meta["ranges"]}
    return meta, spans


def compare(folder: Path, tgm: Path, profile: Path, controls: Path) -> dict:
    before = json.loads((folder / "before.json").read_text())
    manifest = json.loads((folder / "manifest.json").read_text())
    observations = json.loads((folder / "observation.json").read_text())
    if (sha(tgm) != manifest["tgm_sha256"] or
            manifest["source_sha256"] != before["source_sha256"] or
            len(observations["phases"]) != len(PHASES)):
        raise ValueError("Native Case7 capture identity differs")
    setup_path = folder / "setup.bin"
    setup_meta = json.loads((folder / "setup.json").read_text())
    if (sha(setup_path) != manifest["setup_sha256"] or
            setup_meta["sha256"] != manifest["setup_sha256"] or
            observations["setup_sha256"] != manifest["setup_sha256"]):
        raise ValueError("Case7 setup packet digest differs")
    phases = {name: _phase(folder, name, before, manifest, saved)
              for name, saved in zip(PHASES, observations["phases"])}
    metas = [phases[name][0] for name in PHASES]
    if len({(meta["thread"], meta["state_begin"], meta["profile_begin"],
             meta["qsa"], meta["controller"]) for meta in metas}) != 1:
        raise ValueError("Case7 packets are not one thread/state allocation")
    spans = {name: phases[name][1] for name in PHASES}
    entry = spans["force_entry"]["states"]
    if (spans["step_entry"]["states"] != entry or
            entry != spans["feedback_entry"]["states"] or
            entry != spans["feedback_exit"]["states"]):
        raise ValueError("Dynamic node state changed before initial force computation")
    h0 = spans["feedback_entry"]["qsa_header"]
    h1 = spans["feedback_exit"]["qsa_header"]
    h2 = spans["force_exit"]["qsa_header"]
    native_force = struct.unpack_from("<2d", h1, 0xb8)
    native_width = struct.unpack_from("<d", h1, 0xb0)[0]
    if (struct.unpack_from("<2d", h0, 0xb8) != (-2500.0, 0.0) or
            native_force != (-2500.0, 0.0) or
            struct.unpack_from("<2d", h2, 0xb8) != native_force or
            struct.unpack_from("<d", h2, 0xb0)[0] != native_width):
        raise ValueError("Native fixed-force/feedback chronology differs")
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ("GaugePressure", "CarcassTemperature", "RotationSquared"))
    records, kind = _records(profile, counts=tuple(map(len, axes)), nodes=len(model.nodes))
    if kind != "outer_profiles_only":
        raise ValueError("Source Case0 profile-only structural cell required")
    base = json.loads(controls.read_text())
    base["patch_case_target_offsets"] = patch_test_forces_v2(model)
    settings, _ = patch_source_settings(
        base, axes=axes, structural_records=records,
        nodes=len(geometry_from_tgm(model)), sections=122,
        case=7, test=0, normal=(0.0, 1.0, 0.0))
    prepared = prepare_source_state(model, settings, axisymmetric=False)
    inputs = prepared.assembly_inputs
    native_p = _vectors(entry, 0x30)
    native_v = _vectors(entry, 0x18)
    native_m = tuple(struct.unpack_from("<d", entry, i * 0xb0 + 0x48)[0]
                     for i in range(STATE_COUNT))
    source_m = prepared.state.masses
    source_p = prepared.state.positions
    native_dir = ROOT / "tyres/output/reconstruction/native"
    result = assemble_forces(
        native_p, native_v, native_m,
        inputs["inner_geometry"], inputs["outer_geometry"],
        layers=2, sections=122, bulk_groups=prepared.state.bulk_groups,
        link_coefficients=inputs["link_coefficients"],
        anchor_stiffness=inputs["anchor_stiffness"],
        plane_stiffness=inputs["plane_stiffness"],
        plane_normal=struct.unpack_from("<3d", h0, 0x70),
        plane_offset=struct.unpack_from("<d", h0, 0x88)[0],
        inner_pressure=struct.unpack_from("<d", h0, 0x48)[0],
        outer_pressure=struct.unpack_from("<d", h0, 0x38)[0],
        target_x=struct.unpack_from("<d", h0, 0x98)[0],
        target_z=struct.unpack_from("<d", h0, 0xa0)[0],
        patch_force=struct.unpack_from("<2d", h0, 0xb8),
        width_parameter=struct.unpack_from("<d", h0, 0xb0)[0],
        angular_speed=struct.unpack_from("<d", h0, 0x68)[0],
        rotational_blend=struct.unpack_from("<d", h0, 0x268)[0],
        selected_force=struct.unpack_from("<3d", h0, 0xc8),
        selected_torque=struct.unpack_from("<3d", h0, 0xe0),
        reference_geometry=bool(h0[0xf8]), refresh_rotations=True,
        capture_stages=False,
        bulk_force_kernel=NativeHexForce(native_dir / "rf2_bulk.dll"),
        stage_kernel=NativeQsaStages(native_dir / "rf2_qsa_stages.dll"),
        rsqrtss=load_rsqrtss(native_dir / "rf2_sse.dll"))
    native_contact = tuple(struct.unpack_from("<d", spans["force_exit"]["states"],
                                              i * 0xb0 + 0x90)[0]
                           for i in range(STATE_COUNT))
    return {
        "scope": "Native first-entry dynamic state/controls; TGM-built reference cells, links and boundary coefficients; isolated formula check only",
        "capture_manifest_sha256": sha(folder / "manifest.json"),
        "tgm_sha256": sha(tgm), "profile_sha256": sha(profile),
        "controls_sha256": sha(controls),
        "binary_sha256": {name: sha(native_dir / name) for name in
                          ("rf2_bulk.dll", "rf2_qsa_stages.dll", "rf2_sse.dll")},
        "implementation_sha256": {name: sha(ROOT / name) for name in (
            "tyres/tools/compare_sport_patch_case7_first_force.py",
            "tyres/reconstruction/qsa_feedback.py",
            "tyres/reconstruction/qsa_patch_force_defaults_v2.py",
            "tyres/reconstruction/qsa_initial_forces.py",
            "tyres/reconstruction/qsa_force_assembly.py",
            "tyres/reconstruction/qsa_source_state.py",
            "tyres/reconstruction/qsa_preparation.py",
            "tyres/reconstruction/qsa_bulk.py",
            "tyres/reconstruction/qsa_links.py",
            "tyres/reconstruction/qsa_pressure.py")},
        "native_width_before": struct.unpack_from("<d", h0, 0xb0)[0],
        "native_width_after": native_width,
        "source_width_after": result.feedback.width_parameter,
        "width_bitwise_equal": struct.pack("<d", native_width) ==
                               struct.pack("<d", result.feedback.width_parameter),
        "native_force_xz_n": native_force,
        "source_force_xz_n": result.feedback.patch_force,
        "source_setup_positions_m": _difference(source_p, native_p),
        "source_setup_masses_kg": scalars(source_m, native_m),
        "force_exit": _difference(result.forces,
                                  _vectors(spans["force_exit"]["states"], 0)),
        "contact_load": scalars(result.plane_magnitudes, native_contact),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--profile", type=Path, default=PROFILE)
    parser.add_argument("--controls", type=Path, default=CONTROLS)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    report = compare(args.capture, args.tgm, args.profile, args.controls)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"width_bitwise_equal": report["width_bitwise_equal"],
                      "force_exact_components": report["force_exit"]["exact_components"],
                      "contact_exact_nodes": report["contact_load"]["bitwise_equal"]}))


if __name__ == "__main__":
    main()
