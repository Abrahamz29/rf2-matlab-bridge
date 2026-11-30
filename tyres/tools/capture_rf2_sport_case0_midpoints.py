"""Read-only same-invocation Sport225 structural Case-0 midpoint recorder.

Captures full node state after selected integrations and after the following
adaptive scheduler update. The caller stops tTool after this recorder exits.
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
from capture_rf2_sport_combined_firststeps import CASE0_BYTES

COUNTERS = (3, 4, 5, 7, 15, 16, 17, 31, 32, 33, 63, 64, 65)
PHASES = tuple(f"counter{counter}_{phase}" for counter in COUNTERS
               for phase in ("exit", "scheduled"))
STATE_COUNT = NODES * 2 * 122
STATE_BYTES = STATE_COUNT * 0xB0
STATE_OFFSET = 0x2D0
VECTOR_FIELDS = {"current_force": 0x00, "velocity": 0x18,
                 "position": 0x30, "previous_force": 0x98}


def _vector_hash(raw: bytes, field: int) -> str:
    import hashlib
    h = hashlib.sha256()
    for i in range(STATE_COUNT):
        start = STATE_OFFSET + i * 0xB0 + field
        h.update(raw[start:start + 24])
    return h.hexdigest()


def decode_case0_midpoint(meta: dict, raw: bytes, before: dict,
                          phase: str, counter: int) -> dict:
    """Validate one complete Case-0 packet before interpreting its nodes."""
    labels = ("qsa_header", "scheduler_globals", "states")
    sizes = (0x2A0, 0x30, STATE_BYTES)
    ranges = meta.get("ranges")
    if (meta.get("kind") != "case0_midpoint" or meta.get("phase") != phase or
            meta.get("counter") != counter or meta.get("test_id") != 0 or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            type(meta.get("thread")) is not int or len(raw) != CASE0_BYTES or
            meta.get("total_bytes") != CASE0_BYTES or
            meta.get("sha256") != digest(raw) or
            not isinstance(ranges, list) or len(ranges) != 3):
        raise ValueError("Case-0 midpoint packet identity/hash")
    cursor = 0
    for row, label, size in zip(ranges, labels, sizes):
        if (row.get("label") != label or row.get("offset") != cursor or
                row.get("size") != size):
            raise ValueError("Case-0 midpoint range")
        cursor += size
    qsa = int(before["qsa"], 16)
    base = int(before["loaded_image_base"], 16)
    if (int(ranges[0]["address"], 16) != qsa or
            int(ranges[1]["address"], 16) != base + 0x4D1BFB0 or
            int(ranges[2]["address"], 16) != int(meta["state_begin"], 16)):
        raise ValueError("Case-0 midpoint addresses")
    header, globals_ = raw[:0x2A0], raw[0x2A0:STATE_OFFSET]
    if (header[0] != 1 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 4)[0] != counter or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<I", header, 0x258)[0] != 0 or
            struct.unpack_from("<d", header, 0x48)[0] != AXES["GaugePressure"] + 101325. or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != 0.):
        raise ValueError("Case-0 midpoint condition")
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if (state_begin != int(meta["state_begin"], 16) or
            state_end - state_begin != STATE_BYTES or
            profile_begin != int(meta["profile_begin"], 16) or
            profile_end - profile_begin != NODES * 0x2D0):
        raise ValueError("Case-0 midpoint allocation")
    history = struct.unpack_from("<3d", globals_)
    if any(not math.isfinite(value) for value in history):
        raise ValueError("Case-0 midpoint scheduler")
    return {"phase": phase, "counter": counter, "thread": meta["thread"],
            "state_begin": meta["state_begin"],
            "profile_begin": meta["profile_begin"],
            "packet_sha256": digest(raw), "states_sha256": digest(raw[STATE_OFFSET:]),
            "ramp": struct.unpack_from("<d", header, 0x18)[0],
            "damping": struct.unpack_from("<d", header, 0x28)[0],
            "scheduler": {"previous_mean": history[0],
                          "previous_previous_mean": history[1],
                          "reference_mean": history[2],
                          "counter": struct.unpack_from("<I", globals_, 0x18)[0],
                          "stagnant_samples": struct.unpack_from("<I", globals_, 0x20)[0]}}


def validate_pair(folder: Path, before: dict, counter: int) -> dict:
    if counter not in COUNTERS:
        raise ValueError("Unselected midpoint counter")
    rows = []
    metas = []
    for phase in ("exit", "scheduled"):
        name = f"counter{counter}_{phase}"
        meta = json.loads((folder / f"{name}-ranges.json").read_text(encoding="utf-8"))
        raw = (folder / f"{name}.bin").read_bytes()
        row = decode_case0_midpoint(meta, raw, before, name, counter)
        if (meta.get("kind") != "case0_midpoint" or len(raw) != STATE_OFFSET + STATE_BYTES or
                meta.get("total_bytes") != len(raw) or meta.get("sha256") != digest(raw) or
                meta.get("qsa") != before["qsa"] or
                meta.get("controller") != before["controller"] or
                int(meta["ranges"][0]["address"], 16) != int(before["qsa"], 16) or
                int(meta["ranges"][1]["address"], 16) !=
                int(before["loaded_image_base"], 16) + 0x4D1BFB0 or
                int(meta["ranges"][2]["address"], 16) != int(meta["state_begin"], 16) or
                struct.unpack_from("<d", raw, 0x68)[0] != 0.0):
            raise ValueError("Midpoint packet shape/identity")
        row["vectors_sha256"] = {key: _vector_hash(raw, offset)
                                  for key, offset in VECTOR_FIELDS.items()}
        rows.append(row)
        metas.append(meta)
    if ((metas[0]["thread"], metas[0]["state_begin"], metas[0]["profile_begin"]) !=
            (metas[1]["thread"], metas[1]["state_begin"], metas[1]["profile_begin"]) or
            rows[0]["states_sha256"] != rows[1]["states_sha256"] or
            rows[0]["scheduler"]["counter"] != counter or
            rows[1]["scheduler"]["counter"] != rows[0]["scheduler"]["counter"] + 1):
        raise ValueError("Midpoint exit/scheduled chronology")
    return {"counter": counter, "thread": metas[0]["thread"],
            "state_begin": metas[0]["state_begin"],
            "profile_begin": metas[0]["profile_begin"], "phases": rows}


def validate_capture(folder: Path, before: dict) -> dict:
    pairs = [validate_pair(folder, before, counter) for counter in COUNTERS]
    first = pairs[0]
    if any((pair["thread"], pair["state_begin"], pair["profile_begin"]) !=
           (first["thread"], first["state_begin"], first["profile_begin"])
           for pair in pairs[1:]):
        raise ValueError("Midpoint invocation/thread/allocation changed")
    return {"pairs": pairs, "identity": {key: first[key] for key in
            ("thread", "state_begin", "profile_begin")},
            "last_counter": COUNTERS[-1],
            "scope": "Selected Case-0 post-integration and post-scheduler states; no UI control"}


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
            template.count("Interceptor.attach(base.add(0x99f260)") != 1 or
            template.count("Interceptor.attach(base.add(0x9a3cd0)") != 1):
        raise ValueError("Midpoint hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES, "layers": 2,
           "sections": 122, "axes": [AXES["GaugePressure"],
                                  AXES["CarcassTemperature"],
                                  AXES["RotationSquared"]],
           "compact_hex": compact.hex(), "counters": COUNTERS}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout, "counters": COUNTERS}
    bridge = Path(__file__).with_name("capture_rf2_sport_case0_midpoints_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request),
                   text=True, check=True)
    observed = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during midpoint capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact), "counters": COUNTERS,
              "phase_sha256": {phase["phase"]: phase["packet_sha256"]
                               for pair in observed["pairs"] for phase in pair["phases"]}})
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
