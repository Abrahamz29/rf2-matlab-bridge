"""Capture original Sport225 full-grid record 28 at completed native case 144.

This opt-in recorder requires an exact original TGM, fresh virgin QSA and
zero adaptive scheduler history. It never starts or controls tTool.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_sport225_onepoint_legacy import SOURCE, SOURCE_SHA
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, decode_packet, digest, save_json
from capture_rf2_qsa_snapshot import capture
from tgm_container_schema import compact_legacy, native_bytes
from tgm_lookup_extract import decode_lookup_data, parse_qsa_axes, parse_sections


AXES = {"GaugePressure": [0.0, 160000.0, 234100.0, 275500.0, 331000.0],
        "CarcassTemperature": [273.15, 353.15, 423.15],
        "RotationSquared": [0.0, 18701.1, 37591.1, 56670.0]}
COMPACT_SHA = "51f7b6e49686aec84ee460c5edfea2ac1640ab82ed8187488abab4eb73efbc83"
TARGET_INPUT_SHA = "1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25"
NODES, LAYERS, SECTIONS = 49, 2, 122
STATE_COUNT = NODES * LAYERS * SECTIONS
RECORD_STRIDE = (24 + 4 * NODES) * 8
GRID_INDEX = 28
TEST_ID = GRID_INDEX * 5 + 4
STRUCTURAL_TEST_LIMIT = 5 * 3 * 4 * 5


def source_lookup(tgm: Path) -> bytes:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA or tgm.read_bytes() != source:
        raise ValueError("Exact original Sport225 TGM required")
    sections = parse_sections(source.decode("utf-8-sig"))
    if parse_qsa_axes(sections["QuasiStaticAnalysis"]) != AXES:
        raise ValueError("Original full QSA axes changed")
    info = decode_lookup_data(sections["LookupData"])
    payload = native_bytes(info["payload"])
    if info["version"] != "1.103":
        raise ValueError("Original legacy lookup version changed")
    compact = compact_legacy(payload, NODES, 60, 1.103)
    if (len(compact) != 60 * RECORD_STRIDE or digest(compact) != COMPACT_SHA or
            digest(compact[GRID_INDEX * RECORD_STRIDE:(GRID_INDEX + 1) * RECORD_STRIDE]) != TARGET_INPUT_SHA):
        raise ValueError("Original full compact lookup changed")
    return compact


def validate_idle(before: dict, pid: int) -> None:
    if (before.get("pid") != pid or before.get("source_sha256") != EXE_SHA or
            before.get("tgm_sha256") != SOURCE_SHA or
            (before.get("nodes"), before.get("layers"), before.get("sections")) !=
            (NODES, LAYERS, SECTIONS) or len(before.get("profile", [])) != NODES):
        raise ValueError("Original Sport process/source/geometry identity")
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


def full_grid_script(before: dict, compact: bytes) -> str:
    template = Path(__file__).with_name("capture_rf2_qsa_matrix.js").read_text(encoding="utf-8")
    marker = "axisGate();\nconst hook=Interceptor.attach"
    if template.count("const cfg=CONFIG") != 1 or template.count(marker) != 1:
        raise ValueError("Native matrix hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES, "layers": LAYERS,
           "sections": SECTIONS, "structural_test_limit": STRUCTURAL_TEST_LIMIT,
           "target_test_id": TEST_ID, "expected_axis_vectors": list(AXES.values()),
           "expected_lookup_hex": compact.hex(),
           "outer_profile": [item["outer"] for item in before["profile"]]}
    check = """axisGate();
const legacyBase=qsa.add(0xb48).readPointer();
if(legacyBase.isNull())throw Error('Missing full Sport lookup');
const legacyBytes=new Uint8Array(checked(legacyBase,cfg.expected_lookup_hex.length/2));
for(let i=0;i<legacyBytes.length;i++){
 if(legacyBytes[i]!==parseInt(cfg.expected_lookup_hex.slice(i*2,i*2+2),16))
  throw Error('Full Sport lookup differs from original source');
}
const hook=Interceptor.attach"""
    return (template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
            .replace(marker, check, 1))


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    compact = source_lookup(tgm)
    before = capture(pid, tgm)
    validate_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    script = full_grid_script(before, compact)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "expected_test_id": TEST_ID, "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_qsa_matrix_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out / "matrix-ranges.json").read_text(encoding="utf-8"))
    observation = decode_packet(meta, (out / "matrix.bin").read_bytes(), before)
    if (observation["test_id"] != TEST_ID or observation["grid_index"] != GRID_INDEX or
            observation["axis_counts"] != [5, 3, 4] or
            (observation["pressure_pa"], observation["temperature_k"],
             observation["angular_speed_rad_s"]) != (335425.0, 353.15, 0.0)):
        raise ValueError("Unexpected original Sport record-28 matrix condition")
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != SOURCE_SHA:
        raise ValueError("Source/TGM changed during full Sport capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": SOURCE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": COMPACT_SHA,
              "compact_target_input_sha256": TARGET_INPUT_SHA,
              "observation": observation,
              "limitations": ["One selected original-grid point only",
                              "Requires native convergence through case 144",
                              "Source legacy record has no original solver history"]})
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
