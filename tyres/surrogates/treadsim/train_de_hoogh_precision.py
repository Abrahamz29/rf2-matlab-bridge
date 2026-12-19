"""Refine a factored de Hoogh member using independent, peak-weighted curves."""

import argparse
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from torch import nn

from .model import (
    TreadSimSurrogate, column_values, de_hoogh_axial, de_hoogh_factors,
    load_schema, response_geometry, response_scale,
)
from .train import _capture_update
from .train_de_hoogh import FactoredNetwork
from .validation import _evaluate


def _raw_response(prediction, lever):
    fx, fy, residual = prediction.unbind(dim=1)
    return torch.stack((fx, fy, residual - lever * fx * fy), dim=1)


def _curve_loss(prediction, target):
    raw = _raw_response(prediction, target[:, 3])
    error = (raw - target[:, :3]) / target[:, 4:7]
    weights = target[:, 7:10]
    point = nn.functional.smooth_l1_loss(error, torch.zeros_like(error), beta=0.004, reduction="none")
    # Emphasize high local errors without letting a few irregular reference
    # points dictate the calibration of an entire curve.
    tail = (error.abs().clamp(max=0.12) ** 2) * weights
    return (point * weights).mean() + 2.5 * tail.mean()


def _scales(x, y, schema, steps):
    fz, a, _ = response_geometry(x, schema)
    if steps:
        shape = (-1, steps)
        floor = np.column_stack((0.01 * fz, 0.01 * fz, 0.005 * fz * a))
        floor = np.median(floor.reshape(*shape, 3), axis=1)
        peak = np.max(np.abs(y[:, :3]).reshape(*shape, 3), axis=1)
        return np.maximum(peak, floor).repeat(steps, axis=0), peak >= floor
    floor = np.column_stack((0.10 * fz, 0.10 * fz, 0.045 * fz * a))
    return np.maximum(np.abs(y[:, :3]), floor), None


def _pack(x, y, change, steps, schema, numerics, template, curve_weight):
    encoded_scale = response_scale(x, schema)
    peak, valid = _scales(x, y, schema, steps)
    axial = de_hoogh_axial(x, schema, numerics) if template["axial_anchor"] else None
    features, basis = de_hoogh_factors(x, schema, axial)
    inputs = ((features - template["offset"]) / template["spread"], basis)
    if axial is not None:
        inputs = (*inputs, axial)
    raw = y[:, :3] / encoded_scale
    v = column_values(x, schema)
    ring = v["Clat"] * (0.4 + 0.6 * v["Pinfl"] / 2e5) * 2 * np.pi * v["r0"]
    lever = encoded_scale[:, 0] ** 2 / (ring * encoded_scale[:, 2])
    if change is not None:
        scale = np.maximum(peak, 0.03 * encoded_scale)
        reliability = 1 / (1 + (np.abs(change) / (0.045 * scale)) ** 1.5)
        reliability = np.maximum(reliability, 0.025)
    else:
        reliability = np.ones_like(raw)
    target = np.column_stack((raw, lever, peak / encoded_scale, curve_weight * reliability))
    return np.column_stack(inputs).astype(np.float32), target.astype(np.float32), valid


def _get_model(initial, schema, numerics, device):
    with np.load(initial, allow_pickle=False) as data:
        encoding = data["encoding"].item()
        if (encoding not in ("de_hoogh_factored", "de_hoogh_factored_axial")
                or json.loads(data["schema"].item()) != schema
                or json.loads(data["numerics"].item()) != numerics):
            raise ValueError("The initial artifact must be a compatible factored member")
        layer_count = int(data["layer_count"])
        width = data["bias0"].size
        skips = bool(data["skip_pairs"])
        axial_anchor = encoding == "de_hoogh_factored_axial"
        template = dict(offset=data["offset"], spread=data["spread"], axial_anchor=axial_anchor)
        net = FactoredNetwork(template["offset"].size, width, layer_count - 1, skips, axial_anchor)
        with torch.no_grad():
            for i, layer in enumerate([*net.layers, net.output]):
                layer.weight.copy_(torch.from_numpy(data[f"weight{i}"].T.copy()))
                layer.bias.copy_(torch.from_numpy(data[f"bias{i}"]))
    return net.to(device), template


def _curve_score(net, x, y, steps, valid):
    with torch.no_grad():
        raw = _raw_response(net(x), y[:, 3])
        error = ((raw - y[:, :3]).abs() / y[:, 4:7]).reshape(-1, steps, 3)
        maxima = error.amax(dim=1).cpu().numpy() * 100
    result = np.array([np.quantile(maxima[valid[:, i], i], 0.90) for i in range(3)])
    return result


