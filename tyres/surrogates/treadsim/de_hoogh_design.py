"""Generate de Hoogh training points around low-signal and combined-slip curves."""

import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.stats import qmc

from .dataset import DEFAULT_NUMERICS, DEFAULT_WORK, SOURCES, _design, _portable_labels
from .model import default_values, feature_bounds, feature_matrix, load_schema


def small_signal_design(size, seed):
    schema = load_schema("de_hoogh")
    numerics = DEFAULT_NUMERICS["de_hoogh"]
    defaults = default_values(schema)
    features = schema["features"]
    names = {f["name"]: i for i, f in enumerate(features)}
    x = _design(schema, size, seed, training=False, numerics=numerics)
    u = qmc.Sobol(11, scramble=True, seed=seed + 1).random_base2((size - 1).bit_length())[:size]

    # Keep one broad stratum, a denser neighbourhood around the default tyre,
    # and single-parameter variations for typical use of the app sliders.
    parameters = [f["name"] for f in features
                  if f["group"] == "tyre" or f["name"] in ("Fz", "Vc", "Pinfl")]
    near = u[:, 0] < 0.62
    axis_only = u[:, 0] < 0.28
    axis = (u[:, 1] * len(parameters)).astype(int)
    for i, name in enumerate(parameters):
        j = names[name]
        x[near & ~axis_only, j] = defaults[name] + 0.36 * (x[near & ~axis_only, j] - defaults[name])
        x[axis_only & (axis != i), j] = defaults[name]

    # Distribute angular amplitudes logarithmically and include axial slip
    # throughout its design range, even when the lateral signal is tiny.
    amplitude = 0.035 * (3.5 / 0.035) ** u[:, 2]
    lateral = (2 * u[:, 3:6] - 1) * amplitude[:, None]
    lateral[:, 2] *= 0.06
    pure_axis = u[:, 6] < 0.40
    primary = (u[:, 7] * 3).astype(int)
    lateral[pure_axis[:, None] & (np.arange(3)[None, :] != primary[:, None])] = 0
    zero_axial = u[:, 8] < 0.25
    small_axial = (u[:, 8] >= 0.25) & (u[:, 8] < 0.68)
    x[zero_axial, names["kappa"]] = 0
    x[small_axial, names["kappa"]] = (2 * u[small_axial, 9] - 1) * 0.04

    # A separate combined-slip stratum reaches farther into saturation.
    combined = u[:, 10] < 0.16
    lateral[combined] *= 4
    for i, name in enumerate(("alphadeg", "gammadeg", "curvature")):
        j = names[name]
        lo, hi = feature_bounds(features[j])
        column = lateral[:, i]
        if name == "alphadeg":
            column = column - x[:, names["alphaply"]]
        x[:, j] = np.clip(column, lo, hi)
    return feature_matrix(schema, x, numerics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=262144)
    parser.add_argument("--seed", type=int, default=80173)
    parser.add_argument("--workers", type=int, default=7)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.size < 1 or args.workers < 1:
        parser.error("--size and --workers must be positive")
    output = args.output or DEFAULT_WORK / "de_hoogh" / f"focused-{args.seed}-{args.size}.npz"
    if output.is_file():
        print(f"Dataset: {output.resolve()}", flush=True)
        return
    start = perf_counter()
    x = small_signal_design(args.size, args.seed)
    work = output.parent / output.stem
    work.mkdir(parents=True, exist_ok=True)
    y = _portable_labels("de_hoogh", work, SOURCES / "ftreadsim.m", x, args.workers)
    temporary = output.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, x=x, y=y, seed=args.seed)
    temporary.replace(output)
    print(f"Dataset: {output.resolve()} ({perf_counter() - start:.1f} s)", flush=True)


if __name__ == "__main__":
    main()
