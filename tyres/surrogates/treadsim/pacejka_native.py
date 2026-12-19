"""Train a residual for the Pacejka brush approximation on native MATLAB loads."""

import argparse
import json
from pathlib import Path
import re
from time import perf_counter

import numpy as np
from numba import njit, prange

from .dataset import DEFAULT_NUMERICS
from .model import (
    TRAIL_FORCE_FRACTION, check_training_schema, feature_matrix,
    legacy_training_schema, load_schema, response_scale,
)
from .pacejka_precision import accelerated_state, state_encoding, state_history
from .pacejka_precision_brush import _project, brush_inputs, dimensional_outputs, project_batch


NUMERICS = DEFAULT_NUMERICS["pacejka"]
RISK_TARGET = np.array([0.0002, 0.00025, 0.0009])
FEATURE_VERSION = 1


@njit(cache=True, nogil=True, parallel=True)
def _resume_brush(inputs, third):
    """Finish the archived fixed number of contact steps from the third state."""
    result = np.empty((len(inputs), 3))
    for i in prange(len(inputs)):
        fy, moment = third[i]
        fx = mz = 0.0
        for _ in range(3, int(inputs[i, 17])):
            fx, fy, mz, moment = _project(inputs[i], fy, moment)
        result[i, 0] = fx
        result[i, 1] = fy
        result[i, 2] = mz
    return result


def _weighted_norm(values):
    return np.hypot(values[:, 0], 2 * values[:, 1])


def _features(inputs):
    """Construct the fast brush result, symmetry coordinates and error indicators."""
    history = state_history(inputs)
    state, extras = accelerated_state(inputs, history)
    encoded, _, _, direction = state_encoding(inputs, history, (state, extras))
    projection = project_batch(inputs, state)
    reflected = projection * np.column_stack((np.ones(len(inputs)), direction, direction, direction))
    previous_step = _weighted_norm(history[:, 1] - history[:, 0])
    last_step = _weighted_norm(history[:, 2] - history[:, 1])
    forecast_defect = _weighted_norm(projection[:, [1, 3]] - state)
    ratio = np.clip(last_step / np.maximum(previous_step, 1e-8), 0, 1.3)
    a, b, c, d = extras[:, 4:8].T
    discriminant = (a - d)**2 + 4 * b * c
    radius = np.where(discriminant >= 0, 0.5 * (np.abs(a + d) + np.sqrt(np.maximum(0, discriminant))),
                      np.sqrt(np.abs(a * d - b * c)))
    radius = np.minimum(radius, 1.3)
    diagnostic = np.maximum.reduce((last_step * ratio**7, last_step * radius**7,
                                    forecast_defect * radius**3))
    scale = np.clip(2e-8 + 0.06 * forecast_defect + 0.01 * last_step, 2e-8, 0.0005)
    encoded = np.column_stack((encoded, reflected, np.log10(np.maximum(
        np.column_stack((last_step, forecast_defect, diagnostic, scale)), 1e-12)), ratio, radius))
    return encoded.astype(np.float32), reflected[:, :3], scale, direction, diagnostic, history[:, 2]


def _correction(output, scale):
    return np.sinh(np.clip(output[:, :3], -5, 5)) * scale[:, None]


