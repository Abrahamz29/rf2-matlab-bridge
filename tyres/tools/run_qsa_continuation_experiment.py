"""Time a source-only QSA build with the experimental Patch continuation."""

import argparse
import json
from pathlib import Path

from tyres.tools.tyre_build_cli import write_report
from tyres.tools.tyre_build_grid_full import build_grid_full


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tgm", type=Path, required=True)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--structure-workers", type=int, default=4)
    parser.add_argument("--max-seconds", type=float, default=21600)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--structure-equilibrium", action="store_true")
    args = parser.parse_args()

    job = args.out.resolve()
    job.mkdir(parents=True, exist_ok=False)
    request = dict(kind="qsa_full", tgm=str(args.tgm), nativeLibrary=str(args.dll),
                   maxSeconds=args.max_seconds, patchWorkers=args.workers,
                   structureWorkers=args.structure_workers, solveMode="fast")
    if args.resume is not None:
        request["resumeFull"] = str(args.resume)

    report = build_grid_full(
        request, job=job, experimental_continuation=True,
        experimental_structure=args.structure_equilibrium
    )
    path = job / "result.json"
    write_report(path, report)
    print(json.dumps({key: report[key] for key in (
        "status", "completedPatchTestCount", "patchInvocationSteps",
        "patchNativeWorkSteps", "fullBuildSeconds"
    )} | {"report": str(path)}))


if __name__ == "__main__":
    main()
