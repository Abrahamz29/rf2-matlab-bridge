"""Prepared candidate admission in ModMode98f150's late terrain branch.

The producer of candidate triangles and depths is deliberately separate. This
function starts at the e08 pool-index mapping and models the ordered mutations
shown by 9911bc..99125f. It does not initialize unrelated bristle state.
"""
from dataclasses import dataclass
import math
from .runtime_collision_prune import UNVISITED_DEPTH


@dataclass(frozen=True)
class CollisionCandidate:
    pool_index: int
    depth: float
    point: tuple
    normal: tuple
    primitive_pointer: int


def admit_prepared_candidates(active_pool_indices, pool, candidates, *, capacity=504):
    """Apply native order: admit inactive pool entry, then strict depth maximum.

    ``pool`` maps each candidate pool index to a dict with at least signed
    ``active_index`` and ``depth``. It is copied before mutation. An admitted
    inactive entry receives the sentinel even if its candidate depth is lower.
    The routine must be given the complete ordered event stream for its scope;
    it cannot infer terrain intersections or the e08 index mapping.
    """
    if type(capacity) is not int or not 0<capacity<=504:
        raise ValueError('Bounded native pool capacity required')
    active=list(active_pool_indices)
    if len(active)>capacity or len(set(active))!=len(active) or any(type(i) is not int or not 0<=i<capacity for i in active):
        raise ValueError('Invalid active pool list')
    state={k:dict(v) for k,v in pool.items()}
    for i,index in enumerate(active):
        if index not in state or state[index].get('active_index')!=i:
            raise ValueError('Active pool/index mismatch')
    trace=[]
    for candidate in candidates:
        if not isinstance(candidate,CollisionCandidate):raise ValueError('Typed candidate required')
        index=candidate.pool_index
        if type(index) is not int or not 0<=index<capacity or index not in state:
            raise ValueError('Candidate pool index outside prepared mapping')
        if len(candidate.point)!=3 or len(candidate.normal)!=3 or not all(map(math.isfinite,(*candidate.point,*candidate.normal,candidate.depth))):
            raise ValueError('Finite three-dimensional candidate required')
        if type(candidate.primitive_pointer) is not int or candidate.primitive_pointer<0:
            raise ValueError('Opaque primitive pointer required')
        row=state[index]
        if type(row.get('active_index')) is not int or not -1<=row['active_index']<capacity:
            raise ValueError('Invalid signed pool active index')
        if row['active_index']>=0 and (row['active_index']>=len(active) or active[row['active_index']]!=index):
            raise ValueError('Candidate active index disagrees with pointer list')
        admitted=False
        if row['active_index']<0:
            if len(active)>=capacity:raise ValueError('Native pool capacity exceeded')
            row['active_index']=len(active)
            active.append(index)
            row['depth']=UNVISITED_DEPTH
            admitted=True
        old=row['depth']
        if not math.isfinite(old):raise ValueError('Finite prepared pool depth required')
        selected=old<candidate.depth
        if selected:
            x,y,z=candidate.point;nx,ny,nz=candidate.normal
            row.update(depth=candidate.depth,normal=candidate.normal,
                       plane_constant=(y*ny+x*nx)+z*nz,
                       primitive_pointer=candidate.primitive_pointer)
        trace.append(dict(pool_index=index,admitted=admitted,selected=selected,
                          previous_depth=old,result_depth=row['depth']))
    return dict(active_pool_indices=tuple(active),pool=state,trace=tuple(trace),
                scope='98f150 late terrain candidate storage; producer and other candidate branch excluded')