class PacejkaNativeSurrogate:
    """Load a standalone checkpoint and evaluate within its fitted input bounds."""

    def __init__(self, path):
        self.numerics = NUMERICS
        with np.load(path, allow_pickle=False) as data:
            if int(data["feature_version"]) != FEATURE_VERSION:
                raise ValueError("Incompatible native Pacejka feature version")
            self.schema = _stored_schema(data)
            check_training_schema(load_schema("pacejka"), self.schema)
            self.offset = data["offset"]
            self.spread = data["spread"]
            self.layers = [(data[f"weight{i}"], data[f"bias{i}"]) for i in range(int(data["layer_count"]))]
            self.probability = float(data["risk_probability"])
            self.diagnostic_limit = float(data["diagnostic_limit"])

    def _network(self, encoded):
        h = (encoded - self.offset) / self.spread
        for w, b in self.layers[:-1]:
            h = h @ w + b
            h *= 1 / (1 + np.exp(-np.clip(h, -80, 80)))
        w, b = self.layers[-1]
        return h @ w + b

    def predict_with_diagnostics(self, x, *, replay=True):
        x = feature_matrix(self.schema, x, NUMERICS)
        u = brush_inputs(x)
        normalized = np.empty((len(x), 3))
        rigid = x[:, 6] == 1
        if rigid.any():
            normalized[rigid] = project_batch(u[rigid], np.zeros((int(rigid.sum()), 2)))[:, :3]
        risk = np.zeros(len(x), dtype=bool)
        if (~rigid).any():
            compliant = u[~rigid]
            encoded, reflected, scale, direction, diagnostic, third = _features(compliant)
            output = self._network(encoded)
            probability = 1 / (1 + np.exp(-np.clip(output[:, 3], -80, 80)))
            result = (reflected + _correction(output, scale)) * np.column_stack(
                (np.ones(len(compliant)), direction, direction))
            flagged = (diagnostic > self.diagnostic_limit) | (probability > self.probability)
            flagged |= ~np.isfinite(result).all(axis=1)
            if replay and flagged.any():
                result[flagged] = _resume_brush(compliant[flagged], third[flagged])
            normalized[~rigid] = result
            risk[~rigid] = flagged
        loads = dimensional_outputs(x, normalized)
        fy = loads[:, 1]
        trail = np.divide(-loads[:, 2], fy, out=np.full(len(x), np.nan),
                          where=np.abs(fy) >= TRAIL_FORCE_FRACTION * x[:, 5])
        return np.column_stack((loads, trail)), risk

    def predict(self, x):
        return self.predict_with_diagnostics(x)[0]


def _read_shard(path, schema):
    with np.load(path, allow_pickle=False) as batch:
        x = feature_matrix(schema, batch["x"], NUMERICS)
        y = batch["y"]
        if y.ndim != 2 or y.shape != (len(x), 4) or not len(x):
            raise ValueError(f"Invalid native labels in {path}")
        stratum = str(batch["stratum"].item())
        start = int(batch["design_start"])
        if stratum not in {"interior", "small_slip", "boundaries"} or start < 0:
            raise ValueError(f"Invalid sample metadata in {path}")
    return x, y, stratum, start


def _finished_shards(folder):
    return [path for path in sorted(folder.glob("batch_*.npz"))
            if re.fullmatch(r"batch_[0-9]{6}\.npz", path.name)]


def _stored_schema(data):
    if "schema" in data:
        return json.loads(data["schema"].item())
    return legacy_training_schema("pacejka")


def prepare(source, target, limit):
    """Create bounded, atomic feature shards from finished native label files."""
    manifest_path = source.parent / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["model"] != "pacejka" or manifest["numerics"] != NUMERICS:
            raise ValueError(f"Incompatible native Pacejka manifest {manifest_path}")
        schema = manifest["schema"]
    else:
        schema = legacy_training_schema("pacejka")
    check_training_schema(load_schema("pacejka"), schema)
    target.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in _finished_shards(source):
        destination = target / path.name
        if destination.exists():
            with np.load(destination, allow_pickle=False) as prepared:
                if _stored_schema(prepared) != schema:
                    raise ValueError(f"Prepared batch uses different fitting bounds: {destination}")
            continue
        x, y, stratum, start = _read_shard(path, schema)
        compliant = (x[:, 6] == 0) & np.isfinite(y[:, :3]).all(axis=1)
        x, y = x[compliant], y[compliant]
        encoded, baseline, scale, direction, diagnostic, _ = _features(brush_inputs(x))
        normalized = y[:, :3].copy()
        normalized[:, 2] += y[:, 0] * x[:, 28]
        normalized /= response_scale(x, schema)
        normalized[:, 1:] *= direction[:, None]
        difference = normalized - baseline
        valid = np.isfinite(encoded).all(axis=1) & np.isfinite(difference).all(axis=1)
        risk = (np.abs(difference) > RISK_TARGET).any(axis=1)
        temporary = destination.with_suffix(".writing.npz")
        np.savez(temporary, encoded=encoded[valid], difference=difference[valid].astype(np.float32),
                 scale=scale[valid].astype(np.float32), diagnostic=diagnostic[valid].astype(np.float32),
                 risk=risk[valid], stratum=stratum, design_start=start, feature_version=FEATURE_VERSION,
                 schema=json.dumps(schema))
        temporary.replace(destination)
        count += 1
        print(f"Prepared {destination.name}, {int(valid.sum()):,} compliant native rows, "
              f"{int(risk[valid].sum()):,} high-residual rows ({stratum})", flush=True)
        if limit and count >= limit:
            break
    return count


