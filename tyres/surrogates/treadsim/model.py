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


def legacy_training_schema(model):
    """Return the input bounds used by the original released weights."""
    original = {
        "pacejka": {"Fz": (1000, 6500), "b": (0.055, 0.13)},
        "de_hoogh": {"Fz": (800, 7500), "Pinfl": (130000, 320000), "b": (0.075, 0.2)},
    }
    schema = load_schema(model)
    for feature in schema["features"]:
        if feature["name"] in original[model]:
            feature["min"], feature["max"] = original[model][feature["name"]]
    return schema


def check_training_schema(schema, trained):
    """Accept unchanged feature definitions with a narrower fitted range."""
    current_features = schema["features"]
    trained_features = trained.get("features", ())
    top_level = {key: value for key, value in schema.items() if key != "features"}
    if ({key: value for key, value in trained.items() if key != "features"} != top_level
            or len(current_features) != len(trained_features)):
        raise ValueError(f"Trained model schema mismatch: {schema['model']}")
    for active, fitted in zip(current_features, trained_features):
        if active == fitted:
            continue
        active_description = {key: value for key, value in active.items() if key not in ("min", "max")}
        fitted_description = {key: value for key, value in fitted.items() if key not in ("min", "max")}
        if (active["kind"] == "float" and active_description == fitted_description
                and active["min"] <= fitted.get("min", -np.inf)
                < fitted.get("max", np.inf) <= active["max"]):
            continue
        raise ValueError(f"Trained feature definition mismatch: {schema['model']}/{active['name']}")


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


def de_hoogh_axial(x, schema, numerics):
    """Normalized pure-longitudinal Fx from the scalar adhesion envelope."""
    v = column_values(x, schema)
    fz, a, mu = response_geometry(x, schema)
    n = numerics["nbristle"]
    dx = 2 * a / n
    j = np.arange(n) + 1
    z = (j - 0.5) / n
    result = np.empty(len(x), dtype=np.float32)
    for start in range(0, len(x), 8192):
        i = slice(start, start + 8192)
        c1, c2 = v["c1"][i, None], v["c2"][i, None]
        shape = np.where(z <= c1, z / c1, np.where(
            z <= 1 - c2, 1, 1 - ((z - 1 + c2) / c2)**2,
        ))
        peak = fz[i] / (4 * v["b"][i] * a[i] * (1 - 0.5 * c1[:, 0] - c2[:, 0] / 3))
        p = peak[:, None] * shape
        speed_factor = 1 + v["amu"][i] * v["Vc"][i] * np.abs(v["kappa"][i])
        limit = (v["mu0"][i] / speed_factor)[:, None] * (p / 2e5)**(-v["dmudp"][i, None]) * p
        increment = v["cpx"][i] * dx[i] * np.abs(v["kappa"][i]) / (1 + v["kappa"][i])
        ramp = increment[:, None] * j
        # A clipped cumulative ramp with positive steps has a prefix-minimum
        # solution. Negative slip follows by reversing the traction sign.
        traction = ramp + np.minimum(0, np.minimum.accumulate(limit - ramp, axis=1))
        fx = traction.sum(axis=1) * dx[i] * (2 * v["b"][i]) * np.sign(v["kappa"][i])
        result[i] = fx / (fz[i] * mu[i])
    return result


def de_hoogh_factors(x, schema, axial=None):
    """Dimensionless source inputs and a reflection-equivariant output basis."""
    v = column_values(x, schema)
    fz, a, mu = response_geometry(x, schema)
    force = fz * mu
    ratio = a / v["r0"]
    width = v["b"] / a
    shape = 1 - v["c1"] / 2 - v["c2"] / 3
    stiffness_x = 4 * a**2 * v["b"] * shape * v["cpx"] / force
    stiffness_y = 4 * a**2 * v["b"] * shape * v["cpy"] / force
    pressure_factor = 0.4 + 0.6 * v["Pinfl"] / 2e5
    kappa = v["kappa"]
    roll = 1 + kappa
    tangent = np.tan(np.deg2rad(v["alphadeg"] + v["alphaply"]))
    sine = np.sin(np.deg2rad(v["gammadeg"]))
    turn = a * v["curvature"]

    # Under a left/right reflection these three inputs change sign together.
    # Pair products are invariant and retain how slip, camber and turn interact.
    lateral = np.column_stack((stiffness_y * tangent / roll,
                               stiffness_y * sine * ratio,
                               stiffness_y * turn / roll))
    lateral /= np.sqrt(1 + np.sum(lateral**2, axis=1, keepdims=True))
    angle, camber, curvature = lateral.T
    longitudinal = stiffness_x * kappa / roll
    invariant = (
        angle**2, camber**2, curvature**2, angle * camber,
        angle * curvature, camber * curvature,
    )
    x_features = np.column_stack((
        np.arcsinh(longitudinal), kappa, np.log(a), np.log(ratio), np.log(width),
        v["c1"], v["c2"], v["dmudp"], v["amu"] * v["Vc"], np.log(stiffness_x),
        np.log(stiffness_y), np.log(v["EI"] * pressure_factor / (force * a**2)),
        np.log(v["Clat"] * pressure_factor * a**2 / force), np.log(v["Cyaw"] / force),
        np.arcsinh(stiffness_y * np.sqrt((tangent / roll)**2 + (sine * ratio)**2 + (turn / roll)**2)),
        *invariant,
    )).astype(np.float32)
    # No angle-squared term: lateral slip alone cannot produce Fx when the
    # contact has no longitudinal, camber or turn excitation.
    driver = longitudinal / np.sqrt(1 + longitudinal**2)
    if axial is not None:
        x_features = np.column_stack((x_features, axial))
        driver = driver * angle**2
    basis = np.column_stack((driver, *invariant[1:], lateral)).astype(np.float32)
    return x_features, basis


