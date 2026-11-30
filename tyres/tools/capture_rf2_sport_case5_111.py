"""Read-only Sport225 case-5 step-99..107 bracketing recorder.

Captures full node state after selected integrations and after the following
adaptive scheduler update. The caller stops tTool after this recorder exits.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from capture_rf2_sport_patch_scheduler import packet as decode_stage

COUNTERS = (97, 99, 103, 107, 112)
PHASES = tuple(f"counter{counter}_{phase}" for counter in COUNTERS
               for phase in ("exit", "scheduled"))
STATE_COUNT = NODES * 2 * 122
STATE_BYTES = STATE_COUNT * 0xB0
STATE_OFFSET = 0x2D0
CELL_COUNT = 122 * (NODES - 1)
CELL_SIZE = 0xBF8
ROTATION_OFFSET = 0x108
TETRA_STRIDE = 0x118
ROTATION_BYTES = 10 * 9 * 8
CELL_PACKET_BYTES = 8 * 8 + ROTATION_BYTES
CHUNK_CELLS = 512
CHUNKS = (CELL_COUNT + CHUNK_CELLS - 1) // CHUNK_CELLS
VECTOR_FIELDS = {"current_force": 0x00, "velocity": 0x18,
                 "position": 0x30, "previous_force": 0x98}


def _vector_hash(raw: bytes, field: int) -> str:
    import hashlib
    h = hashlib.sha256()
    for i in range(STATE_COUNT):
        start = STATE_OFFSET + i * 0xB0 + field
        h.update(raw[start:start + 24])
    return h.hexdigest()


def _validate_rotation_packet(meta: dict, raw: bytes, *, phase: str,
                              counter: int, chunk: int, stage: dict,
                              before: dict) -> dict:
    cells = min(CHUNK_CELLS, CELL_COUNT - chunk * CHUNK_CELLS)
    if (meta.get("kind") != "rotation_chunk" or meta.get("phase") != phase or
            meta.get("chunk") != chunk or meta.get("counter") != counter or
            meta.get("test_id") != 5 or meta.get("thread") != stage["thread"] or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("state_begin") != stage["state_begin"] or
            meta.get("cells") != cells or
            not isinstance(meta.get("cells_begin"), str) or
            int(meta["cells_begin"], 16) < 0x10000 or
            len(raw) != cells * CELL_PACKET_BYTES or
            meta.get("total_bytes") != len(raw) or
            meta.get("sha256") != digest(raw)):
        raise ValueError("Narrow rotation chunk identity/shape")
    return {"name": f"{phase}_rot-{chunk:02d}", "sha256": digest(raw),
            "bytes": len(raw), "cells_begin": meta["cells_begin"]}


def _validate_rotation_stability(exit_chunks: list[dict],
                                 scheduled_chunks: list[dict]) -> None:
    """The adaptive scheduler must not mutate persisted cell topology/rotations."""
    if (len(exit_chunks) != CHUNKS or len(scheduled_chunks) != CHUNKS or
            any(a["sha256"] != b["sha256"] or a["bytes"] != b["bytes"]
                for a, b in zip(exit_chunks, scheduled_chunks))):
        raise ValueError("Midpoint exit/scheduled rotation or topology changed")


def _inter_phase_force_change(exit_raw: bytes, scheduled_raw: bytes) -> dict:
    """Allow force changes between integration exit and next step entry only."""
    changed_nodes = 0
    changed_bytes = 0
    max_abs_component_delta = 0.0
    for i in range(STATE_COUNT):
        start = STATE_OFFSET + i * 0xB0
        if exit_raw[start + 24:start + 0xB0] != scheduled_raw[start + 24:start + 0xB0]:
            raise ValueError("Midpoint inter-phase interval changed non-force state")
        old = exit_raw[start:start + 24]
        new = scheduled_raw[start:start + 24]
        if old != new:
            changed_nodes += 1
            changed_bytes += sum(a != b for a, b in zip(old, new))
            for a, b in zip(struct.unpack("<3d", old), struct.unpack("<3d", new)):
                max_abs_component_delta = max(max_abs_component_delta, abs(b - a))
    return {"changed_nodes": changed_nodes, "changed_bytes": changed_bytes,
            "max_abs_component_delta": max_abs_component_delta}


def validate_pair(folder: Path, before: dict, counter: int) -> dict:
    if counter not in COUNTERS:
        raise ValueError("Unselected midpoint counter")
    rows = []
    metas = []
    rotations = []
    states = []
    for phase in ("exit", "scheduled"):
        name = f"counter{counter}_{phase}"
        meta = json.loads((folder / f"{name}-ranges.json").read_text(encoding="utf-8"))
        raw = (folder / f"{name}.bin").read_bytes()
        row = decode_stage(folder, name, counter, before)
        if (meta.get("kind") != "stage" or len(raw) != STATE_OFFSET + STATE_BYTES or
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
        states.append(raw)
        rotation_rows = []
        for chunk in range(CHUNKS):
            name_rot = f"{name}_rot-{chunk:02d}"
            rm = json.loads((folder / f"{name_rot}-ranges.json").read_text(encoding="utf-8"))
            rb = (folder / f"{name_rot}.bin").read_bytes()
            rotation_rows.append(_validate_rotation_packet(
                rm, rb, phase=name, counter=counter, chunk=chunk,
                stage=meta, before=before))
        if len({item["cells_begin"] for item in rotation_rows}) != 1:
            raise ValueError("Narrow rotation allocation changed within phase")
        rotations.append(rotation_rows)
    if ((metas[0]["thread"], metas[0]["state_begin"], metas[0]["profile_begin"]) !=
            (metas[1]["thread"], metas[1]["state_begin"], metas[1]["profile_begin"]) or
            rows[1]["scheduler"]["counter"] != rows[0]["scheduler"]["counter"] + 1):
        raise ValueError("Midpoint exit/scheduled chronology")
    force_change = _inter_phase_force_change(states[0], states[1])
    if rotations[0][0]["cells_begin"] != rotations[1][0]["cells_begin"]:
        raise ValueError("Narrow rotation allocation changed across scheduler")
    _validate_rotation_stability(rotations[0], rotations[1])
    return {"counter": counter, "thread": metas[0]["thread"],
            "state_begin": metas[0]["state_begin"],
            "profile_begin": metas[0]["profile_begin"],
            "cells_begin": rotations[0][0]["cells_begin"],
            "phases": rows, "rotations": rotations,
            "inter_phase_force_change": force_change}


def validate_capture(folder: Path, before: dict) -> dict:
    pairs = [validate_pair(folder, before, counter) for counter in COUNTERS]
    first = pairs[0]
    if any((pair["thread"], pair["state_begin"], pair["profile_begin"], pair["cells_begin"]) !=
           (first["thread"], first["state_begin"], first["profile_begin"], first["cells_begin"])
           for pair in pairs[1:]):
        raise ValueError("Midpoint invocation/thread/allocation changed")
    return {"pairs": pairs, "identity": {key: first[key] for key in
            ("thread", "state_begin", "profile_begin", "cells_begin")},
            "last_counter": COUNTERS[-1],
            "scope": "Selected case-5 post-integration/post-scheduler nodes and all persisted 5856x10x9 rotation doubles; no UI control"}


def _hook_script(before: dict, compact: bytes) -> str:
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
    return template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)


def _write_results(out: Path, before: dict, tgm: Path,
                   compact: bytes, script: str) -> Path:
    observed = validate_capture(out, before)
    if (digest(Path(before["source"]).read_bytes()) != EXE_SHA or
            digest(tgm.read_bytes()) != PROBE_SHA or
            before.get("source_sha256") != EXE_SHA or
            before.get("tgm_sha256") != PROBE_SHA or
            Path(before["tgm"]).resolve() != tgm.resolve()):
        raise ValueError("Source/TGM changed during midpoint capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact), "counters": COUNTERS,
              "phase_sha256": {phase["phase"]: phase["sha256"]
                               for pair in observed["pairs"] for phase in pair["phases"]},
              "rotation_sha256": {item["name"]: item["sha256"]
                                  for pair in observed["pairs"]
                                  for group in pair["rotations"] for item in group}})
    return out


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    script = _hook_script(before, compact)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout, "counters": COUNTERS}
    bridge = Path(__file__).with_name("capture_rf2_sport_case5_111_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request),
                   text=True, check=True)
    return _write_results(out, before, tgm, compact, script)


def finalize_existing(out: Path, tgm: Path) -> Path:
    """Validate and finalize raw packets after a successful bridge capture."""
    if not out.is_dir() or (out / "manifest.json").exists() or (out / "observation.json").exists():
        raise ValueError("Require unfinished existing capture")
    before = json.loads((out / "before.json").read_text(encoding="utf-8"))
    if (digest(Path(before["source"]).read_bytes()) != EXE_SHA or
            digest(tgm.read_bytes()) != PROBE_SHA or
            before.get("source_sha256") != EXE_SHA or
            before.get("tgm_sha256") != PROBE_SHA or
            Path(before["tgm"]).resolve() != tgm.resolve()):
        raise ValueError("Source/TGM identity for existing capture")
    compact = probe_record(tgm)
    return _write_results(out, before, tgm, compact, _hook_script(before, compact))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid_or_tgm")
    parser.add_argument("tgm", type=Path, nargs="?")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=7200)
    parser.add_argument("--finalize-existing", action="store_true")
    args = parser.parse_args()
    if args.finalize_existing:
        if args.tgm is not None:
            parser.error("PID must be omitted with --finalize-existing")
        print(finalize_existing(args.out, Path(args.pid_or_tgm)))
    else:
        if args.tgm is None:
            parser.error("PID and TGM are required for capture")
        print(capture_probe(int(args.pid_or_tgm), args.tgm, args.out,
                            timeout=args.timeout))


if __name__ == "__main__":
    main()
