"""Inspectable composition of the evidenced lookup interpolation primitives.

No contact, thermal update or complete runtime initialization is implied.
Queries outside the stored grid are rejected by default. The opt-in R1 policy
is bound to one observed source and exact axis grid; no generic policy is inferred.
"""
import math
from lookup_runtime import Axis, corners, f32, interpolate_runtime52, interpolate_coefficients, evaluate_cubic

AXIS_NAMES = ('GaugePressure', 'CarcassTemperature', 'RotationSquared')
AXIS_ORDER = ' -> '.join(AXIS_NAMES)
R1_BOUNDARY_POLICY = 'r1-native-clamp-20261129'
R1_TGM_SHA256 = 'df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1'
R1_EXE_SHA256 = '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460'
R1_AXES = {
    'GaugePressure': (0.0, 145000.0, 210000.0, 275000.0, 350000.0),
    'CarcassTemperature': (273.15, 348.15, 423.15),
    'RotationSquared': (0.0, 20400.0, 43066.7, 68000.0),
}


def _query_axes(document, boundary_policy):
    if boundary_policy is None:
        return [Axis(document['axes'][name]) for name in AXIS_NAMES], None
    if boundary_policy != R1_BOUNDARY_POLICY:
        raise ValueError('Unsupported explicit boundary policy')
    if document.get('source_sha256') != R1_TGM_SHA256 or any(
        tuple(document['axes'][name]) != R1_AXES[name] for name in AXIS_NAMES
    ):
        raise ValueError('R1 boundary policy requires exact source hash and axis grid')
    # All three native runtime axes carried these float32 boundary controls.
    axes = [Axis(R1_AXES[name], 1.0, 0.0, 1.0, 1.0) for name in AXIS_NAMES]
    evidence = {'name': R1_BOUNDARY_POLICY, 'tgm_sha256': R1_TGM_SHA256,
                'executable_sha256': R1_EXE_SHA256,
                'boundary_controls': [1.0, 0.0, 1.0, 1.0],
                'source': 'r1-native-admitted-linked-20261129/manifest.json',
                'native_out_of_grid_output_compared': False}
    return axes, evidence


def query_lookup(document, values, *, contact_load_n=0.0, boundary_policy=None):
    if document.get('schema_version') != 1 or document.get('status') != 'partial_reconstruction':
        raise ValueError('Expected version 1 partial reconstruction')
    if document.get('axis_order') != AXIS_ORDER:
        raise ValueError('Unsupported axis ordering')
    if len(values) != 3 or not all(math.isfinite(x) for x in values):
        raise ValueError('Three finite query values required')
    if not math.isfinite(contact_load_n):raise ValueError('Finite contact-normal load required')
    axes, boundary_evidence = _query_axes(document, boundary_policy)
    if boundary_evidence is None and any(x < axis.values[0] or x > axis.values[-1] for axis, x in zip(axes, values)):
        raise ValueError('Outside stored grid: native extrapolation settings not established')
    table = document['table']
    if any(not math.isfinite(v) or f32(v) != v for row in table for v in row):
        raise ValueError('Expected finite, exactly float32 source values')
    indices, weights = corners(axes, values)
    output = interpolate_runtime52(table, axes, values)
    coefficients = interpolate_coefficients(table, axes, values)
    return {
        'inputs': dict(zip(AXIS_NAMES, values)),
        'policy': 'within stored grid only; no extrapolation configuration assumed' if boundary_evidence is None else R1_BOUNDARY_POLICY,
        'boundary_evidence': boundary_evidence,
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