def _read_prepared(folder, limit):
    keys = ("encoded", "difference", "scale", "diagnostic", "risk")
    data = {key: [] for key in keys}
    selected = 0
    schema = None
    for path in _finished_shards(folder):
        with np.load(path, allow_pickle=False) as shard:
            if int(shard["feature_version"]) != FEATURE_VERSION:
                raise ValueError(f"Incompatible prepared batch {path}")
            shard_schema = _stored_schema(shard)
            if schema is None:
                schema = shard_schema
                check_training_schema(load_schema("pacejka"), schema)
            elif schema != shard_schema:
                raise ValueError(f"Prepared batch uses different fitting bounds: {path}")
            for key in keys:
                data[key].append(shard[key])
        selected += 1
        if limit and selected >= limit:
            break
    if not selected:
        raise ValueError(f"No prepared batches in {folder}")
    return tuple(np.concatenate(data[key]) for key in keys), schema


def _calibrate(output, scale, diagnostic, difference):
    """Use tuning rows to choose the smallest replay rate that catches errors."""
    probability = 1 / (1 + np.exp(-np.clip(output[:, 3], -80, 80)))
    error = np.abs(_correction(output, scale) - difference)
    severity = np.max(error / RISK_TARGET, axis=1)
    excessive = severity > 1
    best = None
    for limit in (3e-6, 1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 3e-3):
        for confidence in (0.002, 0.01, 0.025, 0.06, 0.12, 0.25, 0.5, 1):
            replay = (diagnostic > limit) | (probability > confidence)
            if replay.mean() > 0.6:
                continue
            missed = excessive & ~replay
            # Meet the tuning limits first. Prefer lower cost and lower residual
            # severity among equally successful gates.
            ranking = (int(missed.sum()), int(replay.sum()), float(severity[~replay].max(initial=0)))
            if best is None or ranking < best[0]:
                best = (ranking, confidence, limit, replay)
    if best is None:
        replay = diagnostic > 3e-3
        best = ((int((excessive & ~replay).sum()), int(replay.sum()), 0.), 1., 3e-3, replay)
    score, confidence, limit, replay = best
    screened_error = np.where(replay[:, None], 0., error)
    return dict(risk_probability=confidence, diagnostic_limit=limit, count=len(error),
                replay_count=score[1], fast_violations=score[0],
                fast_p99_percent=(100 * np.quantile(error, 0.99, axis=0)).tolist(),
                guarded_p99_percent=(100 * np.quantile(screened_error, 0.99, axis=0)).tolist(),
                guarded_max_percent=(100 * np.max(screened_error, axis=0)).tolist())


def _save(path, linear, offset, spread, epoch, device, tuning, training_rows, schema):
    arrays = dict(offset=offset, spread=spread, layer_count=len(linear), feature_version=FEATURE_VERSION,
                  risk_probability=tuning["risk_probability"], diagnostic_limit=tuning["diagnostic_limit"],
                  schema=json.dumps(schema),
                  settings=json.dumps(dict(epoch=epoch, device=str(device), training_rows=training_rows,
                                           tuning=tuning)))
    for i, layer in enumerate(linear):
        arrays[f"weight{i}"] = layer.weight.detach().cpu().numpy().T
        arrays[f"bias{i}"] = layer.bias.detach().cpu().numpy()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".writing.npz")
    np.savez(temporary, **arrays)
    temporary.replace(path)


