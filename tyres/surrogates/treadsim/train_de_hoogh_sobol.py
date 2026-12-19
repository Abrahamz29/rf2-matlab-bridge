"""Train and measure a de Hoogh fit from completed native MATLAB shards."""

import argparse
import json
import math
from pathlib import Path
import re
from time import perf_counter, sleep

import numpy as np

from .dataset import DEFAULT_NUMERICS, _design
from .de_hoogh_sobol import DeHooghSobolSurrogate, ENCODING, signed_features
from .model import (
    OUTPUTS, TRAIL_FORCE_FRACTION, TreadSimSurrogate, check_training_schema,
    column_values, feature_matrix, legacy_training_schema, load_schema, response_scale,
)
from .validation import compare_curves


STRATA = ("interior", "small_slip", "boundaries")
NUMERICS = DEFAULT_NUMERICS["de_hoogh"]
SCHEMA = load_schema("de_hoogh")
COMPLETE_BATCH = re.compile(r"batch_[0-9]{6}\.npz")


def _batch_paths(directory):
    return sorted(path for path in directory.glob("batch_*.npz") if COMPLETE_BATCH.fullmatch(path.name))


def _corpus_schema(directory):
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        return legacy_training_schema("de_hoogh")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["model"] != "de_hoogh" or manifest["numerics"] != NUMERICS:
        raise ValueError(f"Incompatible native de Hoogh manifest {manifest_path}")
    schema = manifest["schema"]
    check_training_schema(SCHEMA, schema)
    return schema


def _read_shard(path, schema):
    if not COMPLETE_BATCH.fullmatch(path.name):
        raise ValueError(f"Expected a published native Sobol batch, got {path}")
    with np.load(path, allow_pickle=False) as data:
        x, y = data["x"], data["y"]
        stratum = str(data["stratum"].item())
        design_start = data["design_start"].item()
    if (x.ndim != 2 or x.shape[1] != len(schema["features"]) or y.shape != (len(x), 4)
            or x.dtype != np.float64 or y.dtype != np.float64 or len(x) == 0
            or stratum not in STRATA or not isinstance(design_start, int) or design_start < 0):
        raise ValueError(f"Invalid native Sobol shard {path}")
    return feature_matrix(schema, x, NUMERICS), y, stratum, design_start


def _record_range(ranges, stratum, start, count, path):
    end = start + count
    blocks = ranges[stratum]
    if any(max(start, lower) < min(end, upper) for lower, upper in blocks):
        raise ValueError(f"Overlapping Sobol chunks within {stratum}: {path}")
    blocks.append((start, end))


def _native_targets(x, y, late, schema):
    from .train_de_hoogh import _targets

    return np.column_stack((_targets(x, y, schema), late)).astype(np.float32)


def _collect(directory, seen, ranges, weight_late, schema, max_shards=None):
    import torch

    count = 0
    pending = [path for path in _batch_paths(directory) if path not in seen]
    for path in pending[:max_shards]:
        x, y, stratum, start = _read_shard(path, schema)
        _record_range(ranges, stratum, start, len(x), path)
        finite = np.isfinite(y[:, :3]).all(axis=1)
        num_native = len(finite)
        x, y = x[finite], y[finite]
        late = np.zeros(len(x), dtype=bool)
        if weight_late and len(x):
            from .de_hoogh_reference import evaluate_condensed

            # The route only controls sample weights and diagnostic groups.
            # Every response target comes from a native MATLAB label.
            late = ~np.isfinite(evaluate_condensed(x, 10)[:, :3]).all(axis=1)
        features, basis = signed_features(x, schema)
        inputs = np.column_stack((features, basis))
        target = _native_targets(x, y, late, schema)
        seen[path] = (torch.from_numpy(inputs).cuda(), torch.from_numpy(target).cuda(), stratum, num_native)
        count += 1
        if count % 8 == 0:
            print(f"Indexed {len(seen)} native {directory.name} shards, {_rows(seen):,} usable rows", flush=True)
    return count


def _criterion(prediction, target, late_weight):
    import torch
    from torch.nn import functional as f

    lever = target[:, 4]
    moment = prediction[:, 2] - lever * prediction[:, 0] * prediction[:, 1]
    moment_scale = 1 + 0.12 * lever
    forces = f.smooth_l1_loss(prediction[:, :2], target[:, :2], beta=0.012, reduction="none")
    forces = forces * (1 + 0.06 / (0.03 + target[:, :2].abs()))
    moments = f.smooth_l1_loss(moment / moment_scale, target[:, 2] / moment_scale,
                               beta=0.012, reduction="none")
    correction = f.smooth_l1_loss(prediction[:, 2], target[:, 3], beta=0.015, reduction="none")
    weight = torch.lerp(torch.ones_like(lever), late_weight, target[:, 5])
    return ((forces.mean(dim=1) + 0.8 * moments + 0.2 * correction) * weight).mean()


