"""Arm a bounded completed case-4 matrix capture for one exact Sport225 point.

This is an opt-in read-only hook. Native loading and convergence must be
checked separately. The legacy payload is checked against its compact native
lookup representation before the first solver step.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_sport225_onepoint_legacy import AXES, OUTPUT, SOURCE, derive
from capture_rf2_qsa_matrix import SOURCE_SHA, decode_packet, digest, save_json
from capture_rf2_qsa_snapshot import capture
from tgm_container_schema import compact_legacy, native_bytes
from tgm_lookup_extract import decode_lookup_data, parse_sections


PROBE_SHA = "eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506"
SOURCE_TGM_SHA = "aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171"
NODES, LAYERS, SECTIONS = 49, 2, 122
STATE_COUNT = NODES * LAYERS * SECTIONS
COMPACT_STRIDE = (24 + 4 * NODES) * 8
EXPECTED_COMPACT_SHA = "1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25"


def probe_record(tgm: Path) -> bytes:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_TGM_SHA:
        raise ValueError("Sport225 source changed")
    generated, _ = derive(source)
    if digest(generated) != PROBE_SHA or tgm.read_bytes() != generated:
        raise ValueError("Exact Sport225 one-point diagnostic required")
    sections = parse_sections(generated.decode("utf-8-sig"))
    payload = native_bytes(decode_lookup_data(sections["LookupData"])["payload"])
    record = compact_legacy(payload, NODES, 1, 1.103)
    if len(record) != COMPACT_STRIDE or digest(record) != EXPECTED_COMPACT_SHA:
        raise ValueError("Compact legacy record changed")
    return record


def validate_idle(before: dict, pid: int) -> None:
    if (before.get("pid") != pid or before.get("source_sha256") != SOURCE_SHA or
            before.get("tgm_sha256") != PROBE_SHA or
            (before.get("nodes"), before.get("layers"), before.get("sections")) !=
            (NODES, LAYERS, SECTIONS) or len(before.get("profile", [])) != NODES):
        raise ValueError("Sport process/source/geometry identity")
    if before.get("step_counter") != 0xffffffff or any(before["ui_flags"].values()):
        raise ValueError("Require idle virgin QSA")
    scheduler = before["automatic_scheduler"]
    if (not scheduler["adaptive_history_stable"] or
            scheduler["before"]["adaptive_history"]["counter"] != 0):
        raise ValueError("Require zero stable adaptive history")
    states = before["states"]
    if len(states) != STATE_COUNT or any(
            any(value != 0.0 for value in (*state["force"], *state["velocity"],
                                            *state["previous_force"])) for state in states):
        raise ValueError("Require virgin state force and velocity")


def config(before: dict, compact: bytes) -> dict:
    if len(before["profile"]) != NODES or len(compact) != COMPACT_STRIDE:
        raise ValueError("Sport profile/record size")
    return {"base": before["loaded_image_base"], "qsa": before["qsa"],
            "controller": before["controller"], "nodes": NODES, "layers": LAYERS,
            "sections": SECTIONS, "structural_test_limit": 5,
            "expected_axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                              AXES["RotationSquared"]],
            "expected_lookup_hex": compact.hex(),
            "outer_profile": [item["outer"] for item in before["profile"]]}


def sport_script(before: dict, compact: bytes) -> str:
    template = Path(__file__).with_name("capture_rf2_qsa_matrix.js").read_text(encoding="utf-8")
    marker = "axisGate();\nconst hook=Interceptor.attach"
    if template.count("const cfg=CONFIG") != 1 or template.count(marker) != 1:
        raise ValueError("Native matrix hook template changed")
    check = """axisGate();
const legacyBase=qsa.add(0xb48).readPointer();
if(legacyBase.isNull())throw Error('Missing Sport compact lookup');
const legacyBytes=new Uint8Array(checked(legacyBase,cfg.expected_lookup_hex.length/2));
for(let i=0;i<legacyBytes.length;i++){
 if(legacyBytes[i]!==parseInt(cfg.expected_lookup_hex.slice(i*2,i*2+2),16))
  throw Error('Sport legacy lookup differs from selected source record');
}
const hook=Interceptor.attach"""
    return (template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(config(before, compact)), 1)
            .replace(marker, check, 1))


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != SOURCE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    script = sport_script(before, compact)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_qsa_matrix_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out / "matrix-ranges.json").read_text(encoding="utf-8"))
    observation = decode_packet(meta, (out / "matrix.bin").read_bytes(), before)
    if (observation["test_id"] != 4 or observation["axis_counts"] != [1, 1, 1] or
            (observation["pressure_pa"], observation["temperature_k"],
             observation["angular_speed_rad_s"]) !=
            (AXES["GaugePressure"] + 101325.0, AXES["CarcassTemperature"], 0.0)):
        raise ValueError("Unexpected Sport matrix condition")
    if digest(source.read_bytes()) != SOURCE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source changed during Sport capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": SOURCE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": EXPECTED_COMPACT_SHA, "observation": observation,
              "limitations": ["One diagnostic point only", "Requires native Fy/My convergence",
                              "Matrix inversion does not validate physical tyre force"]})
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
