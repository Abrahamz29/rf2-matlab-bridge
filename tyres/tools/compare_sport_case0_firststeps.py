"""Compare source case-0 counters 0..3 against one native combined invocation."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from capture_rf2_sport_combined_firststeps import (
    CASE0_PHASES, CASE0_COUNTERS, decode_case0_stage, validate_combined_early,
)
from predict_sport_case0_first4 import predict

STATE_OFFSET = 0x2d0
STATE_STRIDE = 0xb0
COUNT = 11956
ACTIVE = 98


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _compare_vectors(source, states: bytes, field_offset: int, *, limit: int = COUNT):
    if len(source) < limit or len(states) != COUNT * STATE_STRIDE:
        raise ValueError("Native/source state dimensions")
    exact = 0
    maximum = 0.0
    first = None
    for node in range(limit):
        for axis, value in enumerate(source[node]):
            native = struct.unpack_from("<d", states,
                                        node * STATE_STRIDE + field_offset + 8 * axis)[0]
            if struct.pack("<d", value) == struct.pack("<d", native):
                exact += 1
            else:
                if first is None:
                    first = {"node": node, "axis": axis,
                             "source": value, "native": native}
                maximum = max(maximum, abs(value - native))
    return {"exact": exact, "components": limit * 3,
            "max_abs": maximum, "first_mismatch": first}


def _scalar(source: float, raw: bytes, offset: int) -> dict:
    native = struct.unpack_from("<d", raw, offset)[0]
    return {"source": source, "native": native,
            "exact": struct.pack("<d", source) == raw[offset:offset + 8]}


def _masses(source, states: bytes) -> dict:
    if len(source) != COUNT:
        raise ValueError("Source mass dimensions")
    exact = sum(struct.pack("<d", mass) ==
                states[node * STATE_STRIDE + 0x48:node * STATE_STRIDE + 0x50]
                for node, mass in enumerate(source))
    return {"exact": exact, "components": COUNT}


def _history(source, raw: bytes) -> dict:
    globals_ = raw[0x2a0:0x2d0]
    checks = {}
    for name, offset in (("previous_mean", 0), ("previous_previous_mean", 8),
                         ("reference_mean", 16)):
        checks[name] = _scalar(getattr(source, name), globals_, offset)
    for name, offset in (("counter", 0x18), ("stagnant_samples", 0x20)):
        native = struct.unpack_from("<I", globals_, offset)[0]
        checks[name] = {"source": getattr(source, name), "native": native,
                        "exact": getattr(source, name) == native}
    return checks


def _phase(raw: bytes, state, history, previous) -> dict:
    header = raw[:0x2a0]
    states = raw[STATE_OFFSET:]
    result = {
        "step_counter": {"source": state.step_counter,
                         "native": struct.unpack_from("<I", header, 4)[0],
                         "exact": state.step_counter ==
                         struct.unpack_from("<I", header, 4)[0]},
        "positions": _compare_vectors(state.positions, states, 0x30),
        "velocities": _compare_vectors(state.velocities, states, 0x18),
        "forces": _compare_vectors(state.forces, states, 0),
        "masses": _masses(state.masses, states),
        "ramp": _scalar(state.ramp, header, 0x18),
        "damping": _scalar(state.damping, header, 0x28),
        "plane_offset": _scalar(state.plane_offset, header, 0x88),
        "scheduler": _history(history, raw),
    }
    if previous is not None:
        result["active_previous_forces"] = _compare_vectors(previous, states, 0x98,
                                                               limit=ACTIVE)
    return result


def _partial_validate(folder: Path, before: dict) -> dict:
    rows = []
    for phase, counter in zip(CASE0_PHASES, CASE0_COUNTERS):
        meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        raw = (folder / f"{phase}.bin").read_bytes()
        rows.append(decode_case0_stage(meta, raw, before, phase, counter))
    if (len({row["thread"] for row in rows}) != 1 or
            len({row["state_begin"] for row in rows}) != 1 or
            len({row["profile_begin"] for row in rows}) != 1 or
            rows[1]["states_sha256"] != rows[2]["states_sha256"] or
            rows[3]["states_sha256"] != rows[4]["states_sha256"] or
            [row["scheduler"]["counter"] for row in rows] != [0, 0, 1, 3, 4]):
        raise ValueError("Partial case-0 chronology/state differs")
    return {"case0_firststeps": rows}


def compare(folder: Path, tgm: Path, *, deadline_seconds: float = 120.,
            partial: bool = False) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before_raw = (folder / "before.json").read_bytes()
    before = json.loads(before_raw)
    manifest_raw = None if partial else (folder / "manifest.json").read_bytes()
    manifest = None if partial else json.loads(manifest_raw)
    if (before["source_sha256"] != EXE_SHA or before["tgm_sha256"] != PROBE_SHA or
            (not partial and (manifest["source_sha256"] != EXE_SHA or
                              manifest["tgm_sha256"] != PROBE_SHA)) or
            _sha(tgm.read_bytes()) != PROBE_SHA):
        raise ValueError("Sport225 source/fixture identity")
    observed = _partial_validate(folder, before) if partial else validate_combined_early(folder, before)
    if not partial:
        saved = json.loads((folder / "observation.json").read_text(encoding="utf-8"))
        expected_hashes = {
            "case0_phase_sha256": {row["phase"]: row["packet_sha256"]
                                   for row in observed["case0_firststeps"]},
            "early_sha256": {str(row["test_id"]): row["packet_sha256"]
                             for row in observed["early_structural"]},
            "phase_sha256": {row["phase"]: row["sha256"]
                             for row in observed["phases"]},
            "success_sha256": observed["success"]["packet_sha256"],
        }
        # The recorder serializes native matrix tuples as JSON arrays.
        normalized = json.loads(json.dumps(observed, allow_nan=False))
        if saved != normalized or any(manifest.get(key) != value
                                      for key, value in expected_hashes.items()):
            raise ValueError("Case-0 packet/manifest observation differs")
    raw_phases = {phase: (folder / f"{phase}.bin").read_bytes()
                  for phase in CASE0_PHASES}
    checks = {}

    def at_boundary(phase, state, history, previous):
        checks[phase] = _phase(raw_phases[phase], state, history, previous)

    prediction = predict(folder / "before.json", tgm,
                         deadline_seconds=deadline_seconds,
                         boundary_hook=at_boundary)
    if tuple(checks) != CASE0_PHASES:
        raise AssertionError("Source/native case-0 phase chronology")
    exact = all(
        row["positions"]["exact"] == row["positions"]["components"] and
        row["velocities"]["exact"] == row["velocities"]["components"] and
        row["forces"]["exact"] == row["forces"]["components"] and
        row["masses"]["exact"] == COUNT and
        all(row[key]["exact"] for key in
            ("step_counter", "ramp", "damping", "plane_offset")) and
        all(item["exact"] for item in row["scheduler"].values()) and
        ("active_previous_forces" not in row or
         row["active_previous_forces"]["exact"] ==
         row["active_previous_forces"]["components"])
        for row in checks.values())
    return {"status": "exact" if exact else "divergent",
            "capture_status": "partial_early_packets" if partial else "complete_manifest",
            "identity": {"source_sha256": EXE_SHA, "tgm_sha256": PROBE_SHA,
                         "before_sha256": _sha(before_raw),
                         "manifest_sha256": None if partial else _sha(manifest_raw)},
            "prediction": prediction, "boundaries": checks,
            "scope": "One native case-0 start, integration exits 0/3 and post-scheduler states; no case-0 convergence or later matrix parity"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--deadline-seconds", type=float, default=120.)
    parser.add_argument("--partial", action="store_true",
                        help="Read atomic case-0 packets before the full case-5 run ends")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture, args.tgm, deadline_seconds=args.deadline_seconds,
                     partial=args.partial)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps({"status": result["status"],
                      "phases": list(result["boundaries"])}, indent=2))


if __name__ == "__main__":
    main()
