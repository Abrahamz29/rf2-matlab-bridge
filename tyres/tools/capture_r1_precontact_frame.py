"""Record one R1 9ac770 entry and its same-call 98f150 entry, read-only."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

from capture_rf2_qsa_snapshot import capture, EXPECTED_SOURCE
from capture_r1_segment_frame import (ANALYSIS, ANALYSIS_SHA, FRIDA, R1_SHA,
                                      SIGNATURES as FRAME_SIGNATURES, verify_static as frame_verify)

EXTRA_SIGNATURES = (
    (0x9ac770, "488bc448895808f20f115820f20f1148"),
    (0x7dcfeb, "e880f71c00"),
)
SIGNATURES = FRAME_SIGNATURES + EXTRA_SIGNATURES
RUNTIME_BYTES = 0x1408
PHASES = ("entry", "collision")


def expected_config(before: dict) -> dict:
    """Bind the hook to the preflighted image base and runtime allocation."""
    return dict(base=before["loaded_image_base"],
                runtime=before["runtime_contacts"]["runtime"],
                signatures=[dict(rva=rva, hex=signature) for rva, signature in SIGNATURES])


def instrumented_script(config: dict) -> str:
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if source.count("const cfg=CONFIG") != 1:
        raise ValueError("Precontact recorder insertion point")
    return source.replace("const cfg=CONFIG", "const cfg=" + json.dumps(config), 1)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def verify_static(image: Path = ANALYSIS) -> dict:
    prior = frame_verify(image)
    data = Path(image).read_bytes()
    pe = struct.unpack_from("<I", data, 0x3c)[0]
    count = struct.unpack_from("<H", data, pe + 6)[0]
    section_base = pe + 24 + struct.unpack_from("<H", data, pe + 20)[0]
    sections = [struct.unpack_from("<4I", data, section_base + 40 * index + 8)
                for index in range(count)]
    for rva, signature in EXTRA_SIGNATURES:
        size = len(signature) // 2
        offsets = [raw + rva - start for _, start, extent, raw in sections
                   if start <= rva and rva + size <= start + extent]
        if len(offsets) != 1 or data[offsets[0]:offsets[0] + size].hex() != signature:
            raise ValueError(f"Caller signature mismatch at {rva:#x}")
    return {**prior, "code_signatures": len(SIGNATURES),
            "phases": PHASES, "bytes_per_phase": RUNTIME_BYTES}


def _save(path: Path, obj) -> None:
    if path.exists():
        raise ValueError("Fresh output path required")
    temp = path.with_name(path.name + ".tmp")
    with temp.open("x", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, allow_nan=False)
        handle.write("\n")
    temp.rename(path)


def validate_directory(folder: Path, *, runtime: str, base: str) -> dict:
    folder = Path(folder)
    identity = None
    hashes = {}
    for phase in PHASES:
        meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        raw = (folder / f"{phase}.bin").read_bytes()
        if (meta.get("kind") != "snapshot" or meta.get("phase") != phase or
                meta.get("runtime") != runtime or meta.get("address") != runtime or
                meta.get("total_bytes") != RUNTIME_BYTES or len(raw) != RUNTIME_BYTES or
                meta.get("sha256") != _sha(raw)):
            raise ValueError("Precontact packet phase/hash/byte budget")
        key = (meta.get("thread"), meta.get("caller_return"))
        if (type(key[0]) is not int or key[0] <= 0 or
                not isinstance(key[1], str) or int(key[1], 16) != int(base, 16) + 0x7dcff0):
            raise ValueError("Precontact caller identity")
        if identity is None:
            identity = key
        elif identity != key:
            raise ValueError("Precontact invocation changed")
        hashes[phase] = meta["sha256"]
    complete = json.loads((folder / "completion.json").read_text(encoding="utf-8"))
    if (complete.get("kind") != "complete" or complete.get("runtime") != runtime or
            (complete.get("thread"), complete.get("caller_return")) != identity):
        raise ValueError("Incomplete precontact invocation")
    return dict(runtime=runtime, thread=identity[0], caller_return=identity[1],
                raw_sha256=hashes, packet_bytes=RUNTIME_BYTES,
                scope="Same 9ac770 entry to first 98f150 collision entry")


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 60) -> Path:
    if type(pid) is not int or pid <= 0 or not 1 <= timeout <= 120:
        raise ValueError("Positive PID and timeout 1..120 required")
    tgm, out = Path(tgm), Path(out)
    if out.exists() or _sha(tgm.read_bytes()) != R1_SHA:
        raise ValueError("Fresh output and exact stock R1 TGM required")
    static = verify_static()
    before = capture(pid, tgm, runtime_contacts=True)
    ctrl = before["realtime_controller"]
    if (before["source_sha256"] != EXPECTED_SOURCE or before["tgm_sha256"] != R1_SHA or
            before["nodes"] != 69 or before["runtime_contacts"]["pool_count"] != 504 or
            any(before["ui_flags"].values()) or ctrl["test_mode"] > -2 or
            ctrl["pending_single_step"] or
            not math.isfinite(ctrl["sample_rate"]) or ctrl["sample_rate"] <= 0 or
            not math.isfinite(ctrl["single_step_dt"]) or
            ctrl["single_step_dt"] != 1. / ctrl["sample_rate"]):
        raise ValueError("Executable/TGM/idle single-step gate")
    if not FRIDA.is_file():
        raise FileNotFoundError("Installed Frida Node binding required")
    config = expected_config(before)
    source = instrumented_script(config)
    out.mkdir(parents=True)
    _save(out / "before.json", before)
    request = dict(pid=pid, script=source, out=str(out.resolve()),
                   runtime=config["runtime"], timeout=timeout)
    subprocess.run(["node", str(Path(__file__).with_name("capture_r1_precontact_frame_bridge.mjs"))],
                   input=json.dumps(request), text=True, check=True)
    observation = validate_directory(out, runtime=config["runtime"], base=config["base"])
    if (_sha(tgm.read_bytes()) != R1_SHA or
            _sha(Path(before["source"]).read_bytes()) != EXPECTED_SOURCE):
        raise ValueError("Source changed during precontact capture")
    _save(out / "observation.json", observation)
    _save(out / "manifest.json", dict(pid=pid, source_sha256=EXPECTED_SOURCE,
          tgm_sha256=R1_SHA, static_gate=static, configuration=config,
          script_sha256=_sha(source.encode()), raw_sha256=observation["raw_sha256"],
          limitations=["Read-only Frida hook changes timing",
                       "One selected 9ac770 prefix; upstream pose and sector history remain inputs",
                       "No terrain, contact or completed force captured"]))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify-static")
    command = commands.add_parser("capture")
    command.add_argument("pid", type=int)
    command.add_argument("tgm", type=Path)
    command.add_argument("--out", type=Path, required=True)
    command.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()
    if args.command == "verify-static":
        print(json.dumps(verify_static(), indent=2))
    else:
        print(run(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
