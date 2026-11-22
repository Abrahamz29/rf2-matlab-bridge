"""989870 terrain/contact producers upstream of the existing friction mixer.

Normalized vertex channels and named runtime/terrain fields are prepared inputs;
this does not invent their source assignment or collision interpolation.
"""
import math
from .runtime_logspeed import f32
from .runtime_bristle_inputs import surface_factors


def normalized_terrain_channels(*, center_offset, center_depth, normal, ring_center,
                                origin_xz, coefficients, vertex_rgba,
                                rounding_policy='nearest_even'):
    """989870 fixed-point interpolation of three cached vertex RGBA records.

    coefficients follow cache40,48,50,58; origin is cache30,38. The center
    sample projection uses the ASM-verified bristle-point addition order.
    Integer products/sums wrap as uint32; independent weight clamps are retained.
    """
    if rounding_policy != 'nearest_even':
        raise NotImplementedError('Explicit nearest-even conversion policy required')
    offset,n,center = map(tuple,(center_offset,normal,ring_center))
    origin=tuple(origin_xz);coeff=tuple(coefficients);vertices=tuple(map(tuple,vertex_rgba))
    if any(len(v)!=3 for v in (offset,n,center)) or len(origin)!=2 or len(coeff)!=4:
        raise ValueError('Complete center geometry and four cache coefficients required')
    if not all(math.isfinite(x) for x in (*offset,*n,*center,*origin,*coeff,center_depth)):
        raise ValueError('Finite center/cache geometry required')
    if len(vertices)!=3 or any(len(v)!=4 or any(type(x) is not int or not 0<=x<=255 for x in v) for v in vertices):
        raise ValueError('Three exact four-byte vertex colors required')
    x=(offset[0]+center[0])+n[0]*center_depth
    z=(offset[2]+center[2])+n[2]*center_depth
    dx=x-origin[0];dz=z-origin[1]
    query1=dz*coeff[3]+dx*coeff[2]
    query2=dz*coeff[1]+dx*coeff[0]
    if not all(map(math.isfinite,(x,z,dx,dz,query1,query2))):
        raise ValueError('Nonfinite terrain interpolation arithmetic')
    scale=16843009
    w1=round(max(0.,min(float(scale),query1)))
    w2=round(max(0.,min(float(scale),query2)))
    w0=(scale-w1-w2)&0xffffffff
    words=tuple((vertices[1][k]*w1+vertices[0][k]*w0+vertices[2][k]*w2)&0xffffffff for k in range(4))
    channels=tuple(value*2.3283064370807974e-10 for value in words)
    return dict(center_projected_xz=(x,z),offset_xz=(dx,dz),weight_queries=(query1,query2),
                weights_uint32=(w0,w1,w2),channel_words=words,channels=channels)


def contact_friction_inputs(*, channels, terrain, runtime, contact_temperature,
                            degradation_coordinate, degradation_multiplier,
                            degradation_table, surface_table, surface_index):
    """Expose wetness, four curve weights, degradation and adhesion scales.

    Runtime/terrain dictionaries use hexadecimal offsets without the 0x prefix.
    contact20, contactf0 and contactf8 supply the three named contact scalars.
    No contact-temperature clamp or extrapolation of the degradation table is
    introduced. Temperatures use the native Kelvin scale.
    """
    channels = tuple(channels); table = tuple(degradation_table)
    if len(channels) != 4 or not all(math.isfinite(x) for x in channels):
        raise ValueError('Four finite normalized terrain channels required')
    names = ('730','7d8','7f8','818','820','828','830','880','888','890',
             '8e0','8e8','8f0','940','948','950')
    if not all(math.isfinite(runtime[key]) for key in names) or not all(
            math.isfinite(x) for x in (contact_temperature,degradation_coordinate,degradation_multiplier,*table)):
        raise ValueError('Finite prepared contact/runtime fields required')
    fields = {key:f32(terrain[key]) for key in ('10','14','18','1c','20','28')}
    if not all(map(math.isfinite,fields.values())):
        raise ValueError('Finite float32 terrain fields required')
    c0,c1,c2,c3 = channels
    water = min(1.,(c0*.4+1.)*c2)
    saturation = min(1.,water*4.)
    low = min(water,.15000000596046448)
    damp = low*6.666666401757145
    wet = (water-low)*1.176470596485072
    ground_temperature = c3*85.+265.1499938964844
    groove = (1.-saturation)*c0
    area_weight = ((1.-saturation)*c1)*runtime['730']+1.
    a = (((groove*runtime['828']+runtime['820'])*groove+1.)
         *(fields['20']*runtime['818']+1.))*(damp*runtime['830']+1.)
    weights = [a]
    for linear,quadratic,damping in (('880','888','890'),('8e0','8e8','8f0'),('940','948','950')):
        weights.append(((groove*runtime[quadratic]+runtime[linear])*groove+1.)*(damp*runtime[damping]+1.))
    mixed_temperature = (ground_temperature-contact_temperature)*runtime['7d8']+contact_temperature
    index = math.trunc(degradation_coordinate)
    if not 0 <= index < len(table)-1:
        raise ValueError('Degradation interpolation requires two admitted adjacent entries')
    fraction = degradation_coordinate-index
    degradation = (table[index+1]-table[index])*fraction+table[index]
    base = ((fields['28']*(1.-wet*runtime['7f8']))*degradation)*degradation_multiplier
    common = fields['10']*base
    surfaces = surface_factors(surface_table,surface_index=surface_index,local_17e0=wet)
    result = dict(water=water,saturation=saturation,low_water=low,damp=damp,wet=wet,
                  ground_temperature=ground_temperature,groove=groove,area_weight=area_weight,
                  mixed_temperature=mixed_temperature,degradation_index=index,
                  degradation_fraction=fraction,degradation=degradation,
                  static_adhesion_scale=common*weights[0],kinetic_adhesion_scale=common*weights[1],
                  surface_factors=surfaces,
                  mix_inputs=dict(prepared_B=base,local_1748=weights[0],local_17f0=weights[1],
                                  local_1640=weights[2],local_15e0=weights[3],
                                  terrain14=fields['14'],terrain18=fields['18'],terrain1c=fields['1c']))
    scalars = tuple(x for x in result.values() if isinstance(x,(int,float)))
    if not all(math.isfinite(x) for x in (*scalars,*surfaces,*result['mix_inputs'].values())):
        raise ValueError('Nonfinite prepared friction arithmetic')
    return result
