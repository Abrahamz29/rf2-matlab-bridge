# Post-contact ring/body coupling140988a30

2026-11-23. Retained988a30 and helper0b01e0 C+ASM, checkpoint216 in
`modmode-evidence-index.json`. This is force coupling, not time integration.
Arguments R runtime, dt, B optional body pointer. B=null returns unchanged.

Caller9ac770 sequence: incoming omega² and runtime lookup/inertia preparation;
collision98f150; sector98d510; contact989870; gas9894d0; coupling988a30;
then, only if R13d2, mass-center corrections/external acceleration and rigid-body
integration ab3d40/ab3790, followed by position-frame adjustment.

## Prepared input fields

Ring position Re50/e58/e60, linear velocity Re38/e40/e48, orientation9 doubles
Rea0..ee0, angular velocity Ref0/ef8/f00. Body equivalents: B40/48/50,
B28/30/38, B90..d0, Be0/e8/f0. Input force/torque accumulators R e20/e28/e30,
f38/f40/f48 and body10/18/20,128/130/138 are carried, not assumed zero.
Lookup coefficients1050..107c are float32 widened to double; multipliers1370..
1398 and damping13a0..13c8 are double. Output power1408 and sector heat58 are
also modified. No position or velocity writes occur in988a30.

Let body orientation be B row-major3x3; native transforms vectors to local
coordinates by B transpose. Local displacement u=B^T*(ringPos-bodyPos),
local velocity v=B^T*(ringVelocity-bodyVelocity), local angular rate
w=B^T*(ringOmega-bodyOmega). Projection grouping is X+Y+Z for local component0,
Y+X+Z for components1/2. Relative matrix A is produced by0b01e0:
A[i,j]=dot(ringRow[i],bodyRow[j]); additions use X+Y+Z except entries01,02,10,20
which use Y+X+Z. Preserve these operation orders, not generic BLAS.

c=((A11+A00)+A22-1)*0.5. If abs(c)<1, theta=acos(c), scale=theta/(sin(theta)*2),
world rotation-vector r=((A21-A12),(A02-A20),(A10-A01))*scale. Otherwise r=(0,0,0)
for c>0, and r=(pi,0,0) for c<=0. Local rotation a=B^T*r uses the projection
grouping above. Native CRT acos/sin are required for general bit identity.

## Six local loads

Use kOFF for widened float atR+OFF; sOFF for double multipliers.

```
Fx = (k1054*a.x + k1050*u.x)*s1370 + v.x*s13a0
Fy = (((k1058*u.y + k105c*u.z) + k1060*a.y) + k1064*a.z)*s1378 + v.y*s13a8
Fz = (((-k105c*u.y + k1058*u.z) - k1064*a.y) + k1060*a.z)*s1380 + v.z*s13b0
Tx = (k106c*a.x + k1068*u.x)*s1388 + w.x*s13b8
Ty = (((k1070*u.y + k1074*u.z) + k1078*a.y) + k107c*a.z)*s1390 + w.y*s13c0
Tz = (((-k1074*u.y + k1070*u.z) - k107c*a.y) + k1078*a.z)*s1398 + w.z*s13c8
```

Negative coefficients use float sign-bit negation before widening. Native
actually adds the negative products; do not algebraically regroup four terms.
Damping loads dv=(v.x*s13a0,v.y*s13a8,v.z*s13b0), dw analogous13b8/c0/c8.
Power=((w.x*dw.x+dw.y*w.y)+dw.z*w.z)+
((v.x*dv.x+dv.y*v.y)+dv.z*v.z), ASM989105..17e. Store1408, then increment
E=power*dt into each of eight sector58 fields (no division by eight here).

## Accumulator updates

Transform F,T back with B. Component0 uses Y+X+Z; components1/2 X+Y+Z.
Write body.force += Fworld and body.torque += Tworld, then ring.force -= Fworld.
Let d=ringPos-bodyPos. Native ring torque updates are:

```
R.f38 -= (d.z*F.y - d.y*F.z) + T.x
R.f40 -= (d.x*F.z - d.z*F.x) + T.y
R.f48 -= (d.y*F.x - d.x*F.y) + T.z
```

Thus the lever-arm term has the opposite sign to d cross F inside the
subtraction. Preserve native signs rather than assuming an external convention.
This completes coupling outputs before caller integration, but requires the
actual B object and incoming contact accumulators; final snapshot forces are
not a direct contact-force oracle. Native general rotation parity is pending.

## Prepared implementation

`tyres/reconstruction/runtime_ring_coupling.py` provides CoupledBody and
ring_body_coupling with explicit positions, velocities, orientations, force and
torque seeds, twelve prequantized lookup floats, six stiffness multipliers,
six damping multipliers and eight sector heat values. A null body is a literal
no-op including prior damping power. General rotation accepts injected acos/sin;
host defaults carry no native CRT identity claim. Ten analytic tests cover
null/equal bodies, spring action/reaction, damping energy, lever-arm sign,
half-turn fallback, rotated-body projection, all twelve cross-coupling
coefficients, cancellation-sensitive power and rejected non-float32 coefficients. No native coupling
output comparison has yet been performed.