def _normalize(raw, offset, spread):
    import torch

    n = len(offset)
    return torch.cat(((raw[:, :n] - offset) / spread, raw[:, n:]), dim=1)


def _device_sets(entries, offset, spread):
    import torch

    sets = {}
    for stratum in STRATA:
        group = [(x, y) for x, y, t, _ in entries.values() if t == stratum and len(x)]
        if group:
            x, y = (torch.cat(chunks) for chunks in zip(*group))
            sets[stratum] = (_normalize(x, offset, spread), y)
    return sets


def _rows(entries):
    return sum(len(x) for x, _, _, _ in entries.values())


def _native_rows(entries):
    return sum(n for _, _, _, n in entries.values())


def _tune(net, sets, late_weight, batch):
    import torch

    metrics = {}
    net.eval()
    with torch.no_grad():
        for stratum, (x, y) in sets.items():
            pred = torch.cat([net(piece) for piece in x.split(batch)])
            loss = _criterion(pred, y, late_weight).item()
            moment = pred[:, 2] - y[:, 4] * pred[:, 0] * pred[:, 1]
            abs_error = (torch.column_stack((pred[:, :2], moment)) - y[:, :3]).abs().cpu().numpy() * 100
            late = y[:, 5].cpu().numpy() > 0
            metrics[stratum] = dict(rows=len(x), loss=loss, p90_percent=np.quantile(abs_error, 0.90, axis=0).tolist(),
                                    late_rows=int(late.sum()), late_p90_percent=(
                                        np.quantile(abs_error[late], 0.90, axis=0).tolist() if late.any() else None))
    net.train()
    score = np.mean([part["loss"] for part in metrics.values()])
    return float(score), metrics


def _save(path, net, offset, spread, report, schema):
    path.parent.mkdir(parents=True, exist_ok=True)
    layers = [*net.layers, net.output]
    data = dict(offset=offset.cpu().numpy(), spread=spread.cpu().numpy(), layer_count=len(layers),
                encoding=ENCODING, schema=json.dumps(schema), numerics=json.dumps(NUMERICS),
                training=json.dumps(report, allow_nan=False))
    for i, layer in enumerate(layers):
        data[f"weight{i}"] = layer.weight.detach().cpu().numpy().T
        data[f"bias{i}"] = layer.bias.detach().cpu().numpy()
    temporary = path.with_suffix(".writing.npz")
    np.savez_compressed(temporary, **data)
    # Windows readers can briefly hold the previous checkpoint open while
    # they copy a snapshot. Preserve the completed write and retry the rename.
    for attempt in range(10):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            if attempt == 9:
                raise
            sleep(0.15)


def _resume(path, net, args):
    import torch

    with np.load(path, allow_pickle=False) as data:
        report = json.loads(data["training"].item())
        if (data["encoding"].item() != ENCODING or report["width"] != args.width
                or report["depth"] != args.depth or report["seed"] != args.seed
                or data["offset"].size != net.feature_count):
            raise ValueError("Warm restart uses a different Sobol training configuration")
        with torch.no_grad():
            for i, layer in enumerate([*net.layers, net.output]):
                layer.weight.copy_(torch.from_numpy(data[f"weight{i}"].T.copy()))
                layer.bias.copy_(torch.from_numpy(data[f"bias{i}"]))
        return torch.from_numpy(data["offset"]).cuda(), torch.from_numpy(data["spread"]).cuda()


def _wait_for_start(args, corpus, tuning, train_ranges, tune_ranges):
    schema = None
    while True:
        if schema is None and (_batch_paths(args.data / "train") or _batch_paths(args.data / "tune")):
            schema = _corpus_schema(args.data)
        if schema is not None:
            _collect(args.data / "train", corpus, train_ranges, args.late_weight > 1, schema, max_shards=3)
            _collect(args.data / "tune", tuning, tune_ranges, args.late_weight > 1, schema)
            if _rows(corpus) >= args.batch_size and _rows(tuning):
                return schema
        if not args.expect_train:
            raise ValueError("Expected at least one full train batch and a nonempty native tune split")
        print(f"Waiting for completed MATLAB shards, train={_rows(corpus):,}, tune={_rows(tuning):,}", flush=True)
        sleep(args.poll)


