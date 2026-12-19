"""Generate carcass-state labels and train the Pacejka precision surrogate."""

import argparse
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np

from .pacejka_precision import accelerated_state, state_encoding


def _flexible_design(size, seed, schema):
    from scipy.stats import qmc

    from .dataset import DEFAULT_NUMERICS, _design
    from .model import default_values

    numerics = DEFAULT_NUMERICS["pacejka"]
    x = _design(schema, size, seed, training=False, numerics=numerics)
    defaults = np.array(list({**default_values(schema), **numerics}.values()))
    samples = qmc.Sobol(13, scramble=True, seed=seed + 1001).random_base2((size - 1).bit_length())[:size]
    x[:, 6] = 0
    # Include both broad coverage and small deviations from the archived
    # defaults. Positive and negative slip are preserved at every scale.
    tyre_multiplier = 1 - 0.96 * samples[:, 0]**0.2
    tyre_multiplier[samples[:, 1] < 0.28] = 1
    x[:, 10:] = defaults[10:] + tyre_multiplier[:, None] * (x[:, 10:] - defaults[10:])
    for column, exponent, choice, zero_fraction in (
        (1, 1.6, 2, 0.18), (2, 1.6, 4, 0.18), (3, 2.2, 6, 0.22), (4, 2.1, 8, 0.18),
    ):
        x[:, column] *= 10**(-exponent * samples[:, choice])
        x[samples[:, choice + 1] < zero_fraction, column] = 0
    x[samples[:, 10] < 0.12, 15] = 0
    x[samples[:, 11] < 0.10, 0] = 30
    x[samples[:, 12] < 0.10, 5] = 3000
    return x


def make_states(base_dataset, output, extra_size, tuning_size, training_seed, tuning_seed):
    """Use only the original training partition and two independent Sobol designs."""
    from .model import check_training_schema, legacy_training_schema, load_schema
    from .pacejka_precision_brush import brush_inputs, state_labels

    if extra_size < 1 or tuning_size < 1 or training_seed == tuning_seed:
        raise ValueError("Training and tuning designs need positive sizes and distinct seeds")
    with np.load(base_dataset, allow_pickle=False) as data:
        original_training = data["train_x"]
        schema = (json.loads(data["signature"].item())["schema"] if "signature" in data
                  else legacy_training_schema("pacejka"))
    check_training_schema(load_schema("pacejka"), schema)
    if original_training.ndim != 2 or original_training.shape[1] != 29:
        raise ValueError("The base dataset must contain a Pacejka training design with 29 columns")
    original_training = original_training[original_training[:, 6] == 0]
    train = np.vstack((original_training, _flexible_design(extra_size, training_seed, schema)))
    tuning = _flexible_design(tuning_size, tuning_seed, schema)
    train_inputs = brush_inputs(train)
    tuning_inputs = brush_inputs(tuning)
    metadata = dict(schema=schema, base_samples=len(original_training), extra_samples=extra_size,
                    tuning_samples=tuning_size, training_seed=training_seed, tuning_seed=tuning_seed)
    print(f"Labeling {len(train):,} training and {len(tuning):,} tuning points", flush=True)
    np.savez(output, train_u=train_inputs, train_s=state_labels(train_inputs),
             val_u=tuning_inputs, val_s=state_labels(tuning_inputs), metadata=json.dumps(metadata))


def _targets(inputs, states, elements):
    history = states[:, :3]
    physics = accelerated_state(inputs, history, elements)
    x, seed, scale, direction = state_encoding(inputs, history, physics)
    difference = states[:, 3] * direction[:, None] - seed
    y = np.arcsinh(difference / scale[:, None] / [1, 0.5]).astype(np.float32)
    finite = np.isfinite(x).all(axis=1) & np.isfinite(y).all(axis=1)
    return x[finite], y[finite], scale[finite]


def _save_fit(path, linear_layers, offset, spread, epoch, loss, config):
    result = dict(offset=offset, spread=spread, epoch=epoch, validation_loss=loss,
                  layer_count=len(linear_layers), training=json.dumps(config))
    if "schema" in config:
        result["schema"] = json.dumps(config["schema"])
    for i, part in enumerate(linear_layers):
        result[f"weight{i}"] = part.weight.detach().cpu().numpy().T
        result[f"bias{i}"] = part.bias.detach().cpu().numpy()
    scratch = path.with_suffix(".writing.npz")
    np.savez(scratch, **result)
    scratch.replace(path)


