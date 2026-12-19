"""Sample separate de Hoogh training and tuning curves for precision refinement."""

import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
from numba import set_num_threads
from scipy.stats import qmc

from .dataset import DEFAULT_NUMERICS, DEFAULT_WORK, _design
from .de_hoogh_reference import evaluate_with_diagnostics
from .model import default_values, feature_bounds, feature_matrix, load_schema


def curve_design(count, steps, seed):
    schema = load_schema("de_hoogh")
    numerics = DEFAULT_NUMERICS["de_hoogh"]
    features = schema["features"]
    names = {f["name"]: i for i, f in enumerate(features)}
    defaults = default_values(schema)
    active = [f for f in features if f["name"] not in numerics]
    original = _design(schema, count, seed, training=False, numerics=numerics)
    u = qmc.Sobol(13, scramble=True, seed=seed + 1).random_base2((count - 1).bit_length())[:count]
    center = original.copy()

    # Close but distinct profiles around the nominal tyre, regular settings,
    # and broadly varied tyre parameters. Do not reuse any benchmark profiles.
    radius = np.where(u[:, 0] < 0.20, 0.016 + 0.07 * u[:, 1],
                      np.where(u[:, 0] < 0.84, 0.18 + 0.33 * u[:, 1], 0.85 + 0.15 * u[:, 1]))
    for f in active:
        name = f["name"]
        i = names[name]
        center[:, i] = defaults[name] + radius * (original[:, i] - defaults[name])
    alpha = names["alphadeg"]
    ply = names["alphaply"]
    kappa = names["kappa"]
    gamma = names["gammadeg"]
    turn = names["curvature"]
    weak = u[:, 2] < 0.55
    scale = np.where(weak, 0.035 * (1.7 / 0.035)**u[:, 3], 0.8 + 5.2 * u[:, 3])
    center[:, alpha] = (2 * u[:, 4] - 1) * scale - center[:, ply]
    center[:, gamma] = (2 * u[:, 5] - 1) * scale
    center[:, turn] = np.clip((2 * u[:, 6] - 1) * scale * 0.085, -0.3, 0.3)
    center[:, kappa] *= np.where(weak, 0.025 + 0.60 * u[:, 7]**2, 1)

    axes = [f["name"] for f in active] + [
        "kappa", "kappa", "alphadeg", "alphadeg", "Fz", "Fz", "Pinfl",
        "gammadeg", "curvature", "Vc", "Clat", "EI", "cpx", "cpy",
    ]
    axis = np.array([names[axes[i]] for i in (u[:, 8] * len(axes)).astype(int)])
    spans = np.linspace(-1, 1, steps)[None, :]
    grid = np.broadcast_to(center[:, None, :], (count, steps, len(features))).copy()
    for i, f in enumerate(features):
        if f["name"] in numerics:
            continue
        selected = axis == i
        if not selected.any():
            continue
        lo, hi = feature_bounds(f)
        name = f["name"]
        unit = 0.5 * (hi - lo)
        widths = unit * np.where(u[:, 9] < 0.57, 0.18 + 0.64 * u[:, 10], 1)
        middle = 0.5 * (lo + hi) + (u[:, 11] - 0.5) * 0.12 * (hi - lo)
        if name in ("alphadeg", "kappa", "gammadeg", "curvature"):
            widths *= np.where(weak & (u[:, 12] < 0.62), 0.06 + 0.43 * u[:, 10], 1)
            middle = np.zeros(count)
            if name == "alphadeg":
                middle -= center[:, ply]
        swept = middle[:, None] + widths[:, None] * spans
        grid[selected, :, i] = np.clip(swept[selected], lo, hi)
    x = feature_matrix(schema, grid.reshape(-1, len(features)), numerics)
    return x, axis


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curves", type=int, default=4096)
    parser.add_argument("--steps", type=int, default=65)
    parser.add_argument("--seed", type=int, default=206377)
    parser.add_argument("--workers", type=int, default=7)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.curves < 1 or args.steps < 3 or args.workers < 1:
        parser.error("Use positive curve and worker counts and at least three points per curve")
    output = args.output or DEFAULT_WORK / "de_hoogh" / f"precision-{args.seed}-{args.curves}x{args.steps}.npz"
    if output.is_file():
        print(f"Dataset: {output.resolve()}", flush=True)
        return
    start = perf_counter()
    set_num_threads(args.workers)
    x, axes = curve_design(args.curves, args.steps, args.seed)
    labels = []
    for i in range(0, len(x), 16384):
        labels.append(evaluate_with_diagnostics(x[i:i + 16384]))
        print(f"de Hoogh precision reference {min(len(x), i + 16384):,}/{len(x):,}", flush=True)
    results = np.vstack(labels)
    output.parent.mkdir(exist_ok=True, parents=True)
    temporary = output.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, x=x, y=results[:, :4], change=results[:, 4:7],
                        iterations=results[:, 7], axes=axes, steps=args.steps, seed=args.seed)
    temporary.replace(output)
    print(f"Dataset: {output.resolve()} ({perf_counter() - start:.1f} s)", flush=True)


if __name__ == "__main__":
    main()
