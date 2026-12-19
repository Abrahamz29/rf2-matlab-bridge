"""Fit the de Hoogh surrogate with nondimensional inputs and a physical output basis."""

import argparse
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from torch import nn

from .model import (
    TreadSimSurrogate, aligning_correction, column_values, de_hoogh_axial, de_hoogh_factors,
    load_schema, response_scale,
)
from .train import _capture_update, _update
from .validation import _evaluate


class FactoredNetwork(nn.Module):
    def __init__(self, feature_count, width, depth, skips, axial_anchor):
        super().__init__()
        self.feature_count = feature_count
        self.layers = nn.ModuleList(
            nn.Linear(feature_count if i == 0 else width, width) for i in range(depth)
        )
        self.output = nn.Linear(width, 12)
        self.skips = skips
        self.axial_anchor = axial_anchor

    def forward(self, inputs):
        h = inputs[:, :self.feature_count]
        basis = inputs[:, self.feature_count:self.feature_count + 9]
        for i, layer in enumerate(self.layers):
            h = nn.functional.silu(layer(h))
            if self.skips and i % 2 == 0:
                if i > 0:
                    h = h + skip
                skip = h
        c = self.output(h).float()
        fx = (c[:, :6] * basis[:, :6]).sum(dim=1)
        if self.axial_anchor:
            fx = fx + inputs[:, -1]
        return torch.stack((
            fx,
            (c[:, 6:9] * basis[:, 6:]).sum(dim=1),
            (c[:, 9:12] * basis[:, 6:]).sum(dim=1),
        ), dim=1)


def _targets(x, y, schema):
    v = column_values(x, schema)
    scale = response_scale(x, schema)
    ring = v["Clat"] * (0.4 + 0.6 * v["Pinfl"] / 2e5) * 2 * np.pi * v["r0"]
    lever = scale[:, 0] ** 2 / (ring * scale[:, 2])
    raw = y[:, :3] / scale
    correction = aligning_correction(x, y, schema) / scale[:, 2]
    return np.column_stack((raw, raw[:, 2] - correction, lever)).astype(np.float32)


def _criterion(prediction, target):
    fx, fy, residual = prediction.unbind(dim=1)
    lever = target[:, 4]
    moment = residual - lever * fx * fy
    force_loss = nn.functional.smooth_l1_loss(prediction[:, :2], target[:, :2], beta=0.025, reduction="none")
    force_loss = force_loss * (1 + 0.10 / (0.022 + target[:, :2].abs()))
    residual_loss = nn.functional.smooth_l1_loss(residual, target[:, 3], beta=0.025)
    scale = 1 + 0.15 * lever
    moment_loss = nn.functional.smooth_l1_loss(moment / scale, target[:, 2] / scale, beta=0.025, reduction="none")
    moment_loss = moment_loss * (1 + 0.13 / (0.025 + (target[:, 2] / scale).abs()))
    return force_loss.mean() + 0.35 * residual_loss + 0.65 * moment_loss.mean()


def _validation_metrics(net, validation):
    return [_criterion(net(x), y).item() for x, y in validation]


def _pack(x, y, schema, numerics, axial_anchor):
    valid = np.isfinite(y[:, :3]).all(axis=1)
    x = x[valid]
    axial = de_hoogh_axial(x, schema, numerics) if axial_anchor else None
    features, basis = de_hoogh_factors(x, schema, axial)
    if axial_anchor:
        basis = np.column_stack((basis, axial))
    return features, basis, _targets(x, y[valid], schema)


def _extra(path):
    with np.load(path, allow_pickle=False) as data:
        return data["x"], data["y"]


