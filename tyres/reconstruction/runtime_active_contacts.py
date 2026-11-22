"""Prepared 989870 active-contact loop, before its rolling-torque tail.

The callback must replay both bristles using the supplied current active index.
Collision admission/record initialization belongs before this bounded loop.
"""
import math
from .runtime_contact_removal import swap_remove_active


def replay_active_contacts(active_pool_indices, replay_contact, *, initial_force, initial_torque):
    """Run a complete prepared list or reject an incomplete callback result.

    Explicit seeds are native e20/e28/e30 and f38/f40/f48 on entry to989870.
    No zero seed or missing-contact force is silently assumed. Callback signature
    is replay_contact(pool_index, active_index), returning replay_two_bristles.
    Returned sums precede the separate989870 rolling-torque tail and988a30.
    """
    active=list(active_pool_indices)
    if any(type(p) is not int or p<0 for p in active) or len(set(active))!=len(active):
        raise ValueError('Unique nonnegative pool indices required')
    force=list(initial_force);torque=list(initial_torque)
    if len(force)!=3 or len(torque)!=3 or not all(math.isfinite(v) for v in force+torque):
        raise ValueError('Explicit finite three-component force/torque seeds required')
    indices={p:i for i,p in enumerate(active)};trace=[];i=0
    while i<len(active):
        pool=active[i];result=replay_contact(pool,i)
        if result.get('status')!='two_bristles_complete':
            raise ValueError(f'Incomplete contact replay for pool {pool}; no whole-list sum available')
        rows=result['bristles']
        if len(rows)!=2 or [r['bristle'] for r in rows]!=[0,1]:
            raise ValueError('Both bristles in native order required')
        increments=[]
        for row in rows:
            replay=row['replay'];dispatch=replay['dispatch']
            if replay['status'] in ('whole_contact_gate_noop','negative_new_load_noop'):
                increments.append(None);continue
            if dispatch is None or dispatch.world_force is None or dispatch.world_torque is None:
                raise ValueError('Missing established-contact force contribution')
            f,t=dispatch.world_force,dispatch.world_torque
            if len(f)!=3 or len(t)!=3 or not all(math.isfinite(v) for v in (*f,*t)):
                raise ValueError('Finite force/torque contributions required')
            # Native writes contribution + existing accumulator per bristle.
            for k in range(3):force[k]=f[k]+force[k];torque[k]=t[k]+torque[k]
            increments.append(dict(force=tuple(f),torque=tuple(t)))
        entry=dict(pool_index=pool,active_index=i,result=result,increments=increments,
                   force_after=tuple(force),torque_after=tuple(torque))
        if type(result.get('removed')) is not bool:raise ValueError('Explicit removal decision required')
        if result['removed']:
            removal=swap_remove_active(active,i);active=list(removal['active_pool_indices'])
            indices.update(removal['active_index_writes']);entry['swap_remove']=removal
            # Native decrements the loop index before its outer increment.
        else:i+=1
        trace.append(entry)
    return dict(active_pool_indices=tuple(active),active_indices=indices,visited_pool_indices=tuple(r['pool_index'] for r in trace),
                force_before_tail=tuple(force),torque_before_tail=tuple(torque),contacts=trace,
                scope='Prepared collision-phase list only; rolling torque tail and988a30 excluded')