def fit(args):
    import numba
    import torch

    from .train import _capture_update
    from .train_de_hoogh import FactoredNetwork

    if not torch.cuda.is_available():
        raise RuntimeError("The native Sobol training implementation requires CUDA")
    if (args.late_weight < 1 or args.epochs < 1 or args.partial_epochs < 1 or args.poll <= 0
            or args.batch_size < 1 or args.width < 1 or args.depth < 1 or args.tune_every < 1
            or args.numba_threads < 1 or args.expect_train < 0 or args.expect_tune < 0
            or not math.isfinite(args.learning_rate) or args.learning_rate <= 0):
        raise ValueError("Invalid training schedule or model dimensions")
    started = perf_counter()
    numba.set_num_threads(min(args.numba_threads, numba.config.NUMBA_NUM_THREADS))
    torch.manual_seed(args.seed)
    torch.set_float32_matmul_precision("highest" if args.full_precision else "high")
    corpus, tuning = {}, {}
    train_ranges = {name: [] for name in STRATA}
    tune_ranges = {name: [] for name in STRATA}
    schema = _wait_for_start(args, corpus, tuning, train_ranges, tune_ranges)
    design = _design(schema, 4096, args.seed + 11, training=False, numerics=NUMERICS)
    features, _ = signed_features(design, schema)
    feature_count = features.shape[1]
    net = FactoredNetwork(feature_count, args.width, args.depth, True, False).cuda()
    offset = torch.from_numpy(features.mean(axis=0)).cuda()
    spread = torch.from_numpy(np.maximum(features.std(axis=0), 0.025)).cuda()
    if args.resume is not None:
        offset, spread = _resume(args.resume, net, args)
    rate = torch.tensor(args.learning_rate, device="cuda")
    late_weight = torch.full((1,), args.late_weight, device="cuda")
    optim = torch.optim.AdamW(net.parameters(), lr=rate, weight_decay=0.00005, capturable=True, fused=True)
    use_bfloat = not args.full_precision and torch.cuda.is_bf16_supported()
    best = math.inf
    total_epochs, complete_epochs, partial_epochs = 0, 0, 0
    training = validation = None
    capture = None
    was_complete = False
    while complete_epochs < args.epochs:
        grown = _collect(args.data / "train", corpus, train_ranges, args.late_weight > 1, schema, max_shards=8)
        tuned = _collect(args.data / "tune", tuning, tune_ranges, args.late_weight > 1, schema)
        if training is None or grown:
            groups = _device_sets(corpus, offset, spread)
            training = tuple(torch.cat(chunks) for chunks in zip(*groups.values()))
            del groups
            partial_epochs = 0
        if validation is None or tuned:
            validation = _device_sets(tuning, offset, spread)
            best = math.inf
        x, y = training
        complete = _native_rows(corpus) >= args.expect_train and _native_rows(tuning) >= args.expect_tune
        if complete and not was_complete:
            best = math.inf
        was_complete = complete
        if not complete and partial_epochs >= args.partial_epochs:
            sleep(args.poll)
            continue
        if capture is None:
            capture = _capture_update(net, optim, lambda p, t: _criterion(p, t, late_weight),
                                      x, y, args.batch_size, use_bfloat)
        batch_x, batch_y, step = capture
        anneal = (1 + math.cos(math.pi * complete_epochs / args.epochs)) / 2
        rate.fill_(args.learning_rate * (0.08 + 0.92 * anneal) if complete else args.learning_rate * 0.65)
        order = torch.randperm(len(x), device="cuda")
        for take in torch.cat((order, order[: (-len(x)) % args.batch_size])).split(args.batch_size):
            batch_x.copy_(x[take])
            batch_y.copy_(y[take])
            step.replay()
        total_epochs += 1
        complete_epochs += int(complete)
        partial_epochs += int(not complete)
        if (total_epochs == 1 or total_epochs % args.tune_every == 0 or tuned or grown
                or complete_epochs == args.epochs or partial_epochs == args.partial_epochs):
            score, scores = _tune(net, validation, late_weight, args.batch_size)
            report = dict(width=args.width, depth=args.depth, seed=args.seed,
                          native_rows=_native_rows(corpus), train_usable=_rows(corpus),
                          tuning_native_rows=_native_rows(tuning), elapsed_s=perf_counter() - started,
                          total_epochs=total_epochs, complete_epochs=complete_epochs, native_complete=complete,
                          late_weight=args.late_weight, tuning_score=score, tuning_strata=scores,
                          train_shards=len(corpus), tuning_shards=len(tuning))
            print(json.dumps(report, allow_nan=False), flush=True)
            if score < best:
                best = score
                _save(args.artifact, net, offset, spread, report, schema)
    if not args.artifact.is_file():
        raise RuntimeError("Training produced no finite checkpoint")
    print(f"Selected native Sobol checkpoint {args.artifact}", flush=True)


