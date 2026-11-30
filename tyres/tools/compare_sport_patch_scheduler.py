"""Compare native-seeded Sport225 case-5 first 33 steps and adaptive cadence."""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]
from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_patch_scheduler import PHASES, COUNTERS, STATE_COUNT, packet
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from compare_sport_patch_source_start import _equal
from compare_sport_patch_first_force import _vectors
from compare_sport_step512_to538 import _controls
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_step import nonaxisymmetric_step
from tyres.reconstruction.tgm_input import load_tgm


def _native(folder: Path) -> tuple[dict, dict, dict, dict]:
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    saved = json.loads((folder / "observation.json").read_text(encoding="utf-8"))["phases"]
    observed = [packet(folder, phase, counter, before)
                for phase, counter in zip(PHASES, COUNTERS)]
    if (saved != observed or manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != before["tgm_sha256"] or
            manifest["phase_sha256"] != {row["phase"]: row["sha256"] for row in observed}):
        raise ValueError("Native scheduler packet manifest/observation differs")
    packets = {phase: (folder / f"{phase}.bin").read_bytes() for phase in PHASES}
    return before, manifest, dict(zip(PHASES, observed)), packets


def _history(raw: bytes) -> AdaptiveHistory:
    g = raw[0x2a0:0x2d0]
    return AdaptiveHistory(struct.unpack_from("<I", g, 0x18)[0],
                           struct.unpack_from("<d", g, 0)[0],
                           struct.unpack_from("<d", g, 8)[0],
                           struct.unpack_from("<d", g, 0x10)[0],
                           struct.unpack_from("<I", g, 0x20)[0])


def _state(raw: bytes, state) -> dict:
    native = raw[0x2d0:]
    return {"positions": _equal(state.positions, _vectors(native, 0x30)),
            "velocities": _equal(state.velocities, _vectors(native, 0x18)),
            "forces": _equal(state.forces, _vectors(native, 0)),
            "ramp": {"source": state.ramp,
                     "native": struct.unpack_from("<d", raw, 0x18)[0],
                     "exact": struct.pack("<d", state.ramp) == raw[0x18:0x20]},
            "damping": {"source": state.damping,
                        "native": struct.unpack_from("<d", raw, 0x28)[0],
                        "exact": struct.pack("<d", state.damping) == raw[0x28:0x30]}}


def _scheduler(source: AdaptiveHistory, raw: bytes) -> dict:
    native = _history(raw)
    result = {}
    for field in ("counter", "previous_mean", "previous_previous_mean", "reference_mean",
                  "stagnant_samples"):
        a, b = getattr(source, field), getattr(native, field)
        result[field] = {"source": a, "native": b,
                         "exact": struct.pack("<d", a) == struct.pack("<d", b)
                         if isinstance(a, float) else a == b}
    return result


def compare(folder: Path, tgm: Path) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before, manifest, observed, packets = _native(folder)
    if digest(tgm.read_bytes()) != PROBE_SHA or manifest["tgm_sha256"] != PROBE_SHA:
        raise ValueError("Exact Sport225 one-point TGM required")
    epoch = _history(packets["start"]).counter
    expected_epoch = {"start": epoch, "counter0_exit": epoch,
                      "counter0_scheduled": epoch+1, "counter3_exit": epoch+3,
                      "counter3_scheduled": epoch+4, "counter32_exit": epoch+32,
                      "counter32_scheduled": epoch+33}
    if any(_history(packets[phase]).counter != value for phase, value in expected_epoch.items()):
        raise ValueError("Native integration/scheduler epoch sequence differs")
    for counter in (0, 3, 32):
        if packets[f"counter{counter}_exit"][0x2d0:] != packets[f"counter{counter}_scheduled"][0x2d0:]:
            raise ValueError(f"Native node state changed in scheduler after counter {counter}")
    start = packets["start"]
    controls = _controls(start[:0x2a0], before)
    controls["step_counter"] = 0xffffffff
    model = load_tgm(tgm).require_valid()
    prepared = prepare_source_state(model, controls)
    zeros = ((0., 0., 0.),) * STATE_COUNT
    state = replace(prepared.state, forces=zeros)
    start_check = _state(start, state)
    history = _history(start)
    total_mass = native_total_mass(state.masses)
    checks = {"start": {"state": start_check, "scheduler": _scheduler(history, start)}}
    for counter in range(33):
        result = nonaxisymmetric_step(state, assembly_inputs=prepared.assembly_inputs,
                                     gas=prepared.gas, step_factor=controls["step_factor"],
                                     time_scale=controls["time_scale_s"], auto_damping=True,
                                     goal_load=controls["goal_load_n"], capture_stages=False)
        state = result.state
        if counter in (0, 3, 32):
            phase = f"counter{counter}_exit"
            checks[phase] = {"state": _state(packets[phase], state),
                             "scheduler": _scheduler(history, packets[phase])}
        metric = completion_metric(state.forces, total_mass=total_mass,
                                   full_state_count=STATE_COUNT, section_count=122,
                                   axisymmetric=False)
        adaptive = adaptive_update(history, mean_force=metric.mean_force_norm,
                                   ramp=state.ramp, user_dt_multiplier=controls["step_factor"],
                                   round_to_int=round)
        history = adaptive.history
        state = replace(state, ramp=adaptive.ramp)
        if counter in (0, 3, 32):
            phase = f"counter{counter}_scheduled"
            checks[phase] = {"state": _state(packets[phase], state),
                             "scheduler": _scheduler(history, packets[phase]),
                             "sampled": adaptive.sampled,
                             "mean_force_norm": metric.mean_force_norm}
    return {"identity": {"source_sha256": manifest["source_sha256"],
                         "tgm_sha256": PROBE_SHA,
                         "native_manifest_sha256": digest((folder/"manifest.json").read_bytes())},
            "steps": 33, "checks": checks,
            "boundary": "Native case-5 start controls and global history; no preceding structural replay"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: {"scheduler": v["scheduler"]} for k, v in result["checks"].items()}, indent=2))


if __name__ == "__main__":
    main()
