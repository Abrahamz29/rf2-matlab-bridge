"""Prepared patch lookup and projected-point normal load from ModMode989870."""
import math
from .runtime_logspeed import f32


def source_normal_damping_from_tgm(model):
    from .runtime_source_area import source_material_areas
    from .tgm_input import strict_numbers
    areas=source_material_areas(model)
    # Verified0b2580 defaults at source1d0 and1d8..208.
    hysteretic=0.;multipliers=(1.,)*7;provenance=[]
    for section in model.sections:
        if section.name!='Realtime':continue
        for field in section.assignments:
            if field.key=='HystereticVerticalDamperPerUnitArea':
                hysteretic=strict_numbers(field.raw_value)[0]
            elif field.key=='VerticalDampingMultiplier':
                multipliers=strict_numbers(field.raw_value,7)
            else:continue
            provenance.append(dict(line=field.line,key=field.key,raw_value=field.raw_value))
    resolved=areas['source_constants']
    result=source_normal_damping(material_areas=tuple(d['trace']['area'] for d in areas['descriptors']),
        damper_middle=resolved['source']['BaseDamperPerUnitArea'][1],damper_per_area=resolved['damper_per_area'],
        vertical_damping_multipliers=multipliers,hysteretic_vertical_damper_per_unit_area=hysteretic)
    result.update(source_sha256=model.sha256,assignments=provenance)
    return result


def source_normal_damping(*, material_areas, damper_middle, damper_per_area,
                          vertical_damping_multipliers, hysteretic_vertical_damper_per_unit_area):
    """9b117e..1205 seven tread coefficients; default nearest-even MXCSR.

    Runtime1260 retains the last eligible (mapped index<4) write, i.e. tread3.
    Source fields are explicit: no guessed missing TGM defaults.
    """
    areas=tuple(material_areas);multipliers=tuple(vertical_damping_multipliers)
    if len(areas)!=7 or len(multipliers)!=7 or type(damper_per_area) is not bool:
        raise ValueError('Seven source areas/multipliers and explicit damper flag required')
    if not all(math.isfinite(v) for v in (*areas,*multipliers,damper_middle,hysteretic_vertical_damper_per_unit_area)):
        raise ValueError('Finite normal-damping source inputs required')
    rows=[];runtime1260=None
    for i,area in enumerate(areas):
        product=damper_middle*(area if damper_per_area else 1.)
        base=max(1e-9,product)
        mapped=round(float(i*6)*0.16666666666666666)
        coefficient=(base*.5)*multipliers[mapped]
        if mapped<4:runtime1260=(hysteretic_vertical_damper_per_unit_area*area)/base
        rows.append(dict(material=i,multiplier_index=mapped,source_product=product,clamped_base=base,material_220=coefficient))
    if not all(math.isfinite(r['material_220']) for r in rows) or not math.isfinite(runtime1260):
        raise ValueError('Nonfinite normal damping arithmetic')
    return dict(materials=rows,runtime_1260=runtime1260,runtime_1260_source_material=3)


def patch_weights(*, absolute_pressure, carcass_temperature, angular_velocity, runtime):
    """Runtime offsets remain hexadecimal strings; no inferred source defaults."""
    omega=tuple(angular_velocity)
    if len(omega)!=3:raise ValueError('Three angular velocity components required')
    rotation=(omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2]
    deltas=((absolute_pressure-101325.)-runtime['11d8'],carcass_temperature-runtime['11f0'],
            rotation-runtime['1208'],runtime['12e8'],runtime['12f0'])
    inverse_pairs=(('11e0','11e8'),('11f8','1200'),('1210','1218'),('1220','1228'),('1230','1238'))
    if not all(math.isfinite(v) for v in (*omega,*deltas,*runtime.values())):raise ValueError('Finite patch inputs required')
    rows=[]
    for i,(delta,pair) in enumerate(zip(deltas,inverse_pairs)):
        side=int(delta>=0);inverse=runtime[pair[side]]
        rounded=f32(delta*inverse);weight=min(2. if i<3 else 1.,rounded)
        rows.append(dict(index=1+2*i+side,delta=delta,inverse=inverse,unclamped_float32=rounded,weight=weight))
    return dict(rotation_squared=rotation,weights=rows)


