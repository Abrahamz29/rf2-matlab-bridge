"""One Frida session for case-0 first steps, cases 0-2 and case-5 success.

The axisymmetric first integration and first sampled scheduler epoch precede
successful structural returns 0-2 and the case-5 scheduler/success packets.
No simulator control is performed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import math
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from capture_rf2_sport_patch_combined import validate_combined as validate_patch

EARLY_IDS = (0, 1, 2)
EARLY_LABELS = ("qsa_matrix_header", "total_mass", "states", "profile",
                "lookup_record", "scheduler_globals")
EARLY_SIZES = (0x3d8, 8, NODES * 2 * 122 * 0xb0, NODES * 0x2d0,
               (24 + 4 * NODES) * 8, 0x28)
EARLY_BYTES = sum(EARLY_SIZES)
CASE0_PHASES = ("case0_start", "case0_counter0_exit", "case0_counter0_scheduled",
                "case0_counter3_exit", "case0_counter3_scheduled")
CASE0_COUNTERS = (0xffffffff, 0, 0, 3, 3)
CASE0_LABELS = ("qsa_header", "scheduler_globals", "states")
CASE0_SIZES = (0x2a0, 0x30, NODES * 2 * 122 * 0xb0)
CASE0_BYTES = sum(CASE0_SIZES)


def decode_case0_stage(meta: dict, raw: bytes, before: dict,
                       phase: str, counter: int) -> dict:
    if (phase not in CASE0_PHASES or meta.get("kind") != "case0_stage" or
            meta.get("phase") != phase or meta.get("counter") != counter or
            meta.get("test_id") != 0 or meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            type(meta.get("thread")) is not int or
            len(raw) != CASE0_BYTES or meta.get("total_bytes") != CASE0_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError("Case-0 first-step packet identity/hash")
    ranges = meta.get("ranges")
    if not isinstance(ranges, list) or [r.get("label") for r in ranges] != list(CASE0_LABELS):
        raise ValueError("Case-0 first-step range labels")
    offset = 0
    for row, size in zip(ranges, CASE0_SIZES):
        if row.get("offset") != offset or row.get("size") != size:
            raise ValueError("Case-0 first-step range size/offset")
        offset += size
    qsa = int(before["qsa"], 16)
    base = int(before["loaded_image_base"], 16)
    header = raw[:0x2a0]
    if (int(ranges[0]["address"], 16) != qsa or
            int(ranges[1]["address"], 16) != base + 0x4d1bfb0 or
            header[0] != 1 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 4)[0] != counter or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<I", header, 0x258)[0] != 0 or
            struct.unpack_from("<d", header, 0x48)[0] != AXES["GaugePressure"] + 101325. or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != 0.):
        raise ValueError("Case-0 first-step QSA condition")
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if (state_begin != int(ranges[2]["address"], 16) or
            state_end - state_begin != CASE0_SIZES[2] or
            profile_end - profile_begin != NODES * 0x2d0 or
            meta.get("state_begin") != hex(state_begin) or
            meta.get("profile_begin") != hex(profile_begin)):
        raise ValueError("Case-0 first-step allocation")
    globals_ = raw[0x2a0:0x2d0]
    history = struct.unpack_from("<3d", globals_)
    if not all(map(math.isfinite, history)):
        raise ValueError("Case-0 first-step scheduler nonfinite")
    return {"phase": phase, "counter": counter, "thread": meta["thread"],
            "state_begin": meta["state_begin"], "profile_begin": meta["profile_begin"],
            "packet_sha256": digest(raw), "states_sha256": digest(raw[0x2d0:]),
            "ramp": struct.unpack_from("<d", header, 0x18)[0],
            "damping": struct.unpack_from("<d", header, 0x28)[0],
            "scheduler": {"previous_mean": history[0],
                          "previous_previous_mean": history[1],
                          "reference_mean": history[2],
                          "counter": struct.unpack_from("<I", globals_, 0x18)[0],
                          "stagnant_samples": struct.unpack_from("<I", globals_, 0x20)[0]}}


def decode_early(meta: dict, raw: bytes, before: dict, test_id: int) -> dict:
    if (test_id not in EARLY_IDS or meta.get("kind") != "early" or
            meta.get("test_id") != test_id or meta.get("return_value") != 1 or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            type(meta.get("thread")) is not int or
            len(raw) != EARLY_BYTES or meta.get("total_bytes") != EARLY_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError("Early structural packet identity/hash")
    labels = [r.get("label") for r in meta.get("ranges", [])]
    if labels != list(EARLY_LABELS):
        raise ValueError("Early structural range labels")
    spans = {}
    cursor = 0
    for row, label, size in zip(meta["ranges"], EARLY_LABELS, EARLY_SIZES):
        if (row.get("size") != size or row.get("offset") != cursor or
                not isinstance(row.get("address"), str)):
            raise ValueError("Early structural range size/offset")
        spans[label] = (int(row["address"], 16), raw[cursor:cursor + size])
        cursor += size
    qsa, base = int(before["qsa"], 16), int(before["loaded_image_base"], 16)
    header = spans["qsa_matrix_header"][1]
    if (spans["qsa_matrix_header"][0] != qsa or
            spans["total_mass"][0] != qsa + 0xa88 or
            spans["scheduler_globals"][0] != base + 0x4d1bfb0 or
            header[0] > 1 or meta.get("axisymmetric") != (header[0] == 1) or
            header[0x40] != 1 or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<I", header, 0x258)[0] != test_id or
            struct.unpack_from("<I", header, 4)[0] != meta.get("step") or
            struct.unpack_from("<d", header, 0x48)[0] != AXES["GaugePressure"] + 101325. or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != 0.):
        raise ValueError("Early structural QSA condition")
    sb, se = struct.unpack_from("<QQ", header, 0x150)
    pb, pe = struct.unpack_from("<QQ", header, 0x100)
    if (sb != spans["states"][0] or se - sb != EARLY_SIZES[2] or
            pb != spans["profile"][0] or pe - pb != EARLY_SIZES[3] or
            spans["lookup_record"][0] != int(meta["lookup_base"], 16) or
            meta.get("state_begin") != hex(sb) or
            meta.get("profile_begin") != hex(pb)):
        raise ValueError("Early structural pointers/allocations")
    profile = spans["profile"][1]
    outer_matches_idle = all(
        struct.unpack_from("<3d", profile, i * 0x2d0) == tuple(node["outer"])
        for i, node in enumerate(before["profile"]))
    mass = struct.unpack("<d", spans["total_mass"][1])[0]
    matrix = struct.unpack_from("<36d", header, 0x2b8)
    record = spans["lookup_record"][1]
    baseline = struct.unpack_from("<9d", record, 0)
    globals_ = spans["scheduler_globals"][1]
    history = struct.unpack_from("<3d", globals_, 0)
    if (not math.isfinite(mass) or mass <= 0 or
            not all(map(math.isfinite, (*matrix, *baseline, *history)))):
        raise ValueError("Early structural nonfinite observation")
    return {"test_id": test_id, "thread": meta["thread"], "step": meta["step"],
            "axisymmetric": bool(header[0]),
            "outer_profile_matches_idle": outer_matches_idle,
            "packet_sha256": digest(raw),
            "states_sha256": digest(spans["states"][1]),
            "profile_sha256": digest(profile),
            "record_sha256": digest(record),
            "matrix_row_major": matrix,
            "baseline_header0_8": baseline,
            "total_mass_kg": mass,
            "ramp": struct.unpack_from("<d", header, 0x18)[0],
            "damping": struct.unpack_from("<d", header, 0x28)[0],
            "scheduler": {"previous_mean": history[0],
                          "previous_previous_mean": history[1],
                          "reference_mean": history[2],
                          "counter": struct.unpack_from("<I", globals_, 0x18)[0],
                          "stagnant_samples": struct.unpack_from("<I", globals_, 0x20)[0]},
            "observation_scope": "Native successful case return, source ring observation not separately hooked"}


def validate_combined_early(folder: Path, before: dict) -> dict:
    folder = Path(folder)
    first = []
    for phase, counter in zip(CASE0_PHASES, CASE0_COUNTERS):
        meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        first.append(decode_case0_stage(meta, (folder / f"{phase}.bin").read_bytes(),
                                        before, phase, counter))
    if (len({row["thread"] for row in first}) != 1 or
            len({row["state_begin"] for row in first}) != 1 or
            len({row["profile_begin"] for row in first}) != 1 or
            first[1]["states_sha256"] != first[2]["states_sha256"] or
            first[3]["states_sha256"] != first[4]["states_sha256"] or
            [row["scheduler"]["counter"] for row in first] != [0, 0, 1, 3, 4]):
        raise ValueError("Case-0 first-step chronology/state changed")
    early = []
    for test_id in EARLY_IDS:
        meta = json.loads((folder / f"early-{test_id}-ranges.json").read_text(encoding="utf-8"))
        early.append(decode_early(meta, (folder / f"early-{test_id}.bin").read_bytes(),
                                  before, test_id))
    if len({row["thread"] for row in early}) != 1 or first[0]["thread"] != early[0]["thread"]:
        raise ValueError("Early structural thread changed")
    patch = validate_patch(folder, before)
    return {"case0_firststeps": first, "early_structural": early, **patch,
            "thread_relation": {"early": early[0]["thread"],
                                "case5": patch["identity"]["thread"],
                                "same_thread": early[0]["thread"] ==
                                               patch["identity"]["thread"]}}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if (template.count("const cfg=CONFIG") != 1 or
            template.count("Interceptor.attach(base.add(0x99f260)") != 1):
        raise ValueError("Combined hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES, "layers": 2,
           "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex()}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_sport_combined_firststeps_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request),
                   text=True, check=True)
    observed = validate_combined_early(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during combined capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "case0_phase_sha256": {x["phase"]: x["packet_sha256"]
                                     for x in observed["case0_firststeps"]},
              "early_sha256": {str(x["test_id"]): x["packet_sha256"]
                               for x in observed["early_structural"]},
              "phase_sha256": {x["phase"]: x["sha256"] for x in observed["phases"]},
              "success_sha256": observed["success"]["packet_sha256"]})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
