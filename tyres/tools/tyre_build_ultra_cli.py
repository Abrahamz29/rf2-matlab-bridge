"""Run an explicit experimental ultra_fast full tyre build from a JSON request."""

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools import tyre_build_timeline as trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or args.out.with_suffix(".checkpoint").exists():
        raise FileExistsError("Fresh report/checkpoint required")

    timeline = args.out.parent / "timeline" if os.environ.get("RF2_ULTRA_TIMELINE") == "1" else None
    if timeline is not None:
        timeline.mkdir()
    with trace.capture(timeline, "foreground"):
        report = _build(args.request, args.out)
    if timeline is not None:
        trace.export(timeline)
    print(json.dumps({key: report[key] for key in ("status", "structuralSteps", "invocationSteps", "elapsedSeconds")}))


def _build(request_path, output_path):
    with trace.span("foreground.imports"):
        from tyres.reconstruction.tgm_input import load_tgm
        from tyres.tools.tyre_build_cli import write_report

    request = json.loads(request_path.read_text(encoding="utf-8-sig"))
    if request.get("kind") != "qsa_full" or request.get("solveMode") != "ultra_fast":
        raise ValueError("The ultra_fast CLI requires kind=qsa_full and solveMode=ultra_fast")
    if "shortPatchConfirmation" in request and type(request["shortPatchConfirmation"]) is not bool:
        raise ValueError("shortPatchConfirmation requires a boolean")
    model = load_tgm(request["tgm"]).require_valid()
    if any(len(axis) > 1 for axis in model.axes.values()):
        from tyres.tools.tyre_build_grid_full import build_grid_full
        from tyres.tools.tyre_build_patch_normal_runtime import normal_prediction_job

        with normal_prediction_job():
            report = build_grid_full(request, job=output_path.parent)
    else:
        from tyres.tools.tyre_build_full import build_full

        short = request.pop("shortPatchConfirmation", False)
        request.pop("patchPrefetchWorkers", None)
        del request["solveMode"]
        report = build_full(request, job=output_path.parent)
        report.update(solveModeRequested="ultra_fast", solveModeEffective="reference",
                      solveModeFallbackReason="ultra_fast_requires_finite_grid")
        if short:
            report.update(shortPatchConfirmationRequested=True, shortPatchConfirmationEffective=False,
                          shortPatchConfirmationFallbackReason="ultra_fast_requires_finite_grid")
    with trace.span("foreground.final_report"):
        write_report(output_path, report)
    return report


if __name__ == "__main__":
    main()
