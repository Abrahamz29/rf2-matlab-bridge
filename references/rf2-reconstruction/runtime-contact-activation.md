# Contact activation: prepared boundary

Source: ModMode hybrid `14098f150`, `140989870` C and latter ASM, retrieved
2026-11-22; hashes/bundle in modmode-evidence-index.json (checkpoint170).

## Geometry candidate bookkeeping

98f150 uses preallocated 0x108-byte contact records at runtime+708. Active
pointers are runtime+d70, count d68; contact+60 is signed 16-bit active index
(-1 denotes inactive). Before new collision candidates it removes contacts
whose previous +c0<=0 with swap-last compaction, repairing the moved contact's
index. Remaining records have +c0 reset to negative FLT_MAX (as double).
Collision candidates add previously inactive records to this vector, then
replace geometry only when the candidate's scalar depth exceeds stored +c0.
Candidate records carry a point and normal: contact+c8/d0/d8 receives normal,
contact+e0 receives dot(point,normal), contact+e8 the terrain primitive pointer.
This bookkeeping alone does not set the bristle state to sticking.

989870 computes each of three geometric sample depths as planeConstant minus
the plane-normal dot of ring center plus sample offset. Samples0/1 drive two
bristles; sample2 supports terrain interpolation. Projected world contact point
P equals ringCenter+sampleOffset+depth*normal. Normal-force lookup and normal
damping then supply the load before adhesion. Packed contact+67 stores two
2-bit states. Anchor vectors live at +68+0x18*j; velocity histories at
+98+8*j and +a8+8*j. Material descriptor index is contact+66, geometric
cell index +64. Full collision candidate generation and lookup axes are not
yet reconstructed by this note.

## Prepared state0 to state1

This branch requires positive effective load after the first history pass.
Inputs are projected point P, orthonormal basis T0/N/T1, local velocity
v0/vn/v1, depth d, dt, normalLoad, muStatic and prepared material/adhesion values.

If vn*d<0, set a=max(-1,d/(vn*dt)), tau=a*dt, u0=tau*v0, un=tau*vn,
u1=tau*v1, and fraction=a+1. Anchor per component is
`((T0*u0+N*un)+T1*u1)+P`. Otherwise anchor=P, u0=un=u1=0, fraction=1.

Recomputed history is
`((staticCurve*M1c0+M1b8)*adhesionScale)*(staticRelax*fraction)`.
ASM 98c91a..98c94c proves relax*fraction is multiplied separately.
EffectiveLoad=max(normalLoad-history,0). Trial forces are
f0=u0*M1f0-v0*M210 and f1=u1*M200-v1*M218.
Damping power is `(v1*(v1*M218)+v0*(v0*M210))*(1-fraction)`.

Let capacity=EffectiveLoad*muStatic. Only if f1*f1+f0*f0>capacity*capacity,
scale both forces by capacity/sqrt(f1*f1+f0*f0), with double SQRTPD at98c9e2.
The anchor is NOT rewritten by this cap. State becomes1 at98ca09 even if
the initial trial exceeded capacity; no immediate kinetic transition occurs.
World force uses normalLoad*N + f0*T0 + f1*T1 in that order. Torque uses the
new anchor relative to ring center. History is ultimately stored as float32.