def fit(args):
    start = perf_counter()
    schema = load_schema("de_hoogh")
    data = np.load(args.dataset, allow_pickle=False)
    source = json.loads(data["signature"].item())
    if source["schema"] != schema:
        raise ValueError("Expected a de Hoogh dataset with the current schema")
    numerics = source["numerics"]
    physical = (schema, numerics, args.axial_anchor)
    train_packs = [_pack(data["train_x"], data["train_y"], *physical)]
    train_packs.extend(_pack(*_extra(path), *physical) for path in args.extra)
    tuning_packs = [_pack(data["validation_x"][::2], data["validation_y"][::2], *physical)]
    tuning_packs.extend(_pack(*_extra(path), *physical) for path in args.tune_extra)
    x, basis, y = [np.concatenate(group) for group in zip(*train_packs)]
    del train_packs
    offset = x.mean(axis=0)
    spread = np.maximum(0.02, x.std(axis=0))
    stage_width = x.shape[1]
    torch.manual_seed(args.seed)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this training configuration")
    torch.set_float32_matmul_precision("highest" if args.full_precision else "high")
    use_bfloat = not args.full_precision and torch.cuda.is_bf16_supported()

    def put(features, output_basis, target):
        return (
            torch.from_numpy(np.column_stack(((features - offset) / spread, output_basis))).cuda(),
            torch.from_numpy(target).cuda(),
        )

    x, y = put(x, basis, y)
    validation = [put(*pack) for pack in tuning_packs]
    del basis, tuning_packs
    net = FactoredNetwork(stage_width, args.width, args.depth, not args.plain, args.axial_anchor).cuda()
    rate = torch.tensor(args.learning_rate, device="cuda")
    optimizer = torch.optim.AdamW(net.parameters(), lr=rate, weight_decay=0.000035,
                                  fused=True, capturable=True)
    batch = args.batch_size
    if len(x) < batch:
        raise ValueError("Training data must contain at least one full batch")
    print(f"de Hoogh factored: {len(x):,} training rows, "
          f"tuning={[len(v[0]) for v in validation]}, width={args.width}, "
          f"depth={args.depth}, bfloat16={use_bfloat}", flush=True)
    bx, by, step = _capture_update(net, optimizer, _criterion, x, y, batch, use_bfloat)
    best_loss, best_epoch, best = float("inf"), 0, None
    padding = (-len(x)) % batch
    for epoch in range(args.epochs):
        lr = 0.00005 + (args.learning_rate - 0.00005) * (1 + math.cos(math.pi * epoch / args.epochs)) / 2
        rate.fill_(lr)
        order = torch.randperm(len(x), device="cuda")
        for indices in torch.cat((order, order[:padding])).split(batch):
            bx.copy_(x[indices])
            by.copy_(y[indices])
            step.replay()
        with torch.no_grad():
            losses = _validation_metrics(net, validation)
        loss = losses[0] if len(losses) == 1 else 0.5 * (losses[0] + np.mean(losses[1:]))
        if loss < best_loss:
            best_loss, best_epoch = loss, epoch + 1
            best = {key: value.detach().cpu().clone() for key, value in net.state_dict().items()}
        if epoch == 0 or (epoch + 1) % 10 == 0:
            print(f"epoch {epoch + 1}/{args.epochs} tuning="
                  f"{np.round(losses, 6).tolist()} best={best_loss:.6f} "
                  f"elapsed={perf_counter() - start:.0f}s", flush=True)
        if epoch + 1 - best_epoch >= args.patience:
            break
    if best is None:
        raise RuntimeError("No finite validation checkpoint")
    net.load_state_dict(best)
    target = args.artifacts
    target.mkdir(exist_ok=True, parents=True)
    layers = [*net.layers, net.output]
    encoding = "de_hoogh_factored_axial" if args.axial_anchor else "de_hoogh_factored"
    weights = dict(
        offset=offset, spread=spread, target_spread=np.ones(3, dtype=np.float32),
        schema=json.dumps(schema), activation="silu", encoding=encoding,
        layer_count=len(layers), skip_pairs=net.skips, numerics=json.dumps(numerics),
    )
    for i, layer in enumerate(layers):
        weights[f"weight{i}"] = layer.weight.detach().cpu().numpy().T
        weights[f"bias{i}"] = layer.bias.detach().cpu().numpy()
    temporary = target / "de_hoogh.tmp.npz"
    np.savez_compressed(temporary, **weights)
    temporary.replace(target / "de_hoogh.npz")
    portable = TreadSimSurrogate("de_hoogh", target)
    torch.set_float32_matmul_precision("highest")
    with torch.no_grad():
        probe = data["validation_x"][:32]
        axial = de_hoogh_axial(probe, schema, numerics) if args.axial_anchor else None
        f, b = de_hoogh_factors(probe, schema, axial)
        if args.axial_anchor:
            b = np.column_stack((b, axial))
        gpu = torch.from_numpy(np.column_stack(((f - offset) / spread, b))).cuda()
        force = net(gpu).cpu().numpy() * response_scale(probe, schema)
        force[:, 2] += aligning_correction(probe, force, schema)
        np.testing.assert_allclose(portable.predict(probe)[:, :3], force, rtol=2e-5, atol=0.04)
    report = _evaluate(portable, data, schema, target / "de_hoogh_validation.npz")
    report.update(
        model="de_hoogh", feature_count=21, train_usable=len(x), source=source,
        best_epoch=best_epoch, best_validation_loss=best_loss, device="cuda",
        architecture={"hidden_width": args.width, "hidden_layers": args.depth,
                      "skip_pairs": net.skips, "encoding": encoding},
        training={"seed": args.seed, "epochs": args.epochs, "batch_size": batch,
                  "learning_rate": args.learning_rate, "extra": [str(p) for p in args.extra],
                  "tune_extra": [str(p) for p in args.tune_extra], "mixed_precision": use_bfloat},
    )
    (target / "de_hoogh_validation.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report["curve_summary"], indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--extra", type=Path, action="append", default=[])
    parser.add_argument("--tune-extra", type=Path, action="append", default=[])
    parser.add_argument("--width", type=int, default=384)
    parser.add_argument("--depth", type=int, default=6)
    parser.add_argument("--epochs", type=int, default=210)
    parser.add_argument("--batch-size", type=int, default=4096)
    parser.add_argument("--seed", type=int, default=2049)
    parser.add_argument("--learning-rate", type=float, default=0.002)
    parser.add_argument("--patience", type=int, default=75)
    parser.add_argument("--full-precision", action="store_true")
    parser.add_argument("--plain", action="store_true")
    parser.add_argument("--axial-anchor", action="store_true")
    fit(parser.parse_args())


if __name__ == "__main__":
    main()
