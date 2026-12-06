"""Source-backed ring and surface/history constructor components (9ae430).

No tyre identity gate, captured constants, or constructor-completion claim.
Only source fields and an explicit initial binary32 lookup are consumed.
"""
from __future__ import annotations

import math
from .tgm_input import strict_numbers
from .runtime_ring_damping import initial_ring_damping


# 0b2580 defaults; reader9a6550 maps these exact fields to the source object.
DEFAULTS = {
    'TemporaryRingMassInertia': (0., 0., 0., 0.),
    'TemporaryRingDamper': (.2,) * 6,
    'MassInertiaMultiplier': (1.,) * 4,
    'RingStiffnessMultiplier': (1.,) * 6,
    'MaxRadiusWithExtension': (.375,),
    'DegradationCurveParameters': (0., 3.4028234663852886e38),
}
HISTORY_NUMERATOR = 0.005333333333333333


def resolve_constructor_source(model):
    """Resolve verified defaults and unique source assignments with provenance.

    RingMass/RingInertiaStandard must be calculated QSA metadata. Duplicate
    relevant fields are rejected, rather than silently choose parser semantics.
    """
    model.require_valid()
    source = dict(DEFAULTS)
    seen = set()
    assignments = []
    widths = {'RingMass': 1, 'RingInertiaStandard': 3}
    for section in model.sections:
        for field in section.assignments:
            key = field.key
            width = (len(DEFAULTS[key]) if section.name == 'Realtime' and key in DEFAULTS
                     else widths.get(key) if section.name == 'QuasiStaticAnalysis' else None)
            if width is None:
                continue
            if key in seen:
                raise ValueError('Repeated constructor source field: ' + key)
            seen.add(key)
            source[key] = strict_numbers(field.raw_value, width if width != 1 else None)
            if len(source[key]) != width:
                raise ValueError('Incorrect constructor source width: ' + key)
            assignments.append(dict(key=key, line=field.line, values=source[key]))
    if not set(widths) <= seen:
        raise ValueError('Calculated RingMass and RingInertiaStandard required')
    return dict(source=source, source_sha256=model.sha256, assignments=assignments,
                defaulted=tuple(key for key in DEFAULTS if key not in seen))


def prepare_ring_constants(initial_runtime52, *, ring_mass, ring_inertia,
                           mass_inertia_multipliers, mass_inertia_override,
                           stiffness_multipliers, damping_ratios):
    """9b274e..9b30ba effective ring body constants and six initial dampers.

    Body overrides are applied after multiplication. An inertia override is
    selected only when all three override components are positive. Source
    multiplier effects on the resident lookup table remain a separate stage;
    they are not reapplied to the effective body inertia after its override.
    """
    inertia = tuple(ring_inertia)
    multipliers = tuple(mass_inertia_multipliers)
    override = tuple(mass_inertia_override)
    stiffness = tuple(stiffness_multipliers)
    ratios = tuple(damping_ratios)
    if tuple(map(len, (inertia, multipliers, override, stiffness, ratios))) != (3, 4, 4, 6, 6):
        raise ValueError('Expected 3 inertias, 4 multipliers/overrides and 6 springs/dampers')
    if not all(math.isfinite(x) for x in (ring_mass, *inertia, *multipliers, *override, *stiffness, *ratios)):
        raise ValueError('Finite ring constructor inputs required')
    if ring_mass <= 0 or any(x <= 0 for x in (*inertia, *multipliers)):
        raise ValueError('Positive source mass, inertias and multipliers required')
    if any(x < 0 for x in (*stiffness, *ratios)):
        raise ValueError('Nonnegative ring stiffness and damping ratios required')
    mass = multipliers[0] * ring_mass
    principal = tuple(multipliers[i + 1] * inertia[i] for i in range(3))
    mass_overridden = override[0] > 0
    inertia_overridden = all(x > 0 for x in override[1:])
    if mass_overridden:
        mass = override[0]
    if inertia_overridden:
        principal = override[1:]
    if not all(math.isfinite(x) and x > 0 for x in (mass, *principal)):
        raise ValueError('Positive finite effective mass and inertias required')
    inverse_mass = 1. / mass
    inverse_inertia = tuple(1. / x for x in principal)
    damping = initial_ring_damping(initial_runtime52, mass=mass,
        principal_inertia=principal, damping_ratios=ratios)
    if not all(math.isfinite(x) for x in (mass, inverse_mass, *principal, *inverse_inertia, *damping)):
        raise ValueError('Nonfinite effective ring constants')
    fields = {0xe18:mass, 0xe68:inverse_mass, 0xf68:mass}
    fields.update({0xf50+8*i:x for i,x in enumerate(principal)})
    fields.update({0xf08+8*i:x for i,x in enumerate(inverse_inertia)})
    fields.update({0x1370+8*i:x for i,x in enumerate(stiffness)})
    fields.update({0x13a0+8*i:x for i,x in enumerate(damping)})
    return dict(mass=mass, inverse_mass=inverse_mass, principal_inertia=principal,
        inverse_principal_inertia=inverse_inertia, stiffness=stiffness,
        damping=damping, damping_ratios=ratios, runtime_fields=fields,
        mass_override_applied=mass_overridden, inertia_override_applied=inertia_overridden)


