"""One Frida session for Sport225 case-5 early scheduler and success state.

The seven early boundaries and the successful ID-5 return share one thread,
allocation and hook. No simulator control is performed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from capture_rf2_sport_patch_scheduler import PHASES, COUNTERS, packet
from capture_rf2_sport_patch_success import decode_success


def validate_combined(folder: Path, before: dict) -> dict:
    folder = Path(folder)
    stages = [packet(folder, phase, counter, before)
              for phase, counter in zip(PHASES, COUNTERS)]
    metas = [json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
             for phase in PHASES]
    success_meta = json.loads((folder / "success-ranges.json").read_text(encoding="utf-8"))
    success = decode_success(success_meta, (folder / "success.bin").read_bytes(), before)
    first = metas[0]
    if (any((m["thread"], m["state_begin"], m["profile_begin"]) !=
            (first["thread"], first["state_begin"], first["profile_begin"])
            for m in metas[1:]) or
            (success_meta["thread"], success_meta["state_begin"],
             success_meta["profile_begin"]) !=
            (first["thread"], first["state_begin"], first["profile_begin"])):
        raise ValueError("Combined invocation/thread/allocation changed")
    if success["step"] < 33:
        raise ValueError("Successful ID5 preceded scheduler checkpoints")
    return {"phases": stages, "success": success,
            "identity": {"thread": first["thread"],
                         "state_begin": first["state_begin"],
                         "profile_begin": first["profile_begin"]}}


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
    bridge = Path(__file__).with_name("capture_rf2_sport_patch_combined_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request),
                   text=True, check=True)
    observed = validate_combined(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during combined capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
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
