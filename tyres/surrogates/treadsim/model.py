"""Batch prediction with a trained TreadSim surrogate and NumPy."""

import json
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MODELS = ("pacejka", "de_hoogh")
OUTPUTS = ("Fx", "Fy", "Mz", "trail")
SOURCE_NAMES = {"pacejka": "TreadSim.m", "de_hoogh": "ftreadsim.m"}
DEFAULT_ARTIFACTS = REPO / "output" / "treadsim-surrogates"
TRAIL_FORCE_FRACTION = 0.05


def load_schema(model):
    if model not in MODELS:
        raise ValueError(f"Unknown TreadSim model: {model}")
    return json.loads((HERE / f"{model}.json").read_text(encoding="utf-8"))


def feature_bounds(feature):
    if feature["kind"] == "choice":
        return min(feature["values"]), max(feature["values"])
    return feature["min"], feature["max"]


def default_values(schema):
    return {f["name"]: f["default"] for f in schema["features"]}


def column_values(x, schema):
    return {f["name"]: x[:, i] for i, f in enumerate(schema["features"])}


def feature_matrix(schema, inputs, numerics=None):
    """Broadcast named values (with schema defaults) or validate a numeric batch."""
    features = schema["features"]
    numerics = {} if numerics is None else numerics
    if isinstance(inputs, dict):
        defaults = default_values(schema)
        unknown = set(inputs) - defaults.keys()
        if unknown:
            raise ValueError(f"Unknown features: {', '.join(sorted(unknown))}")
        defaults.update(numerics)
        defaults.update(inputs)
        columns = np.broadcast_arrays(*(np.asarray(v, dtype=float) for v in defaults.values()))
        if columns[0].ndim > 1:
            raise ValueError("Named features must be scalars or one-dimensional arrays")
        x = np.column_stack(columns)
    else:
        x = np.asarray(inputs, dtype=float)
        if x.ndim == 1:
            x = x[None, :]
    if x.ndim != 2 or x.shape[1] != len(features):
        raise ValueError(f"Expected a batch with {len(features)} feature columns")
    for f, column in zip(features, x.T):
        lo, hi = feature_bounds(f)
        valid = np.isfinite(column) & (column >= lo) & (column <= hi)
        if f["kind"] == "int":
            valid &= column == np.rint(column)
        elif f["kind"] == "choice":
            valid &= np.isin(column, f["values"])
        if f["name"] in numerics and not (column == numerics[f["name"]]).all():
            raise ValueError(f"{f['name']} is fixed at {numerics[f['name']]} for this trained model")
        if not valid.all():
            idx = np.flatnonzero(~valid)[0]
            allowed = f.get("values", (lo, hi))
            raise ValueError(f"Invalid {f['name']} at row {idx}: {column[idx]} (allowed {allowed})")
    return x


def response_geometry(x, schema):
    """Return normal load, contact half-length and peak friction coefficient."""
    v = column_values(x, schema)
    if schema["model"] == "pacejka":
        return v["Fz"], v["a"], v["mu0"]
    pressure_ratio = v["Pinfl"] / 2e5
    cvert = v["Cvert"] * (1 + 0.1 * (v["Vc"] * 3.6 - 60) / 150) * pressure_ratio
    deflection = v["Fz"] / cvert / v["r0"]
    half_length = 0.4 * v["r0"] * (deflection + 2.25 * np.sqrt(deflection))
    peak_pressure = v["Fz"] / (4 * v["b"] * half_length * (1 - v["c1"] / 2 - v["c2"] / 3))
    mu = v["mu0"] * (peak_pressure / 2e5) ** -v["dmudp"]
    return v["Fz"], half_length, mu


def response_scale(x, schema):
    fz, a, mu = response_geometry(x, schema)
    force = fz * mu
    return np.column_stack((force, force, force * a))


def aligning_correction(x, force, schema):
    """Analytic part of Mz, with the remaining contribution learned from the reference."""
    v = column_values(x, schema)
    fx, fy = force[:, 0], force[:, 1]
    if schema["model"] == "pacejka":
        return -fx * (v["y0"] + v["rigid"] * v["c"] * fy)
    # The uniform ring mode translates against the entire lateral foundation.
    # The residual learns local bending and the difference between the last two iterates.
    distributed_stiffness = v["Clat"] * (0.4 + 0.6 * v["Pinfl"] / 2e5)
    ring_stiffness = distributed_stiffness * (2 * np.pi * v["r0"])
    return -fx * fy / ring_stiffness


