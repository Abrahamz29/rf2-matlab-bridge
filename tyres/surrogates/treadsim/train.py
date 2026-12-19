"""Fit a neural TreadSim surrogate and verify it on independent reference curves."""

import argparse
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from torch import nn

from .model import (
    DEFAULT_ARTIFACTS, OUTPUTS, TRAIL_FORCE_FRACTION, TreadSimSurrogate,
    aligning_correction, column_values, encode, load_schema, response_geometry, response_scale,
)


def _usable_labels(y):
    return np.isfinite(y[:, :3]).all(axis=1)


def _network(inputs, width, depth):
    layers = []
    for i in range(depth):
        layers.extend((nn.Linear(inputs if i == 0 else width, width), nn.SiLU()))
    layers.append(nn.Linear(width, 3))
    return nn.Sequential(*layers)


def _small_signal_loss(prediction, target):
    base = nn.functional.smooth_l1_loss(prediction, target, beta=0.12, reduction="none")
    # Keep the transition through zero and weak force/moment responses visible
    # on the same scale as nearly saturated points.
    weight = 1 + 0.6 / (0.25 + torch.abs(target))
    return (base * weight).mean()


def _update(net, optimizer, criterion, x, y, use_bfloat):
    with torch.autocast("cuda", dtype=torch.bfloat16, enabled=use_bfloat, cache_enabled=False):
        prediction = net(x)
    criterion(prediction.float(), y).backward()
    optimizer.step()


def _capture_update(net, optimizer, criterion, x, y, batch_size, use_bfloat):
    """Capture a fixed-shape CUDA step to reduce per-batch launch overhead."""
    bx = x[:batch_size].clone()
    by = y[:batch_size].clone()
    current = torch.cuda.current_stream()
    warmup = torch.cuda.Stream()
    warmup.wait_stream(current)
    with torch.cuda.stream(warmup):
        for _ in range(3):
            optimizer.zero_grad(set_to_none=True)
            _update(net, optimizer, criterion, bx, by, use_bfloat)
    current.wait_stream(warmup)
    optimizer.zero_grad(set_to_none=True)
    captured = torch.cuda.CUDAGraph()
    with torch.cuda.graph(captured):
        _update(net, optimizer, criterion, bx, by, use_bfloat)
    return bx, by, captured


def _summarize(values):
    values = np.asarray(values, dtype=float)
    if not values.size:
        return {"count": 0}
    return dict(count=len(values), median=float(np.median(values)),
                p90=float(np.quantile(values, 0.9)), max=float(np.max(values)))


def _evaluate(surrogate, data, schema, output):
    val_x, val_y = data["validation_x"][1::2], data["validation_y"][1::2]
    val_prediction = surrogate.predict(val_x)
    valid = _usable_labels(val_y)
    residual = val_prediction[valid, :3] - val_y[valid, :3]
    metrics = {}
    for i, name in enumerate(OUTPUTS[:3]):
        error = residual[:, i]
        peak = np.max(np.abs(val_y[valid, i]))
        metrics[name] = dict(
            rmse=float(np.sqrt(np.mean(error**2))),
            mae=float(np.mean(np.abs(error))),
            rmse_pct_reference_peak=float(100 * np.sqrt(np.mean(error**2)) / peak),
            p95_absolute_error=float(np.quantile(np.abs(error), 0.95)),
        )
    fz = column_values(val_x, schema)["Fz"]
    valid_trail = valid & np.isfinite(val_y[:, 3]) & (np.abs(val_y[:, 1]) >= TRAIL_FORCE_FRACTION * fz)
    matched_trail = valid_trail & np.isfinite(val_prediction[:, 3])
    if matched_trail.any():
        residual_trail = val_prediction[matched_trail, 3] - val_y[matched_trail, 3]
        metrics["trail"] = dict(
            samples=int(matched_trail.sum()), reference_available=int(valid_trail.sum()),
            rmse=float(np.sqrt(np.mean(residual_trail**2))), mae=float(np.mean(np.abs(residual_trail))),
        )
    curve_x, curve_y = data["curve_x"], data["curve_y"]
    curve_prediction = surrogate.predict(curve_x)
    curves = json.loads(data["curve_info"].item())
    fz_curve, a_curve, _ = response_geometry(curve_x, schema)
    valid_curve = _usable_labels(curve_y)
    result = []
    for case in curves:
        rows = slice(case["start"], case["start"] + case["size"])
        ref = curve_y[rows]
        predicted = curve_prediction[rows]
        limits = np.array([0.01 * np.median(fz_curve[rows])] * 2 + [
            0.005 * np.median(fz_curve[rows] * a_curve[rows]),
        ])
        key = dict(case)
        key["usable_force_points"] = int(valid_curve[rows].sum())
        key["reference_peak"] = {name: None for name in OUTPUTS[:3]}
        key["max_error_absolute"] = {name: None for name in OUTPUTS[:3]}
        key["max_error_pct_reference_peak"] = {name: None for name in OUTPUTS[:3]}
        if valid_curve[rows].all():
            peak = np.max(np.abs(ref[:, :3]), axis=0)
            maximum = np.max(np.abs(predicted[:, :3] - ref[:, :3]), axis=0)
            for i, name in enumerate(OUTPUTS[:3]):
                key["reference_peak"][name] = float(peak[i])
                key["max_error_absolute"][name] = float(maximum[i])
                if peak[i] >= limits[i]:
                    key["max_error_pct_reference_peak"][name] = float(100 * maximum[i] / peak[i])
        result.append(key)

    def summary(cases):
        return {
            name: _summarize([value for case in cases
                              if (value := case["max_error_pct_reference_peak"][name]) is not None])
            for name in OUTPUTS[:3]
        }

    if output is not None:
        np.savez_compressed(
            output, validation_x=val_x, validation_reference=val_y, validation_prediction=val_prediction,
            curve_x=curve_x, curve_reference=curve_y, curve_prediction=curve_prediction,
            curve_info=data["curve_info"],
        )
    return dict(
        point_validation=metrics,
        held_out_point_count=int(valid.sum()),
        held_out_requested_count=len(valid),
        curves=result,
        curve_summary=summary(result),
        nominal_curve_summary=summary([case for case in result if case["profile"] == "nominal"]),
    )


