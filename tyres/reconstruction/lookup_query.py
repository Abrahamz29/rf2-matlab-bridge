"""Inspectable composition of the evidenced lookup interpolation primitives.

No contact, thermal update or complete runtime initialization is implied.
Queries outside the stored grid are rejected until target-specific extrapolation
configuration is established; this is an offline guard, not native behavior.
"""
import math
from lookup_runtime import Axis, corners, f32, interpolate_runtime52, interpolate_coefficients, evaluate_cubic

AXIS_NAMES = ('GaugePressure', 'CarcassTemperature', 'RotationSquared')
AXIS_ORDER = ' -> '.join(AXIS_NAMES)


def query_lookup(document, values, *, contact_load_n=0.0):
    if document.get('schema_version') != 1 or document.get('status') != 'partial_reconstruction':
        raise ValueError('Expected version 1 partial reconstruction')
    if document.get('axis_order') != AXIS_ORDER:
        raise ValueError('Unsupported axis ordering')
    if len(values) != 3 or not all(math.isfinite(x) for x in values):
        raise ValueError('Three finite query values required')
    if not math.isfinite(contact_load_n):raise ValueError('Finite contact-normal load required')
    axes = [Axis(document['axes'][name]) for name in AXIS_NAMES]
    if any(x < axis.values[0] or x > axis.values[-1] for axis, x in zip(axes, values)):
        raise ValueError('Outside stored grid: native extrapolation settings not established')
    table = document['table']
    if any(not math.isfinite(v) or f32(v) != v for row in table for v in row):
        raise ValueError('Expected finite, exactly float32 source values')
    indices, weights = corners(axes, values)
    output = interpolate_runtime52(table, axes, values)
    coefficients = interpolate_coefficients(table, axes, values)
    return {
        'inputs': dict(zip(AXIS_NAMES, values)),
        'policy': 'within stored grid only; no extrapolation configuration assumed',
        'intervals': [{'axis': name, 'lower_index': axis.interval(x)[0],
                       'fraction': axis.interval(x)[1]} for name, axis, x in zip(AXIS_NAMES, axes, values)],
        'corners': [{'row_index': i, 'weight_float64': w, 'weight_float32': f32(w)}
                    for i, w in zip(indices, weights)],
        'runtime52': output,
        'header24': output[:24],
        'node7': [output[i:i+4] for i in range(24, 52, 4)],
        'coefficients_float64': coefficients,
        'polynomial_at_zero': evaluate_cubic(coefficients, 0.0),
        'volume_law': {'contact_normal_load_n':contact_load_n,
                       'volume_m3':evaluate_cubic(coefficients,contact_load_n),
                       'coefficient_units':['m^3','m^3/N','m^3/N^2','m^3/N^3'],
                       'argument_evidence':'ModMode99f260 samples summed node-state+90 via9a4d50',
                       'load_range_validation':'not established; raw polynomial evaluation only'},
        'limitations': ['A separate native in-grid52-float case is validated; this query is not automatically validated',
                        'Volume law load range and original-runtime agreement not established',
                        'Interpolated directions are not renormalized by this primitive',
                        'No contact forces, time stepping or thermal evolution'],
    }