def _metrics(x, reference, prediction):
    valid_ref = np.isfinite(reference[:, :3]).all(axis=1)
    valid_pred = np.isfinite(prediction[:, :3]).all(axis=1)
    valid = valid_ref & valid_pred
    result = dict(total=len(x), usable=int(valid.sum()), nonfinite_reference=int((~valid_ref).sum()),
                  nonfinite_prediction=int((~valid_pred).sum()))
    if valid.any():
        error = np.abs(prediction[valid, :3] - reference[valid, :3])
        scaled = 100 * error / response_scale(x[valid], SCHEMA)
        for i, key in enumerate(OUTPUTS[:3]):
            result[key] = dict(absolute=np.quantile(error[:, i], [.5, .9, .99, 1]).tolist(),
                               percent_response_scale=np.quantile(scaled[:, i], [.5, .9, .99, 1]).tolist())
        fz = column_values(x, SCHEMA)["Fz"]
        stable_trail = valid & np.isfinite(reference[:, 3]) & (np.abs(reference[:, 1]) >= TRAIL_FORCE_FRACTION * fz)
        common = stable_trail & np.isfinite(prediction[:, 3])
        result["trail"] = dict(usable=int(common.sum()), reference_available=int(stable_trail.sum()))
        if common.any():
            error = 1000 * np.abs(prediction[common, 3] - reference[common, 3])
            result["trail"]["absolute_mm"] = np.quantile(error, [.5, .9, .99, 1]).tolist()
    return result


def _source_cap_control(x):
    from .de_hoogh_reference import evaluate_condensed

    raw = evaluate_condensed(x, NUMERICS["iitend"])
    fz = column_values(x, SCHEMA)["Fz"]
    raw[np.abs(raw[:, 1]) < TRAIL_FORCE_FRACTION * fz, 3] = np.nan
    return raw


def _predict_set(x, reference, installed, candidate, budgets, source_cap_control):
    from .de_hoogh_reference import evaluate_condensed

    installed_prediction = installed.predict(x)
    baseline_tail = ~np.isfinite(evaluate_condensed(x, 10)[:, :3]).all(axis=1)
    results = {"installed": _metrics(x, reference, installed_prediction),
               "installed_uses_network": int(baseline_tail.sum()),
               "installed_late_metrics": _metrics(x[baseline_tail], reference[baseline_tail], installed_prediction[baseline_tail])}
    for budget in budgets:
        prediction, learned = candidate.predict_with_routes(x, budget)
        results[f"candidate_{budget}"] = dict(uses_network=int(learned.sum()), overall=_metrics(x, reference, prediction),
                                              installed_late_metrics=_metrics(x[baseline_tail], reference[baseline_tail], prediction[baseline_tail]),
                                              own_late_metrics=_metrics(x[learned], reference[learned], prediction[learned]))
        if budget:
            verified_route = ~learned
            results[f"candidate_{budget}"]["completion_guard"] = dict(
                flagged=int(learned.sum()), coverage=float(verified_route.mean()),
                unflagged_metrics=_metrics(x[verified_route], reference[verified_route], prediction[verified_route]),
            )
    if source_cap_control:
        reduced = _source_cap_control(x)
        results["reduced_belt_source_cap_control"] = dict(overall=_metrics(x, reference, reduced),
                                                          installed_late_metrics=_metrics(x[baseline_tail], reference[baseline_tail], reduced[baseline_tail]))
    return results