def fit(dataset, artifacts, width, depth, epochs, batch_size, seed, device_name, patience,
        cuda_graph, init_weights, learning_rate, full_precision, small_signal):
    stamp = perf_counter()
    data = np.load(dataset, allow_pickle=False)
    source = json.loads(data["signature"].item())
    schema = source["schema"]
    model = schema["model"]
    if schema != load_schema(model):
        raise ValueError(f"{model}: the labeled data use a different input schema")
    tx, ty = data["train_x"], data["train_y"]
    vx, vy = data["validation_x"][::2], data["validation_y"][::2]
    train_scale = response_scale(tx, schema)
    valid_scale = response_scale(vx, schema)
    use_train = _usable_labels(ty)
    use_valid = _usable_labels(vy)
    if use_train.sum() < 64 or use_valid.sum() < 32:
        raise ValueError("Too few usable reference cases for training or held-out validation")
    x = encode(tx[use_train], schema)
    xv = encode(vx[use_valid], schema)
    raw_train = ty[use_train, :3].copy()
    raw_valid = vy[use_valid, :3].copy()
    raw_train[:, 2] -= aligning_correction(tx[use_train], raw_train, schema)
    raw_valid[:, 2] -= aligning_correction(vx[use_valid], raw_valid, schema)
    y = (raw_train / train_scale[use_train]).astype(np.float32)
    yv = (raw_valid / valid_scale[use_valid]).astype(np.float32)
    offset = x.mean(axis=0)
    spread = np.maximum(0.03, x.std(axis=0))
    target_spread = np.maximum(0.05, y.std(axis=0))
    initial_layers = None
    if init_weights is not None:
        with np.load(init_weights, allow_pickle=False) as initial:
            if (json.loads(initial["schema"].item()) != schema
                    or json.loads(initial["numerics"].item()) != source["numerics"]):
                raise ValueError("Initial model does not match the dataset")
            offset, spread = initial["offset"], initial["spread"]
            target_spread = initial["target_spread"]
            initial_layers = [(initial[f"weight{i}"], initial[f"bias{i}"])
                              for i in range(int(initial["layer_count"]))]
        depth = len(initial_layers) - 1
        width = initial_layers[0][1].size

    torch.manual_seed(seed)
    device = torch.device(("cuda" if torch.cuda.is_available() else "cpu") if device_name == "auto" else device_name)
    cuda = device.type == "cuda"
    use_bfloat = cuda and not full_precision and torch.cuda.is_bf16_supported()
    if cuda:
        torch.set_float32_matmul_precision("highest" if full_precision else "high")
    else:
        torch.set_num_threads(min(torch.get_num_threads(), 6))
    x = torch.from_numpy((x - offset) / spread).to(device)
    xv = torch.from_numpy((xv - offset) / spread).to(device)
    y = torch.from_numpy(y / target_spread).to(device)
    yv = torch.from_numpy(yv / target_spread).to(device)
    net = _network(x.shape[1], width, depth).to(device)
    if initial_layers:
        with torch.no_grad():
            for layer, (weight, bias) in zip(net[::2], initial_layers):
                layer.weight.copy_(torch.from_numpy(weight.T))
                layer.bias.copy_(torch.from_numpy(bias))
    if learning_rate is None:
        learning_rate = min(0.003, 0.0015 * (batch_size / 1024)**0.5)
    min_rate = min(0.00008, learning_rate / 20) if init_weights else 0.00008
    if cuda_graph and (not cuda or len(x) < batch_size):
        raise ValueError("CUDA graph training needs CUDA and at least one full training batch")
    rate = torch.tensor(learning_rate, device=device) if cuda_graph else learning_rate
    optimizer = torch.optim.AdamW(net.parameters(), lr=rate, weight_decay=0.00005,
                                  fused=cuda, capturable=cuda_graph)
    criterion = _small_signal_loss if small_signal else nn.SmoothL1Loss(beta=0.12)
    print(f"{model}: {len(x):,}/{len(use_train):,} usable training rows on {device}; "
          f"{len(xv):,}/{len(use_valid):,} tuning rows; batch={batch_size}, "
          f"bfloat16={use_bfloat}, graph={cuda_graph}", flush=True)
    best_loss = float("inf")
    best = None
    best_epoch = 0
    if initial_layers:
        with torch.no_grad():
            best_loss = criterion(net(xv), yv).item()
        best = {key: value.detach().cpu().clone() for key, value in net.state_dict().items()}
    if cuda_graph:
        bx, by, captured = _capture_update(net, optimizer, criterion, x, y, batch_size, use_bfloat)
    for epoch in range(epochs):
        net.train()
        lr = min_rate + (learning_rate - min_rate) * (1 + math.cos(math.pi * epoch / epochs)) / 2
        order = torch.randperm(len(x), device=device)
        if cuda_graph:
            rate.fill_(lr)
            padding = (-len(x)) % batch_size
            order = torch.cat((order, order[:padding]))
            for batch in order.split(batch_size):
                bx.copy_(x[batch])
                by.copy_(y[batch])
                captured.replay()
        else:
            optimizer.param_groups[0]["lr"] = lr
            for batch in order.split(batch_size):
                optimizer.zero_grad(set_to_none=True)
                _update(net, optimizer, criterion, x[batch], y[batch], use_bfloat)
        net.eval()
        with torch.no_grad():
            loss = criterion(net(xv), yv).item()
        if loss < best_loss:
            best_loss = loss
            best_epoch = epoch + 1
            best = {key: value.detach().cpu().clone() for key, value in net.state_dict().items()}
        if epoch == 0 or (epoch + 1) % 10 == 0:
            print(f"{model}: epoch {epoch + 1:3}/{epochs} validation={loss:.5f} "
                  f"best={best_loss:.5f} elapsed={perf_counter() - stamp:.0f}s", flush=True)
        if epoch + 1 - best_epoch >= patience:
            break
    if best is None:
        raise RuntimeError(f"{model}: training did not yield a finite validation loss")
    net.load_state_dict(best)
    artifacts.mkdir(parents=True, exist_ok=True)
    linear = [module for module in net if isinstance(module, nn.Linear)]
    weights = dict(
        offset=offset, spread=spread, target_spread=target_spread, schema=json.dumps(schema),
        activation="silu", layer_count=len(linear), numerics=json.dumps(source["numerics"]),
    )
    for i, layer in enumerate(linear):
        weights[f"weight{i}"] = layer.weight.detach().cpu().numpy().T
        weights[f"bias{i}"] = layer.bias.detach().cpu().numpy()
    temporary = artifacts / f"{model}.tmp.npz"
    np.savez_compressed(temporary, **weights)
    temporary.replace(artifacts / f"{model}.npz")
    portable = TreadSimSurrogate(model, artifacts)
    report = _evaluate(portable, data, schema, artifacts / f"{model}_validation.npz")
    report.update(dict(
        model=model, feature_count=len(schema["features"]) - len(source["numerics"]), source=source,
        train_requested=len(use_train), train_usable=int(use_train.sum()), best_epoch=best_epoch,
        best_validation_loss=best_loss, device=str(device), seconds=perf_counter() - stamp,
        architecture={"hidden_width": width, "hidden_layers": depth, "activation": "SiLU"},
        training={"batch_size": batch_size, "mixed_precision": bool(use_bfloat),
                  "epochs": epochs, "cuda_graph": cuda_graph, "learning_rate": learning_rate,
                  "initial_weights": init_weights.name if init_weights else None,
                  "small_signal_loss": small_signal},
    ))
    report_path = artifacts / f"{model}_validation.json"
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{model}: {report_path}\n{json.dumps(report['curve_summary'], indent=2)}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", type=Path)
    p.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS)
    p.add_argument("--width", type=int, default=256)
    p.add_argument("--depth", type=int, default=4)
    p.add_argument("--epochs", type=int, default=160)
    p.add_argument("--batch-size", type=int, default=4096)
    p.add_argument("--seed", type=int, default=1988)
    p.add_argument("--device-name", choices=("auto", "cpu", "cuda"), default="auto")
    p.add_argument("--cuda-graph", action="store_true")
    p.add_argument("--init-weights", type=Path)
    p.add_argument("--learning-rate", type=float)
    p.add_argument("--full-precision", action="store_true")
    p.add_argument("--small-signal", action="store_true")
    p.add_argument("--patience", type=int, default=35)
    fit(**vars(p.parse_args()))


if __name__ == "__main__":
    main()
