"""Capture the 88 cells adjacent to the sparse first-Fy bulk force mismatch.

This opt-in recorder reuses the verified first-step Frida gates and force
packet decoder. Importing it does not attach to or launch ModMode.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

import capture_rf2_fy_bulk_seed as seed
from capture_rf2_fy_force_stages import (
    SOURCE_SHA, TGM_SHA, PROLOGUES, STATE_COUNT, digest, save_json, validate_idle,
)
from tyres.reconstruction.qsa_initialization import bulk_cells


# Derived from every unequal post-bulk component of the hashed first-step
# R1 capture. The resulting cell set is the complete one-hop contributor set.
MISMATCH_NODES = (
    12, 129, 1709, 1710, 1779, 1848, 7048, 7049, 7117, 7186,
    7512, 7513, 7581, 7650, 9303, 9304, 9373, 9442, 21402, 21450,
    21471, 21472, 21588, 21589, 21609, 21657, 21953, 21954, 22023,
    22092, 23887, 23955, 23956, 24094, 28580, 28650, 28719, 28787,
    28854, 28855, 28902, 28923, 28971, 28972,
)
HOTSPOT_INDICES = tuple(
    index for index, nodes in enumerate(bulk_cells(profile_count=69, section_count=210, layer_count=2))
    if any(node in MISMATCH_NODES for node in nodes)
)
MAX_PACKET = 5_500_000


@contextmanager
def hotspot_decode():
    """Use the established decoder with this recorder's fixed cell selection."""
    old_indices, old_limit = seed.CELL_INDICES, seed.MAX_PACKET
    seed.CELL_INDICES, seed.MAX_PACKET = HOTSPOT_INDICES, MAX_PACKET
    try:
        yield
    finally:
        seed.CELL_INDICES, seed.MAX_PACKET = old_indices, old_limit


def validate_directory(out: Path, before: dict) -> dict:
    with hotspot_decode():
        return seed.validate_directory(Path(out), before)


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 1800) -> Path:
    tgm, out = Path(tgm), Path(out)
    if not 1 <= timeout <= 7200 or out.exists() or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Fresh output, exact R1 TGM and timeout 1..7200 required")
    if len(HOTSPOT_INDICES) != 88 or set(HOTSPOT_INDICES) & set(seed.CELL_INDICES):
        raise ValueError("Hotspot cell selection changed")
    # Entry contains the full state/profile and all selected cells. The JS
    # bridge has a distinct 5.5 MB ceiling for this bounded selection.
    entry_bytes = 0x2a0 + STATE_COUNT * 0xb0 + 8 + 69 * 0x2d0 + len(HOTSPOT_INDICES) * seed.CELL_STRIDE
    if entry_bytes > MAX_PACKET:
        raise ValueError("Hotspot packet exceeds bounded recorder budget")
    from capture_rf2_qsa_snapshot import capture
    before = capture(pid, tgm)
    validate_idle(before)
    if digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source changed before attach")
    cfg = dict(base=before["loaded_image_base"], qsa=before["qsa"],
               controller=before["controller"], target_step=1,
               state_count=STATE_COUNT, cell_indices=HOTSPOT_INDICES,
               outer_profile=[p["outer"] for p in before["profile"]],
               prologues=PROLOGUES)
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace(
        "const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_fy_bulk_hotspots_bridge.mjs")
    request = dict(pid=pid, script=source, out=str(out.resolve()),
                   qsa=before["qsa"], controller=before["controller"],
                   target_step=1, cell_indices=HOTSPOT_INDICES, timeout=timeout)
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    result = validate_directory(out, before)
    if digest(tgm.read_bytes()) != TGM_SHA or digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source/TGM changed during capture")
    save_json(out / "observation.json", result)
    save_json(out / "manifest.json", dict(source_sha256=SOURCE_SHA, tgm_sha256=TGM_SHA,
              script_sha256=digest(source.encode()), pid=pid,
              mismatch_nodes=MISMATCH_NODES, cell_indices=HOTSPOT_INDICES,
              entry_packet_bytes=entry_bytes, observation=result,
              limitations=["Frida changes timing", "Only cells adjacent to the observed first-step mismatch",
                           "Native first step is not a converged QSA matrix"]))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    print(run(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
