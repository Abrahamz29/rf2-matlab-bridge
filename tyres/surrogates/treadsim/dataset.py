"""Reproduce the training and validation batches using the MATLAB originals."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

import numpy as np
from scipy.stats import qmc

from .model import (
    HERE, MODELS, REPO, SOURCE_NAMES, default_values, feature_bounds,
    feature_matrix, load_schema,
)


DEFAULT_WORK = REPO / "tyres" / "cache" / "treadsim-surrogates"
SOURCES = REPO / "output" / "treadsim-originale"
CHUNK_SIZE = 2048
DEFAULT_NUMERICS = {
    "pacejka": {"n": 128, "nrow": 3, "iitend": 12},
    "de_hoogh": {"nbristle": 90, "nrow": 3, "nbeamelem": 360, "iitend": 60},
}


def _design(schema, size, seed, training, numerics):
    features = schema["features"]
    q = qmc.Sobol(len(features) + 2, scramble=True, seed=seed)
    u = q.random_base2((size - 1).bit_length())[:size]
    points = np.empty((size, len(features)), dtype=float)
    for i, f in enumerate(features):
        if f["name"] in numerics:
            points[:, i] = numerics[f["name"]]
            continue
        bounds = feature_bounds(f)
        lo, hi = bounds
        z = u[:, i]
        if f["kind"] == "choice":
            choices = np.asarray(f["values"])
            points[:, i] = choices[(z * len(choices)).astype(int)]
            continue
        if lo > 0 and hi / lo >= 6 and f["kind"] == "float":
            column = lo * (hi / lo) ** z
        else:
            column = lo + z * (hi - lo)
        if training:
            near = u[:, -2] < (0.50 if f["group"] == "operating" else 0.28)
            center = 0 if f["name"] in ("alphadeg", "kappa", "gammadeg", "aphit", "curvature") else f["default"]
            column[near] = center + 0.29 * (column[near] - center)
            if f["group"] != "operating":
                column[u[:, -2] < 0.10] = f["default"]
            if f["name"] in ("alphadeg", "kappa", "aphit", "curvature"):
                column[u[:, -1] < 0.025] = 0
        if f["kind"] == "int":
            column = np.rint(column)
        points[:, i] = np.clip(column, lo, hi)
    return feature_matrix(schema, points, numerics)


def _curves(schema, profiles, steps, seed, numerics):
    features = schema["features"]
    axes = [i for i, f in enumerate(features) if f["name"] not in numerics]
    rng = np.random.default_rng(seed)
    anchors = _design(schema, profiles, seed, training=False, numerics=numerics)
    defaults = np.array(list({**default_values(schema), **numerics}.values()))
    for i, f in enumerate(features):
        if f["kind"] == "float":
            anchors[:, i] = defaults[i] + 0.32 * (anchors[:, i] - defaults[i])
    index = {f["name"]: i for i, f in enumerate(features)}
    for name in ("alphadeg", "gammadeg", "aphit", "curvature", "kappa"):
        if name in index:
            anchors[: max(1, profiles // 2), index[name]] *= 0.15
    grid = []
    records = []
    for i, anchor in enumerate(anchors):
        for axis in axes if i == 0 else (axes[(i - 1) % len(axes)],):
            f = features[axis]
            row = defaults if i == 0 else anchor
            x = np.broadcast_to(row, (steps, len(features))).copy()
            lo, hi = feature_bounds(f)
            if i == 0:
                # Common straight-path curves also exercise the sharp small-slip response.
                for name in ("aphit", "curvature", "alphadeg", "kappa"):
                    if name in index:
                        x[:, index[name]] = 0
                if f["group"] != "operating":
                    x[:, index["alphadeg"]] = 4
                    x[:, index["kappa"]] = 0.06
            if f["kind"] == "choice":
                options = np.array(f["values"])
                x[:, axis] = options[np.rint(np.linspace(0, len(options) - 1, steps)).astype(int)]
            else:
                z = np.linspace(0, 1, steps)
                if i > 0:
                    z[1:-1] += rng.uniform(-0.15, 0.15, steps - 2) / (steps - 1)
                x[:, axis] = np.clip(lo + z * (hi - lo), lo, hi)
                if f["kind"] == "int":
                    x[:, axis] = np.rint(x[:, axis])
            grid.append(x)
            records.append({"axis": f["name"], "start": (len(grid) - 1) * steps, "size": steps,
                            "profile": "nominal" if i == 0 else "held_out"})
    return feature_matrix(schema, np.vstack(grid), numerics), records


def _anchored_training(schema, size, seed, numerics):
    """Include partially frozen tyre setups and dense variations at user defaults."""
    data = _design(schema, size, seed, training=True, numerics=numerics)
    rng = np.random.default_rng(seed)
    defaults = np.array(list({**default_values(schema), **numerics}.values()))
    for i, f in enumerate(schema["features"]):
        if f["group"] != "operating":
            data[rng.random(size) < 0.65, i] = defaults[i]
    index = {f["name"]: i for i, f in enumerate(schema["features"])}
    for name in ("aphit", "curvature", "kappa", "alphadeg"):
        if name in index:
            data[rng.random(size) < 0.35, index[name]] = 0
    return data


def _low_slip_design(schema, size, seed, numerics):
    features = schema["features"]
    rng = np.random.default_rng(seed + 11)
    points = _design(schema, size, seed, training=False, numerics=numerics)
    defaults = default_values(schema)
    names = {f["name"]: i for i, f in enumerate(features)}
    u = qmc.Sobol(7, scramble=True, seed=seed + 1).random_base2((size - 1).bit_length())[:size]
    typical = u[:, 0] < 0.6
    isolate = u[:, 0] < 0.15
    tyre = [f for f in features if f["group"] == "tyre"]
    varied = (u[:, 6] * len(tyre)).astype(int)
    for i, f in enumerate(tyre):
        j = names[f["name"]]
        default = defaults[f["name"]]
        mixed = typical & ~isolate
        points[mixed, j] = default + 0.38 * (points[mixed, j] - default)
        points[isolate & (varied != i), j] = default
    for name in ("Fz", "Vc", "Pinfl"):
        j = names[name]
        points[typical, j] = defaults[name] + 0.55 * (points[typical, j] - defaults[name])
    almost_longitudinal = u[:, 1] < 0.28
    almost_lateral = u[:, 1] > 0.73
    joint_small = ~(almost_longitudinal | almost_lateral)
    alpha = names["alphadeg"]
    kappa = names["kappa"]
    alpha_small = (2 * u[:, 2] - 1) * np.where(almost_longitudinal, 0.75, 3.5)
    kappa_small = (2 * u[:, 3] - 1) * np.where(almost_lateral, 0.011, 0.035)
    points[~almost_lateral, alpha] = alpha_small[~almost_lateral] - points[~almost_lateral, names["alphaply"]]
    points[~almost_longitudinal, kappa] = kappa_small[~almost_longitudinal]
    points[joint_small & (u[:, 4] < 0.06), kappa] = 0
    points[typical, names["gammadeg"]] *= 0.52
    points[typical, names["curvature"]] *= 0.32
    points[rng.random(size) < 0.15, names["curvature"]] = 0
    return feature_matrix(schema, points, numerics)


def _escape_matlab(path):
    return str(path).replace("'", "''")


def _matlab_run(model, source, worker, matlab):
    prefs = worker / "prefs"
    prefs.mkdir(exist_ok=True)
    env = dict(os.environ, MATLAB_PREFDIR=str(prefs))
    script = (
        f"addpath('{_escape_matlab(HERE / 'matlab')}'); "
        f"treadsim_label_batches('{model}', '{_escape_matlab(source)}', '{_escape_matlab(worker)}');"
    )
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    expected = [worker / f"label_{path.name[6:]}" for path in worker.glob("input_*.csv")]
    with (worker / "matlab.log").open("a", encoding="utf-8") as log:
        process = subprocess.Popen(
            [matlab, "-singleCompThread", "-batch", script],
            env=env, stdout=log, stderr=subprocess.STDOUT, **kwargs,
        )
        completed = 0
        deadline = time.monotonic() + 900
        try:
            while process.poll() is None:
                available = sum(path.is_file() for path in expected)
                if available == len(expected):
                    # Completed CSVs were published atomically by the MATLAB driver.
                    # Some Windows launchers linger after the last result is written.
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        process.terminate()
                        process.wait()
                    break
                if available > completed:
                    completed = available
                    deadline = time.monotonic() + 900
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"MATLAB worker {worker.name}: no completed labels for 15 minutes")
                time.sleep(1)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait()
    if not all(path.is_file() for path in expected):
        tail = (worker / "matlab.log").read_text(encoding="utf-8", errors="replace").splitlines()[-18:]
        raise RuntimeError(f"MATLAB worker {worker.name} missed label batches:\n" + "\n".join(tail))


def _label(model, source, folder, x, workers, matlab):
    folder.mkdir(parents=True, exist_ok=True)
    starts = list(range(0, len(x), CHUNK_SIZE))
    workers = min(workers, len(starts))
    jobs = []
    for batch, start in enumerate(starts):
        worker = folder / f"worker_{batch % workers:02}"
        worker.mkdir(exist_ok=True)
        csv = worker / f"input_{batch:04}.csv"
        if not csv.exists():
            tmp = csv.with_suffix(".tmp")
            np.savetxt(tmp, x[start:start + CHUNK_SIZE], delimiter=",", fmt="%.16g")
            tmp.replace(csv)
        jobs.append((worker, worker / f"label_{batch:04}.csv"))
    pending = {worker for worker, label in jobs if not label.is_file()}
    if pending:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_matlab_run, model, source, worker, matlab) for worker in pending]
            for future in futures:
                future.result()
    chunks = [np.genfromtxt(label, delimiter=",", ndmin=2) for _, label in jobs]
    y = np.vstack(chunks)
    if y.shape != (len(x), 4):
        raise ValueError(f"{folder.name}: unexpected reference shape {y.shape}")
    return y


def _portable_labels(model, work, source, x, workers):
    import numba

    ref = importlib.import_module(f".{model}_reference", __package__)
    evaluator = ref.evaluate_pacejka if model == "pacejka" else ref.evaluate
    expected_source_hashes = {
        "pacejka": "f928faab852a2bf2058c23fbd4f72c3ed6516645fdaf234c0cddaebd9e3ee144",
        "de_hoogh": "b564e58163d8172cae7c0831595266f6ad6f5949f03224734dbc1f06a1d18084",
    }
    source_bytes = source.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(source_bytes).hexdigest() != expected_source_hashes[model]:
        raise ValueError(f"{model}: the portable evaluator is tied to the archived source text")
    numba.set_num_threads(min(workers, numba.config.NUMBA_NUM_THREADS))
    cache = work / "portable_labels.npy"
    if cache.is_file():
        return np.load(cache, allow_pickle=False)
    labels = []
    for start in range(0, len(x), 16384):
        labels.append(evaluator(x[start:start + 16384]))
        print(f"{model}: portable reference {min(len(x), start + 16384):,}/{len(x):,}", flush=True)
    y = np.vstack(labels)
    if y.shape != (len(x), 4):
        raise ValueError(f"{model}: unexpected portable reference shape {y.shape}")
    tmp = cache.with_suffix(".tmp.npy")
    np.save(tmp, y)
    tmp.replace(cache)
    return y


def make_dataset(model, work, train_size, val_size, curve_profiles, curve_steps, seed, workers,
                 matlab, source_dir, backend, matlab_validation, numerics):
    schema = load_schema(model)
    numerics = {**DEFAULT_NUMERICS[model], **numerics}
    numerical_names = {f["name"] for f in schema["features"] if f["group"] == "numerical"}
    if numerics.keys() != numerical_names:
        raise ValueError(f"Fixed numerical settings must be exactly {sorted(numerical_names)}")
    feature_matrix(schema, {}, numerics)
    source = (source_dir / SOURCE_NAMES[model]).resolve(strict=True)
    adapter_files = sorted((HERE / "matlab").glob(f"*{model}*.m"))
    adapter_files.append(HERE / "matlab" / "treadsim_label_batches.m")
    if backend == "portable":
        adapter_files.append(HERE / f"{model}_reference.py")
    signature = dict(
        schema=schema, source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        code_sha256=hashlib.sha256(
            b"".join(path.read_bytes() for path in [Path(__file__), *adapter_files])
        ).hexdigest(),
        train_size=train_size, val_size=val_size, curve_profiles=curve_profiles,
        curve_steps=curve_steps, seed=seed, workers=workers,
        training_reference=backend,
        validation_reference="matlab" if matlab_validation or backend == "matlab" else "portable",
        numerics=numerics,
    )
    signature_json = json.dumps(signature, sort_keys=True)
    run = work.resolve() / model / hashlib.sha256(signature_json.encode()).hexdigest()[:16]
    run.mkdir(parents=True, exist_ok=True)
    ready = run / "dataset.npz"
    if ready.is_file():
        return ready
    general = train_size * 7 // 8
    train = np.vstack((_design(schema, general, seed, training=True, numerics=numerics),
                       _anchored_training(schema, train_size - general, seed + 101, numerics)))
    validation = _design(schema, val_size, seed + 501, training=False, numerics=numerics)
    curves, curve_info = _curves(schema, curve_profiles, curve_steps, seed + 1001, numerics)
    points = np.vstack((train, validation, curves))
    print(f"{model}: labeling {len(points):,} points ({backend}) in {run}", flush=True)
    if backend == "matlab":
        labels = _label(model, source, run, points, workers, matlab)
    elif matlab_validation:
        training_labels = _portable_labels(model, run, source, train, workers)
        validation_labels = _label(model, source, run, points[len(train):], workers, matlab)
        labels = np.vstack((training_labels, validation_labels))
    else:
        labels = _portable_labels(model, run, source, points, workers)
    split = len(train) + len(validation)
    tmp = run / "dataset.tmp.npz"
    np.savez_compressed(
        tmp, train_x=train, train_y=labels[:len(train)],
        validation_x=validation, validation_y=labels[len(train):split],
        curve_x=curves, curve_y=labels[split:], curve_info=json.dumps(curve_info),
        signature=signature_json,
    )
    tmp.replace(ready)
    return ready


def augment_low_slip(base_dataset, work, source_dir, size, seed, workers):
    with np.load(base_dataset, allow_pickle=False) as base:
        source_info = json.loads(base["signature"].item())
        schema = load_schema("de_hoogh")
        if source_info["schema"] != schema:
            raise ValueError("The small-slip design requires a de Hoogh source dataset")
        numerics = source_info["numerics"]
        source = (source_dir / SOURCE_NAMES["de_hoogh"]).resolve(strict=True)
        source_info["low_slip_samples"] = size
        source_info["low_slip_seed"] = seed
        metadata = json.dumps(source_info, sort_keys=True)
        run = work.resolve() / "de_hoogh" / hashlib.sha256(metadata.encode()).hexdigest()[:16]
        run.mkdir(parents=True, exist_ok=True)
        ready = run / "dataset.npz"
        if ready.exists():
            return ready
        extra = _low_slip_design(schema, size, seed, numerics)
        labels = _portable_labels("de_hoogh", run, source, extra, workers)
        tmp = run / "dataset.tmp.npz"
        data = {field: base[field] for field in base.files if field not in ("train_x", "train_y", "signature")}
        np.savez_compressed(tmp, train_x=np.vstack((base["train_x"], extra)),
                            train_y=np.vstack((base["train_y"], labels)), signature=metadata, **data)
        tmp.replace(ready)
        return ready


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    parser.add_argument("--source-dir", type=Path, default=SOURCES)
    parser.add_argument("--matlab", default=shutil.which("matlab") or "matlab")
    parser.add_argument("--backend", choices=("portable", "matlab"), default="matlab")
    parser.add_argument("--matlab-validation", action="store_true")
    parser.add_argument("--append-small-slip", type=Path, metavar="DATASET")
    parser.add_argument("--numeric", action="append", default=[], metavar="NAME=VALUE")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--train-size", type=int, default=131072)
    parser.add_argument("--val-size", type=int, default=4096)
    parser.add_argument("--curve-profiles", type=int, default=36)
    parser.add_argument("--curve-steps", type=int, default=101)
    parser.add_argument("--seed", type=int, default=1974)
    args = parser.parse_args()
    if args.train_size < 8 or args.val_size < 2 or args.curve_profiles < 1 or args.curve_steps < 2 or args.workers < 1:
        parser.error("Provide at least 8 training points, 2 validation points, 1 curve with 2 steps, and 1 worker")
    options = vars(args)
    assignments = options.pop("numeric")
    base_dataset = options.pop("append_small_slip")
    if base_dataset:
        if args.model != "de_hoogh" or assignments:
            parser.error("--append-small-slip requires de_hoogh and preserves the existing numerics")
        dataset = augment_low_slip(base_dataset, args.work, args.source_dir, args.train_size,
                                   args.seed, args.workers)
        print(f"Dataset: {dataset}")
        return
    try:
        options["numerics"] = {name: int(value) for name, value in (x.split("=", 1) for x in assignments)}
    except ValueError:
        parser.error("--numeric expects an integer NAME=VALUE")
    dataset = make_dataset(**options)
    print(f"Dataset: {dataset}")


if __name__ == "__main__":
    main()
