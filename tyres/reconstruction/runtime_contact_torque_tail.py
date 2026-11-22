"""989870 normal-only torque accumulation and axial removal at function tail."""
import math


def normal_torque_increment(auxiliary_normal,normal,anchor,ring_center):
    x,y,z=(anchor[i]-ring_center[i] for i in range(3))
    nx,ny,nz=(auxiliary_normal*normal[i] for i in range(3))
    value=(nz*y-ny*z,nx*z-nz*x,ny*x-nx*y)
    if not all(map(math.isfinite,value)):raise ValueError('Finite normal torque required')
    return value


def apply_contact_torque_tail(replay,*,axis_a,ring_center):
    total=[0.,0.,0.];rows=[]
    for contact in replay['contacts']:
        for bristle in contact['result']['bristles']:
            phase=bristle['replay'];dispatch=phase['dispatch']
            if dispatch is None or dispatch.branch=='nonpositive_load_state_clear':continue
            load=phase['stages']['initial_history'].auxiliary_normal
            increment=normal_torque_increment(load,contact['result']['geometry'].normal,dispatch.state.anchor,ring_center)
            for i in range(3):total[i]=total[i]+increment[i]
            rows.append(dict(pool_index=contact['pool_index'],bristle=bristle['bristle'],auxiliary_normal=load,increment=increment))
    q=(total[0]*axis_a[0]+axis_a[1]*total[1])+axis_a[2]*total[2]
    torque=tuple(replay['torque_before_tail'][i]-q*axis_a[i] for i in range(3))
    return dict(normal_torque=tuple(total),axial_projection=q,torque_after_tail=torque,contributions=rows)
