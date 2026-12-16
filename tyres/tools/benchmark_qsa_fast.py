"""Cold MATLAB tyreBuild on Windows with a budget for cores and worker threads.

Use the same Python environment as tyreBuild, including the verified QSA
angle table. Each invocation requires a new output directory. MATLAB and
its solver inherit only this launcher's affinity and reduced priority.
"""
import argparse
import ctypes as ct
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter, sleep


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.tools.tyre_build_cpu import WindowsCpuAffinity, select_threads

MATLAB = """
entry = fullfile(pwd,'tyres','matlab','functions');
addpath(entry,'-begin');
assert(strcmpi(which('tyreBuild'),fullfile(entry,'tyreBuild.m')));
out = getenv('RF2_COLD_OUTPUT');
options = jsondecode(fileread(fullfile(out,'options.json')));
clock = tic;
[model, report] = tyreBuild(getenv('RF2_COLD_TGM'),struct('kind','qsa_full'),options);
record = struct('matlabInvocationSeconds',toc(clock),'resultFile',model.resultFile,'report',report);
f = fopen(fullfile(out,'cold-result.json'),'wt','n','UTF-8');
assert(f >= 0);
fprintf(f,'%s',jsonencode(record,PrettyPrint=true));
assert(fclose(f) == 0);
"""


def host_ticks(kernel):
    idle, system, user = (ct.c_uint64() for _ in range(3))
    if not kernel.GetSystemTimes(ct.byref(idle), ct.byref(system), ct.byref(user)):
        raise ct.WinError()
    return idle.value, system.value + user.value


def busy(start, end):
    return 100 * (1 - (end[0] - start[0]) / (end[1] - start[1]))


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2, allow_nan=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("tgm", "library", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--structure-workers", type=int, help="Override the structure phase worker count")
    parser.add_argument("--physical-cores", type=int, default=6)
    parser.add_argument("--parallel-cases", action="store_true")
    parser.add_argument("--axis-limit", type=int, help="Override the Fast axisymmetric step limit")
    parser.add_argument("--max-steps", type=int, default=1000000)
    parser.add_argument("--max-seconds", type=int, default=21600)
    args = parser.parse_args()
    matlab = shutil.which("matlab.exe")
    if sys.platform != "win32" or ct.sizeof(ct.c_void_p) != 8 or not matlab:
        parser.error("Requires Windows x64 and matlab.exe on PATH")
    structure_workers = args.workers if args.structure_workers is None else args.structure_workers
    processors = WindowsCpuAffinity()
    kernel = processors.kernel
    affinity = select_threads(processors.core_masks(), args.physical_cores, max(args.workers, structure_workers))
    processors.set(affinity)
    if not kernel.SetPriorityClass(processors.process, subprocess.BELOW_NORMAL_PRIORITY_CLASS):
        raise ct.WinError(ct.get_last_error())
    source, core = args.tgm.resolve(strict=True), args.library.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True)
    prefs = output / "matlab-prefs"
    prefs.mkdir()
    options = dict(solveMode="fast", nativeLibrary=str(core), pythonExecutable=sys.executable,
                   outputDirectory=str(output / "jobs"), patchWorkers=args.workers,
                   structureWorkers=structure_workers, patchCaseParallel=args.parallel_cases,
                   physicalCores=min(args.physical_cores, affinity.bit_count()),
                   maxSteps=args.max_steps, maxSeconds=args.max_seconds)
    if args.axis_limit is not None:
        options["axisymmetricStepLimit"] = args.axis_limit
    save(output / "options.json", options)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    changes = subprocess.check_output(["git", "diff", "--binary", "HEAD", "--", "tyres"], cwd=ROOT)
    config = dict(mode="fast", revision=revision, trackedTyresDiffSha256=hashlib.sha256(changes).hexdigest(),
                  sourceTgm=str(source), sourceTgmSha256=sha(source), library=str(core),
                  packageSha256={p.name: sha(p) for p in sorted(core.parent.iterdir())
                                 if p.suffix.lower() in (".dll", ".json") and p.is_file()},
                  matlab=matlab, python=sys.version, affinityMask=hex(affinity), priority="BelowNormal",
                  physicalCores=options["physicalCores"], logicalProcessors=affinity.bit_count(),
                  structureWorkers=structure_workers, patchWorkers=args.workers, patchCaseParallel=args.parallel_cases)
    save(output / "configuration.json", config)
    env = dict(os.environ, RF2_COLD_OUTPUT=str(output), RF2_COLD_TGM=str(source),
               MATLAB_PREFDIR=str(prefs), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    cmd = [matlab, "-wait", "-logfile", str(output / "matlab.log"), "-batch", MATLAB.replace("\n", " ")]
    previous = host_ticks(kernel)
    sleep(1)
    start = host_ticks(kernel)
    run = dict(startUtc=datetime.now(timezone.utc).isoformat(), hostBusyBeforePercent=busy(previous, start))
    with (output / "launcher.log").open("xb") as log:
        clock = perf_counter()
        result = subprocess.run(cmd, env=env, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        run.update(launcherSeconds=perf_counter() - clock, exitCode=result.returncode)
    end = host_ticks(kernel)
    sleep(1)
    run.update(hostTotalBusyDuringPercent=busy(start, end), hostBusyAfterPercent=busy(end, host_ticks(kernel)))
    save(output / "run.json", run)
    result.check_returncode()
    cold = json.loads((output / "cold-result.json").read_bytes())
    report = cold["report"]
    print(report["status"], cold["matlabInvocationSeconds"], cold["resultFile"])
    if report["status"] != "grid_lookup_complete" or report["solveModeEffective"] != "fast":
        raise SystemExit("No completed regular Fast measurement. Inspect cold-result.json.")
    full = json.loads(Path(cold["resultFile"]).read_bytes())
    for field in ("calculatedTgm", "runtime52"):
        if sha(full[field]) != full[field + "Sha256"]:
            raise ValueError(f"Export digest mismatch: {field}")
        print(field, full[field + "Sha256"])


if __name__ == "__main__":
    main()