def fit(args):
    start = perf_counter()
    schema = load_schema("de_hoogh")
    with np.load(args.regular, allow_pickle=False) as regular:
        signature = json.loads(regular["signature"].item())
        numerics = signature["numerics"]
        if signature["schema"] != schema:
            raise ValueError("The scatter dataset uses a different schema")
        rng = np.random.default_rng(args.seed + 11)
        count = min(args.regular_points, len(regular["train_x"]))
        take = rng.choice(len(regular["train_x"]), count, replace=False)
        regular_x, regular_y = regular["train_x"][take], regular["train_y"][take]
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for precision training")
    torch.manual_seed(args.seed)
    torch.set_float32_matmul_precision("highest")
    net, template = _get_model(args.initial, schema, numerics, "cuda")
    x, y, sizes = [], [], []
    for path in args.curves:
        with np.load(path, allow_pickle=False) as data:
            a, b, _ = _pack(data["x"], data["y"], data["change"], int(data["steps"]),
                            schema, numerics, template, 1)
            sizes.append(len(a))
        x.append(a)
        y.append(b)
    a, b, _ = _pack(regular_x, regular_y, None, None, schema, numerics, template, 0.5)
    x.append(a)
    y.append(b)
    del regular_x, regular_y, a, b
    x = torch.from_numpy(np.concatenate(x)).cuda()
    y = torch.from_numpy(np.concatenate(y)).cuda()
    with np.load(args.tune, allow_pickle=False) as tune:
        steps = int(tune["steps"])
        tx, ty, valid = _pack(tune["x"], tune["y"], tune["change"], steps, schema, numerics, template, 1)
    tx = torch.from_numpy(tx).cuda()
    ty = torch.from_numpy(ty).cuda()
    pace_limit = np.array([0.05404926727429351, 0.07047866439490209, 0.30767207630902074])
    rate = torch.tensor(args.learning_rate, device="cuda")
    optimizer = torch.optim.AdamW(net.parameters(), lr=rate, weight_decay=0.00001,
                                  fused=True, capturable=True)
    epoch_best = 0
    best_q90 = _curve_score(net, tx, ty, steps, valid)
    best_loss = np.mean(best_q90 / pace_limit)
    best = {key: value.detach().cpu().clone() for key, value in net.state_dict().items()}
    print(f"Precision refinement: {sizes} curve rows + {count:,} scatter rows. "
          f"Initial independent tuning P90={best_q90.tolist()}%", flush=True)
    bx, by, step = _capture_update(net, optimizer, _curve_loss, x, y, args.batch_size, False)
    padding = (-len(x)) % args.batch_size
    for epoch in range(1, args.epochs + 1):
        rate.fill_(0.000012 + (args.learning_rate - 0.000012) *
                   (1 + math.cos(math.pi * (epoch - 1) / args.epochs)) / 2)
        order = torch.randperm(len(x), device="cuda")
        for indices in torch.cat((order, order[:padding])).split(args.batch_size):
            bx.copy_(x[indices])
            by.copy_(y[indices])
            step.replay()
        if epoch % 4 and epoch != 1 and epoch != args.epochs:
            continue
        p90 = _curve_score(net, tx, ty, steps, valid)
        loss = np.mean(p90 / pace_limit)
        if loss < best_loss:
            best_loss, best_q90, epoch_best = loss, p90, epoch
            best = {key: value.detach().cpu().clone() for key, value in net.state_dict().items()}
        print(f"Epoch {epoch}/{args.epochs} tuning P90={np.round(p90,4).tolist()}% "
              f"best epoch={epoch_best}, elapsed={perf_counter() - start:.0f}s", flush=True)
        if epoch - epoch_best >= args.patience:
            break
    net.load_state_dict(best)
    target = args.artifacts
    target.mkdir(exist_ok=True, parents=True)
    layers = [*net.layers, net.output]
    encoding = "de_hoogh_factored_axial" if net.axial_anchor else "de_hoogh_factored"
    weights = dict(offset=template["offset"], spread=template["spread"],
                   target_spread=np.ones(3, dtype=np.float32), schema=json.dumps(schema),
                   activation="silu", encoding=encoding, layer_count=len(layers),
                   skip_pairs=net.skips, numerics=json.dumps(numerics))
    for i, layer in enumerate(layers):
        weights[f"weight{i}"] = layer.weight.detach().cpu().numpy().T
        weights[f"bias{i}"] = layer.bias.detach().cpu().numpy()
    temporary = target / "de_hoogh.tmp.npz"
    np.savez_compressed(temporary, **weights)
    temporary.replace(target / "de_hoogh.npz")
    (target / "precision_training.json").write_text(json.dumps({
        "initial": str(args.initial), "curves": [str(path) for path in args.curves],
        "regular": str(args.regular), "regular_points": count, "tune": str(args.tune),
        "training_rows": len(x), "seed": args.seed, "epochs": args.epochs, "best_epoch": epoch_best,
        "tuning_p90_percent": best_q90.tolist(),
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Precision artifact: {target / 'de_hoogh.npz'}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--initial", type=Path, required=True)
    p.add_argument("--regular", type=Path, required=True)
    p.add_argument("--curves", type=Path, action="append", required=True)
    p.add_argument("--tune", type=Path, required=True)
    p.add_argument("--artifacts", type=Path, required=True)
    p.add_argument("--regular-points", type=int, default=131072)
    p.add_argument("--seed", type=int, default=15581)
    p.add_argument("--batch-size", type=int, default=4096)
    p.add_argument("--epochs", type=int, default=180)
    p.add_argument("--patience", type=int, default=60)
    p.add_argument("--learning-rate", type=float, default=0.00032)
    fit(p.parse_args())


if __name__ == "__main__":
    main()