def fit(train, tune, path, *, epochs, width, depth, batch_size, seed, limit, device_name, warm_start=None):
    """Fit the force residual and risk score using independent native partitions."""
    import torch
    from torch import nn
    import torch.nn.functional as functional

    if train.resolve() == tune.resolve():
        raise ValueError("Training and tuning must use independent partitions")
    torch.manual_seed(seed)
    torch.set_float32_matmul_precision("high")
    device = torch.device("cuda" if device_name == "auto" and torch.cuda.is_available()
                          else "cpu" if device_name == "auto" else device_name)
    if device.type == "cpu":
        torch.set_num_threads(4)
    (x, difference, scale, _, risk), schema = _read_prepared(train, limit)
    (tx, tdifference, tscale, diagnostic, _), tune_schema = _read_prepared(tune, 0)
    if tune_schema != schema:
        raise ValueError("Training and tuning must use the same fitting bounds")
    if len(x) < 64 or len(tx) < 16:
        raise ValueError("Training needs at least 64 native rows and 16 distinct tuning rows")
    if warm_start is not None:
        prior = PacejkaNativeSurrogate(warm_start)
        offset, spread = prior.offset, prior.spread
        if len(prior.layers) != depth + 1 or prior.layers[0][0].shape[1] != width:
            raise ValueError("Warm start and requested network architecture differ")
    else:
        offset = x.mean(axis=0)
        spread = np.maximum(x.std(axis=0), 1e-5)
    residual = np.clip(np.arcsinh(difference / scale[:, None]), -5, 5)
    train_x = torch.as_tensor((x - offset) / spread, device=device)
    train_residual = torch.as_tensor(residual, device=device)
    train_risk = torch.as_tensor(risk.astype(np.float32), device=device)
    tune_x = torch.as_tensor((tx - offset) / spread, device=device)
    linear = [nn.Linear(x.shape[1], width), *(nn.Linear(width, width) for _ in range(depth - 1)), nn.Linear(width, 4)]
    network = nn.Sequential(*(layer for part in linear[:-1] for layer in (part, nn.SiLU())), linear[-1]).to(device)
    if warm_start is not None:
        with torch.no_grad():
            for current, (weight, bias) in zip(linear, prior.layers):
                current.weight.copy_(torch.as_tensor(weight.T, device=device))
                current.bias.copy_(torch.as_tensor(bias, device=device))
    optimizer = torch.optim.AdamW(network.parameters(), lr=0.0015, fused=device.type == "cuda", weight_decay=1e-5)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs, eta_min=0.00012)
    best = None
    print(f"Fitting {len(x):,} native training and {len(tx):,} tuning rows on {device}", flush=True)
    for epoch in range(1, epochs + 1):
        began = perf_counter()
        for take in torch.randperm(len(x), device=device).split(batch_size):
            pred = network(train_x[take])
            risk_labels = train_risk[take]
            error = functional.smooth_l1_loss(pred[:, :3], train_residual[take], reduction="none", beta=0.1)
            regression = (error.mean(dim=1) * (1 - 0.85 * risk_labels)).mean()
            classification = functional.binary_cross_entropy_with_logits(pred[:, 3], risk_labels,
                                                                         weight=1 + 4 * risk_labels)
            optimizer.zero_grad(set_to_none=True)
            (regression + 0.18 * classification).backward()
            optimizer.step()
        schedule.step()
        with torch.no_grad():
            predicted = torch.cat([network(batch) for batch in tune_x.split(8192)]).cpu().numpy()
        tuning = _calibrate(predicted, tscale, diagnostic, tdifference)
        merit = (tuning["fast_violations"], tuning["replay_count"], max(tuning["guarded_p99_percent"]))
        if best is None or merit < best:
            best = merit
            _save(path, linear, offset, spread, epoch, device, tuning, len(x), schema)
        print(f"Epoch {epoch}/{epochs}, tuning {tuning['replay_count']}/{len(tx)} replays, "
              f"{tuning['fast_violations']} fast errors over point limits, {perf_counter() - began:.1f} s", flush=True)


def _summary(x, y, pred, schema):
    comparable = np.isfinite(y[:, :3]).all(axis=1) & np.isfinite(pred[:, :3]).all(axis=1)
    error = np.abs(pred[comparable, :3] - y[comparable, :3])
    normalized = error / response_scale(x[comparable], schema)
    result = dict(rows=len(x), comparable=int(comparable.sum()))
    if len(error):
        result.update(p90_scale_percent=(100 * np.quantile(normalized, 0.9, axis=0)).tolist(),
                      p99_scale_percent=(100 * np.quantile(normalized, 0.99, axis=0)).tolist(),
                      max_scale_percent=(100 * normalized.max(axis=0)).tolist(),
                      max_absolute=error.max(axis=0).tolist(),
                      rows_above_point_limits=int((normalized > RISK_TARGET).any(axis=1).sum()))
    return result


