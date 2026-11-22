# Rigid-ring impulse and drift

2026-11-23, Mod Mode ab3d40/ab3790 with0e1c80,0ac360,07edd0,0c4020,ab1e00.
Retained C/ASM in modmode-runtime; evidence checkpoint226. Implementation
`runtime_rigid_ring.py` uses explicit prepared state and caller forces.

Body base is runtime+e10. Body offsets: inverseMass58 (R e68), symmetric
inverse world inertia60/68/70/78/80/88 (R e70..e98), orientation90..d0,
rotation counterd8 (R ee8), omegae0/e8/f0, inverse principal inertiaf8/100/108
(R f08/f10/f18), momentum110/118/120, torque128/130/138, principal inertia
140/148/150 (R f50/f58/f60). Principal and inverse principal values are
separately prepared; no inferred reciprocal replaces captured inputs.

ab3d40 increments v by (dt*inverseMass)*force and L by dt*torque, then computes
omega=J*L through0e1c80. ab3790 advances position with updated velocity.
It recomputes L=O*diag(I)*O^T*omega, then forms c=omega cross L, a=J*c,
b=a cross L+omega cross c. d=(a cross omega+J*b)*(dt/3)-a;
effectiveOmega=omega+(d+(dt/6)*(d cross omega))*(dt/2). These vector formulas
summarize topology; module retains individual ASM grouping and asymmetric
X/Y addition order. Its norm uses (y*y+x*x)+z*z.

For nonzero norm, normalize by reciprocal norm, angle=dt*norm, then left-multiply
O by the axis-angle rotation. Below abs(angle)<0.0377,0ac360 uses native
binary64 sine/cosine Taylor polynomials; outside it calls injectable CRT sin/cos.
The diagonal x term is x*(x*(1-cos))+cos, not x*x*(1-cos)+cos.
Decrement uint32 rotation counter only on this nonzero-norm branch. When low
seven bits become zero,0c4020 applies native approximate orthogonalization
(0.75-normSquared*0.0625 factors), not Gram-Schmidt or normalized cross products.
Finally rebuild J from new O and inverse principal inertia, and refresh omega.

Eight analytic tests cover impulses, translation, update order, spherical and
principal-axis spinning, nonprincipal cross-product signs, periodic repair and injected general-angle trig.
Ten coupling tests additionally cover rotated projection and every lookup
coefficient. Caller mass-center
corrections, external acceleration, fullforce preparation and final frame
translation in9ac770 remain outside this isolated integrator.

## Native phase validation

Capture `tyres/output/reconstruction/r1-native-rigid-phase-20261123` contains
the four scoped entry/leave epochs. `compare_native_rigid_ring.py` freshly
decodes raw bytes and binds their hashes to capture metadata; it also checks
the executable/TGM identities, runtime+e10 body, finite state shapes and
observed dt. Both impulse and drift match **35/35 state scalars exactly** at
dt=0.0004166666666666667. Force/torque seeds remain unchanged in both phases;
impulse leave and drift entry are byte-identical. This validates the observed
branch, not general-angle CRT trigonometry or the surrounding caller.

The first comparison exposed a reversed cross product in the drift expansion:
the native term is omega cross c, not c cross omega. Rechecking ASM and adding
a nonprincipal analytic regression corrected this; no fitted correction was used.

Raw SHA-256:

- impulse enter: `e5f61d88c8b6605a653cc70118b72f6d975152e87ca48b312c90f19822448c90`
- impulse leave / drift enter: `e4736689a5934a85e3c8cc5dd3c318fdacc6d2df0b5f81336c4468c2fff73832`
- drift leave: `61d77f1bd780360c2ad39dd3782ed3eb7bf95dc477b9fb4b5c37f84bcd3fc545`
