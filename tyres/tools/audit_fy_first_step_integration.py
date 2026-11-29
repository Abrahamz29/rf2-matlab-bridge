"""Audit the first native Fy state update with the native assembled force.

This separates force-assembly error from the explicit integrator without
requiring a live process. The packet reader checks the retained SHA256 hashes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct

from compare_native_fy_trajectory import read_phase


def compare_component(predicted, observed):
    return {"exact": sum(a == b for a, b in zip(predicted, observed)),
            "total": len(observed),
            "max_abs": max(abs(a-b) for a, b in zip(predicted, observed))}


def audit(folder: Path):
    start, header, initial, initial_previous, _ = read_phase(folder, "start")
    after, end_header, actual, previous, _ = read_phase(folder, "after1")
    if start["ordinal"] != 0 or after["ordinal"] != 1 or len(initial) != len(actual):
        raise ValueError("Expected adjacent first-step native packets")
    if any(value != 0.0 for row in initial for value in row[:6]):
        raise ValueError("Expected zero initial force and velocity")
    if any(value != 0.0 for row in initial_previous for value in row):
        raise ValueError("Expected zero initial force history")
    step_factor = struct.unpack_from("<d", header, 0x10)[0]
    time_scale = struct.unpack_from("<d", header, 8)[0]
    start_ramp = struct.unpack_from("<d", header, 0x18)[0]
    ramp = min(start_ramp + .0002, 1.0)
    dt = (step_factor * time_scale) * ramp
    damping = struct.unpack_from("<d", header, 0x28)[0]
    prediction_v = []
    prediction_p = []
    observed_v = []
    observed_p = []
    force_history_exact = 0
    for start_row, after_row, old_row in zip(initial, actual, previous):
        factor = (1.0 / start_row[9]) * dt
        for component in range(3):
            force = after_row[component]
            # Match 0x1409a3cd0: old velocity and old force are zero here.
            velocity = damping * start_row[component + 3] + (force + (force - start_row[component]) * .1) * factor
            position = dt * velocity + start_row[component + 6]
            prediction_v.append(velocity)
            prediction_p.append(position)
            observed_v.append(after_row[component + 3])
            observed_p.append(after_row[component + 6])
            force_history_exact += old_row[component] == start_row[component]
    return {
        "packet_sha256": {"start": start["sha256"], "after1": after["sha256"]},
        "nodes": len(initial), "dt": dt, "ramp": ramp,
        "native_end_ramp": struct.unpack_from("<d", end_header, 0x18)[0],
        "force_history_exact_components": force_history_exact,
        "velocities_m_s": compare_component(prediction_v, observed_v),
        "positions_m": compare_component(prediction_p, observed_p),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder), indent=2))


if __name__ == "__main__":
    main()
