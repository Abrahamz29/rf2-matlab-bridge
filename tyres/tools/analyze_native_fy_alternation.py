"""Measure the bounded native Fy circumferential alternation at the bead.

Reads only the saved, SHA-checked step-entry packets. It neither starts nor
attaches to rFactor 2, and makes no offline-vs-native causal claim.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import struct


PHASES = ("after1", "after4", "after32")
SECTORS = tuple(range(20, 34))
PROFILE = 68
LAYERS = 2
NODES = 69
SECTION_COUNT = 210
STRIDE = 0xB0


def _read_phase(folder: Path, phase: str, expected_sha: str, link_rest: float) -> list[dict]:
    meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
    raw = (folder / f"{phase}.bin").read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != expected_sha or actual_sha != meta["sha256"] or len(raw) != meta["total_bytes"]:
        raise ValueError(f"{phase}: raw identity or length changed")
    states = [item for item in meta["ranges"] if item["label"] == "states"]
    if len(states) != 1 or states[0]["size"] != SECTION_COUNT * LAYERS * NODES * STRIDE:
        raise ValueError(f"{phase}: R1 state dimensions changed")
    start = states[0]["offset"]
    rows = []
    def position(sector: int) -> tuple[float, float, float]:
        index = (sector * LAYERS) * NODES + PROFILE
        return struct.unpack_from("<3d", raw, start + index * STRIDE + 0x30)
    for sector in SECTORS:
        index = (sector * LAYERS) * NODES + PROFILE
        fx, fy, fz = struct.unpack_from("<3d", raw, start + index * STRIDE)
        _, vy, vz = struct.unpack_from("<3d", raw, start + index * STRIDE + 0x18)
        _, py, pz = struct.unpack_from("<3d", raw, start + index * STRIDE + 0x30)
        angle = (sector * 6.283185307179586) / SECTION_COUNT
        sine, cosine = math.sin(angle), math.cos(angle)
        tangent = -fy * sine + fz * cosine
        link_gap = math.dist(position(sector), position(sector + 1)) - link_rest
        rows.append({"sector": sector, "state_index": index,
                     "force_xyz_n": [fx, fy, fz], "local_tangent_n": tangent,
                     "local_tangent_velocity_m_s": -vy * sine + vz * cosine,
                     "local_tangent_position_m": -py * sine + pz * cosine,
                     "circumferential_link_gap_m": link_gap})
    return rows


def analyze(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    observation = json.loads((folder / "observation.json").read_text(encoding="utf-8"))
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    if manifest["source_sha256"] != before["source_sha256"] or manifest["tgm_sha256"] != before["tgm_sha256"]:
        raise ValueError("Source/TGM identity changed")
    if (before["nodes"], before["layers"], before["sections"]) != (NODES, LAYERS, SECTION_COUNT):
        raise ValueError("R1 profile dimensions changed")
    stiffness = before["profile"][PROFILE]["c0_c8"][1]
    link = before["profile"][PROFILE]["link_slots"][0]
    if stiffness != 850_000_000.0:
        raise ValueError("R1 bead anchor stiffness changed")
    if not all(math.isfinite(link[key]) for key in ("rest", "kt", "kc")):
        raise ValueError("R1 bead link changed")
    result = {}
    for phase in PHASES:
        rows = _read_phase(folder, phase, observation["raw_sha256"][phase], link["rest"])
        tangents = [row["local_tangent_n"] for row in rows]
        gaps = [row["circumferential_link_gap_m"] for row in rows]
        even = statistics.mean(row["local_tangent_n"] for row in rows if row["sector"] % 2 == 0)
        odd = statistics.mean(row["local_tangent_n"] for row in rows if row["sector"] % 2 == 1)
        def parity_difference(key: str) -> float:
            return (statistics.mean(row[key] for row in rows if row["sector"] % 2 == 0)
                    - statistics.mean(row[key] for row in rows if row["sector"] % 2 == 1))
        result[phase] = {"raw_sha256": observation["raw_sha256"][phase],
                         "even_mean_n": even, "odd_mean_n": odd,
                         "even_minus_odd_n": even - odd,
                         "even_minus_odd_velocity_m_s": parity_difference("local_tangent_velocity_m_s"),
                         "even_minus_odd_position_m": parity_difference("local_tangent_position_m"),
                         "max_adjacent_difference_n": max(abs(a-b) for a, b in zip(tangents[1:], tangents[:-1])),
                         "link_gap_min_m": min(gaps), "link_gap_max_m": max(gaps),
                         "link_tension_count": sum(gap > 0 for gap in gaps),
                         "link_compression_count": sum(gap < 0 for gap in gaps),
                         "rows": rows}
    return {"executable_sha256": before["source_sha256"],
            "tgm_sha256": before["tgm_sha256"],
            "profile_node": PROFILE, "layer": 0, "sectors": list(SECTORS),
            "anchor_stiffness_n_per_m": stiffness,
            "circumferential_link_rest_m": link["rest"],
            "circumferential_link_tension_n_per_m": link["kt"],
            "circumferential_link_compression_n_per_m": link["kc"],
            "local_tangent_definition": "-Fy*sin(2*pi*sector/210)+Fz*cos(2*pi*sector/210)",
            "phases": result,
            "scope": "Native circumferential force pattern only; does not prove the primary cause of offline divergence"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_dir", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh report path required")
    report = analyze(args.capture_dir)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({phase: {k: v for k, v in values.items() if k != "rows"}
                      for phase, values in report["phases"].items()}, indent=2))


if __name__ == "__main__":
    main()
