"""Compare independent 99f260 profile-face replay with a native Case-0 record.

The native-state check validates the face arithmetic and pointer topology.
The optional source checkpoint check is independent of native dynamic nodes;
its current Case-0 trajectory is not bitwise identical after step 3.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_combined_firststeps import decode_early
from predict_sport_case0_first4 import COUNT, _settings
from sport_case0_checkpoint import load as load_checkpoint, provenance
from tyres.reconstruction.qsa_automated import prepare_structural_test
from tyres.reconstruction.qsa_initialization import build_mesh
from tyres.reconstruction.qsa_lookup_profile_direction import (
    equal_binary64, profile_direction,
)
from tyres.reconstruction.tgm_input import load_tgm

PROFILE_COUNT = 49
LAYERS = 2
SECTIONS = 122
STATE_STRIDE = 0xB0
RECORD_DOUBLES = 24 + 4 * PROFILE_COUNT


def _range(meta: dict, label: str) -> dict:
    rows = [row for row in meta["ranges"] if row["label"] == label]
    if len(rows) != 1:
        raise ValueError("Missing or duplicate native range")
    return rows[0]


def _positions(states: bytes) -> tuple[tuple[float, float, float], ...]:
    if len(states) != COUNT * STATE_STRIDE:
        raise ValueError("Complete 11,956-node state required")
    return tuple(struct.unpack_from("<3d", states, i * STATE_STRIDE + 0x30)
                 for i in range(COUNT))


def _native_neighbors(states: bytes, base: int, index: int) -> tuple[int | None, ...]:
    slots = struct.unpack_from("<8Q", states, index * STATE_STRIDE + 0x50)
    result = []
    for address in slots:
        if address == 0:
            result.append(None)
        else:
            delta = address - base
            if delta < 0 or delta % STATE_STRIDE or delta // STATE_STRIDE >= COUNT:
                raise ValueError("Native neighbor pointer outside state allocation")
            result.append(delta // STATE_STRIDE)
    return tuple(result)


def _compare(positions, neighbors, record: tuple[float, ...]) -> dict:
    exact = [0, 0, 0, 0]
    maximum = [0.0] * 4
    first = [None] * 4
    angle_arguments = []
    for j in range(PROFILE_COUNT):
        index = PROFILE_COUNT + j  # outer layer of circumferential section 0
        direction = profile_direction(positions[index], tuple(
            positions[n] if n is not None else None for n in neighbors[index]),
            angle_arguments)
        actual = (*positions[index][:2], *direction[:2])
        expected = record[24 + 4 * j:28 + 4 * j]
        for field, (source, native) in enumerate(zip(actual, expected)):
            if equal_binary64(source, native):
                exact[field] += 1
            else:
                maximum[field] = max(maximum[field], abs(source - native))
                if first[field] is None:
                    first[field] = {"profile": j, "source": source, "native": native}
    branches = {"negative_polynomial": 0, "negative_sqrt": 0,
                "negative_exact_minus_one": 0, "negative_tiny": 0,
                "nonnegative_polynomial": 0, "nonnegative_sqrt": 0,
                "positive_exact_one": 0, "nonnegative_tiny": 0}
    for argument in angle_arguments:
        if argument < 0.0:
            key = ("negative_tiny" if -argument < 2.0 ** -56 else
                   "negative_polynomial" if argument > -0.5 else
                   "negative_exact_minus_one" if argument == -1.0 else
                   "negative_sqrt")
        else:
            key = ("nonnegative_tiny" if argument < 2.0 ** -56 else
                   "positive_exact_one" if argument == 1.0 else
                   "nonnegative_polynomial" if argument < 0.5 else
                   "nonnegative_sqrt")
        branches[key] += 1
    return {"field_exact": exact, "field_max_abs": maximum,
            "field_first_mismatch": first, "field_count": PROFILE_COUNT,
            "field_names": ["position_x", "position_y", "direction_x", "direction_y"],
            "face_count": len(angle_arguments), "acos_argument_min": min(angle_arguments),
            "acos_argument_max": max(angle_arguments), "acos_branches": branches}


def audit(native_dir: Path, tgm: Path, checkpoint: Path | None = None) -> dict:
    native_dir, tgm = Path(native_dir), Path(tgm)
    before_raw = (native_dir / "before.json").read_bytes()
    before = json.loads(before_raw)
    manifest = json.loads((native_dir / "manifest.json").read_bytes())
    meta = json.loads((native_dir / "early-0-ranges.json").read_bytes())
    raw = (native_dir / "early-0.bin").read_bytes()
    observation = decode_early(meta, raw, before, 0)
    model = load_tgm(tgm).require_valid()
    if (manifest["early_sha256"]["0"] != observation["packet_sha256"] or
            before["tgm_sha256"] != model.sha256 or
            manifest["tgm_sha256"] != model.sha256):
        raise ValueError("Native packet/TGM provenance differs")
    state_range, lookup_range = (_range(meta, key) for key in ("states", "lookup_record"))
    states = raw[state_range["offset"]:state_range["offset"] + state_range["size"]]
    record = struct.unpack_from(f"<{RECORD_DOUBLES}d", raw, lookup_range["offset"])
    native_positions = _positions(states)
    native_neighbors = tuple(_native_neighbors(states, int(meta["state_begin"], 16), i)
                             for i in range(COUNT))
    mesh = build_mesh([tuple(node["inner"][:2]) for node in before["profile"]],
                      [tuple(node["outer"][:2]) for node in before["profile"]],
                      section_count=SECTIONS, layer_count=LAYERS)
    expected_neighbors = tuple(node.neighbors for node in mesh)
    if native_neighbors != expected_neighbors:
        raise ValueError("Native node-neighbor topology differs from TGM mesh")
    result = {"native_packet_sha256": observation["packet_sha256"],
              "tgm_sha256": model.sha256,
              "native_state_to_record": _compare(native_positions, native_neighbors, record),
              "state_count": COUNT,
              "scope": "Face arithmetic from captured solved native nodes; not independent Case-0 equilibrium"}
    if checkpoint is not None:
        checkpoint = Path(checkpoint)
        source_manifest = json.loads((checkpoint / "manifest.json").read_bytes())
        source_provenance = source_manifest["provenance"]
        before_source = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/before.json"
        source_before_raw = before_source.read_bytes()
        source_before = json.loads(source_before_raw)
        if (source_provenance != provenance(
                ROOT, hashlib.sha256(source_before_raw).hexdigest(), model.sha256,
                before["source_sha256"])):
            raise ValueError("Independent source checkpoint provenance differs")
        settings = _settings(source_before, source_before["total_mass"], model.axes)
        prepared = prepare_structural_test(model, settings, axisymmetric=True)
        state, _, _, steps, _, _ = load_checkpoint(
            checkpoint, prepared.state, expected_source=source_provenance,
            count=COUNT)
        if steps != 20000 or state.step_counter != 19999:
            raise ValueError("Source Case-0 completion checkpoint required")
        result["source_checkpoint_to_native_record"] = _compare(
            state.positions, expected_neighbors, record)
        result["source_checkpoint_manifest_sha256"] = hashlib.sha256(
            (checkpoint / "manifest.json").read_bytes()).hexdigest()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_dir", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = audit(args.native_dir, args.tgm, args.checkpoint)
    if args.out is not None:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
