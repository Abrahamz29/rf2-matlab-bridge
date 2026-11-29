"""Bounded native R1 Fy force-stage recorder; attach only on explicit CLI call.

Requires independently retained, exact in-memory prologue bytes for the two
force functions. It records one target step at force entry, post bulk, and
final force return, and refuses a nonvirgin idle starting state.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

SOURCE_SHA = "0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460"
TGM_SHA = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
PROLOGUES = {"step": "488bc45556574154415541564157",
             "bulk": "48895c2408555657415641574883",
             "force": "488bc4f20f114810555657415441"}
PHASES = ("entry", "post_bulk", "final")
STATE_COUNT = 69 * 2 * 210
STATE_BYTES = STATE_COUNT * 0xb0
MAX_PACKET = 5_300_000


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save_json(path: Path, value: dict) -> None:
    if path.exists():
        raise FileExistsError(path)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")
    temporary.rename(path)


def validate_prologue(value: str) -> str:
    if len(value) != 28 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise ValueError("Prologue must be exactly 14 known code bytes in hex")
    value = value.lower()
    if value.startswith(("e9", "eb", "cc", "00")):
        raise ValueError("Patched/trap/empty prologue is inadmissible")
    return value


def validate_idle(before: dict) -> None:
    if before.get("source_sha256") != SOURCE_SHA or before.get("tgm_sha256") != TGM_SHA:
        raise ValueError("Wrong ModMode/R1 source")
    if (before.get("nodes"), before.get("layers"), before.get("sections")) != (69, 2, 210):
        raise ValueError("Wrong R1 state dimensions")
    if before.get("step_counter") != 0xffffffff or any(before["ui_flags"].values()):
        raise ValueError("Require idle, virgin QSA step counter")
    if not before["automatic_scheduler"]["adaptive_history_stable"]:
        raise ValueError("Adaptive history raced during idle read")
    if before["automatic_scheduler"]["before"]["adaptive_history"]["counter"] != 0:
        raise ValueError("Require virgin automatic scheduler counter")
    states = before["states"]
    if len(states) != STATE_COUNT or any(any(v != 0.0 for v in (*s["force"], *s["velocity"], *s["previous_force"])) for s in states):
        raise ValueError("Require zero force, velocity and previous force before first automated run")
    if len(before["profile"]) != 69:
        raise ValueError("R1 profile length")


def decode_packet(metadata: dict, raw: bytes, before: dict, target_step: int) -> dict:
    phase = metadata.get("phase")
    if (phase not in PHASES or metadata.get("kind") != "stage" or
            len(raw) > MAX_PACKET or len(raw) != metadata.get("total_bytes") or
            digest(raw) != metadata.get("sha256")):
        raise ValueError("Stage packet kind/phase/hash/budget")
    if metadata.get("qsa") != before["qsa"] or metadata.get("controller") != before["controller"] or metadata.get("target_step") != target_step:
        raise ValueError("Stage process identity")
    labels = ["qsa_header", "states", "total_mass"] + (["profile"] if phase == "entry" else [])
    ranges = metadata.get("ranges", [])
    if [r.get("label") for r in ranges] != labels:
        raise ValueError("Stage range labels")
    spans = {}
    offset = 0
    for r in ranges:
        size = r["size"]
        if type(size) is not int or size <= 0 or r["offset"] != offset or offset + size > len(raw):
            raise ValueError("Stage range bounds")
        spans[r["label"]] = (int(r["address"], 16), raw[offset:offset + size])
        offset += size
    if offset != len(raw):
        raise ValueError("Trailing stage bytes")
    qsa = int(before["qsa"], 16)
    state_start = int(metadata["state_begin"], 16)
    profile_start = int(metadata["profile_begin"], 16)
    header = spans["qsa_header"][1]
    if spans["qsa_header"][0] != qsa or len(header) != 0x2a0:
        raise ValueError("Stage QSA header address")
    if (header[0] != 0 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 0x258)[0] != 3 or
            struct.unpack_from("<I", header, 4)[0] != target_step - 1 or
            struct.unpack_from("<II", header, 0x118) != (2, 210)):
        raise ValueError("Stage Fy mode/counter/dimensions")
    if struct.unpack_from("<QQ", header, 0x150) != (state_start, state_start + STATE_BYTES):
        raise ValueError("Stage state allocation")
    if struct.unpack_from("<QQ", header, 0x100) != (profile_start, profile_start + 69 * 0x2d0):
        raise ValueError("Stage profile allocation")
    if spans["states"][0] != state_start or len(spans["states"][1]) != STATE_BYTES:
        raise ValueError("Stage state payload")
    if spans["total_mass"][0] != qsa + 0xa88 or len(spans["total_mass"][1]) != 8:
        raise ValueError("Stage mass range")
    mass = struct.unpack("<d", spans["total_mass"][1])[0]
    if not math.isfinite(mass) or mass <= 0 or struct.unpack_from("<3d", header, 0xc8) != (0.0, mass * 40.0, 0.0):
        raise ValueError("Stage Fy load")
    if phase == "entry":
        if spans["profile"][0] != profile_start or len(spans["profile"][1]) != 69 * 0x2d0:
            raise ValueError("Stage profile payload")
        for i, expected in enumerate(before["profile"]):
            if struct.unpack_from("<3d", spans["profile"][1], i * 0x2d0) != tuple(expected["outer"]):
                raise ValueError("Stage TGM profile")
    state_raw = spans["states"][1]
    peak = 0.0
    total = 0.0
    edge = {}
    for i in range(STATE_COUNT):
        values = struct.unpack_from("<10d", state_raw, i * 0xb0)
        if not all(map(math.isfinite, values)) or values[9] <= 0:
            raise ValueError("Stage nonfinite/node mass")
        norm = math.sqrt(sum(x*x for x in values[:3]))
        peak = max(peak, norm)
        total += norm
        sector, rem = divmod(i, 138)
        layer, profile = divmod(rem, 69)
        if 25 <= sector <= 32 and profile in (0, 1, 67, 68):
            edge[f"{sector}:{layer}:{profile}"] = values[:3]
    return {"phase": phase, "thread": metadata["thread"], "target_step": target_step,
            "state_begin": metadata["state_begin"], "profile_begin": metadata["profile_begin"],
            "raw_sha256": metadata["sha256"], "max_force_n": peak,
            "mean_force_n": total / STATE_COUNT, "edge_force_xyz_n": edge}


def validate_directory(out: Path, before: dict, target_step: int) -> dict:
    completion = json.loads((out / "completion.json").read_text(encoding="utf-8"))
    if completion.get("kind") != "complete" or completion.get("target_step") != target_step or completion.get("qsa") != before["qsa"]:
        raise ValueError("Incomplete stage capture")
    results = []
    for phase in PHASES:
        meta = json.loads((out / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        if meta.get("phase") != phase or type(meta.get("thread")) is not int:
            raise ValueError("Stage file phase/thread mismatch")
        results.append(decode_packet(meta, (out / f"{phase}.bin").read_bytes(), before, target_step))
    if len({r["thread"] for r in results}) != 1 or len({r["state_begin"] for r in results}) != 1 or len({r["profile_begin"] for r in results}) != 1 or completion.get("thread") != results[0]["thread"]:
        raise ValueError("Stage thread/allocation changed")
    return {"target_step": target_step, "stages": results,
            "scope": "Same native R1 Fy step: force entry, post bulk and final; no offline parity inferred"}


def run(pid: int, tgm: Path, out: Path, *, target_step: int, timeout: int = 1800) -> Path:
    if not 1 <= target_step <= 32 or not 1 <= timeout <= 7200:
        raise ValueError("Target step 1..32 and timeout 1..7200 required")
    if out.exists() or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Fresh output and exact R1 TGM required")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from capture_rf2_qsa_snapshot import capture
    before = capture(pid, tgm)
    validate_idle(before)
    if digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source changed before attach")
    binding = Path("C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js")
    if not binding.is_file():
        raise FileNotFoundError(binding)
    cfg = dict(base=before["loaded_image_base"], qsa=before["qsa"], controller=before["controller"],
               target_step=target_step, state_count=STATE_COUNT,
               outer_profile=[p["outer"] for p in before["profile"]],
               prologues=PROLOGUES)
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_fy_force_stages_bridge.mjs")
    request = dict(pid=pid, script=source, out=str(out.resolve()), qsa=before["qsa"],
                   controller=before["controller"], target_step=target_step, timeout=timeout)
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    result = validate_directory(out, before, target_step)
    if digest(tgm.read_bytes()) != TGM_SHA or digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source/TGM changed during capture")
    save_json(out / "observation.json", result)
    save_json(out / "manifest.json", dict(source_sha256=SOURCE_SHA, tgm_sha256=TGM_SHA,
              script_sha256=digest(source.encode()), pid=pid, configuration={k:v for k,v in cfg.items() if k!="outer_profile"},
              observation=result, limitations=["Frida changes timing", "Native stage vectors are not a completed QSA matrix or force-model validation"]))
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pid", type=int)
    p.add_argument("tgm", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--target-step", type=int, required=True)
    p.add_argument("--timeout", type=int, default=1800)
    a = p.parse_args()
    print(run(a.pid, a.tgm, a.out, target_step=a.target_step, timeout=a.timeout))


if __name__ == "__main__":
    main()
