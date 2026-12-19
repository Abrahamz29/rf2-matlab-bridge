"""Qualify saved TreadSim surrogates over the released physical input ranges."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
from time import perf_counter

import numpy as np
from scipy.stats import qmc

from .dataset import SOURCES, _label, _portable_labels
from .model import (
    DEFAULT_ARTIFACTS, MODELS, OUTPUTS, SOURCE_NAMES, TRAIL_FORCE_FRACTION,
    TreadSimSurrogate, column_values, feature_bounds, feature_matrix, response_scale,
)
from .validation import compare_curves


FORCES = OUTPUTS[:3]
TARGETS = dict(zip(FORCES, (0.05404926727429351, 0.07047866439490209, 0.30767207630902074)))
CHUNK = 8192


def _ranges(model):
    return [i for i, f in enumerate(model.schema["features"]) if f["name"] not in model.numerics]


def map_sobol(schema, numerics, u):
    """Map uniform Sobol coordinates to the released feature bounds."""
    features = schema["features"]
    x = np.empty((len(u), len(features)))
    j = 0
    for i, f in enumerate(features):
        if f["name"] in numerics:
            x[:, i] = numerics[f["name"]]
            continue
        lo, hi = feature_bounds(f)
        if f["kind"] == "choice":
            choices = np.array(f["values"])
            x[:, i] = choices[(u[:, j] * len(choices)).astype(int)]
        else:
            x[:, i] = lo + (hi - lo) * u[:, j]
            if f["kind"] == "int":
                x[:, i] = np.rint(x[:, i])
        j += 1
    return x


def _batch_design(model, power, seed):
    u = qmc.Sobol(len(_ranges(model)), scramble=True, seed=seed).random_base2(power)
    return map_sobol(model.schema, model.numerics, u), u


def make_design(model, point_power, profile_power, steps, seed):
    features = model.schema["features"]
    active = _ranges(model)
    continuous = [i for i in active if features[i]["kind"] != "choice"]
    names = {f["name"]: i for i, f in enumerate(features)}
    interior, _ = _batch_design(model, point_power, seed)
    faces = []
    for j, i in enumerate(continuous):
        for side, endpoint in enumerate(feature_bounds(features[i])):
            x, _ = _batch_design(model, 6, seed + 100 + 2 * j + side)
            x[:, i] = endpoint
            faces.append(x)
    corners, unit = _batch_design(model, 9, seed + 5)
    for j, i in enumerate(active):
        if i in continuous:
            lo, hi = feature_bounds(features[i])
            corners[:, i] = np.where(unit[:, j] < 0.5, lo, hi)
    low, unit = _batch_design(model, 11, seed + 6)
    turn = "aphit" if "aphit" in names else "curvature"
    for j, (name, width) in enumerate((("kappa", 0.025), ("alphadeg", 1.5),
                                       (turn, 0.02), ("gammadeg", 2))):
        low[:, names[name]] = (2 * unit[:, j] - 1) * width
        low[j::8, names[name]] = 0

    anchors, _ = _batch_design(model, profile_power, seed + 7)
    axes = np.resize(continuous, len(anchors))
    rng = np.random.default_rng(seed + 8)
    rng.shuffle(axes)
    curves = np.broadcast_to(anchors[:, None, :], (len(anchors), steps, len(features))).copy()
    records = []
    for j, i in enumerate(axes):
        f = features[i]
        lo, hi = feature_bounds(f)
        curves[j, :, i] = np.linspace(lo, hi, steps)
        if lo < 0 < hi:
            zero = np.abs(curves[j, :, i]).argmin()
            curves[j, zero, i] = 0
        records.append(dict(axis=f["name"], start=j * steps, size=steps, profile="sobol"))
    blocks = dict(interior=interior, faces=np.vstack(faces), corners=corners, low_slip=low,
                  curves=curves.reshape(-1, len(features)))
    for x in blocks.values():
        feature_matrix(model.schema, x, model.numerics)
    return blocks, records


def _stats(values):
    levels = (0.5, 0.9, 0.95, 0.99, 0.999, 1)
    names = ("median", "p90", "p95", "p99", "p999", "max")
    return {key: float(value) for key, value in zip(names, np.quantile(values, levels))} if len(values) else {}


def _point_summary(x, reference, prediction, schema):
    good_ref = np.isfinite(reference[:, :3]).all(axis=1)
    good_pred = np.isfinite(prediction[:, :3]).all(axis=1)
    comparable = good_ref & good_pred
    error = np.abs(prediction[comparable, :3] - reference[comparable, :3])
    scaled = 100 * error / response_scale(x[comparable], schema)
    output = dict(rows=len(x), finite_reference=int(good_ref.sum()), finite_prediction=int(good_pred.sum()),
                  comparable=int(comparable.sum()), forces={})
    columns = np.flatnonzero(comparable)
    for i, name in enumerate(FORCES):
        values = output["forces"][name] = dict(absolute=_stats(error[:, i]), scale_percent=_stats(scaled[:, i]))
        if len(columns):
            row = int(columns[np.argmax(scaled[:, i])])
            values["worst"] = dict(row=row, reference=float(reference[row, i]),
                                   prediction=float(prediction[row, i]),
                                   inputs={f["name"]: float(v) for f, v in zip(schema["features"], x[row])})
    fz = column_values(x, schema)["Fz"]
    trail_reference = good_ref & np.isfinite(reference[:, 3]) & (np.abs(reference[:, 1]) >= TRAIL_FORCE_FRACTION * fz)
    usable = trail_reference & good_pred & np.isfinite(prediction[:, 3])
    trail_error = 1000 * np.abs(prediction[usable, 3] - reference[usable, 3])
    output["trail"] = dict(reference_available=int(trail_reference.sum()), comparable=int(usable.sum()),
                           absolute_error_mm=_stats(trail_error))
    return output


def _curve_quality(comparison):
    quality = {}
    incomplete = sum(case["usable_force_points"] != case["size"]
                     or case["usable_prediction_points"] != case["size"] for case in comparison["curves"])
    for name in FORCES:
        values = comparison["curve_summary"][name]
        above = []
        for j, case in enumerate(comparison["curves"]):
            value = case["max_error_pct_reference_peak"][name]
            if value is not None and value > TARGETS[name]:
                above.append(j)
        quality[name] = dict(**values, target=TARGETS[name], curves_above=len(above),
                             incomplete_curves=incomplete,
                             p90_pass=incomplete == 0 and values.get("p90", np.inf) <= TARGETS[name])
    return quality


def _predict(model, x):
    return np.vstack([model.predict(x[i:i + CHUNK]) for i in range(0, len(x), CHUNK)])


def _write_json(path, results):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def _native_indices(blocks, mode, native_count, saved, schema, records):
    if mode == "native":
        return {key: (np.arange(min(len(x), native_count)) if key == "interior"
                      else np.linspace(0, len(x) - 1, min(len(x), 128), dtype=int))
                for key, x in blocks.items() if key != "curves"}
    indices = {}
    for key, x in blocks.items():
        ref, pred = saved[f"{key}_reference"], saved[f"{key}_prediction"]
        comparable = np.isfinite(ref[:, :3]).all(axis=1) & np.isfinite(pred[:, :3]).all(axis=1)
        error = np.where(comparable[:, None], np.abs(ref[:, :3] - pred[:, :3]), -np.inf)
        absolute = np.argsort(error, axis=0)[-8:]
        scaled = np.argsort(error / response_scale(x, schema), axis=0)[-24:]
        invalid = np.flatnonzero(~comparable)[:24]
        indices[key] = np.unique(np.concatenate((scaled.ravel(), absolute.ravel(), invalid)))
    reference, prediction = saved["curves_reference"], saved["curves_prediction"]
    comparison = compare_curves(blocks["curves"], reference, prediction, schema, records)
    worst_rows = []
    for i, name in enumerate(FORCES):
        candidates = [(case["max_error_pct_reference_peak"][name], case) for case in comparison["curves"]
                      if case["max_error_pct_reference_peak"][name] is not None]
        for _, case in sorted(candidates, key=lambda pair: pair[0], reverse=True)[:12]:
            start, end = case["start"], case["start"] + case["size"]
            point = np.argmax(np.abs(reference[start:end, i] - prediction[start:end, i]))
            worst_rows.append(start + point)
    indices["curves"] = np.union1d(indices["curves"], worst_rows).astype(int)
    return indices


def run(args):
    model = TreadSimSurrogate(args.model, args.artifacts)
    source = args.source_dir / SOURCE_NAMES[args.model]
    artifact = args.artifacts / f"{args.model}.npz"
    blocks, records = make_design(model, args.point_power, args.profile_power, args.steps, args.seed)
    settings = dict(model=args.model, seed=args.seed, point_power=args.point_power, profile_power=args.profile_power,
                    curve_steps=args.steps, native_count=args.native_count, numerics=model.numerics,
                    schema_sha256=hashlib.sha256(json.dumps(model.schema, sort_keys=True).encode()).hexdigest(),
                    artifact_sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
                    source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    key = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:14]
    work = args.output / args.model / key
    (work / args.mode).mkdir(parents=True, exist_ok=True)
    print(f"{args.model} {args.mode}: {work.resolve()}", flush=True)
    elapsed = perf_counter()
    if args.mode == "portable":
        saved = {}
        summary = {}
        predicted = {}
        for name, x in blocks.items():
            prediction = _predict(model, x)
            reference = _portable_labels(args.model, _mkdir(work / name), source, x, args.workers)
            saved[f"{name}_reference"], saved[f"{name}_prediction"] = reference, prediction
            summary[name] = _point_summary(x, reference, prediction, model.schema)
            predicted[name] = prediction
            print(f"{args.model} {name}: {summary[name]['comparable']:,}/{len(x):,} finite, "
                  f"{perf_counter() - elapsed:.0f} s", flush=True)
        curves = compare_curves(blocks["curves"], saved["curves_reference"], predicted["curves"], model.schema, records)
        curve_quality = _curve_quality(curves)
        print("Curve P90 (%):", {name: v.get("p90") for name, v in curve_quality.items()}, flush=True)
        temporary = work / "portable" / "predictions.tmp.npz"
        np.savez_compressed(temporary, **saved)
        temporary.replace(work / "portable" / "predictions.npz")
        report = dict(settings=settings, reference="portable archived equations", point_summary=summary,
                      curve_quality=curve_quality, **curves)
        if args.model == "pacejka":
            for label, rigid in (("compliant", 0), ("rigid", 1)):
                select = column_values(blocks["interior"], model.schema)["rigid"] == rigid
                report[label] = _point_summary(blocks["interior"][select], saved["interior_reference"][select],
                                               saved["interior_prediction"][select], model.schema)
    else:
        import numba

        numba.set_num_threads(min(args.workers, numba.config.NUMBA_NUM_THREADS))
        saved = {}
        if args.mode == "worst":
            with np.load(work / "portable" / "predictions.npz", allow_pickle=False) as data:
                saved = dict(data)
        indices = _native_indices(blocks, args.mode, args.native_count, saved, model.schema, records)
        x = np.vstack([blocks[name][rows] for name, rows in indices.items()])
        selection = hashlib.sha256(x.tobytes()).hexdigest()
        labels = _mkdir(work / args.mode / f"labels-{selection[:14]}")
        native = _label(args.model, source, labels / "matlab", x, args.workers, args.matlab)
        predicted = _predict(model, x)
        portable = _portable_labels(args.model, labels, source, x, args.workers)
        extra = {}
        if args.model == "de_hoogh":
            from .de_hoogh_reference import evaluate_condensed, evaluate_with_diagnostics

            extra["full_iterations"] = evaluate_with_diagnostics(x)[:, 7]
            extra["fallback"] = ~np.isfinite(evaluate_condensed(x, model._contact_budget)[:, :3]).all(axis=1)
        np.savez_compressed(work / args.mode / "predictions.npz", x=x, native=native,
                            portable=portable, prediction=predicted, **extra)
        summary = {}
        first = 0
        for name, rows in indices.items():
            group = slice(first, first + len(rows))
            summary[name] = dict(surrogate=_point_summary(x[group], native[group], predicted[group], model.schema),
                                 portable=_point_summary(x[group], native[group], portable[group], model.schema))
            if extra:
                summary[name]["fallback_points"] = int(extra["fallback"][group].sum())
                iterations = extra["full_iterations"][group]
                summary[name]["full_reference_iterations"] = _stats(iterations[np.isfinite(iterations)])
            first = group.stop
        report = dict(settings=settings, reference="archived MATLAB function via project adapter",
                      point_summary=summary, rows=len(x), selection_sha256=selection)
        print(f"{args.model} {args.mode}: {len(x):,} MATLAB rows", flush=True)
    report["elapsed_seconds"] = perf_counter() - elapsed
    destination = work / args.mode / "report.json"
    _write_json(destination, report)
    print(f"Report: {destination.resolve()}", flush=True)


def _mkdir(path):
    path.mkdir(parents=True, exist_ok=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("mode", choices=("portable", "native", "worst"))
    parser.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS)
    parser.add_argument("--source-dir", type=Path, default=SOURCES)
    parser.add_argument("--output", type=Path, default=DEFAULT_ARTIFACTS / "sobol-validation")
    parser.add_argument("--seed", type=int, default=58120837)
    parser.add_argument("--point-power", type=int, default=16)
    parser.add_argument("--profile-power", type=int, default=9)
    parser.add_argument("--steps", type=int, default=121)
    parser.add_argument("--native-count", type=int, default=4096)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--matlab", default=shutil.which("matlab") or "matlab")
    args = parser.parse_args()
    if min(args.point_power, args.profile_power, args.seed) < 0 or min(args.workers, args.native_count) < 1:
        parser.error("The sizes and seed must be nonnegative and workers and native count must be positive")
    if args.steps < 3:
        parser.error("A curve needs at least three points")
    run(args)


if __name__ == "__main__":
    main()