def encode(x, schema):
    """Encode the design and relative slip/stiffness terms seen by the brush."""
    if schema["model"] == "pacejka":
        x = x.copy()
        names = {f["name"]: i for i, f in enumerate(schema["features"])}
        rigid = x[:, names["rigid"]] == 1
        defaults = default_values(schema)
        for name in ("cyaw", "cbend", "clat", "epsyprime", "epsyFy"):
            x[rigid, names[name]] = defaults[name]
        for name in ("c", "y0"):
            x[:, names[name]] = defaults[name]
    features = []
    for f, column in zip(schema["features"], x.T):
        lo, hi = feature_bounds(f)
        if f["kind"] == "choice":
            features.extend(column == choice for choice in f["values"])
        elif lo > 0 and hi / lo >= 6:
            features.append(2 * np.log(column / lo) / np.log(hi / lo) - 1)
        else:
            features.append(2 * (column - lo) / (hi - lo) - 1)
    v = column_values(x, schema)
    fz, a, mu = response_geometry(x, schema)
    if schema["model"] == "pacejka":
        alpha = np.deg2rad(v["alphadeg"])
        curvature = v["aphit"] / a
        radius = v["re"]
        width = v["brow"]
        kx = ky = v["CFkappaFz"] / mu
        gamma = np.deg2rad(v["gammadeg"] + v["gammadegcon"])
        features.extend((
            np.log1p(fz * a / v["cbend"]),
            np.log1p(fz * a / v["cyaw"]),
            np.log1p(fz / (a * v["clat"])),
            gamma * v["epsyrgamma"],
        ))
    else:
        alpha = np.deg2rad(v["alphadeg"] + v["alphaply"])
        curvature = v["curvature"]
        radius = v["r0"]
        width = v["b"]
        kx = 4 * a**2 * width * v["cpx"] / (mu * fz)
        ky = 4 * a**2 * width * v["cpy"] / (mu * fz)
        gamma = np.deg2rad(v["gammadeg"])
        pressure_factor = 0.4 + 0.6 * v["Pinfl"] / 2e5
        features.extend((
            np.log1p(fz * a**2 / (v["EI"] * pressure_factor)),
            np.log1p(fz / (a * v["Clat"] * pressure_factor)),
            np.log1p(fz * a / v["Cyaw"]),
            np.log(kx / ky),
        ))
    roll_ratio = 1 + v["kappa"]
    slip_x = v["kappa"] / roll_ratio
    slip_y = np.tan(alpha) / roll_ratio
    slip_speed = np.hypot(slip_x, slip_y) * v["Vc"] * roll_ratio
    features.extend((
        np.arcsinh(kx * slip_x),
        np.arcsinh(ky * slip_y),
        np.arcsinh(np.hypot(kx * slip_x, ky * slip_y)),
        np.arcsinh(ky * a * curvature / roll_ratio),
        np.arcsinh(kx * width * curvature / roll_ratio),
        np.arcsinh(kx * width * np.sin(gamma) / radius),
        np.log1p(v["amu"] * slip_speed),
    ))
    return np.column_stack(features).astype(np.float32)


class TreadSimSurrogate:
    """Load a portable trained artifact. No MATLAB or training packages needed."""

    def __init__(self, model, artifacts=DEFAULT_ARTIFACTS):
        self.schema = load_schema(model)
        with np.load(Path(artifacts) / f"{model}.npz", allow_pickle=False) as data:
            embedded = json.loads(data["schema"].item())
            if embedded != self.schema:
                raise ValueError(f"Trained model schema mismatch: {model}")
            self.offset = data["offset"]
            self.spread = data["spread"]
            self.target_spread = data["target_spread"]
            self.layers = [(data[f"weight{i}"], data[f"bias{i}"]) for i in range(int(data["layer_count"]))]
            self.activation = data["activation"].item()
            self.numerics = json.loads(data["numerics"].item())

    def predict(self, inputs):
        """Return rows [Fx N, Fy N, Mz Nm, trail m], in the source convention."""
        x = feature_matrix(self.schema, inputs, self.numerics)
        h = (encode(x, self.schema) - self.offset) / self.spread
        for weight, bias in self.layers[:-1]:
            h = h @ weight + bias
            if self.activation == "silu":
                h *= 1 / (1 + np.exp(-np.clip(h, -80, 80)))
            else:
                np.tanh(h, out=h)
        weight, bias = self.layers[-1]
        force = (h @ weight + bias) * self.target_spread * response_scale(x, self.schema)
        if self.schema["model"] == "de_hoogh":
            v = column_values(x, self.schema)
            no_axial_slip = (v["kappa"] == 0) & (v["curvature"] == 0) & (v["gammadeg"] == 0)
            force[no_axial_slip, 0] = 0
            no_slip = no_axial_slip & (v["alphadeg"] + v["alphaply"] == 0)
            force[no_slip] = 0
        force[:, 2] += aligning_correction(x, force, self.schema)
        fx, fy, mz = force.T
        fz = column_values(x, self.schema)["Fz"]
        usable = np.abs(fy) >= TRAIL_FORCE_FRACTION * fz
        trail = np.divide(-mz, fy, out=np.full_like(fy, np.nan), where=usable)
        return np.column_stack((fx, fy, mz, trail))

    def curve(self, axis, points, **fixed):
        if axis in fixed:
            raise ValueError(f"Curve axis {axis} is also fixed")
        return self.predict({**fixed, axis: points})
