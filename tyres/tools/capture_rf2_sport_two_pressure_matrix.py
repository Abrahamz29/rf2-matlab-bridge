"""Capture only completed case 9 of an exact two-pressure Sport225 diagnostic.

The first pressure point supplies scheduler history; the second has the same
physical axes and original source lookup record as the proven one-point run.
This opt-in recorder never launches or controls tTool.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_sport225_two_pressure_legacy import AXES, OUTPUT, SOURCE, SOURCE_SHA, derive
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, decode_packet, digest, save_json
from capture_rf2_qsa_snapshot import capture
from tgm_container_schema import compact_legacy, native_bytes
from tgm_lookup_extract import decode_lookup_data, parse_sections


TGM_SHA = "da607e2cc322d0a0ea0f6919a793de55035c3be4f2f2a299220ae2145d6a79ed"
COMPACT_SHA = "bfd257fb74bbcfbbcff778f5acf2bf66f7a2e95ab69510ee1bdb7bc246294fa2"
TARGET_INPUT_SHA = "1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25"
NODES, LAYERS, SECTIONS, TEST_ID = 49, 2, 122, 9
STATE_COUNT = NODES * LAYERS * SECTIONS
RECORD_STRIDE = (24 + 4 * NODES) * 8


def probe_records(tgm: Path) -> bytes:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA:
        raise ValueError("Sport225 source changed")
    generated, _ = derive(source)
    if digest(generated) != TGM_SHA or tgm.read_bytes() != generated:
        raise ValueError("Exact Sport225 two-pressure diagnostic required")
    sections = parse_sections(generated.decode("utf-8-sig"))
    payload = native_bytes(decode_lookup_data(sections["LookupData"])["payload"])
    compact = compact_legacy(payload, NODES, 2, 1.103)
    if (len(compact) != 2 * RECORD_STRIDE or digest(compact) != COMPACT_SHA or
            digest(compact[RECORD_STRIDE:]) != TARGET_INPUT_SHA):
        raise ValueError("Compact Sport legacy records changed")
    return compact


def validate_idle(before: dict, pid: int) -> None:
    if (before.get("pid") != pid or before.get("source_sha256") != EXE_SHA or
            before.get("tgm_sha256") != TGM_SHA or
            (before.get("nodes"), before.get("layers"), before.get("sections")) !=
            (NODES, LAYERS, SECTIONS) or len(before.get("profile", [])) != NODES):
        raise ValueError("Sport process/source/geometry identity")
    if before.get("step_counter") != 0xffffffff or any(before["ui_flags"].values()):
        raise ValueError("Require virgin idle QSA")
    scheduler = before["automatic_scheduler"]
    expected = {"previous_mean": 0.0, "previous_previous_mean": 0.0,
                "reference_mean": 0.0, "counter": 0, "stagnant_samples": 0}
    if (not scheduler["adaptive_history_stable"] or
            scheduler["before"]["adaptive_history"] != expected or
            scheduler["after"]["adaptive_history"] != expected):
        raise ValueError("Require zero stable adaptive history")
    states = before["states"]
    if len(states) != STATE_COUNT or any(
            any(value != 0.0 for value in (*state["force"], *state["velocity"],
                                            *state["previous_force"])) for state in states):
        raise ValueError("Require virgin state force and velocity")


def two_pressure_script(before: dict, compact: bytes) -> str:
    template = Path(__file__).with_name("capture_rf2_qsa_matrix.js").read_text(encoding="utf-8")
    marker = "axisGate();\nconst hook=Interceptor.attach"
    if template.count("const cfg=CONFIG") != 1 or template.count(marker) != 1:
        raise ValueError("Native matrix hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES, "layers": LAYERS,
           "sections": SECTIONS, "structural_test_limit": 10,
           "target_test_id": TEST_ID, "expected_axis_vectors": list(AXES.values()),
           "expected_lookup_hex": compact.hex(),
           "outer_profile": [item["outer"] for item in before["profile"]]}
    check = """axisGate();
const legacyBase=qsa.add(0xb48).readPointer();
if(legacyBase.isNull())throw Error('Missing Sport two-record lookup');
const legacyBytes=new Uint8Array(checked(legacyBase,cfg.expected_lookup_hex.length/2));
for(let i=0;i<legacyBytes.length;i++){
 if(legacyBytes[i]!==parseInt(cfg.expected_lookup_hex.slice(i*2,i*2+2),16))
  throw Error('Sport two-record lookup differs from selected source records');
}
const hook=Interceptor.attach"""
    return (template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
            .replace(marker, check, 1))


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    compact = probe_records(tgm)
    before = capture(pid, tgm)
    validate_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    script = two_pressure_script(before, compact)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "expected_test_id": TEST_ID, "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_qsa_matrix_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out / "matrix-ranges.json").read_text(encoding="utf-8"))
    observation = decode_packet(meta, (out / "matrix.bin").read_bytes(), before)
    if (observation["test_id"] != TEST_ID or observation["grid_index"] != 1 or
            observation["axis_counts"] != [2, 1, 1] or
            (observation["pressure_pa"], observation["temperature_k"],
             observation["angular_speed_rad_s"]) !=
            (AXES["GaugePressure"][1] + 101325.0, 353.15, 0.0)):
        raise ValueError("Unexpected second Sport pressure matrix condition")
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Source/TGM changed during Sport capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": TGM_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": COMPACT_SHA,
              "compact_target_input_sha256": TARGET_INPUT_SHA,
              "observation": observation,
              "limitations": ["Two pressure points only; historical full-grid history not recreated",
                              "Requires native convergence of ten structural cases",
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
