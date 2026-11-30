"""Compare native and source Sport225 Case-1 states across the first UI update."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case1_first_display import validate_capture  # noqa: E402
from capture_source_sport_case1_boundary1000 import validate as validate_source  # noqa: E402
from compare_sport_case1_earlysteps import (  # noqa: E402
    FIELDS, compare_active_previous, compare_vector,
)
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(native_dir: Path, source_dir: Path) -> dict:
    before = json.loads((native_dir / "before.json").read_text(encoding="utf-8"))
    native = validate_capture(native_dir, before)
    source = validate_source(source_dir)
    if source["points"] != [p["local_completed_steps"] for p in native["pairs"]]:
        raise ValueError("Native/source boundary points differ")
    source_rows = {(r["completed_steps"], r["phase"]): r for r in source["rows"]}
    rows = []
    for pair in native["pairs"]:
        step = pair["local_completed_steps"]
        for n in pair["phases"]:
            native_phase = n["phase"]
            source_phase = "exit" if native_phase == "exit" else "scheduled_model"
            s = source_rows[step, source_phase]
            raw = (native_dir / f"counter{pair['counter']}_{native_phase}.bin").read_bytes()
            with gzip.open(source_dir / f"step{step}-{source_phase}.state.json.gz", "rt") as handle:
                state = json.load(handle)
            if state["iteration"] != step:
                raise ValueError("Source checkpoint step")
            vectors = {name: compare_vector(raw, state[source_name], offset)
                       for name, (offset, source_name) in FIELDS.items()}
            previous = (source_dir / f"step{step}-{source_phase}.active-previous-force.f64le").read_bytes()
            rows.append({"completed_steps": step, "native_phase": native_phase,
                         "source_phase": source_phase,
                         "force_error_native_n": n["computed_convergence"]["error_n"],
                         "force_error_source_n": s["combined_error_n"],
                         "force_error_exact": n["computed_convergence"]["error_n"] == s["combined_error_n"],
                         "ramp_exact": n["ramp"] == s["ramp"],
                         "damping_exact": n["damping"] == s["damping"],
                         "vectors": vectors,
                         "active_previous_force": compare_active_previous(raw, previous)})
        if step == 1000 and source.get("getter_refresh"):
            native_scheduled = next(n for n in pair["phases"]
                                    if n["phase"] == "scheduled")
            raw = (native_dir / "counter999_scheduled.bin").read_bytes()
            phase = "after_display_model"
            with gzip.open(source_dir / f"step1000-{phase}.state.json.gz", "rt") as handle:
                state = json.load(handle)
            metric = completion_metric(
                state["forces"][:98], total_mass=before["total_mass"],
                full_state_count=len(state["forces"]), section_count=122,
                axisymmetric=True)
            previous = (source_dir / f"step1000-{phase}.active-previous-force.f64le").read_bytes()
            rows.append({"completed_steps": step, "native_phase": "scheduled",
                         "source_phase": phase,
                         "force_error_native_n": native_scheduled["computed_convergence"]["error_n"],
                         "force_error_source_n": metric.combined_error,
                         "force_error_exact": native_scheduled["computed_convergence"]["error_n"] == metric.combined_error,
                         "vectors": {name: compare_vector(raw, state[source_name], offset)
                                     for name, (offset, source_name) in FIELDS.items()},
                         "active_previous_force": compare_active_previous(raw, previous)})
    return {"schema": 1,
            "native_manifest_sha256": sha(native_dir / "manifest.json"),
            "source_manifest_sha256": sha(source_dir / "manifest.json"),
            "rows": rows,
            "native_scheduler_transitions": [
                {"completed_steps": p["local_completed_steps"],
                 **p["scheduler_transition"]} for p in native["pairs"]],
            "native_force_boundary_events": native["force_boundary_events"],
            "source_display_transition": source["display_transition"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_dir", type=Path)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = compare(args.native_dir, args.source_dir)
    output = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.write_text(output, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
