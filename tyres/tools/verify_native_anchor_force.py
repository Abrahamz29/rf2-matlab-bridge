"""Check the reconstructed anchor formula against one native Fy stage pair.

Native pre-anchor state, profile and exact instruction-boundary packets are
inputs. This verifies a local force contribution, not QSA convergence.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tyres.reconstruction.qsa_pressure import anchor_force
from capture_rf2_onepoint_anchor_force import (
    COUNT, STATE_SIZE, validate_capture, validate_idle,
)


def verify(directory: Path, *, target_step: int = 24) -> dict:
    before = json.loads((directory / "before.json").read_text(encoding="utf-8"))
    validate_idle(before)
    capture = validate_capture(directory, before, target_step=target_step)
    pre = (directory / "pre_anchor.bin").read_bytes()
    post = (directory / "post_anchor.bin").read_bytes()
    if len(pre) != len(post) or len(pre) != COUNT * STATE_SIZE:
        raise ValueError("State packet length changed")

    exact = 0
    nonendpoint_records = 0
    endpoint_records = 0
    for section in range(210):
        for layer in range(2):
            for node in range(69):
                index = (section * 2 + layer) * 69 + node
                offset = index * STATE_SIZE
                record_pre = pre[offset:offset + STATE_SIZE]
                record_post = post[offset:offset + STATE_SIZE]
                if node not in (0, 68):
                    if record_pre != record_post:
                        raise ValueError(f"Non-endpoint state changed at {index}")
                    nonendpoint_records += 1
                    continue
                if record_pre[24:] != record_post[24:]:
                    raise ValueError(f"Non-force endpoint field changed at {index}")
                profile = before["profile"][node]
                force = struct.unpack_from("<3d", record_pre, 0)
                position = struct.unpack_from("<3d", record_pre, 0x30)
                predicted = anchor_force(
                    position, profile["inner"], profile["outer"][:2],
                    layer_index=layer, layer_count=2,
                    section_index=section, section_count=210,
                    stiffness=profile["c0_c8"][1], initial_force=force,
                )
                if struct.pack("<3d", *predicted) != record_post[:24]:
                    raise ValueError(f"Anchor formula differs at {index}")
                exact += 3
                endpoint_records += 1
    return {
        "status": "exact",
        "target_step": target_step,
        "pre_sha256": capture["raw_sha256"]["pre_anchor"],
        "post_sha256": capture["raw_sha256"]["post_anchor"],
        "nonendpoint_records_exact": nonendpoint_records,
        "endpoint_records_checked": endpoint_records,
        "anchor_force_components_exact": exact,
        "scope": "Same-call native pre-state/profile to anchor force only",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_directory", type=Path)
    parser.add_argument("--target-step", type=int, choices=(1, 24), default=24)
    args = parser.parse_args()
    print(json.dumps(verify(args.capture_directory, target_step=args.target_step), indent=2))


if __name__ == "__main__":
    main()
