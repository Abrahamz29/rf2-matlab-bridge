"""Run hash-checked, bounded Sport225 Case-1 continuations at low priority.

Every child owns fresh report/checkpoint paths. A failed or partial batch is
left intact for inspection; the previous verified checkpoint is never changed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
SOLVER = ROOT / "tyres/tools/solve_sport_case1_bounded.py"
CASE0_STEPS = 20000


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_pair(report_path: Path, checkpoint: Path,
                  *, previous: dict | None = None) -> dict:
    report = json.loads(report_path.read_bytes())
    manifest_path = checkpoint / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    if report["checkpoint_manifest_sha256"] != sha256(manifest_path):
        raise ValueError(f"Checkpoint manifest hash differs: {checkpoint}")
    if (report["entry_recomputes"] != 0 or
            manifest["provenance"]["entry_recomputes"] != 0 or
            report["global_scheduler_counter"] != CASE0_STEPS + report["steps"] or
            report["steps"] > 60000 or report["steps"] < 1):
        raise ValueError(f"Case-1 controls differ: {report_path}")
    if previous is not None:
        if (report["identity"] != previous["identity"] or
                report["steps"] <= previous["steps"]):
            raise ValueError(f"Continuation identity/step differs: {report_path}")
    return report


def run_series(args: argparse.Namespace) -> None:
    if not re.fullmatch(r"[A-Za-z0-9-]{1,60}", args.run_id):
        raise ValueError("Run ID must be short ASCII letters/digits/hyphens")
    if not 1 <= args.seconds <= 300 or not 1 <= args.max_batches <= 64:
        raise ValueError("Bounded seconds/batch count required")
    if not 1 <= args.max_local_steps <= 60000:
        raise ValueError("Case-1 local step cap out of range")
    report = verified_pair(args.resume_report, args.resume_checkpoint)
    if report["complete"] or report["steps"] >= args.max_local_steps:
        print(json.dumps({"status": "already_at_stop", "steps": report["steps"]}), flush=True)
        return
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.preflight:
        print(json.dumps({"status": "preflight_ok", "steps": report["steps"],
                          "report_sha256": sha256(args.resume_report),
                          "manifest_sha256": sha256(args.resume_checkpoint / "manifest.json")}),
              flush=True)
        return
    resume = args.resume_checkpoint
    creationflags = (subprocess.BELOW_NORMAL_PRIORITY_CLASS
                     if sys.platform == "win32" else 0)
    for batch in range(1, args.max_batches + 1):
        stem = args.out_dir / f"{args.run_id}-{batch:03d}"
        out = stem.with_suffix(".json")
        checkpoint = stem.with_suffix(".checkpoint")
        if out.exists() or checkpoint.exists():
            raise FileExistsError(f"Fresh per-batch paths required: {stem}")
        command = [sys.executable, "-B", str(SOLVER), "--resume", str(resume),
                   "--out", str(out), "--checkpoint-out", str(checkpoint),
                   "--entry-recomputes", "0", "--seconds", str(args.seconds),
                   "--max-steps", str(args.max_local_steps)]
        child = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                               creationflags=creationflags, check=False)
        if child.returncode != 0:
            raise RuntimeError(f"Case-1 batch {batch} failed ({child.returncode}): "
                               f"{child.stdout[-1000:]} {child.stderr[-1000:]}")
        next_report = verified_pair(out, checkpoint, previous=report)
        print(json.dumps({"batch": batch, "steps": next_report["steps"],
                          "counter": next_report["global_scheduler_counter"],
                          "error_n": next_report["latest"]["combined_error"],
                          "complete": next_report["complete"],
                          "report_sha256": sha256(out),
                          "manifest_sha256": sha256(checkpoint / "manifest.json")}),
              flush=True)
        report, resume = next_report, checkpoint
        if report["complete"] or report["steps"] >= args.max_local_steps:
            return


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume-report", type=Path, required=True)
    parser.add_argument("--resume-checkpoint", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--seconds", type=float, default=300.)
    parser.add_argument("--max-batches", type=int, default=32)
    parser.add_argument("--max-local-steps", type=int, default=48000)
    parser.add_argument("--preflight", action="store_true")
    run_series(parser.parse_args())


if __name__ == "__main__":
    main()
