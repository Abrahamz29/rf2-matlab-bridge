"""Opt-in, bounded native R1 Fy divergence capture; never attaches on import.

Arm while tTool is idle with R1 loaded. The user/agent then starts the native
automated run. Fy step-entry ordinals 0,1,4,5,8,16,24,32 are retained,
giving an initial state and seven same-test checkpoints through step 32.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

EXPECTED_R1 = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
PHASES = ("start", "after1", "after4", "after5", "after8", "after16", "after24", "after32")
ORDINALS = (0, 1, 4, 5, 8, 16, 24, 32)
GLOBALS = ("previous_mean", "previous_previous_mean", "reference_mean", "counter", "stagnant_samples")
GLOBAL_RVAS = (0x4d1bfb0, 0x4d1bfb8, 0x4d1bfc0, 0x4d1bfc8, 0x4d1bfd0)
MAX_PACKET = 5_300_000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save_json(path, value):
    if path.exists():
        raise FileExistsError(path)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")
    temporary.rename(path)


def decode_snapshot(metadata, raw, *, expected_base, expected_qsa, expected_controller, expected_profile, sections):
    if metadata.get("kind") != "snapshot" or len(raw) > MAX_PACKET or len(raw) != metadata["total_bytes"] or sha(raw) != metadata["sha256"]:
        raise ValueError("Fy packet hash/budget mismatch")
    phase = metadata["phase"]
    if phase not in PHASES or metadata["ordinal"] != ORDINALS[PHASES.index(phase)]:
        raise ValueError("Fy phase/ordinal mismatch")
    if metadata["qsa"] != expected_qsa or metadata["controller"] != expected_controller or type(metadata["thread"]) is not int:
        raise ValueError("Fy runtime identity mismatch")
    count = 69 * 2 * sections
    labels = ["qsa_header", "total_mass", "ring_mass", "states", "display_counter", *GLOBALS]
    if phase == "start":
        labels.append("profile")
    rows = metadata["ranges"]
    if [row["label"] for row in rows] != labels or len(rows) != len(labels):
        raise ValueError("Fy packet range labels")
    by_label = {}
    offset = 0
    for row in rows:
        address = int(row["address"], 16)
        size = row["size"]
        if type(size) is not int or address < 0x10000 or size <= 0 or row["offset"] != offset or offset + size > len(raw):
            raise ValueError("Invalid Fy packet range")
        by_label[row["label"]] = (address, raw[offset:offset + size])
        offset += size
    if offset != len(raw):
        raise ValueError("Trailing Fy packet bytes")
    qsa = int(expected_qsa, 16)
    controller = int(expected_controller, 16)
    header_address, header = by_label["qsa_header"]
    if header_address != qsa or len(header) != 0x2a0:
        raise ValueError("QSA header address/size")
    if header[0] or header[0x40] != 1 or struct.unpack_from("<I", header, 0x258)[0] != 3:
        raise ValueError("Expected full-state fixed-pressure Fy test")
    if struct.unpack_from("<II", header, 0x118) != (2, sections):
        raise ValueError("Fy dimensions changed")
    step_counter = struct.unpack_from("<I", header, 4)[0]
    if step_counter != ((metadata["ordinal"] - 1) & 0xffffffff):
        raise ValueError("Fy step counter mismatch")
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    state_address, state_raw = by_label["states"]
    if state_address != state_begin or state_begin != int(metadata["state_begin"], 16) or state_end - state_begin != count * 0xb0 or len(state_raw) != count * 0xb0:
        raise ValueError("Fy state vector bound")
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if profile_begin != int(metadata["profile_begin"], 16) or profile_end - profile_begin != 69 * 0x2d0:
        raise ValueError("Fy profile vector bound")
    if phase == "start":
        profile_address, profile_raw = by_label["profile"]
        if profile_address != profile_begin or len(profile_raw) != 69 * 0x2d0:
            raise ValueError("Fy profile payload")
        for i, expected in enumerate(expected_profile):
            if struct.unpack_from("<3d", profile_raw, i * 0x2d0) != tuple(expected):
                raise ValueError("Fy source profile mismatch")
    mass_address, mass_raw = by_label["total_mass"]
    if mass_address != qsa + 0xa88 or len(mass_raw) != 8:
        raise ValueError("Fy mass address")
    mass = struct.unpack("<d", mass_raw)[0]
    if not math.isfinite(mass) or mass <= 0:
        raise ValueError("Invalid Fy total mass")
    ring_address, ring_raw = by_label["ring_mass"]
    if ring_address != qsa + 0xaa8 or len(ring_raw) != 8 or not math.isfinite(struct.unpack("<d", ring_raw)[0]):
        raise ValueError("Invalid Fy ring mass")
    if struct.unpack_from("<3d", header, 0xc8) != (0.0, mass * 40.0, 0.0) or struct.unpack_from("<3d", header, 0xe0) != (0.0, 0.0, 0.0):
        raise ValueError("Fy load/torque gate")
    controls = dict(time_scale_s=struct.unpack_from("<d",header,0x8)[0],step_factor=struct.unpack_from("<d",header,0x10)[0],
                    pressure_pa=struct.unpack_from("<d",header,0x48)[0],temperature_k=struct.unpack_from("<d",header,0x60)[0],
                    angular_speed_rad_s=struct.unpack_from("<d",header,0x68)[0],total_mass_kg=mass)
    if not all(map(math.isfinite, controls.values())) or controls["time_scale_s"] <= 0 or controls["step_factor"] <= 0 or controls["pressure_pa"] <= 0 or controls["temperature_k"] <= 0:
        raise ValueError("Invalid Fy controls")
    display_address, display_raw = by_label["display_counter"]
    if display_address != controller + 0x169c or len(display_raw) != 4:
        raise ValueError("Fy display counter")
    adaptive = {}
    for name, rva in zip(GLOBALS, GLOBAL_RVAS):
        address, data = by_label[name]
        if address != int(expected_base, 16) + rva:
            raise ValueError("Fy adaptive global address")
        fmt = "<d" if len(data) == 8 else "<I"
        value = struct.unpack(fmt, data)[0]
        if name in GLOBALS[:3] and (len(data) != 8 or not math.isfinite(value)):
            raise ValueError("Nonfinite Fy adaptive value")
        if name in GLOBALS[3:] and len(data) != 4:
            raise ValueError("Fy adaptive integer width")
        adaptive[name] = value
    peak = 0.0
    total = 0.0
    max_speed = 0.0
    kinetic = 0.0
    for i in range(count):
        values = struct.unpack_from("<10d", state_raw, i * 0xb0)
        previous_force = struct.unpack_from("<3d", state_raw, i * 0xb0 + 0x98)
        if not all(map(math.isfinite, (*values, *previous_force))) or values[9] <= 0:
            raise ValueError("Invalid Fy node state")
        norm = math.sqrt(sum(x * x for x in values[:3]))
        speed2 = sum(x * x for x in values[3:6])
        peak = max(peak, norm)
        total += norm
        max_speed = max(max_speed, math.sqrt(speed2))
        kinetic += 0.5 * values[9] * speed2
    return dict(phase=phase,ordinal=metadata["ordinal"],thread=metadata["thread"],step_counter=step_counter,
                state_begin=metadata["state_begin"],profile_begin=metadata["profile_begin"],nodes=count,
                max_force_n=peak,mean_force_n=total/count,max_speed_m_s=max_speed,kinetic_energy_j=kinetic,
                ramp=struct.unpack_from("<d", header, 0x18)[0],damping=struct.unpack_from("<d", header, 0x28)[0],
                selected_force_y_n=mass*40.0,adaptive_history=adaptive,
                display_counter=struct.unpack("<I", display_raw)[0],controls=controls)


def validate_directory(directory, before):
    directory = Path(directory)
    completion = json.loads((directory / "completion.json").read_text(encoding="utf-8"))
    qsa = before["qsa"]
    if completion.get("kind") != "complete" or completion.get("qsa") != qsa or completion.get("steps_observed") != 32:
        raise ValueError("Incomplete Fy trajectory")
    profile = [node["outer"] for node in before["profile"]]
    snapshots = []
    thread = None
    state_begin = None
    profile_begin = None
    controls = None
    hashes = {}
    for phase in PHASES:
        meta = json.loads((directory / (phase + "-ranges.json")).read_text(encoding="utf-8"))
        raw = (directory / (phase + ".bin")).read_bytes()
        snapshot = decode_snapshot(meta, raw, expected_base=before["loaded_image_base"],expected_qsa=qsa, expected_controller=before["controller"],
                                   expected_profile=profile, sections=before["sections"])
        if thread is not None and snapshot["thread"] != thread:
            raise ValueError("Fy thread changed")
        if state_begin is not None and snapshot["state_begin"] != state_begin:
            raise ValueError("Fy state allocation changed")
        if profile_begin is not None and snapshot["profile_begin"] != profile_begin:
            raise ValueError("Fy profile allocation changed")
        if controls is not None and snapshot["controls"] != controls:
            raise ValueError("Fy operating point or controls changed")
        thread = snapshot["thread"]
        state_begin = snapshot["state_begin"]
        profile_begin = snapshot["profile_begin"]
        controls = snapshot["controls"]
        hashes[phase] = meta["sha256"]
        snapshots.append(snapshot)
    if completion.get("thread") != thread:
        raise ValueError("Fy completion thread")
    return {"snapshots": snapshots, "raw_sha256": hashes,
            "scope": "Same native Fy test: start and after steps 1,4,5,8,16,24,32; no offline trajectory parity inferred"}


def run(pid, tgm, out, *, timeout=7200):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from capture_rf2_qsa_snapshot import capture, EXPECTED_SOURCE
    if not 1 <= timeout <= 7200:
        raise ValueError("Timeout must be 1..7200 seconds")
    tgm, out = Path(tgm), Path(out)
    if out.exists():
        raise FileExistsError("Fresh output directory required")
    if sha(tgm.read_bytes()) != EXPECTED_R1:
        raise ValueError("Exact R1 TGM required")
    before = capture(pid, tgm)
    if before["source_sha256"] != EXPECTED_SOURCE or before["tgm_sha256"] != EXPECTED_R1 or not before["automatic_scheduler"]["adaptive_history_stable"]:
        raise ValueError("Source/TGM/initial history gate")
    if (before["nodes"], before["layers"], before["sections"]) != (69, 2, 210):
        raise ValueError("R1 full-state dimensions changed")
    if any(before["ui_flags"].values()):
        raise ValueError("Arm only with native tTool idle")
    binding = Path("C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js")
    if not binding.is_file():
        raise FileNotFoundError("Existing Frida binding required")
    cfg = dict(base=before["loaded_image_base"],qsa=before["qsa"],controller=before["controller"],
               sections=before["sections"],state_count=before["nodes"]*before["layers"]*before["sections"],
               outer_profile=[node["outer"] for node in before["profile"]])
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace("const cfg=CONFIG", "const cfg="+json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out/"before.json",before)
    bridge = Path(__file__).with_name("capture_rf2_fy_divergence_bridge.mjs")
    request = dict(pid=pid,script=source,out=str(out.resolve()),qsa=before["qsa"],controller=before["controller"],timeout=timeout)
    subprocess.run(["node",str(bridge)],input=json.dumps(request),text=True,check=True)
    result = validate_directory(out,before)
    if sha(tgm.read_bytes()) != EXPECTED_R1 or sha(Path(before["source"]).read_bytes()) != EXPECTED_SOURCE:
        raise ValueError("Source or TGM changed during capture")
    save_json(out/"observation.json",result)
    save_json(out/"manifest.json",dict(source_sha256=EXPECTED_SOURCE,tgm_sha256=EXPECTED_R1,pid=pid,
              script_sha256=sha(source.encode()),configuration={k:v for k,v in cfg.items() if k!="outer_profile"},
              observation=result,limitations=["Instrumented code changes timing", "Native Fy data only; offline trajectory still requires a separate comparison",
              "No complete QSA matrix or tyre-force validation"] ))
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid",type=int)
    parser.add_argument("tgm",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--timeout",type=int,default=7200)
    args=parser.parse_args()
    print(run(args.pid,args.tgm,args.out,timeout=args.timeout))


if __name__ == "__main__":
    main()
