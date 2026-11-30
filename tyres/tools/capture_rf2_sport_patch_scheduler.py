"""Read-only native Sport225 case-5 checkpoints at counters 0 and 32."""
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
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record, validate_idle

PHASES = ("start", "counter0_exit", "counter0_scheduled", "counter3_exit",
          "counter3_scheduled", "counter32_exit", "counter32_scheduled")
COUNTERS = (0xffffffff, 0, 0, 3, 3, 32, 32)
STATE_COUNT = NODES * 2 * 122
STATE_BYTES = STATE_COUNT * 0xb0
LABELS = ("qsa_header", "scheduler_globals", "states")
SIZES = (0x2a0, 0x30, STATE_BYTES)


def packet(folder: Path, phase: str, counter: int, before: dict) -> dict:
    meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
    raw = (folder / f"{phase}.bin").read_bytes()
    if (meta.get("kind") != "stage" or meta.get("test_id") != 5 or
            meta.get("phase") != phase or meta.get("counter") != counter or
            meta.get("qsa") != before["qsa"] or meta.get("controller") != before["controller"] or
            meta.get("total_bytes") != len(raw) or meta.get("sha256") != digest(raw)):
        raise ValueError(f"{phase} identity/digest")
    offset = 0
    for row, label, size in zip(meta.get("ranges", []), LABELS, SIZES):
        if row.get("label") != label or row.get("offset") != offset or row.get("size") != size:
            raise ValueError(f"{phase} range {label}")
        offset += size
    if len(meta["ranges"]) != 3 or offset != len(raw):
        raise ValueError(f"{phase} packet length")
    header = raw[:0x2a0]
    if (header[0] != 0 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 4)[0] != counter or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<I", header, 0x258)[0] != 5 or
            struct.unpack_from("<d", header, 0x48)[0] != AXES["GaugePressure"] + 101325 or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"]):
        raise ValueError(f"{phase} Sport QSA condition")
    globals_ = raw[0x2a0:0x2d0]
    return {"phase": phase, "counter": counter, "sha256": digest(raw),
            "states_sha256": digest(raw[0x2d0:]),
            "ramp": struct.unpack_from("<d", header, 0x18)[0],
            "damping": struct.unpack_from("<d", header, 0x28)[0],
            "scheduler": {"previous_mean": struct.unpack_from("<d", globals_, 0)[0],
                          "previous_previous_mean": struct.unpack_from("<d", globals_, 8)[0],
                          "reference_mean": struct.unpack_from("<d", globals_, 16)[0],
                          "counter": struct.unpack_from("<I", globals_, 24)[0],
                          "stagnant_samples": struct.unpack_from("<I", globals_, 32)[0]}}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 1800) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_idle(before, pid)
    zero = {"previous_mean": 0.0, "previous_previous_mean": 0.0,
            "reference_mean": 0.0, "counter": 0, "stagnant_samples": 0}
    if (before["automatic_scheduler"]["before"]["adaptive_history"] != zero or
            before["automatic_scheduler"]["after"]["adaptive_history"] != zero):
        raise ValueError("Require virgin scheduler")
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("Hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES, "layers": 2,
           "sections": 122, "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                                      AXES["RotationSquared"]], "compact_hex": compact.hex()}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"], "timeout": timeout}
    subprocess.run(["node", str(Path(__file__).with_name("capture_rf2_sport_patch_scheduler_bridge.mjs"))],
                   input=json.dumps(request), text=True, check=True)
    rows = [packet(out, phase, counter, before) for phase, counter in zip(PHASES, COUNTERS)]
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during capture")
    save_json(out / "observation.json", {"phases": rows})
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA, "tgm_sha256": PROBE_SHA,
              "script_sha256": digest(script.encode()), "compact_lookup_sha256": digest(compact),
              "phase_sha256": {row["phase"]: row["sha256"] for row in rows}})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
