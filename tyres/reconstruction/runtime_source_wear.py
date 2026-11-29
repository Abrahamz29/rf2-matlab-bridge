"""Native source abrasion/wear tables (reader9a6550, constructor0b2580)."""
import math
import struct
from .tgm_input import strict_numbers

DEFAULT_ABRASION=struct.unpack('<d',struct.pack('<Q',0x3ddb7cdfd9d7bdbb))[0]


def extend_native_table(values,*,linear):
    values=tuple(values)
    if not 1<=len(values)<=32 or not all(math.isfinite(v) for v in values):
        raise ValueError('One to32finite source entries required')
    result=list(values)
    while len(result)<32:
        result.append(result[-1]*2.-result[-2] if linear and len(result)>1 else result[-1])
    if not all(math.isfinite(v) for v in result):raise ValueError('Nonfinite extended table')
    return tuple(result)


def source_wear_tables(model,*,initializer_wear_scale):
    """param8 is an explicit caller input, never inferred by dividing captures."""
    model.require_valid()
    if not math.isfinite(initializer_wear_scale):raise ValueError('Finite initializer wear scale required')
    selected={};trace=[]
    keys={'AbrasionCurveWLFStartStep','AbrasionVolumePerUnitEnergy','DegradationPerWearFraction','TemporaryAbrasion'}
    for section in model.sections:
        if section.name!='Realtime':continue
        for a in section.assignments:
            if a.key not in keys:continue
            if a.key in selected:raise ValueError('Repeated table declarations outside current admitted source adapter')
            values=strict_numbers(a.raw_value,a.raw_value.count(',')+1 if a.raw_value.strip().startswith('(') else None)
            selected[a.key]=values;trace.append(dict(key=a.key,line=a.line,values=values))
    coordinates=selected.get('AbrasionCurveWLFStartStep',(-8.,1.))
    if len(coordinates)!=2 or coordinates[1]==0:raise ValueError('Nonzero abrasion coordinate step required')
    abrasion=extend_native_table(selected.get('AbrasionVolumePerUnitEnergy',(DEFAULT_ABRASION,)),linear=True)
    # In native reader TemporaryAbrasion overrides the array at that parsed line.
    # Mixed ordering is deliberately rejected instead of silently reordering it.
    if 'TemporaryAbrasion' in selected:
        if 'AbrasionVolumePerUnitEnergy' in selected:raise ValueError('Mixed legacy/modern abrasion declarations not admitted')
        if len(selected['TemporaryAbrasion'])!=1:raise ValueError('One TemporaryAbrasion scalar required')
        abrasion=selected['TemporaryAbrasion']*32
    grip=extend_native_table(selected.get('DegradationPerWearFraction',(1.,)),linear=False)
    scaled=tuple(initializer_wear_scale*v for v in abrasion)
    return dict(source_sha256=model.sha256,initializer_wear_scale=initializer_wear_scale,
        runtime_fields={'0xa48':coordinates[0],'0xa50':1./coordinates[1]},abrasion_table=scaled,wear_grip_table=grip,
        unscaled_abrasion_table=abrasion,assignments=trace,
        limitations=['Initializer param8 must be independently established','Repeated/mixed legacy-modern array declarations rejected'])
