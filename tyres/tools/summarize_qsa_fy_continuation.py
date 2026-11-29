"""Validate and summarize two adjacent saved Auto-QSA full-state Fy frames."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def magnitude(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def load(folder):
    folder = Path(folder)
    meta_path = folder / "metadata.json"
    state_path = folder / "state.json.gz"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if digest(state_path) != meta["state_sha256"]:
        raise ValueError("Checkpoint state SHA mismatch")
    state = json.loads(gzip.decompress(state_path.read_bytes()))
    if state["iteration"] != meta["frames"]:
        raise ValueError("Checkpoint frame mismatch")
    if state["source_sha256"] != meta["source_sha256"] or state["settings_sha256"] != meta["config_sha256"]:
        raise ValueError("Checkpoint source/settings mismatch")
    return meta, state, {"metadata.json": digest(meta_path), "state.json.gz": digest(state_path)}


def stats(state):
    p, v, f, mass = (state[name] for name in ("positions", "velocities", "forces", "masses"))
    n = len(p)
    if not n or any(len(a) != n for a in (v, f, mass)):
        raise ValueError("Invalid state dimensions")
    if any(len(row) != 3 or not all(math.isfinite(x) for x in row) for rows in (p, v, f) for row in rows):
        raise ValueError("Nonfinite vectors")
    if any(not math.isfinite(m) or m <= 0 for m in mass):
        raise ValueError("Invalid masses")
    force_norm = [magnitude(row) for row in f]
    speed = [magnitude(row) for row in v]
    maximum = max(range(n), key=force_norm.__getitem__)
    return {
        "nodes": n,
        "max_force_n": force_norm[maximum],
        "mean_force_n": sum(force_norm) / n,
        "max_force_node": maximum,
        "max_force_vector_n": f[maximum],
        "max_speed_m_s": max(speed),
        "kinetic_energy_j": sum(0.5 * m * s * s for m, s in zip(mass, speed)),
        "ramp": state["ramp"],
        "step_counter": state["step_counter"],
    }


def summarize(previous, current, event_path):
    old_meta, old, old_hashes = load(previous)
    new_meta, new, new_hashes = load(current)
    if new_meta["frames"] != old_meta["frames"] + 1:
        raise ValueError("Frames are not adjacent")
    for key in ("source_sha256", "config_sha256", "helper_sha256", "bulk_kernel_sha256", "stage_kernel_sha256", "case_index"):
        if old_meta[key] != new_meta[key]:
            raise ValueError("Checkpoint binding differs: " + key)
    if old_meta["case_index"] != 3 or not old_meta["initialized"] or not new_meta["initialized"]:
        raise ValueError("Expected ongoing Fy test")
    events = [json.loads(line) for line in Path(event_path).read_text(encoding="utf-8").splitlines()]
    if len(events) != 1 or events[0]["frame"] != old_meta["frames"] or events[0]["test_index"] != 3 or events[0]["event"] != "relaxed_block":
        raise ValueError("Expected exactly one Fy continuation event")
    native = events[0]["completion"]
    if native["complete"] or native["full_state_count"] != len(new["forces"]):
        raise ValueError("Unexpected Fy completion or state size")
    a, b = stats(old), stats(new)
    changes = {}
    for name in ("positions", "velocities", "forces"):
        changes[name] = max(magnitude([x - y for x, y in zip(u, v)]) for u, v in zip(old[name], new[name]))
    return {
        "source_sha256": new_meta["source_sha256"],
        "config_sha256": new_meta["config_sha256"],
        "helper_sha256": new_meta["helper_sha256"],
        "bulk_kernel_sha256": new_meta["bulk_kernel_sha256"],
        "stage_kernel_sha256": new_meta["stage_kernel_sha256"],
        "previous_frame": old_meta["frames"],
        "frame": new_meta["frames"],
        "previous": a,
        "current": b,
        "native_completion": native,
        "maximum_changes": changes,
        "input_sha256": {str(previous): old_hashes, str(current): new_hashes, str(event_path): digest(Path(event_path))},
        "scope": "Adjacent offline Fy checkpoints; not a native tTool trajectory or equilibrium proof",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--events", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = summarize(args.previous, args.current, args.events)
    if args.out.exists():
        parser.error("Fresh report path required")
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"frame": report["frame"], "residual": report["native_completion"]["combined_error"], "complete": report["native_completion"]["complete"]}))


if __name__ == "__main__":
    main()
