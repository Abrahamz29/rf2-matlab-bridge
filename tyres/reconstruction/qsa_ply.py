"""Ply geometry weighting and eight-slot accumulation, ModMode9976f0/997350.

Call order and direction/ply selection belong to initializer9917e0. This module
does not invent that schedule. Materials use six columns returned by the native
sampler: density[0], Young modulus[1], compression multiplier[3].
"""
from dataclasses import dataclass
import math


@dataclass
class LinkSlot:
    rest_length: float
    tension: float = 0.
    compression: float = 0.
    bypass_transition: bool = True
    reference_volume_sum: float = 0.
    current_volume_sum: float = 0.


@dataclass
class ProfileAccumulator:
    slots: list
    mass: float = 0.
    reference_volume: float = 0.


@dataclass(frozen=True)
class PlyContribution:
    reference_volume: float
    mass: float
    current_volume: float
    tension: float
    compression: float
    accepted_neighbor: bool
    mass_recipients: tuple


def prepared_profile_slots(rest_lengths):
    """Native reset values; callers provide all eight established rest lengths."""
    rows=tuple(tuple(float(v) for v in row) for row in rest_lengths)
    if not rows or any(len(row)!=8 or any(not math.isfinite(v) or v<=0 for v in row) for row in rows):
        raise ValueError('Eight positive finite rest lengths per profile required')
    return [ProfileAccumulator([LinkSlot(v) for v in row]) for row in rows]


def accumulate_ply(profiles,profile,direction,geometric_weight,ply_thickness,reference_material,current_material,
                   *,divide_current_volume=None):
    """997350 mutates selected slot and mass recipients in native order.

    Volume sums are accumulated BEFORE the neighbor boundary check, including
    invalid end-profile directions. Their stiffness/mass updates are skipped.
    """
    if not isinstance(profile,int) or not 0<=profile<len(profiles) or direction not in range(8):raise ValueError('Invalid profile/direction')
    reference_material=tuple(reference_material);current_material=tuple(current_material)
    if len(reference_material)!=6 or len(current_material)!=6:raise ValueError('Six-column material samples required')
    slot=profiles[profile].slots[direction]
    values=(geometric_weight,ply_thickness,slot.rest_length,*reference_material,*current_material)
    if not all(math.isfinite(v) for v in values) or slot.rest_length<=0 or current_material[0]<=0:
        raise ValueError('Finite inputs, positive rest length/current density required')
    volume=ply_thickness*.5*geometric_weight*slot.rest_length
    mass=volume*reference_material[0]
    slot.reference_volume_sum=volume+slot.reference_volume_sum
    tension=(current_material[1]*.5*ply_thickness*geometric_weight)/slot.rest_length
    # The low-angle flag-2 branch divides (997350 for slot 1 and inline
    # divsd for slots 0/2); other 9917e0 branches multiply a reciprocal.
    # Callers of the generic helper retain its historical slot-1 default.
    divide=direction==1 if divide_current_volume is None else divide_current_volume
    current_volume=mass/current_material[0] if divide else mass*(1.0/current_material[0])
    slot.current_volume_sum=current_volume+slot.current_volume_sum
    compression=tension*current_material[3]
    if direction in (0,4):recipients=(profile,)
    elif direction in (1,2,3):recipients=(profile,profile+1) if profile+1<len(profiles) else ()
    else:recipients=(profile,profile-1) if profile else ()
    if recipients:
        slot.compression=compression+slot.compression
        slot.tension=tension+slot.tension
        slot.bypass_transition=abs(slot.tension-slot.compression)<(abs(slot.compression)+abs(slot.tension)+1e-16)*1e-8
        for recipient in recipients:
            added_mass=mass if len(recipients)==1 else mass*.5
            added_volume=volume if len(recipients)==1 else volume*.5
            profiles[recipient].mass=added_mass+profiles[recipient].mass
            profiles[recipient].reference_volume=added_volume+profiles[recipient].reference_volume
    return PlyContribution(volume,mass,current_volume,tension,compression,bool(recipients),recipients)


def geometric_ply_weight(p2,p3,p4,p5,p6):
    """9976f0 return recovered from assembly, including zero-vector branch."""
    vectors=tuple(tuple(float(v) for v in p) for p in (p2,p3,p4,p5,p6))
    if any(len(p)!=3 or not all(math.isfinite(v) for v in p) for p in vectors):raise ValueError('Five finite3D vectors required')
    p2,p3,p4,p5,p6=vectors
    norm2=p2[0]*p2[0]+p2[1]*p2[1]+p2[2]*p2[2]
    if norm2==0:return 0.
    inverse=1./math.sqrt(norm2);normal=tuple(v*inverse for v in p2)
    lengths=[]
    for index,point in enumerate((p3,p4,p5,p6)):
        vector=tuple(a-b for a,b in zip(p2,point)) if index<2 else point
        if index<2:projection=vector[1]*normal[1]+vector[0]*normal[0]+vector[2]*normal[2]
        else:projection=vector[0]*normal[0]+vector[1]*normal[1]+vector[2]*normal[2]
        tangent=tuple(v-n*projection for v,n in zip(vector,normal))
        lengths.append(math.sqrt(tangent[1]*tangent[1]+tangent[0]*tangent[0]+tangent[2]*tangent[2]))
    return ((lengths[0]+lengths[1])+lengths[2]+lengths[3])*.25