def benchmark(path, data, report):
    """Compare a candidate on saved MATLAB points or a folder of native shards."""
    from .validation import compare_curves

    model = PacejkaNativeSurrogate(path)
    curve_records = None
    blocks = {}
    if data.is_dir():
        samples = [_read_shard(shard, model.schema) for shard in _finished_shards(data)]
        if not samples:
            raise ValueError(f"No native label batches in {data}")
        x, y = (np.concatenate([sample[i] for sample in samples]) for i in (0, 1))
        cursor = 0
        for sample_x, _, stratum, _ in samples:
            blocks.setdefault(stratum, []).append(np.arange(cursor, cursor + len(sample_x)))
            cursor += len(sample_x)
        blocks = {name: np.concatenate(rows) for name, rows in blocks.items()}
    else:
        with np.load(data, allow_pickle=False) as samples:
            if "curve_info" in samples:
                x = samples["curve_x"]
                y = samples["curve_reference"] if "curve_reference" in samples else samples["curve_y"]
                curve_records = json.loads(samples["curve_info"].item())
            else:
                x = samples["x"]
                y = samples["native"] if "native" in samples else samples["y"]
        metadata = data.with_name("report.json")
        if curve_records is None and metadata.exists():
            groups = json.loads(metadata.read_text(encoding="utf-8")).get("point_summary", {})
            cursor = 0
            for name, result in groups.items():
                count = result.get("surrogate", {}).get("rows", 0)
                blocks[name] = slice(cursor, cursor + count)
                cursor += count
            if cursor != len(x):
                blocks = {}
    outputs = {}
    for replay in (False, True):
        began = perf_counter()
        result = [model.predict_with_diagnostics(x[start:start + 8192], replay=replay)
                  for start in range(0, len(x), 8192)]
        pred, flagged = (np.concatenate([batch[i] for batch in result]) for i in (0, 1))
        duration = perf_counter() - began
        key = "guarded" if replay else "fast"
        outputs[key] = dict(_summary(x, y, pred, model.schema), elapsed_seconds=duration,
                            flagged_points=int(flagged.sum()), replay_points=int(flagged.sum()) if replay else 0)
        if curve_records is not None:
            comparison = compare_curves(x, y, pred, model.schema, curve_records)
            outputs[key]["curves"] = comparison["curve_summary"]
        if blocks:
            outputs[key]["groups"] = {
                name: dict(_summary(x[rows], y[rows], pred[rows], model.schema),
                           flagged_points=int(flagged[rows].sum()))
                for name, rows in blocks.items()
            }
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(outputs, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(outputs), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ready = sub.add_parser("prepare")
    ready.add_argument("source", type=Path)
    ready.add_argument("target", type=Path)
    ready.add_argument("--limit-shards", type=int, default=0)
    train = sub.add_parser("fit")
    train.add_argument("train", type=Path)
    train.add_argument("tune", type=Path)
    train.add_argument("output", type=Path)
    train.add_argument("--epochs", type=int, default=16)
    train.add_argument("--width", type=int, default=128)
    train.add_argument("--depth", type=int, default=3)
    train.add_argument("--batch-size", type=int, default=4096)
    train.add_argument("--seed", type=int, default=91347)
    train.add_argument("--limit-shards", type=int, default=0)
    train.add_argument("--device", default="auto", choices=("auto", "cpu", "cuda"))
    train.add_argument("--warm-start", type=Path)
    score = sub.add_parser("benchmark")
    score.add_argument("model", type=Path)
    score.add_argument("data", type=Path)
    score.add_argument("report", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.source, args.target, args.limit_shards)
    elif args.command == "fit":
        if min(args.epochs, args.width, args.depth, args.batch_size) < 1:
            parser.error("The training dimensions and epoch count must be positive")
        fit(args.train, args.tune, args.output, epochs=args.epochs, width=args.width, depth=args.depth,
            batch_size=args.batch_size, seed=args.seed, limit=args.limit_shards, device_name=args.device,
            warm_start=args.warm_start)
    else:
        benchmark(args.model, args.data, args.report)


if __name__ == "__main__":
    main()
