"""Portable predictor fitted to native MATLAB de Hoogh Sobol samples."""

import json

import numpy as np

from .dataset import DEFAULT_NUMERICS
from .model import (
    TRAIL_FORCE_FRACTION, aligning_correction, check_training_schema,
    column_values, decode_de_hoogh, de_hoogh_factors, feature_matrix, load_schema, response_scale,
)


ENCODING = "de_hoogh_sobol_signed"


def signed_features(x, schema):
    features, basis = de_hoogh_factors(x, schema)
    # The source compares a signed sum of forces and moment to decide when
    # to stop. Mirrored inputs can therefore terminate at different iterates.
    return np.column_stack((features, basis[:, 6:])), basis


class DeHooghSobolSurrogate:
    """Evaluate the direct fit or use it after a bounded reduced belt solve."""

    def __init__(self, path):
        with np.load(path, allow_pickle=False) as data:
            self.numerics = json.loads(data["numerics"].item())
            if data["encoding"].item() != ENCODING or self.numerics != DEFAULT_NUMERICS["de_hoogh"]:
                raise ValueError("Incompatible de Hoogh Sobol artifact")
            self.schema = json.loads(data["schema"].item())
            check_training_schema(load_schema("de_hoogh"), self.schema)
            self.offset = data["offset"]
            self.spread = data["spread"]
            self.layers = [(data[f"weight{i}"], data[f"bias{i}"])
                           for i in range(int(data["layer_count"]))]
        if (self.offset.ndim != 1 or self.spread.shape != self.offset.shape
                or not np.isfinite(self.offset).all() or not (self.spread > 0).all()
                or not self.layers):
            raise ValueError("Invalid feature scaling or layer count in Sobol artifact")

    def _forces(self, x):
        features, basis = signed_features(x, self.schema)
        h = (features - self.offset) / self.spread
        for i, (weight, bias) in enumerate(self.layers[:-1]):
            h = h @ weight + bias
            h *= 1 / (1 + np.exp(-np.clip(h, -80, 80)))
            if i % 2 == 0:
                if i > 0:
                    h += skip
                skip = h
        weight, bias = self.layers[-1]
        force = decode_de_hoogh(h @ weight + bias, basis) * response_scale(x, self.schema)
        force[:, 2] += aligning_correction(x, force, self.schema)
        return force

    def predict_with_routes(self, inputs, budget=0):
        """Return Fx, Fy, Mz, trail and a mask for use of the fitted network."""
        x = feature_matrix(self.schema, inputs, self.numerics)
        if not isinstance(budget, int) or not 0 <= budget <= self.numerics["iitend"]:
            raise ValueError("Expected a contact budget within the source iteration cap")
        if budget:
            from .de_hoogh_reference import evaluate_condensed

            forces = evaluate_condensed(x, budget)[:, :3]
            learned = ~np.isfinite(forces).all(axis=1)
            if learned.any():
                forces[learned] = self._forces(x[learned])
        else:
            learned = np.ones(len(x), dtype=bool)
            forces = self._forces(x)
        fx, fy, mz = forces.T
        fz = column_values(x, self.schema)["Fz"]
        trail = np.divide(-mz, fy, out=np.full_like(fy, np.nan), where=np.abs(fy) >= TRAIL_FORCE_FRACTION * fz)
        return np.column_stack((fx, fy, mz, trail)), learned

    def predict(self, inputs, budget=0):
        return self.predict_with_routes(inputs, budget)[0]
