"""Read-only force snapshots at proven first Sport225 case-0 call boundaries.

Captures entry, after the complete 0b9d20 bulk helper, and 0b7280 exit.
Run only against a freshly loaded, idle one-point tTool process. This script
attaches a recorder; a separate operator starts Run Automated after ARMED.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle

SECTIONS = 122
LAYERS = 2
ROWS_PER_SECTOR = NODES * LAYERS
SECTORS = (0, 1, SECTIONS - 1)
PHASES = ("entry", "after_bulk", "exit")
PACKET_BYTES = len(SECTORS) * ROWS_PER_SECTOR * 24
PROLOGUES = {"step": "488bc45556574154415541564157",
             "axis_force": "488bc4f20f114810555657415441",
             "bulk": "4057415441554883ec408b811c01"}


def decode_stage(meta: dict, raw: bytes, before: dict, phase: str) -> dict:
    """Verify identity and decode all selected force vectors losslessly from raw."""
    if (meta.get("kind") != "force_stage" or meta.get("phase") != phase or
            meta.get("test_id") != 0 or meta.get("counter") != 0 or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("loaded_image_base") != before["loaded_image_base"] or
            type(meta.get("thread")) is not int or
            meta.get("return_rva") != "0x9a3ed6" or
            meta.get("refresh") != 1 or
            meta.get("sectors") != list(SECTORS) or
            meta.get("rows_per_sector") != ROWS_PER_SECTOR or
            meta.get("total_bytes") != PACKET_BYTES or len(raw) != PACKET_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError("Case-0 phase packet identity/hash")
    if (not isinstance(meta.get("state_begin"), str) or
            not isinstance(meta.get("profile_begin"), str) or
            int(meta["state_begin"], 16) < 0x10000 or
            int(meta["profile_begin"], 16) < 0x10000 or
            meta.get("pressure_low64") != struct.pack(
                "<d", AXES["GaugePressure"] + 101325.).hex()):
        raise ValueError("Case-0 phase allocation/pressure")
    forces = tuple(struct.unpack_from("<3d", raw, i * 24)
                   for i in range(len(SECTORS) * ROWS_PER_SECTOR))
    if any(not all(math.isfinite(x) for x in vector) for vector in forces):
        raise ValueError("Nonfinite case-0 force")
    return {"phase": phase, "thread": meta["thread"], "sha256": digest(raw),
            "state_begin": meta["state_begin"], "profile_begin": meta["profile_begin"],
            "node0_xyz_n": forces[0],
            "sector1_node0_xyz_n": forces[ROWS_PER_SECTOR],
            "sector121_node0_xyz_n": forces[2 * ROWS_PER_SECTOR],
            "nonzero_rows": sum(any(x != 0 for x in f) for f in forces)}


def validate_capture(folder: Path, before: dict) -> dict:
    stages = []
    raw_packets = []
    for phase in PHASES:
        meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        raw = (folder / f"{phase}.bin").read_bytes()
        stages.append(decode_stage(meta, raw, before, phase))
        raw_packets.append(raw)
    finish = json.loads((folder / "completion.json").read_text(encoding="utf-8"))
    if (finish.get("kind") != "complete" or finish.get("test_id") != 0 or
            finish.get("qsa") != before["qsa"] or
            finish.get("phases") != list(PHASES) or
            finish.get("thread") != stages[0]["thread"] or
            any(s["thread"] != stages[0]["thread"] or
                s["state_begin"] != stages[0]["state_begin"] or
                s["profile_begin"] != stages[0]["profile_begin"] for s in stages)):
        raise ValueError("Case-0 phase completion/continuity")
    changes = [sum(a[i:i + 24] != b[i:i + 24]
                   for i in range(0, PACKET_BYTES, 24))
               for a, b in zip(raw_packets, raw_packets[1:])]
    return {"phases": stages, "changed_force_rows": changes,
            "scope": "First case-0 0b7280 only; bulk boundary is complete 0b9d20 return"}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 600) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Fresh output, bounded timeout and exact Sport225 TGM required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1 or template.count("0xb9d20") != 2:
        raise ValueError("Force-phase hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "sections": SECTIONS, "layers": LAYERS,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "prologues": PROLOGUES}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_sport_case0_force_phases_bridge.mjs")
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observed = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during force capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "stage_sha256": {p: s["sha256"] for p, s in zip(PHASES, observed["phases"])}})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
