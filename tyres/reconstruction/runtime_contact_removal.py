"""989870 established-zero-load removal predicate and swap-removal semantics."""
import math


def contact_removal_decision(*,prior_state,other_state,active_index,offsets,normal,angular_velocity,linear_velocity):
    if prior_state not in (0,1,2) or other_state not in (0,1,2):raise ValueError('Known bristle states required')
    if type(active_index) is not int:raise ValueError('Signed active index required')
    points=tuple(tuple(row) for row in offsets)
    n,w,linear=map(tuple,(normal,angular_velocity,linear_velocity))
    if len(points)!=3 or any(len(row)!=3 for row in (*points,n,w,linear)) or not all(math.isfinite(x) for row in (*points,n,w,linear) for x in row):
        raise ValueError('Three relative geometry offsets and finite world vectors required')
    speeds=[]
    for q in (points[0],points[2]):
        vx=(q[2]*w[1]-q[1]*w[2])+linear[0]
        vy=(q[0]*w[2]-q[2]*w[0])+linear[1]
        vz=(q[1]*w[0]-q[0]*w[1])+linear[2]
        speeds.append((vy*n[1]+vx*n[0])+vz*n[2])
    return dict(remove=prior_state!=0 and other_state==0 and active_index>=0 and speeds[0]>0 and speeds[1]>0,
                separation_speeds=tuple(speeds),active_index=active_index,other_state=other_state)


def swap_remove_active(active_pool_indices,index):
    """Return native pointer-list order and active-index writes, without mutation."""
    rows=list(active_pool_indices)
    if len(set(rows))!=len(rows) or type(index) is not int or not 0<=index<len(rows):raise ValueError('Unique active list and valid index required')
    removed=rows[index];last=rows[-1];rows[index]=last;rows.pop()
    writes={last:index,removed:-1}
    return dict(active_pool_indices=tuple(rows),active_count=len(rows),active_index_writes=writes,
                removed_pool_index=removed,loop_index_before_outer_increment=index-1)