def decode_de_hoogh(coefficients, basis):
    """Recover normalized Fx, Fy and residual Mz from predicted coefficients."""
    scale_x = basis[:, :6]
    scale_lateral = basis[:, 6:]
    return np.column_stack((
        np.sum(coefficients[:, :6] * scale_x, axis=1),
        np.sum(coefficients[:, 6:9] * scale_lateral, axis=1),
        np.sum(coefficients[:, 9:12] * scale_lateral, axis=1),
    ))


class TreadSimSurrogate:
    """Load a portable trained artifact. No MATLAB or training packages needed."""

    def __init__(self, model, artifacts=DEFAULT_ARTIFACTS):
        self.schema = load_schema(model)
        path = Path(artifacts) / f"{model}.npz"
        self._native_sobol = None
        with np.load(path, allow_pickle=False) as data:
            self._trained_schema = json.loads(data["schema"].item())
            check_training_schema(self.schema, self._trained_schema)
            self._extended_bounds = [
                (i, *feature_bounds(fitted))
                for i, (active, fitted) in enumerate(zip(self.schema["features"], self._trained_schema["features"]))
                if feature_bounds(active) != feature_bounds(fitted)
            ]
            self.numerics = json.loads(data["numerics"].item())
            self._blend = None
            self._contact_budget = int(data["contact_budget"]) if "contact_budget" in data else 0
            if self._contact_budget and (
                model != "de_hoogh" or not 1 <= self._contact_budget <= self.numerics["iitend"]
            ):
                raise ValueError(f"Invalid reduced belt contact budget: {model}")
            encoding = data["encoding"].item() if "encoding" in data else None
            if encoding == "pacejka_native_sobol":
                from .pacejka_native import PacejkaNativeSurrogate

                if model != "pacejka":
                    raise ValueError("Invalid model for native Sobol Pacejka weights")
                self.encoding = encoding
                self._native_sobol = PacejkaNativeSurrogate(path)
                if self.numerics != self._native_sobol.numerics:
                    raise ValueError("Invalid native Sobol Pacejka solver settings")
            elif encoding == "de_hoogh_sobol_signed":
                from .de_hoogh_sobol import DeHooghSobolSurrogate

                if model != "de_hoogh":
                    raise ValueError("Invalid model for native Sobol de Hoogh weights")
                self.encoding = encoding
                self._native_sobol = DeHooghSobolSurrogate(path)
            elif encoding == "pacejka_contact_state":
                if model != "pacejka" or self.numerics != {"nrow": 3, "n": 128, "iitend": 12}:
                    raise ValueError("Invalid Pacejka carcass-state solver settings")
                self.encoding = encoding
                self._contact_elements = int(data["contact_elements"])
                if not 2 <= self._contact_elements < self.numerics["n"]:
                    raise ValueError("Invalid Pacejka reduced contact mesh")
                self.offset = data["offset"]
                self.spread = data["spread"]
                self.layers = [(data[f"weight{i}"], data[f"bias{i}"])
                               for i in range(int(data["layer_count"]))]
            elif "ensemble_weights" in data:
                weights = data["ensemble_weights"]
                if (weights.ndim != 2 or weights.shape[1] != 3 or len(weights) < 2
                        or not np.isfinite(weights).all() or (weights < 0).any()
                        or not np.allclose(weights.sum(axis=0), 1)):
                    raise ValueError(f"Invalid force blending weights: {model}")
                self.encoding = "ensemble"
                self._blend = tuple((self._load_member(data, i), row) for i, row in enumerate(weights))
            else:
                self._load_weights(data)

    def _load_weights(self, data, prefix=""):
        self.offset = data[prefix + "offset"]
        self.spread = data[prefix + "spread"]
        self.target_spread = data[prefix + "target_spread"]
        self.layers = [(data[f"{prefix}weight{i}"], data[f"{prefix}bias{i}"])
                       for i in range(int(data[prefix + "layer_count"]))]
        self.activation = data[prefix + "activation"].item()
        self.encoding = data[prefix + "encoding"].item() if prefix + "encoding" in data else "legacy"
        self.skip_pairs = bool(data[prefix + "skip_pairs"]) if prefix + "skip_pairs" in data else False

    def _load_member(self, data, index):
        member = object.__new__(TreadSimSurrogate)
        member.schema = self.schema
        member._trained_schema = self._trained_schema
        member.numerics = self.numerics
        member._blend = None
        member._load_weights(data, f"member{index}_")
        return member

    def _forces(self, x):
        if self.encoding == "pacejka_contact_state":
            from .pacejka_precision import predict_forces

            return predict_forces(x, self.offset, self.spread, self.layers, self._contact_elements)
        if self._blend is not None:
            total = np.zeros((len(x), 3))
            for member, weight in self._blend:
                total += member._forces(x) * weight
            return total
        schema = self._trained_schema
        factored = self.encoding.startswith("de_hoogh_factored")
        axial = de_hoogh_axial(x, schema, self.numerics) if self.encoding.endswith("_axial") else None
        if factored:
            features, basis = de_hoogh_factors(x, schema, axial)
        else:
            features = encode(x, schema)
        h = (features - self.offset) / self.spread
        for i, (weight, bias) in enumerate(self.layers[:-1]):
            h = h @ weight + bias
            if self.activation == "silu":
                h *= 1 / (1 + np.exp(-np.clip(h, -80, 80)))
            else:
                np.tanh(h, out=h)
            if self.skip_pairs and i % 2 == 0:
                if i > 0:
                    h += skip
                skip = h
        weight, bias = self.layers[-1]
        value = h @ weight + bias
        if factored:
            value = decode_de_hoogh(value, basis)
            if axial is not None:
                value[:, 0] += axial
        force = value * self.target_spread * response_scale(x, schema)
        if schema["model"] == "de_hoogh":
            v = column_values(x, schema)
            no_axial_slip = (v["kappa"] == 0) & (v["curvature"] == 0) & (v["gammadeg"] == 0)
            force[no_axial_slip, 0] = 0
            no_slip = no_axial_slip & (v["alphadeg"] + v["alphaply"] == 0)
            force[no_slip] = 0
        force[:, 2] += aligning_correction(x, force, schema)
        return force

    def _predict_trained(self, x):
        if self._native_sobol is not None:
            if self._contact_budget:
                return self._native_sobol.predict(x, budget=self._contact_budget)
            return self._native_sobol.predict(x)
        if self._contact_budget:
            from .de_hoogh_reference import evaluate_condensed

            force = evaluate_condensed(x, self._contact_budget)[:, :3]
            unresolved = ~np.isfinite(force).all(axis=1)
            if unresolved.any():
                force[unresolved] = self._forces(x[unresolved])
        else:
            force = self._forces(x)
        return self._with_trail(x, force)

    def _with_trail(self, x, force):
        fx, fy, mz = force.T
        fz = column_values(x, self.schema)["Fz"]
        usable = np.abs(fy) >= TRAIL_FORCE_FRACTION * fz
        trail = np.divide(-mz, fy, out=np.full_like(fy, np.nan), where=usable)
        return np.column_stack((fx, fy, mz, trail))

    def _predict_reference(self, x):
        if self.schema["model"] == "pacejka":
            from .pacejka_reference import evaluate_pacejka

            force = evaluate_pacejka(x)[:, :3]
        else:
            from .de_hoogh_reference import evaluate

            force = evaluate(x)[:, :3]
        return self._with_trail(x, force)

    def predict(self, inputs):
        """Return rows [Fx N, Fy N, Mz Nm, trail m], in the source convention."""
        x = feature_matrix(self.schema, inputs, self.numerics)
        extended = np.zeros(len(x), dtype=bool)
        for i, lo, hi in self._extended_bounds:
            extended |= (x[:, i] < lo) | (x[:, i] > hi)
        if not extended.any():
            return self._predict_trained(x)
        if extended.all():
            return self._predict_reference(x)
        result = np.empty((len(x), len(OUTPUTS)))
        result[~extended] = self._predict_trained(x[~extended])
        result[extended] = self._predict_reference(x[extended])
        return result

    def curve(self, axis, points, **fixed):
        if axis in fixed:
            raise ValueError(f"Curve axis {axis} is also fixed")
        return self.predict({**fixed, axis: points})
