"""Source WLF/curve inputs for ModMode runtime, with constructor provenance.

Curve construction is separate from contact-dependent coefficient producers.
No pressure/contact-state coefficients are inferred from source names.
"""
import struct
import math
from .tgm_input import strict_numbers
from .thermal_initialization import prepare_wlf
from .runtime_friction import prepared_curve


def _double(bits):
    return struct.unpack('<d', struct.pack('<Q', int(bits, 16)))[0]


def construct_curve(values):
    """1400b2480 exact two-sided cubic coefficient construction."""
    values = tuple(values)
    if len(values) != 6 or not all(math.isfinite(v) for v in values):
        raise ValueError('Six finite curve inputs required')
    x0,y0,xm,ym,x1,y1 = values
    coefficients = []
    for x,y in ((x0,y0),(x1,y1)):
        distance=xm-x; delta=ym-y
        if distance == 0:
            coefficients.append((0.,0.))
        else:
            square=distance*distance
            if square == 0 or square*distance == 0:
                raise ValueError('Curve denominator underflow outside admitted domain')
            coefficients.append(((delta*3.)/square,(delta*-2.)/(square*distance)))
    result=(xm,x0,y0,*coefficients[0],x1,y1,*coefficients[1])
    if not all(math.isfinite(v) for v in result):
        raise ValueError('Nonfinite curve coefficient arithmetic')
    return result


def resolve_base_coefficients(source, *, initializer_static=None, initializer_sliding=None):
    """9ae430 runtime738/740; nonpositive source selects initializer arguments.

    Caller-provided fallback origins remain explicit, not attributed to TGM.
    """
    result = {}
    for key, offset, fallback in (('StaticBaseCoefficient','738',initializer_static),
                                  ('SlidingBaseCoefficient','740',initializer_sliding)):
        value = source[key][0]
        if not math.isfinite(value):
            raise ValueError('Finite source base coefficient required')
        uses_fallback = value <= 0
        if uses_fallback:
            if fallback is None or not math.isfinite(fallback):
                raise ValueError('Explicit finite initializer argument required for '+key)
            value = fallback
        result[offset] = dict(value=value, source='initializer_argument' if uses_fallback else key)
    return result


def source_adhesion_material(report, *, material_area, static_diffusive_adhesion, sliding_diffusive_adhesion):
    """9b1030..10af source adhesion triples and source descriptor area."""
    rows=tuple(tuple(row) for row in (static_diffusive_adhesion,sliding_diffusive_adhesion))
    if any(len(row)!=3 for row in rows) or not all(math.isfinite(v) for row in rows for v in row) or not math.isfinite(material_area):
        raise ValueError('Finite area and source adhesion triples required')
    result={}; values=[]
    for row,curve_offset,offsets in zip(rows,('838','898'),(('1b8','1c0'),('1c8','1d0'))):
        _,second,third=row
        block=report['curve_blocks'][curve_offset]
        value=prepared_curve(block,block[0]).value
        if value==0:
            raise ValueError('Zero native split curve denominator')
        result[offsets[0]]=-(((1.-third)*material_area)*second)
        result[offsets[1]]=-((third*material_area)*(second/value))
        values.append(value)
    if not all(math.isfinite(v) for v in result.values()):
        raise ValueError('Nonfinite material adhesion arithmetic')
    return dict(fields=result,split_curve_values=tuple(values),material_area=material_area)


def source_friction_inputs(model, *, initializer_static=None, initializer_sliding=None):
    model.require_valid()
    source = {
        'WLFParameters': tuple(_double(v) for v in ('406e64cccccccccc','4049000000000000','c021b851eb851eb8','4049c00000000000')),
        'TerrainWeightOnContactTemperature': (_double('3fb999999999999a'),),
        'StaticBaseCoefficient': (0.,), 'SlidingBaseCoefficient': (0.,),
        'StaticDiffusiveAdhesion': (0.,0.,0.), 'SlidingDiffusiveAdhesion': (0.,0.,0.),
    }
    curve_keys = ('StaticCurve', 'SlidingAdhesionCurve', 'SlidingMicroDeformationCurve', 'SlidingMacroDeformationCurve')
    curves = {}
    # Constructor calls receive these binary64 values directly, already in the
    # evaluator's coordinate domain; do not multiply these defaults by ln(10).
    default_curve_bits = (
        ('4065a00000000000','3fe3333333333333','4077500000000000','3ff2666666666666','4085080000000000','3fe3333333333333'),
        ('c0352f0c64aa21d9','3fd999999999999a','c027f2670d9eee9d','3ffb333333333333','c0061ad547a6661a','3fc999999999999a'),
        ('c027f2670d9eee9d','3fd3333333333333','c0061ad547a6661a','3ffccccccccccccd','4010941ff5bccc94','3fd3333333333333'),
        ('c0061ad547a6661a','3fc999999999999a','4010941ff5bccc94','4000000000000000','40261ad547a6661a','3fd999999999999a'))
    constructor_inputs = {key: tuple(_double(v) for v in bits) for key,bits in zip(curve_keys,default_curve_bits)}
    provenance = []
    for section in model.sections:
        if section.name != 'Realtime':
            continue
        for field in section.assignments:
            if field.key not in source and field.key not in curve_keys:
                continue
            width = 6 if field.key in curve_keys else len(source[field.key])
            values = strict_numbers(field.raw_value, width if width != 1 else None)
            if field.key in curve_keys:
                curves[field.key] = values
                constructor_inputs[field.key] = tuple(value*2.302585092994046 if field.key!='StaticCurve' and i%2==0 else value
                                                       for i,value in enumerate(values))
            else:
                source[field.key] = values
            provenance.append(dict(line=field.line,key=field.key,values=values))
    prepared = prepare_wlf(source['WLFParameters']).runtime_values
    kwargs = dict(temperature_mix=source['TerrainWeightOnContactTemperature'][0],
                  reference_temperature=prepared[0], shift_numerator=prepared[1], shift_denominator=prepared[2])
    raw_blocks={offset:construct_curve(constructor_inputs[key]) for offset,key in zip(('838','898','8f8','958'),curve_keys)}
    bases=resolve_base_coefficients(source,initializer_static=initializer_static,initializer_sliding=initializer_sliding)
    blocks={offset:tuple((bases['738' if offset=='838' else '740']['value']*value) if i in (2,3,4,6,7,8) else value
                         for i,value in enumerate(block)) for offset,block in raw_blocks.items()}
    return dict(source_sha256=model.sha256, source=source, explicit_curves=curves, curve_constructor_inputs=constructor_inputs,
                unscaled_curve_blocks=raw_blocks, base_coefficients=bases, curve_blocks=blocks,
                log_speed_kwargs=kwargs, runtime_fields=dict(zip(('7d8','800','808','810'), kwargs.values())),
                assignments=provenance,
                status='source WLF and four native curve blocks resolved; contact-dependent coefficient producers remain separate')
