# Per-step bristle coefficient producers

Source:989870 ASM989f35..98a17c and C following unrolled seven-material
updates; initializer9ae430 and reader9a6550. Retrieved2026-11-22, existing
evidence index records these functions. Runtime-relative offsets are hex.

Read previous uint32 f88, set n=max(1,value), then reset f88=0. Later each
bristle whose provisional history<=normalLoad increments this count; it is
not simply the number of active contact records.

For each base address b in f90,fb0,fe0,1000 define
`affine(b)=((P*R[b+8]+R[b])+T*R[b+10])+omegaSquared*R[b+18]`,
where P is gauge pressure, T current averaged carcass temperature.
Set D(b)=max(R[b]*0.01,affine(b)). Global compliance contributions are
A=n/D(f90), B=n/D(fb0), U=1/D(fe0), V=1/D(1000).
For each selected material M=materialbase+(m+1)*1cf8, m0..6:

```
M1f8 = M1d8*U + A
M208 = M1d8*V + B
M1f0 = 1/M1f8
M200 = 1/M208
M210 = 1/(n*runtimefd0 + M1e0)
M218 = 1/(n*runtimefd8 + M1e8)
```

M1f0/M200 are the two spring coefficients consumed by the force trial;
M1f8/M208 their stored reciprocals. M210/M218 are damping coefficients.
There is no additional clipping in these formulas.

## Source construction (9ae430 / 9a6550)

Runtime affine tuples map directly: f90=BeltSpringX, fb0=BeltSpringZ,
fe0=TreadSpringXPerUnitArea,1000=TreadSpringZPerUnitArea. Each input tuple
is (base,slopeP,slopeT,slopeRotationSquared). SpringConditions supplies
(Pref,Tref,rotationSquaredRef). Stored intercept is
`base-((Tref*slopeT+Pref*slopeP)+rotationSquaredRef*slopeRotationSquared)`;
ASM9b2db5..de3 confirms this grouping. fd0/fd8 are reciprocals of the two
TemporaryBeltDamper values.

Each seven-node descriptor supplies node index i, interpolation fraction at+8,
and width endpoints at+98/+a0. Interpolate source-node outer y(+8) and inner
y(+f0) between i,i+1, then multiply by SizeMultiplier.second. Compute innerArc
and outerArc as abs((radius*2pi)*(1/72)); outerWidth=(width1-width0)+width0.
Area=((outerArc-innerArc)+innerArc)*outerWidth (ASM9b0c9c..ca6). Preserve the
subtraction/addition even though algebra could simplify it.

M1d8=2/(area if perAreaSpring else1).
M1e0=2/(BaseDamperPerUnitArea.first*(area if perAreaDamper else1));
M1e8=2/(BaseDamperPerUnitArea.third*(area if perAreaDamper else1)).
Reader flags source+100 and+101 respectively are set by BaseSpringPerUnitArea
or either TreadSpringX/ZPerUnitArea, and BaseDamperPerUnitArea. Legacy
TemporaryBristleSpring/TemporaryBristleDamper aliases write their values but do
not set these flags. Alias precedence follows source file parsing order.

Adhesion relaxation is also sourced: reader9a6550 stores StaticDiffusiveAdhesion
tuple at source offsets250,258,260; SlidingDiffusiveAdhesion at268,270,278.
Initializer9ae430 uses the FIRST entries (local1b58/1b40 relative to
source base local1da8): runtime748=ln(2)/max(1e-9,staticFirst),
runtime750=ln(2)/max(1e-9,slidingFirst). Per-step relaxation is
min(1,dt*runtime748) or min(1,dt*runtime750), with no lower clamp.

Before area scaling, effective load=max(normalLoad-provisionalHistory,0).
The pressure/mu path multiplies this by the prepared area factor. Later
activation/sliding/restick history transitions recompute effective load from
normalLoad and their new history without repeating that area multiplication.
This asymmetry must be preserved rather than folded into normalLoad.

## Independent before/after capture inputs

9ac770 ASM9ac7f9..842 sums segment values450,4b0,510,570,5d0,630,690,6f0
in ascending order, multiplies by3f0 and stores12d0 BEFORE scheduled98d510
thermal updates. 989870 then reads12d0 rather than recomputing from those
updated segments. Angular-speed squared is (ef0 squared+ef8 squared)+f00
squared before later988a30 and rigid-ring integration. Gauge pressure is
12c8-101325;98d510 updates gas temperature12c0 but does not write12c8.
Capture before-step f88, these scalar inputs, affine blocks and descriptor
1d8/1e0/1e8; compare independently computed coefficients to after-step stored
1f0/1f8/200/208/210/218. This validates native outputs without stack hooks.
