"""Package the portable precision models for the standard prediction API."""

import argparse
import json
from pathlib import Path

import numpy as np

from .dataset import DEFAULT_NUMERICS
from .model import MODELS, check_training_schema, legacy_training_schema, load_schema


def pack(model, network, directory, budget=10, contact_elements=None, native_sobol=False):
    schema = load_schema(model)
    numerics = DEFAULT_NUMERICS[model]
    with np.load(network, allow_pickle=False) as data:
        arrays = dict(data)
    trained = json.loads(arrays["schema"].item()) if "schema" in arrays else legacy_training_schema(model)
    check_training_schema(schema, trained)
    if model == "pacejka" and native_sobol:
        if not {"feature_version", "risk_probability", "diagnostic_limit"} <= arrays.keys():
            raise ValueError("Expected a native Sobol Pacejka checkpoint")
        arrays.update(schema=json.dumps(trained), numerics=json.dumps(numerics),
                      encoding="pacejka_native_sobol")
    elif model == "pacejka":
        if contact_elements is None and "training" in arrays:
            contact_elements = json.loads(arrays["training"].item())["elements"]
        if contact_elements is None or not 2 <= contact_elements < numerics["n"]:
            raise ValueError("A Pacejka mesh size between 2 and n-1 is required")
        arrays.update(schema=json.dumps(trained), numerics=json.dumps(numerics),
                      encoding="pacejka_contact_state", contact_elements=contact_elements)
    else:
        if native_sobol:
            from .de_hoogh_sobol import ENCODING

            if arrays["encoding"].item() != ENCODING:
                raise ValueError("Expected a native Sobol de Hoogh checkpoint")
        if "schema" not in arrays or json.loads(arrays["numerics"].item()) != numerics:
            raise ValueError("The de Hoogh fallback has incompatible feature or solver settings")
        if not 1 <= budget <= numerics["iitend"]:
            raise ValueError("The de Hoogh contact budget must be within the released source iteration cap")
        arrays["contact_budget"] = budget

    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{model}.npz"
    temporary = directory / f"{model}.tmp.npz"
    np.savez_compressed(temporary, **arrays)
    temporary.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("network", type=Path)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("--contact-budget", type=int, default=10)
    parser.add_argument("--contact-elements", type=int)
    parser.add_argument("--native-sobol", action="store_true", help="package native Sobol Pacejka weights")
    args = parser.parse_args()
    print(pack(args.model, args.network, args.artifacts, args.contact_budget, args.contact_elements, args.native_sobol))


if __name__ == "__main__":
    main()
