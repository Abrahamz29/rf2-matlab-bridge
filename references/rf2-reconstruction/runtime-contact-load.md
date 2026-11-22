# Patch lookup to contact load and local velocity

Source: ModMode hybrid `140989870` C/ASM, `1409ae430`, `1409a6550`.
Inspected 2026-11-22; existing exports in
`tyres/output/reconstruction/modmode-runtime/`. No target modifications.

## Patch query

Material `+228` contains 1716 float32 entries: 12 depth rows, 13 angular
columns, 11 condition channels. Channel zero is the baseline. Signed
perturbation channels are selected before iterating contacts:

| Delta | Negative channel/inverse | Nonnegative channel/inverse | Upper weight |
|---|---|---|---|
| `(runtime12c8-101325)-runtime11d8` | 1 / 11e0 | 2 / 11e8 | 2 |
| `runtime12d0-runtime11f0` | 3 / 11f8 | 4 / 1200 | 2 |
| `((ef0²+ef8²)+f00²)-runtime1208` | 5 / 1210 | 6 / 1218 | 2 |
| `runtime12e8` | 7 / 1220 | 8 / 1228 | 1 |
| `runtime12f0` | 9 / 1230 | 10 / 1238 | 1 |

Each weight is `min(upper, float32(delta*inverse))`; there is no lower clamp.
The last two delta fields are retained by offset rather than assuming units.

For sample radial direction V from the existing geometry producer and its
tangent basis T1, use `s=((T1.y*V.y+T1.x*V.x)+T1.z*V.z)*runtime11d0+6`.
Angular index `i=min(11,trunc(max(0,s)))`, fraction
`f=clamp(s-i,runtime11b8,runtime11c0)`. Depth coordinate
`q=depth*runtime11c8`, index `j=min(10,trunc(max(0,q)))`, fraction
`g=clamp(q-j,-30,20)`. Finite, representable integer conversion is assumed.

Corners have float offsets `k=(13*j+i)*11`, `k+11`, `k+143`, `k+154`.
At each corner, start with
`double(float32(weightPressure*table[k+channelPressure]))+double(table[k])`,
then add the four other weighted float32 products, widened individually to
double, in table order above. ASM `98b310..98b3ad` preserves this distinction
from doing all arithmetic in either float32 or float64.

For resulting corner values C0..C3: `lo=(C1-C0)*f+C0`,
`hi=(C3-C2)*f+C2`, `patchHalfLoad=((hi-lo)*g+lo)*0.5`.
If depth<=0 and bristle state is zero, skip this query and use negative
FLT_MAX as the candidate load.

## Velocity and normal damping

First form the previously established projected world point P. Compute each
component `r=P-ringCenter` explicitly, preserving cancellation. Ring angular
velocity is `(ef0,ef8,f00)` and linear velocity `(e38,e40,e48)`.
Point velocity is `omega cross r + linearVelocity`, each component evaluated
as product minus product, then addition. Dot with each basis T0, N and T1
in order `(basis.x*vx+basis.y*vy)+basis.z*vz`. ASM `98b4c6..98b5d4` verifies
the operation order. These are the dispatcher v0, vn and v1 inputs.

`normalDamping=(vn+clamp(vn,-1,1)*runtime1260)*material220` and
`normalLoad=patchHalfLoad-normalDamping`. Keep negative normalLoad. A zero-state
bristle enters the subsequent material/friction code only if normalLoad>=0;
an already active bristle enters regardless. Diagnostics accumulate
`max(0,patchHalfLoad)` at runtime12d8 and `max(0,normalLoad)` at runtime12e0.

Initializer `9ae430` sets `b=max(1e-9, source.f0*areaFactor)` where source.f0
is the middle TemporaryBristleDamper/BaseDamperPerUnitArea component and
areaFactor is area only when source flag101 is set. Material220 becomes
`(b*0.5)*VerticalDampingMultiplier[index]` for tread descriptors. The selector
uses CVTSD2SI at `9b11e4` on `(treadIndex*6)*(1/6)`, with MXCSR rounding. For selected
indices below four, runtime1260 is overwritten with
`(HystereticVerticalDamperPerUnitArea*area)/b`; material iteration order matters.
Reader source offsets are 1d0 for hysteretic damping and 1d8..208 for its seven
vertical multipliers. ASM `9b117e..9b1205` confirms the multiplication and
division order. Constructor0b2580 defaults are source1d0=0 and seven ones at
1d8..208, recorded in runtime-source-defaults.json. The source wrapper applies
these verified defaults. Native R1 initialization comparison reproduces all
eight fields exactly (runtime1260 and seven material220 values); see
`r1-native-normal-damping-comparison.json`.

The runtime snapshot reader exposes patch tables only via explicit
`include_patch_tables=True` (or separate `read_runtime_patch_tables`). Seven
1716-float tables consume 48,048 bytes, plus bounded named controls11b8..1238,
12e8/12f0 and diagnostics12d8/12e0. Caller source/idle/read-budget gates remain
in force. No persistent normalLoad field is invented; comparing a step requires
pre/post captures and sequence reconstruction.

Previous runtimef88 counts accepted adhesion-history tests, not active contact
records. Its old value, floored to one, prepares spring/damper coefficients;
it is then reset and incremented when provisional history<=normalLoad.