def patch_half_load(*,depth,state_code,tangent1,angular_direction,runtime,table,weights):
    """Prepared M+228 float table; output is one bristle's half-load in N."""
    if state_code not in (0,1,2):raise ValueError('Unsupported contact state')
    if not math.isfinite(depth):raise ValueError('Finite contact depth required')
    if depth<=0 and state_code==0:
        return dict(branch='new_nonpenetrating',half_load=-3.4028234663852886e38)
    t=tuple(tangent1);v=tuple(angular_direction)
    if len(t)!=3 or len(v)!=3 or not all(math.isfinite(x) for x in (*t,*v,*runtime.values())):
        raise ValueError('Finite tangent/direction vectors required')
    if len(table)!=1716 or len(weights)!=5:raise ValueError('12x13x11 patch table and five weights required')
    if any(not math.isfinite(row['weight']) or f32(row['weight'])!=row['weight'] for row in weights):
        raise ValueError('Exact finite float32 patch weights required')
    table=tuple(f32(value) for value in table)
    if not all(math.isfinite(value) for value in table):raise ValueError('Finite patch table required')
    s=((t[1]*v[1]+t[0]*v[0])+t[2]*v[2])*runtime['11d0']+6.
    i=min(11,math.trunc(max(0.,s)))
    fraction=max(runtime['11b8'],min(runtime['11c0'],s-i))
    q=depth*runtime['11c8'];j=min(10,math.trunc(max(0.,q)))
    radial_fraction=max(-30.,min(20.,q-j))
    base=(13*j+i)*11;corners=[];terms=[]
    for start in (base,base+11,base+143,base+154):
        contributions=[]
        for axis,row in enumerate(weights):
            if row['index'] not in (1+2*axis,2+2*axis):raise ValueError('Invalid selected patch contribution index')
            contributions.append(float(f32(row['weight']*table[start+row['index']])))
        value=contributions[0]+float(table[start])
        for contribution in contributions[1:]:value=value+contribution
        corners.append(value);terms.append(contributions)
    low=(corners[1]-corners[0])*fraction+corners[0]
    high=(corners[3]-corners[2])*fraction+corners[2]
    half=((high-low)*radial_fraction+low)*.5
    if not all(math.isfinite(x) for x in (s,q,low,high,half)):raise ValueError('Nonfinite patch arithmetic')
    return dict(branch='patch_lookup',s=s,q=q,lateral_index=i,depth_index=j,fraction=fraction,
                depth_fraction=radial_fraction,corner_offsets=(base,base+11,base+143,base+154),
                corner_contributions=terms,corners=corners,low=low,high=high,half_load=half)


def normal_contact_load(*,projected_point,ring_center,angular_velocity,linear_velocity,
                        tangent0,normal,tangent1,patch_half_load,runtime_1260,material_220,state_code):
    vectors=tuple(tuple(v) for v in (projected_point,ring_center,angular_velocity,linear_velocity,tangent0,normal,tangent1))
    if any(len(v)!=3 for v in vectors) or not all(math.isfinite(x) for v in vectors for x in v):raise ValueError('Finite world vectors required')
    if state_code not in (0,1,2) or not all(math.isfinite(x) for x in (patch_half_load,runtime_1260,material_220)):raise ValueError('Invalid normal load inputs')
    p,c,w,linear,t0,n,t1=vectors;r=tuple(a-b for a,b in zip(p,c))
    world=((w[1]*r[2]-w[2]*r[1])+linear[0],(w[2]*r[0]-w[0]*r[2])+linear[1],(w[0]*r[1]-w[1]*r[0])+linear[2])
    velocities=tuple((basis[0]*world[0]+basis[1]*world[1])+basis[2]*world[2] for basis in (t0,n,t1))
    vn=velocities[1];clamped=max(-1.,min(1.,vn))
    damping=(vn+clamped*runtime_1260)*material_220
    load=patch_half_load-damping
    if not all(math.isfinite(x) for x in (*world,*velocities,damping,load)):raise ValueError('Nonfinite contact load arithmetic')
    return dict(projected_offset=r,world_velocity=world,velocity0=velocities[0],normal_velocity=vn,velocity1=velocities[2],
                clamped_normal_velocity=clamped,damping_force=damping,normal_load=load,
                diagnostic_12d8=max(0.,patch_half_load),diagnostic_12e0=max(0.,load),
                enter_dispatch=state_code!=0 or load>=0)
