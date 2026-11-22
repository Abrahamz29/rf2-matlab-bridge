"""98f150 initial contact-list pruning before new collision candidates.

This stage consumes the previous collision depth c0, independently of packed
bristle state. Admission, terrain intersection and record refresh follow it.
"""
import math
import struct
from .runtime_contact_removal import swap_remove_active

UNVISITED_DEPTH=struct.unpack('<d',struct.pack('<Q',0xc7efffffe0000000))[0]


def prune_collision_contacts(active_pool_indices,depths):
    """Return ordered list, index writes and depth writes without mutation.

    Native removes nonpositive previous depths, swaps the last active pointer
    into the same slot and visits it immediately. Surviving positive depths
    are replaced by the exact sentinel before the geometry query starts.
    ``depths`` must cover the complete entry list; inactive pool rows are not
    interpreted. Nonfinite values are outside this admitted offline domain.
    """
    active=list(active_pool_indices)
    if any(type(p) is not int or p<0 for p in active) or len(set(active))!=len(active):
        raise ValueError('Unique nonnegative contact pool indices required')
    if any(p not in depths or not math.isfinite(depths[p]) for p in active):
        raise ValueError('Complete finite entry collision depths required')
    indices={p:i for i,p in enumerate(active)}
    writes={};trace=[];i=0
    while i<len(active):
        pool=active[i];depth=depths[pool]
        if depth<=0.:
            removal=swap_remove_active(active,i)
            active=list(removal['active_pool_indices'])
            indices.update(removal['active_index_writes'])
            trace.append(dict(pool_index=pool,entry_depth=depth,action='remove',slot=i,swap=removal))
        else:
            writes[pool]=UNVISITED_DEPTH
            trace.append(dict(pool_index=pool,entry_depth=depth,action='reset_depth',slot=i))
            i+=1
    return dict(active_pool_indices=tuple(active),active_indices=indices,depth_writes=writes,
                visited_pool_indices=tuple(row['pool_index'] for row in trace),trace=trace)
