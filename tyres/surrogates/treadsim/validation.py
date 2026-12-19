"""Compare surrogate curves and point predictions using NumPy."""

import json

import numpy as np

from .model import OUTPUTS, TRAIL_FORCE_FRACTION, column_values, response_geometry


def _usable_labels(y):
    return np.isfinite(y[:, :3]).all(axis=1)


def _summarize(values):
    values = np.asarray(values, dtype=float)
    if not values.size:
        return {"count": 0}
    return dict(count=len(values), median=float(np.median(values)),
                p90=float(np.quantile(values, 0.9)), max=float(np.max(values)))


def _evaluate(surrogate, data, schema, output):
    val_x, val_y = data["validation_x"][1::2], data["validation_y"][1::2]
    val_prediction = surrogate.predict(val_x)
    valid = _usable_labels(val_y)
    residual = val_prediction[valid, :3] - val_y[valid, :3]
    metrics = {}
    for i, name in enumerate(OUTPUTS[:3]):
        error = residual[:, i]
        peak = np.max(np.abs(val_y[valid, i]))
        metrics[name] = dict(
            rmse=float(np.sqrt(np.mean(error**2))),
            mae=float(np.mean(np.abs(error))),
            rmse_pct_reference_peak=float(100 * np.sqrt(np.mean(error**2)) / peak),
            p95_absolute_error=float(np.quantile(np.abs(error), 0.95)),
        )
    fz = column_values(val_x, schema)["Fz"]
    valid_trail = valid & np.isfinite(val_y[:, 3]) & (np.abs(val_y[:, 1]) >= TRAIL_FORCE_FRACTION * fz)
    matched_trail = valid_trail & np.isfinite(val_prediction[:, 3])
    if matched_trail.any():
        residual_trail = val_prediction[matched_trail, 3] - val_y[matched_trail, 3]
        metrics["trail"] = dict(
            samples=int(matched_trail.sum()), reference_available=int(valid_trail.sum()),
            rmse=float(np.sqrt(np.mean(residual_trail**2))), mae=float(np.mean(np.abs(residual_trail))),
        )
    curve_x, curve_y = data["curve_x"], data["curve_y"]
    curve_prediction = surrogate.predict(curve_x)
    curves = json.loads(data["curve_info"].item())
    comparison = compare_curves(curve_x, curve_y, curve_prediction, schema, curves)
    if output is not None:
        np.savez_compressed(
            output, validation_x=val_x, validation_reference=val_y, validation_prediction=val_prediction,
            curve_x=curve_x, curve_reference=curve_y, curve_prediction=curve_prediction,
            curve_info=data["curve_info"],
        )
    return dict(
        point_validation=metrics,
        held_out_point_count=int(valid.sum()),
        held_out_requested_count=len(valid),
        **comparison,
    )


def compare_curves(curve_x, curve_y, curve_prediction, schema, curves):
    """Score precomputed curves using the repository's peak-normalized error."""
    fz_curve, a_curve, _ = response_geometry(curve_x, schema)
    valid_curve = _usable_labels(curve_y)
    valid_prediction = _usable_labels(curve_prediction)
    result = []
    for case in curves:
        rows = slice(case["start"], case["start"] + case["size"])
        ref = curve_y[rows]
        predicted = curve_prediction[rows]
        limits = np.array([0.01 * np.median(fz_curve[rows])] * 2 + [
            0.005 * np.median(fz_curve[rows] * a_curve[rows]),
        ])
        key = dict(case)
        key["usable_force_points"] = int(valid_curve[rows].sum())
        key["usable_prediction_points"] = int(valid_prediction[rows].sum())
        key["reference_peak"] = {name: None for name in OUTPUTS[:3]}
        key["max_error_absolute"] = {name: None for name in OUTPUTS[:3]}
        key["max_error_pct_reference_peak"] = {name: None for name in OUTPUTS[:3]}
        if valid_curve[rows].all() and valid_prediction[rows].all():
            peak = np.max(np.abs(ref[:, :3]), axis=0)
            maximum = np.max(np.abs(predicted[:, :3] - ref[:, :3]), axis=0)
            for i, name in enumerate(OUTPUTS[:3]):
                key["reference_peak"][name] = float(peak[i])
                key["max_error_absolute"][name] = float(maximum[i])
                if peak[i] >= limits[i]:
                    key["max_error_pct_reference_peak"][name] = float(100 * maximum[i] / peak[i])
        result.append(key)

    def summary(cases):
        return {
            name: _summarize([value for case in cases
                              if (value := case["max_error_pct_reference_peak"][name]) is not None])
            for name in OUTPUTS[:3]
        }

    return dict(
        curves=result,
        curve_summary=summary(result),
        nominal_curve_summary=summary([case for case in result if case["profile"] == "nominal"]),
    )