def benchmark(args):
    from numba import config, set_num_threads

    set_num_threads(min(args.numba_threads, config.NUMBA_NUM_THREADS))
    installed = TreadSimSurrogate("de_hoogh")
    candidate = DeHooghSobolSurrogate(args.artifact)
    with np.load(args.artifact, allow_pickle=False) as data:
        training = json.loads(data["training"].item())
    report = dict(split=args.split, quantiles=[0.5, 0.9, 0.99, 1.0], training=training,
                  point_metrics={}, curve_metrics={}, sweep_runtime_ms={})
    if args.data:
        schema = _corpus_schema(args.data)
        coordinates = {s: [] for s in STRATA}
        ranges = {s: [] for s in STRATA}
        for path in _batch_paths(args.data / args.split):
            x, y, stratum, start = _read_shard(path, schema)
            _record_range(ranges, stratum, start, len(x), path)
            coordinates[stratum].append((x, y))
        if not any(coordinates.values()):
            raise ValueError("The selected benchmark split contains no completed native shards")
        for stratum, chunks in coordinates.items():
            if chunks:
                x, y = (np.concatenate(part) for part in zip(*chunks))
                report["point_metrics"][stratum] = _predict_set(x, y, installed, candidate, args.budgets, args.source_cap_control)
                print(f"Compared {len(x):,} native {args.split} points from {stratum}", flush=True)
    for path in args.native:
        with np.load(path, allow_pickle=False) as data:
            x = feature_matrix(SCHEMA, data["x"], NUMERICS)
            y = data["native"]
        if y.shape != (len(x), 4):
            raise ValueError(f"Invalid native benchmark labels {path}")
        report["point_metrics"][str(path)] = _predict_set(x, y, installed, candidate, args.budgets, args.source_cap_control)
        print(f"Compared {len(x):,} separately generated native points from {path}", flush=True)
    for path in args.curves:
        with np.load(path, allow_pickle=False) as data:
            x = data["curve_x"]
            y = data["curve_y"] if "curve_y" in data else data["curve_reference"]
            curves = json.loads(data["curve_info"].item())
        predictions = {"installed": installed.predict(x)}
        predictions.update({f"candidate_{b}": candidate.predict(x, b) for b in args.budgets})
        if args.source_cap_control:
            predictions["reduced_belt_source_cap_control"] = _source_cap_control(x)
        report["curve_metrics"][str(path)] = {name: compare_curves(x, y, yhat, SCHEMA, curves)["curve_summary"]
                                              for name, yhat in predictions.items()}
    probes = dict(kappa=np.linspace(-0.2, 0.2, 501), Fz=3750, alphadeg=4)
    runners = {"installed": installed.predict}
    runners.update({f"candidate_{b}": lambda rows, budget=b: candidate.predict(rows, budget) for b in args.budgets})
    if args.source_cap_control:
        runners["reduced_belt_source_cap_control"] = lambda rows: _source_cap_control(feature_matrix(SCHEMA, rows, NUMERICS))
    entries = list(runners.items())
    for _, fn in entries:
        fn(probes)
    timings = {name: [] for name, _ in entries}
    for repeat in range(10):
        shift = repeat % len(entries)
        for label, fn in entries[shift:] + entries[:shift]:
            start = perf_counter()
            fn(probes)
            timings[label].append(1000 * (perf_counter() - start))
    report["sweep_runtime_ms"] = {label: float(np.median(times)) for label, times in timings.items()}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Native Sobol benchmark {args.report}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    train = sub.add_parser("fit")
    train.add_argument("--data", type=Path, required=True)
    train.add_argument("--artifact", type=Path, required=True)
    train.add_argument("--resume", type=Path)
    train.add_argument("--expect-train", type=int, default=0)
    train.add_argument("--expect-tune", type=int, default=0)
    train.add_argument("--partial-epochs", type=int, default=6)
    train.add_argument("--epochs", type=int, default=100)
    train.add_argument("--batch-size", type=int, default=4096)
    train.add_argument("--width", type=int, default=512)
    train.add_argument("--depth", type=int, default=7)
    train.add_argument("--learning-rate", type=float, default=0.0015)
    train.add_argument("--late-weight", type=float, default=4.0)
    train.add_argument("--seed", type=int, default=53277)
    train.add_argument("--poll", type=float, default=20.)
    train.add_argument("--tune-every", type=int, default=5)
    train.add_argument("--numba-threads", type=int, default=2)
    train.add_argument("--full-precision", action="store_true")
    check = sub.add_parser("benchmark")
    check.add_argument("--artifact", type=Path, required=True)
    check.add_argument("--report", type=Path, required=True)
    check.add_argument("--data", type=Path)
    check.add_argument("--split", choices=("tune", "test"), default="tune")
    check.add_argument("--native", type=Path, action="append", default=[])
    check.add_argument("--curves", type=Path, action="append", default=[])
    check.add_argument("--budgets", type=int, nargs="+", default=(0, 10, 24))
    check.add_argument("--source-cap-control", action="store_true", help="measure the reduced belt at all 60 source contact steps")
    check.add_argument("--numba-threads", type=int, default=2)
    args = parser.parse_args()
    fit(args) if args.action == "fit" else benchmark(args)


if __name__ == "__main__":
    main()
