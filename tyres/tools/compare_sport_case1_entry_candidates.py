"""Compare first native Sport225 Case-1 entry with 0..3 source force passes.

The native recorder observes the b7280 call count. Source Case 0 has a
measured end-state drift, so a nonexact Case-1 comparison cannot by itself
disprove the native call count or isolate a new Case-1 arithmetic error.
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

from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_case1_entry import validate_capture
from capture_rf2_sport_case0_force_phases import PROLOGUES
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from pilot_sport_case1_from_case0 import CASE0_CHECKPOINT, CASE0_REPORT, _recompute
from predict_sport_case0_first4 import ACTIVE, SECTIONS, _settings
from solve_sport_case0_bounded import BEFORE, BEFORE_SHA, EXE_SHA, TGM
from sport_case0_checkpoint import load as load_case0, provenance as case0_provenance
from tyres.reconstruction.qsa_automated import prepare_structural_test, structural_settings
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.tgm_input import load_tgm


COUNT = NODES * 2 * 122
OFFSET = 0x2D0
STRIDE = 0xB0


def _same_double(a: float, b: float) -> bool:
    return struct.pack("<d", a) == struct.pack("<d", b)


def _scalar(source: float | int, native: float | int) -> dict:
    exact = (_same_double(source, native) if isinstance(source, float) and
             isinstance(native, float) else source == native)
    return {"source": source, "native": native, "exact": exact,
            "abs_error": abs(source-native)}


def _vectors(source, raw: bytes, field: int, *, count: int = COUNT) -> dict:
    if len(source) != COUNT or not 0 < count <= COUNT:
        raise ValueError("Full source vector allocation required")
    exact, largest, first = 0, 0., None
    for node in range(count):
        native = struct.unpack_from("<3d", raw, OFFSET + node*STRIDE + field)
        for axis, (a, b) in enumerate(zip(source[node], native)):
            if not math.isfinite(a) or not math.isfinite(b):
                raise ValueError("Nonfinite source/native vector")
            if _same_double(a, b):
                exact += 1
            else:
                largest = max(largest, abs(a-b))
                if first is None:
                    first = {"node": node, "axis": axis, "source": a, "native": b}
    return {"exact": exact, "components": count*3, "max_abs": largest,
            "first_mismatch": first}


def _scalars(source, raw: bytes, field: int, *, count: int = COUNT) -> dict:
    if len(source) != COUNT or not 0 < count <= COUNT:
        raise ValueError("Full source scalar allocation required")
    exact, largest, first = 0, 0., None
    for node in range(count):
        a = source[node]
        b = struct.unpack_from("<d", raw, OFFSET + node*STRIDE + field)[0]
        if not math.isfinite(a) or not math.isfinite(b):
            raise ValueError("Nonfinite source/native scalar")
        if _same_double(a, b):
            exact += 1
        else:
            largest = max(largest, abs(a-b))
            if first is None:
                first = {"node": node, "source": a, "native": b}
    return {"exact": exact, "components": count, "max_abs": largest,
            "first_mismatch": first}


def _native(folder: Path, tgm: Path):
    before_raw = (folder / "before.json").read_bytes()
    before = json.loads(before_raw)
    observed = validate_capture(folder, before)
    saved = json.loads((folder / "observation.json").read_bytes())
    manifest_raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    raw = (folder / "case1-entry.bin").read_bytes()
    source = Path(before["source"])
    compact = probe_record(tgm)
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"]}
    template = Path(__file__).with_name("capture_rf2_sport_case1_entry.js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("Case-1 hook template changed")
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    entry = observed["case1_entry"]
    if (before["source_sha256"] != EXE_SHA or before["tgm_sha256"] != PROBE_SHA or
            digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA or
            saved != observed or manifest.get("source_sha256") != EXE_SHA or
            manifest.get("tgm_sha256") != PROBE_SHA or
            manifest.get("script_sha256") != digest(script.encode()) or
            manifest.get("compact_lookup_sha256") != digest(compact) or
            manifest.get("entry_sha256") != entry["packet_sha256"] or
            manifest.get("force_call_count") != entry["force_call_count"]):
        raise ValueError("Case-1 native capture manifest/identity differs")
    return before, observed, raw, digest(before_raw), digest(manifest_raw)


def _source_start(report_path: Path, checkpoint: Path, completed: int):
    before_raw = BEFORE.read_bytes()
    before = json.loads(before_raw)
    model = load_tgm(TGM).require_valid()
    if (digest(before_raw) != BEFORE_SHA or model.sha256 != PROBE_SHA or
            before["source_sha256"] != EXE_SHA or before["tgm_sha256"] != PROBE_SHA):
        raise ValueError("Source/TGM/virgin native identity differs")
    report_raw = report_path.read_bytes()
    report = json.loads(report_raw)
    if (report["steps"] != completed or not report["complete"] or
            report["identity"] != {"snapshot_sha256": BEFORE_SHA,
                                   "tgm_sha256": PROBE_SHA,
                                   "executable_sha256": EXE_SHA}):
        raise ValueError("Source Case-0 report must complete at measured native count")
    case0_settings = _settings(before, before["total_mass"], model.axes)
    template = prepare_structural_test(model, case0_settings, axisymmetric=True)
    source = case0_provenance(ROOT, BEFORE_SHA, PROBE_SHA, EXE_SHA)
    state, _, history, steps, display, _ = load_case0(
        checkpoint, template.state, expected_source=source, count=COUNT)
    metric = completion_metric(state.forces[:ACTIVE], total_mass=before["total_mass"],
                               full_state_count=COUNT, section_count=SECTIONS,
                               axisymmetric=True)
    if (steps != completed or history.counter != completed or not metric.complete or
            metric.combined_error != report["latest"]["combined_error"]):
        raise ValueError("Source Case-0 checkpoint/report chronology differs")
    condition = dict(gauge_pressure=model.axes["GaugePressure"][0],
                     temperature=model.axes["CarcassTemperature"][0],
                     rotation_squared=model.axes["RotationSquared"][0])
    settings, symmetric = structural_settings(
        case0_settings, test_index=1, total_mass=before["total_mass"], **condition)
    if not symmetric:
        raise ValueError("Case 1 must use symmetric structure")
    settings.update(ramp=state.ramp, damping=state.damping)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    if (prepared.state.positions != template.state.positions or
            prepared.state.masses != state.masses or
            prepared.state.step_counter != 0xffffffff or
            prepared.assembly_inputs["selected_force"] !=
            (before["total_mass"] * 40., 0., 0.)):
        raise ValueError("Fresh source Case-1 initialization differs")
    return before, state, prepared, settings, history, display, digest(report_raw)


def compare(folder: Path, tgm: Path, *, source_case0_report: Path = CASE0_REPORT,
            source_case0_checkpoint: Path = CASE0_CHECKPOINT) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before, observed, raw, before_sha, manifest_sha = _native(folder, tgm)
    completed = observed["case0_success"]["completed_steps"]
    if (completed != observed["case0_success"]["step"] + 1 or
            observed["case0_success"]["scheduler"]["counter"] != completed or
            observed["case1_entry"]["scheduler"]["counter"] != completed):
        raise ValueError("Measured native Case-0/Case-1 chronology differs")
    source_before, case0_state, prepared, settings, history, display, report_sha = _source_start(
        Path(source_case0_report), Path(source_case0_checkpoint), completed)
    if (digest(TGM.read_bytes()) != PROBE_SHA or
            source_before["total_mass"] != before["total_mass"] or
            observed["case0_success"]["scheduler"]["counter"] != history.counter or
            observed["case1_entry"]["scheduler"]["counter"] != history.counter):
        raise ValueError("Source/native Case-1 condition differs")
    case0_raw = (folder / "case0-success.bin").read_bytes()
    drift = {"position": _vectors(case0_state.positions, case0_raw, 0x30),
             "velocity": _vectors(case0_state.velocities, case0_raw, 0x18),
             "force": _vectors(case0_state.forces, case0_raw, 0x00),
             "ramp": _scalar(case0_state.ramp, struct.unpack_from("<d", case0_raw, 0x18)[0]),
             "damping": _scalar(case0_state.damping, struct.unpack_from("<d", case0_raw, 0x28)[0])}
    header = raw[:0x2A0]
    globals_ = raw[0x2A0:OFFSET]
    state = prepared.state
    baseline = {
        "position": _vectors(state.positions, raw, 0x30),
        "velocity": _vectors(state.velocities, raw, 0x18),
        "mass": _scalars(state.masses, raw, 0x48),
    }
    controls = {
        "ramp": _scalar(state.ramp, struct.unpack_from("<d", header, 0x18)[0]),
        "damping": _scalar(state.damping, struct.unpack_from("<d", header, 0x28)[0]),
        "plane_offset": _scalar(state.plane_offset, struct.unpack_from("<d", header, 0x88)[0]),
        "pressure_pa": _scalar(settings["gas"]["pressure_pa"], struct.unpack_from("<d", header, 0x48)[0]),
        "temperature_k": _scalar(settings["carcass_temperature_k"], struct.unpack_from("<d", header, 0x60)[0]),
        "selected_force": [_scalar(a, b) for a, b in zip(prepared.assembly_inputs["selected_force"],
                       struct.unpack_from("<3d", header, 0xC8))],
        "selected_torque": [_scalar(a, b) for a, b in zip(prepared.assembly_inputs["selected_torque"],
                        struct.unpack_from("<3d", header, 0xE0))],
    }
    scheduler = {name: _scalar(getattr(history, name), value) for name, value in (
        ("previous_mean", struct.unpack_from("<d", globals_, 0)[0]),
        ("previous_previous_mean", struct.unpack_from("<d", globals_, 8)[0]),
        ("reference_mean", struct.unpack_from("<d", globals_, 16)[0]),
        ("counter", struct.unpack_from("<I", globals_, 24)[0]),
        ("stagnant_samples", struct.unpack_from("<I", globals_, 32)[0]))}
    candidates = []
    for count in range(4):
        candidate, contacts = _recompute(prepared, count)
        force = _vectors(candidate.forces, raw, 0x00)
        contact = _scalars(contacts, raw, 0x90)
        candidates.append({"entry_recomputes": count, "force": force,
                           "contact": contact,
                           "active_force": _vectors(candidate.forces, raw, 0x00, count=NODES*2),
                           "active_contact": _scalars(contacts, raw, 0x90, count=NODES*2),
                           "exact_force_contact":
                           force["exact"] == force["components"] and
                           contact["exact"] == contact["components"]})
    calls = observed["case1_entry"]["force_calls"]
    observed_count = len(calls)
    same_thread = all(call["thread"] == observed["case1_entry"]["thread"] for call in calls)
    selected = candidates[observed_count] if observed_count < len(candidates) else None
    return {
        "status": ("observed_count_outside_0_3" if selected is None else
                   "observed_candidate_exact_force_contact" if selected["exact_force_contact"] else
                   "observed_candidate_divergent"),
        "identity": {"native_before_sha256": before_sha,
                     "native_manifest_sha256": manifest_sha,
                     "native_entry_sha256": observed["case1_entry"]["packet_sha256"],
                     "source_tgm_sha256": PROBE_SHA, "source_exe_sha256": EXE_SHA,
                     "source_case0_report_sha256": report_sha,
                     "source_case0_checkpoint_manifest_sha256":
                     digest((source_case0_checkpoint / "manifest.json").read_bytes())},
        "native_case0_completed_steps": completed,
        "native_pre_step_force_calls": {"count": observed_count,
                                         "same_thread_as_entry": same_thread,
                                         "calls": calls},
        "source_case0_drift": drift,
        "case1_baseline": baseline, "case1_controls": controls,
        "case1_scheduler": scheduler, "source_display_counter": display,
        "candidates": candidates,
        "selected_candidate": selected,
        "scope": "Read-only first Case-1 integration entry; source Case 1 rebuilds fresh TGM nodes and carries independently solved Case-0 ramp/damping/history at the measured native completion count. Native Case-0 drift is compared within this same invocation. Tests 0..3 diagnostic b7280 recomputes; native call count is observed independently. Nonexact force/contact does not disprove that call count. No Case-1 integration or converged LookupV2 parity claimed."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_entry", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--source-case0-report", type=Path, default=CASE0_REPORT)
    parser.add_argument("--source-case0-checkpoint", type=Path, default=CASE0_CHECKPOINT)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.native_entry, args.tgm,
                     source_case0_report=args.source_case0_report,
                     source_case0_checkpoint=args.source_case0_checkpoint)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({"status": result["status"],
                      "native_pre_step_force_calls": result["native_pre_step_force_calls"]["count"],
                      "selected_exact": None if result["selected_candidate"] is None else
                      result["selected_candidate"]["exact_force_contact"]}, indent=2))


if __name__ == "__main__":
    main()
