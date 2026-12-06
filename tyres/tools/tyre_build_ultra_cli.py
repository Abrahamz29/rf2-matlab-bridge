"""Run an explicit experimental ultra_fast full tyre build from a JSON request."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.tyre_build_cli import write_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or args.out.with_suffix(".checkpoint").exists():
        raise FileExistsError("Fresh report/checkpoint required")

    request = json.loads(args.request.read_text(encoding="utf-8-sig"))
    if request.get("kind") != "qsa_full" or request.get("solveMode") != "ultra_fast":
        raise ValueError("The ultra_fast CLI requires kind=qsa_full and solveMode=ultra_fast")
    if "shortPatchConfirmation" in request and type(request["shortPatchConfirmation"]) is not bool:
        raise ValueError("shortPatchConfirmation requires a boolean")
    model = load_tgm(request["tgm"]).require_valid()
    if any(len(axis) > 1 for axis in model.axes.values()):
        from tyres.tools.tyre_build_grid_full import build_grid_full
        from tyres.tools.tyre_build_patch_normal_runtime import normal_prediction_job

        with normal_prediction_job():
            report = build_grid_full(request, job=args.out.parent)
    else:
        from tyres.tools.tyre_build_full import build_full

        short = request.pop("shortPatchConfirmation", False)
        del request["solveMode"]
        report = build_full(request, job=args.out.parent)
        report.update(solveModeRequested="ultra_fast", solveModeEffective="reference",
                      solveModeFallbackReason="ultra_fast_requires_finite_grid")
        if short:
            report.update(shortPatchConfirmationRequested=True, shortPatchConfirmationEffective=False,
                          shortPatchConfirmationFallbackReason="ultra_fast_requires_finite_grid")
    write_report(args.out, report)
    print(json.dumps({key: report[key] for key in ("status", "structuralSteps", "invocationSteps", "elapsedSeconds")}))


if __name__ == "__main__":
    main()
