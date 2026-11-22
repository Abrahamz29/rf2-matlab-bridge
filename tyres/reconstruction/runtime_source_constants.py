"""Source-resolved 9ae430 spring/material constants; no captured runtime values.

The source mapping must contain resolved constructor defaults. Missing entries
are errors, not zero-valued assumptions. Legacy aliases should be resolved in
reader order before calling this numerical stage.
"""
import math
from .tgm_input import strict_numbers


def resolve_source_constants(model):
    """Reader-order aliases over verified 0b2580 defaults, with provenance."""
    model.require_valid()
    maximum = 3.4028234663852886e38
    source = {'SpringConditions': (0., 0., 0.),
              'BeltSpringX': (maximum, 0., 0., 0.), 'BeltSpringZ': (maximum, 0., 0., 0.),
              'TreadSpringXPerUnitArea': (24000., 0., 0., 0.),
              'TreadSpringZPerUnitArea': (31500., 0., 0., 0.),
              'TemporaryBeltDamper': (maximum, maximum), 'BaseDamperPerUnitArea': (.5, .2, .5),
              'StaticDiffusiveAdhesion': (0., 0., 0.), 'SlidingDiffusiveAdhesion': (0., 0., 0.),
              'SizeMultiplier': (1., 1.)}
    spring_flag = damper_flag = False
    provenance = []
    aliases = {'TemporaryBeltSpring': 2, 'TemporaryBristleSpring': 3,
               'BaseSpringPerUnitArea': 3, 'TemporaryBristleDamper': 3}
    for section in model.sections:
        if section.name != 'Realtime':
            continue
        for assignment in section.assignments:
            key = assignment.key
            if key not in source and key not in aliases:
                continue
            values = strict_numbers(assignment.raw_value, aliases[key] if key in aliases else len(source[key]))
            if key == 'TemporaryBeltSpring':
                for target, value in zip(('BeltSpringX', 'BeltSpringZ'), values):
                    source[target] = (value, *source[target][1:])
            elif key in ('TemporaryBristleSpring', 'BaseSpringPerUnitArea'):
                for target, value in zip(('TreadSpringXPerUnitArea', 'TreadSpringZPerUnitArea'), (values[0], values[2])):
                    source[target] = (value, *source[target][1:])
            elif key == 'TemporaryBristleDamper':
                source['BaseDamperPerUnitArea'] = values
            else:
                source[key] = values
            spring_flag |= key in ('BaseSpringPerUnitArea', 'TreadSpringXPerUnitArea', 'TreadSpringZPerUnitArea')
            damper_flag |= key == 'BaseDamperPerUnitArea'
            provenance.append({'line': assignment.line, 'key': key, 'values': values})
    return dict(source=source, spring_per_area=spring_flag, damper_per_area=damper_flag,
                rates=adhesion_rates(source['StaticDiffusiveAdhesion'], source['SlidingDiffusiveAdhesion']),
                source_sha256=model.sha256, assignments=provenance)


def descriptor_area(*, outer_radii, inner_radii, fraction, size_y, width98, width_a0):
    """9b0c9c source descriptor interpolation, fixed 72 circumferential cells."""
    outer_radii, inner_radii = tuple(outer_radii), tuple(inner_radii)
    if len(outer_radii) != 2 or len(inner_radii) != 2:
        raise ValueError('Two adjacent source radii per surface required')
    if not all(math.isfinite(v) for v in (*outer_radii, *inner_radii, fraction, size_y, width98, width_a0)):
        raise ValueError('Finite descriptor geometry required')
    outer = ((outer_radii[1] - outer_radii[0]) * fraction + outer_radii[0]) * size_y
    inner = ((inner_radii[1] - inner_radii[0]) * fraction + inner_radii[0]) * size_y
    inner_arc = abs((inner * 6.283185307179586) * (1 / 72))
    outer_arc = abs((outer * 6.283185307179586) * (1 / 72))
    width = (width_a0 - width98) + width98
    area = ((outer_arc - inner_arc) + inner_arc) * width
    if not all(math.isfinite(v) for v in (outer, inner, inner_arc, outer_arc, width, area)):
        raise ValueError('Nonfinite descriptor arithmetic')
    return dict(area=area, outer_radius=outer, inner_radius=inner,
                inner_arc=inner_arc, outer_arc=outer_arc, width=width)


def adhesion_rates(static_diffusive_adhesion, sliding_diffusive_adhesion):
    """First tuple entry supplies the time parameter, not the third entry."""
    rows = tuple(tuple(row) for row in (static_diffusive_adhesion, sliding_diffusive_adhesion))
    if any(len(row) != 3 for row in rows) or not all(math.isfinite(v) for row in rows for v in row):
        raise ValueError('Two finite source triples required')
    return dict(zip(('748', '750'), (0.6931471805599453 / max(1e-9, row[0]) for row in rows)))


def source_spring_constants(source, *, material_area, spring_per_area, damper_per_area):
    """Return keyword arguments for prepare_spring_damping and source trace.

    ``material_area`` is the proven descriptor-derived M20*M48 area in m²;
    geometry production remains external. Flags correspond to reader100/101.
    Area may be None when both flags are false; no synthetic area is needed.
    """
    if type(spring_per_area) is not bool or type(damper_per_area) is not bool:
        raise ValueError('Explicit reader flags required')
    widths = {'SpringConditions': 3, 'BeltSpringX': 4, 'BeltSpringZ': 4,
              'TreadSpringXPerUnitArea': 4, 'TreadSpringZPerUnitArea': 4,
              'TemporaryBeltDamper': 2, 'BaseDamperPerUnitArea': 3}
    rows = {key: tuple(source[key]) for key in widths}
    if any(len(rows[key]) != width for key, width in widths.items()):
        raise ValueError('Incorrect resolved source tuple width')
    if material_area is None and (spring_per_area or damper_per_area):
        raise ValueError('Material area required by per-area source flags')
    if (material_area is not None and not math.isfinite(material_area)) or not all(math.isfinite(v) for row in rows.values() for v in row):
        raise ValueError('Finite source values required')
    p, t, r = rows['SpringConditions']
    result = {}
    for key, offset in (('BeltSpringX', 'f90'), ('BeltSpringZ', 'fb0'),
                        ('TreadSpringXPerUnitArea', 'fe0'), ('TreadSpringZPerUnitArea', '1000')):
        base, sp, st, sr = rows[key]
        result['affine_' + offset] = (base - ((t * st + p * sp) + r * sr), sp, st, sr)
    belt0, belt1 = rows['TemporaryBeltDamper']
    damper0, _, damper1 = rows['BaseDamperPerUnitArea']
    area_s = material_area if spring_per_area else 1.0
    area_d = material_area if damper_per_area else 1.0
    denominators = (belt0, belt1, area_s, damper0 * area_d, damper1 * area_d)
    if any(v == 0 for v in denominators):
        raise ValueError('Zero native reciprocal denominator')
    result.update(zip(('runtime_fd0', 'runtime_fd8', 'material_1d8', 'material_1e0', 'material_1e8'),
                      (1 / belt0, 1 / belt1, 2 / area_s, 2 / denominators[3], 2 / denominators[4])))
    if not all(math.isfinite(v) for value in result.values() for v in (value if isinstance(value, tuple) else (value,))):
        raise ValueError('Nonfinite source constant arithmetic')
    return result
