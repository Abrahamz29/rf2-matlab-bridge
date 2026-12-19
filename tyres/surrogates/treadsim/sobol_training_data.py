"""Generate resumable, direct MATLAB Sobol training shards for TreadSim."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import monotonic, sleep

import numpy as np
from scipy.io import loadmat, savemat
from scipy.stats import qmc

from .dataset import DEFAULT_NUMERICS, DEFAULT_WORK, SOURCES, _escape_matlab
from .model import HERE, MODELS, SOURCE_NAMES, feature_bounds, feature_matrix, load_schema
from .sobol_validation import map_sobol


ROOT = DEFAULT_WORK / "sobol-training"
STRATA = ("interior", "small_slip", "boundaries")


@dataclass(frozen=True)
class Shard:
    number: int
    split: str
    stratum: str
    start: int
    count: int
    worker: int

    def paths(self, work):
        spool = work / "spool" / f"worker_{self.worker:02}"
        suffix = f"{self.number:06}"
        return (spool / f"input_{suffix}.mat", spool / f"label_{suffix}.mat",
                work / self.split / f"batch_{suffix}.npz")


@contextmanager
def _lock(path):
    """Use an operating-system lock so interrupted runs can be resumed."""
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _plan(counts, batch_size, workers):
    plan = []
    for split in ("tune", "train"):
        sizes = counts[split]
        for start in range(0, max(sizes.values()), batch_size):
            for stratum in STRATA:
                if start < sizes[stratum]:
                    i = len(plan)
                    plan.append(Shard(i, split, stratum, start, min(batch_size, sizes[stratum] - start), i % workers))
    return plan


def _sample(schema, numerics, active, unit, stratum):
    x = map_sobol(schema, numerics, unit)
    if stratum == "interior":
        return x
    if stratum == "small_slip":
        by_name = {f["name"]: (i, f) for i, f in active}
        unit_by_name = {f["name"]: j for j, (_, f) in enumerate(active)}
        turn = "aphit" if "aphit" in by_name else "curvature"
        for j, (name, width) in enumerate((("kappa", 0.07), ("alphadeg", 5), (turn, 0.07), ("gammadeg", 5))):
            i, _ = by_name[name]
            extent = width * (0.12 + 0.88 * unit[:, -2])
            x[:, i] = (2 * unit[:, unit_by_name[name]] - 1) * extent
            exact = (unit[:, -1] >= 0.04 * j) & (unit[:, -1] < 0.04 * (j + 1))
            x[exact, i] = 0
        # Bias the small-slip sample gently towards lower loads on narrower
        # contact patches, retaining the entire load range at every width.
        i, load = by_name["Fz"]
        lo, hi = feature_bounds(load)
        exponent = 1.25 - 0.5 * unit[:, unit_by_name["b"]]
        x[:, i] = lo + (hi - lo) * unit[:, unit_by_name["Fz"]] ** exponent
        if "rigid" in by_name:
            x[unit[:, -3] < 0.8, by_name["rigid"][0]] = 0
        return x

    continuous = [(i, f) for i, f in active if f["kind"] != "choice"]
    columns = np.array([i for i, _ in continuous])
    bounds = np.array([feature_bounds(f) for _, f in continuous])
    count = len(columns)
    rows = np.arange(len(x))
    face = (unit[:, -1] * count).astype(int)
    side = (unit[:, -2] * 2).astype(int)
    x[rows, columns[face]] = bounds[face, side]
    edge = unit[:, -3] < 0.35
    secondary = (face + 1 + (unit[:, -4] * (count - 1)).astype(int)) % count
    side2 = (unit[:, -5] * 2).astype(int)
    x[rows[edge], columns[secondary[edge]]] = bounds[secondary[edge], side2[edge]]
    return x


def _atomic_json(path, content):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _prepare(args, work, schema, numerics, plan):
    active = [(i, f) for i, f in enumerate(schema["features"]) if f["name"] not in numerics]
    streams = {}
    for j, split in enumerate(("tune", "train")):
        for i, stratum in enumerate(STRATA):
            streams[split, stratum] = qmc.Sobol(len(active) + 5, scramble=True, seed=args.seed + 20 * j + i)
    staged = 0
    for job in plan:
        input_path, _, finished = job.paths(work)
        sampler = streams[job.split, job.stratum]
        if finished.is_file() or input_path.is_file():
            sampler.fast_forward(job.count)
            continue
        unit = sampler.random(job.count)
        x = _sample(schema, numerics, active, unit, job.stratum)
        feature_matrix(schema, x, numerics)
        input_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = input_path.with_suffix(".tmp")
        savemat(temporary, {"X": x}, appendmat=False)
        temporary.replace(input_path)
        staged += job.count
        if job.number % 16 == 0:
            print(f"{args.model}: {staged:,} new input rows staged, shard {job.number + 1}/{len(plan)}", flush=True)
    print(f"{args.model}: input staging complete ({staged:,} new rows)", flush=True)


def _collect(job, work):
    input_path, label_path, finished = job.paths(work)
    if not label_path.is_file():
        return None
    x = loadmat(input_path, variable_names=("X",))["X"]
    y = loadmat(label_path, variable_names=("Y",))["Y"]
    if x.shape[0] != job.count or y.shape != (job.count, 4):
        raise ValueError(f"Shard {job.number} has unexpected input or output dimensions")
    finished.parent.mkdir(parents=True, exist_ok=True)
    temporary = finished.with_name(f".staged_{finished.stem}.partial")
    with temporary.open("wb") as stream:
        np.savez(stream, x=x, y=y, stratum=job.stratum, design_start=job.start)
    for attempt in range(12):
        try:
            temporary.replace(finished)
            break
        except PermissionError:
            if attempt == 11:
                raise
            sleep(0.25 * (attempt + 1))
    return int(np.isfinite(y[:, :3]).all(axis=1).sum())


def _launch(args, directory, source, attempt):
    prefs = directory / "prefs"
    prefs.mkdir(exist_ok=True)
    env = dict(os.environ, MATLAB_PREFDIR=str(prefs))
    script = (f"addpath('{_escape_matlab(HERE / 'matlab')}'); "
              f"treadsim_label_mat_batches('{args.model}', '{_escape_matlab(source)}', "
              f"'{_escape_matlab(directory)}');")
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    log = directory / "matlab.log"
    with log.open("a", encoding="utf-8") as stream:
        print(f"Starting worker attempt {attempt}", file=stream, flush=True)
        return subprocess.Popen([args.matlab, "-singleCompThread", "-batch", script],
                                stdout=stream, stderr=subprocess.STDOUT, env=env, **kwargs)


def _label_pending(args, work, source, plan):
    processes = {}
    attempts = {}
    pending = {j.number: j for j in plan if not j.paths(work)[2].is_file()}
    all_rows = sum(job.count for job in plan)
    finished_rows = all_rows - sum(job.count for job in pending.values())
    deadline = monotonic() + 1800
    start = monotonic()
    try:
        while pending:
            for number, job in tuple(pending.items()):
                finite = _collect(job, work)
                if finite is None:
                    continue
                del pending[number]
                finished_rows += job.count
                deadline = monotonic() + 1800
                print(f"{args.model} {job.split}/{job.stratum}: {finished_rows:,}/{all_rows:,}, "
                      f"{finite:,}/{job.count:,} finite in shard {number}, {monotonic()-start:.0f} s", flush=True)
            for worker in {j.worker for j in pending.values()}:
                proc = processes.get(worker)
                if proc is not None and proc.poll() is None:
                    continue
                directory = work / "spool" / f"worker_{worker:02}"
                attempts[worker] = attempts.get(worker, 0) + 1
                if attempts[worker] > 3:
                    log = (directory / "matlab.log").read_text(encoding="utf-8", errors="replace")
                    raise RuntimeError(f"{args.model} worker {worker} stalled:\n" + "\n".join(log.splitlines()[-25:]))
                processes[worker] = _launch(args, directory, source, attempts[worker])
            if pending:
                if monotonic() > deadline:
                    raise TimeoutError(f"{args.model}: no MATLAB shard finished in 30 minutes")
                sleep(2)
    finally:
        for proc in processes.values():
            if proc.poll() is None:
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait(timeout=20)


def run(args):
    schema, numerics = load_schema(args.model), DEFAULT_NUMERICS[args.model]
    work = (args.output / args.run_id / args.model).resolve()
    work.mkdir(parents=True, exist_ok=True)
    source = (args.source_dir / SOURCE_NAMES[args.model]).resolve()
    adapter = HERE / "matlab" / f"treadsim_{args.model}_reference.m"
    counts = dict(tune=dict(zip(STRATA, (2**p for p in args.tune_powers))),
                  train=dict(zip(STRATA, (2**p for p in args.train_powers))))
    plan = _plan(counts, 2**args.batch_power, args.workers)
    manifest = dict(model=args.model, seed=args.seed, counts=counts, batch_power=args.batch_power,
                    workers=args.workers, numerics=numerics, schema=schema, shards=len(plan),
                    source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    adapter_sha256=hashlib.sha256(adapter.read_bytes()).hexdigest())
    with _lock(work / "generation.lock"):
        path = work / "manifest.json"
        if path.is_file() and json.loads(path.read_text(encoding="utf-8")) != manifest:
            raise ValueError("The run settings differ from its manifest. Select a new run ID.")
        _atomic_json(path, manifest)
        frozen = work / source.name
        if not frozen.is_file():
            shutil.copyfile(source, frozen)
        if hashlib.sha256(frozen.read_bytes()).hexdigest() != manifest["source_sha256"]:
            raise ValueError(f"Original source snapshot changed: {frozen}")
        print(f"{args.model}: {sum(j.count for j in plan):,} native training/tuning rows in {work}", flush=True)
        _prepare(args, work, schema, numerics, plan)
        _label_pending(args, work, frozen, plan)
        for job in plan:
            for temporary in job.paths(work)[:2]:
                temporary.unlink(missing_ok=True)
        _atomic_json(work / "complete.json", dict(rows=sum(j.count for j in plan), shards=len(plan)))
        print(f"{args.model}: completed every native training and tuning shard", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("--run-id", default="v1")
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--source-dir", type=Path, default=SOURCES)
    parser.add_argument("--seed", type=int, default=94826513)
    parser.add_argument("--train-powers", type=int, nargs=3, default=(20, 18, 17),
                        metavar=("INTERIOR", "SMALL_SLIP", "BOUNDARIES"))
    parser.add_argument("--tune-powers", type=int, nargs=3, default=(14, 13, 12),
                        metavar=("INTERIOR", "SMALL_SLIP", "BOUNDARIES"))
    parser.add_argument("--batch-power", type=int, default=13)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--matlab", default=shutil.which("matlab") or "matlab")
    args = parser.parse_args()
    if min(*args.train_powers, *args.tune_powers, args.batch_power, args.seed) < 0 or args.workers < 1:
        parser.error("The sizes and seed must be nonnegative and workers must be positive")
    if Path(args.run_id).name != args.run_id or args.run_id in ("", ".", ".."):
        parser.error("Use a single directory name for the run ID")
    run(args)


if __name__ == "__main__":
    main()