def fit(states_path, output, epochs, width, depth, elements, batch_size, seed):
    """Fit the residual to synthetic tuning loss and save portable NumPy weights."""
    import torch
    from torch import nn

    from .train import _capture_update

    torch.manual_seed(seed)
    torch.set_float32_matmul_precision("high")
    with np.load(states_path, allow_pickle=False) as data:
        x, y, _ = _targets(data["train_u"], data["train_s"], elements)
        xv, yv, scale = _targets(data["val_u"], data["val_s"], elements)
        config = json.loads(data["metadata"].item()) if "metadata" in data else {}
    config.update(epochs=epochs, width=width, depth=depth, elements=elements,
                  batch_size=batch_size, seed=seed, used_samples=len(x), used_tuning_samples=len(xv))
    if len(x) < batch_size or not len(xv):
        raise ValueError("Training needs a complete CUDA batch and finite tuning targets")
    offset = x.mean(axis=0)
    spread = np.maximum(x.std(axis=0), 1e-6)
    x, y, xv, yv = (torch.as_tensor(a, device="cuda") for a in ((x - offset) / spread, y, (xv - offset) / spread, yv))
    linear = [nn.Linear(x.shape[1], width), *(nn.Linear(width, width) for _ in range(depth - 1)), nn.Linear(width, 2)]
    layers = [module for part in linear[:-1] for module in (part, nn.SiLU())]
    net = nn.Sequential(*layers, linear[-1]).cuda()
    learning_rate = torch.tensor(0.002, device="cuda")
    optimizer = torch.optim.AdamW(net.parameters(), lr=learning_rate, capturable=True, fused=True, weight_decay=1e-7)
    criterion = nn.SmoothL1Loss(beta=0.07)
    batch_x, batch_y, graph = _capture_update(net, optimizer, criterion, x, y, batch_size, False)
    best_loss = np.inf
    print(f"Training on {len(x):,} points with {len(xv):,} independent tuning points", flush=True)
    for epoch in range(1, epochs + 1):
        start = perf_counter()
        learning_rate.fill_(0.00006 + 0.0019 * (0.5 + 0.5 * math.cos(math.pi * (epoch - 1) / epochs)))
        order = torch.randperm(len(x), device="cuda")
        for index in order[:len(order) // batch_size * batch_size].view(-1, batch_size):
            batch_x.copy_(x[index])
            batch_y.copy_(y[index])
            graph.replay()
        with torch.no_grad():
            guess = net(xv)
            loss = criterion(guess, yv).item()
            if epoch == 1 or epoch % 8 == 0 or epoch == epochs:
                error = np.abs(np.sinh(np.clip(guess.cpu().numpy(), -5, 5)) - np.sinh(yv.cpu().numpy()))
                p90 = np.quantile(error * scale[:, None] * [1, 0.5], 0.9, axis=0)
                print(f"epoch {epoch:3d} tuning loss {loss:.8g} P90 state errors {p90} ({perf_counter() - start:.2f} s)", flush=True)
            if loss < best_loss:
                best_loss = loss
                _save_fit(output, linear, offset, spread, epoch, loss, config)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    states = subparsers.add_parser("states", help="Generate offline flexible-carcass state labels")
    states.add_argument("--base-dataset", type=Path, required=True)
    states.add_argument("--output", type=Path, required=True)
    states.add_argument("--extra-size", type=int, default=524_288)
    states.add_argument("--tuning-size", type=int, default=16_384)
    states.add_argument("--training-seed", type=int, default=80011)
    states.add_argument("--tuning-seed", type=int, default=80326)
    train = subparsers.add_parser("fit", help="Fit and export a NumPy-compatible neural residual")
    train.add_argument("--states", type=Path, required=True)
    train.add_argument("--output", type=Path, required=True)
    train.add_argument("--epochs", type=int, default=100)
    train.add_argument("--width", type=int, default=192)
    train.add_argument("--depth", type=int, default=4)
    train.add_argument("--elements", type=int, default=32)
    train.add_argument("--batch-size", type=int, default=4096)
    train.add_argument("--seed", type=int, default=47)
    args = parser.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    if args.command == "states":
        make_states(args.base_dataset, args.output, args.extra_size, args.tuning_size, args.training_seed, args.tuning_seed)
    else:
        fit(args.states, args.output, args.epochs, args.width, args.depth, args.elements, args.batch_size, args.seed)


if __name__ == "__main__":
    main()
