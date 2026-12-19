"""Package two trained de Hoogh networks and their calibrated force weights."""

import argparse
import json
from pathlib import Path

import numpy as np

from .model import check_training_schema, load_schema


def combine(first, second, output, first_weights):
    schema = load_schema("de_hoogh")
    first_weights = np.asarray(first_weights, dtype=float)
    if (first_weights.shape != (3,) or not np.isfinite(first_weights).all()
            or ((first_weights < 0) | (first_weights > 1)).any()):
        raise ValueError("Provide three blending weights between 0 and 1 for Fx, Fy and Mz")
    arrays = {"ensemble_weights": np.stack((first_weights, 1 - first_weights))}
    for i, path in enumerate((first, second)):
        with np.load(path, allow_pickle=False) as member:
            if "ensemble_weights" in member:
                raise ValueError(f"{path}: expected a single trained de Hoogh network")
            check_training_schema(schema, json.loads(member["schema"].item()))
            for key in ("schema", "numerics"):
                if key in arrays and json.loads(arrays[key].item()) != json.loads(member[key].item()):
                    raise ValueError("Both models must use the same schema and discretization")
                arrays[key] = member[key]
            arrays.update({f"member{i}_{key}": member[key] for key in member.files
                           if key not in ("schema", "numerics")})
    output.parent.mkdir(exist_ok=True, parents=True)
    temporary = output.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, **arrays)
    temporary.replace(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--weights", type=float, nargs=3, required=True, metavar=("FX", "FY", "MZ"))
    args = parser.parse_args()
    combine(args.first, args.second, args.output, args.weights)


if __name__ == "__main__":
    main()