def prepare_surface_history_controls(*, max_radius_with_extension,
                                     degradation_curve_parameters, initializer_wear_scale):
    """Source+228/+5b8/+5c0 -> runtime718/720/728/b58/b60.

    MaxRadiusWithExtension is a source maximum-radius control, not an inferred
    nominal tyre radius. The factor 0.005333... belongs to the native sector
    schedule; do not multiply this stored field by dt during construction.
    """
    params = tuple(degradation_curve_parameters)
    if len(params) != 2 or not all(math.isfinite(x) for x in
            (max_radius_with_extension, initializer_wear_scale, *params)):
        raise ValueError('Finite radius, wear scale and two degradation parameters required')
    if max_radius_with_extension <= 0 or params[1] <= 0 or initializer_wear_scale < 0:
        raise ValueError('Positive radius/history interval and nonnegative wear scale required')
    distance = (max_radius_with_extension * 2.) * .2
    if not math.isfinite(distance) or distance <= 0:
        raise ValueError('Positive finite surface distance required')
    inverse_distance = 1. / distance
    history_rate = (initializer_wear_scale * HISTORY_NUMERATOR) / params[1]
    if not all(math.isfinite(x) for x in (distance, inverse_distance, history_rate)):
        raise ValueError('Nonfinite surface/history arithmetic')
    return dict(max_radius_with_extension_m=max_radius_with_extension,
        degradation_activation_temperature_k=params[0], degradation_history_rate=history_rate,
        initializer_wear_scale=initializer_wear_scale,
        runtime_fields={0x718:max_radius_with_extension, 0x720:distance,
                        0x728:inverse_distance, 0xb58:params[0], 0xb60:history_rate})


def constructor_components(model, initial_runtime52, *, initializer_wear_scale):
    """Prepare this bounded constructor subset from a candidate source model."""
    resolved = resolve_constructor_source(model)
    src = resolved['source']
    ring = prepare_ring_constants(initial_runtime52, ring_mass=src['RingMass'][0],
        ring_inertia=src['RingInertiaStandard'], mass_inertia_multipliers=src['MassInertiaMultiplier'],
        mass_inertia_override=src['TemporaryRingMassInertia'],
        stiffness_multipliers=src['RingStiffnessMultiplier'], damping_ratios=src['TemporaryRingDamper'])
    controls = prepare_surface_history_controls(max_radius_with_extension=src['MaxRadiusWithExtension'][0],
        degradation_curve_parameters=src['DegradationCurveParameters'], initializer_wear_scale=initializer_wear_scale)
    return dict(ring=ring, controls=controls, provenance=resolved,
        generic_native_constructor_parity=False, complete_runtime_initializer=False)
