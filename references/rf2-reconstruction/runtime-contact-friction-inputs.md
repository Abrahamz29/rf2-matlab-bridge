# Contact-dependent friction inputs

Source: ModMode `989870` C/ASM, inspected 2026-11-22. Four normalized terrain
channels c0..c3 are produced from triangle vertex bytes upstream; this note
starts after that interpolation. R denotes runtime fields, D terrain descriptor
fields (all indicated terrain values are float32 widened to double), C contact.

```
w = min(1, (c0*.4+1)*c2)
saturation = min(1,w*4)
low = min(w,.15000000596046448)
damp = low*6.666666401757145
wet = (w-low)*1.176470596485072
groundT = c3*85+265.1499938964844
groove = (1-saturation)*c0
areaWeight = ((1-saturation)*c1)*R730+1
a = (((groove*R828+R820)*groove+1)*(D20*R818+1))*(damp*R830+1)
b = ((groove*R888+R880)*groove+1)*(damp*R890+1)
c = ((groove*R8e8+R8e0)*groove+1)*(damp*R8f0+1)
d = ((groove*R948+R940)*groove+1)*(damp*R950+1)
```

No lower clamps appear in these operations. ASM `98ad..98af` verifies grouping.
For each bristle, mixed temperature is `(groundT-C20)*R7d8+C20`. Contact20
can change between the two bristles through the already reconstructed thermal
path; do not freeze it across that path.

With i=trunc(Cf0), interpolate the runtime b68 double array:
`h=(R[b68+8*(i+1)]-R[b68+8*i])*(Cf0-i)+R[b68+8*i]`.
Then `B=((D28*(1-wet*R7f8))*h)*Cf8`. Common adhesion scale is `D10*B`;
static scale is common*a and kinetic scale common*b. Use the existing WLF
log-speed primitive with local v0/v1 and mixed temperature. These values feed
`runtime_bristle_inputs`, pressure correction and `runtime_friction` in that
order. History is float32 at contact b8+4*bristleIndex; provisional history
preceding pressure correction can alter normal heat/load quantities.

Terrain signed integer58 selects runtime surface triplets starting9a0, stride18:
static factor, kinetic factor, sliding-energy multiplier. If index==0 and wet
is nonzero, interpolate each component between entries zero and one as
`(next-current)*wet+current`; otherwise use the indexed triplet directly.
The final coefficient mixer already documents D14/D18/D1c contributions.

Native field offsets are authoritative here; terrain-channel physical names
and arbitrary terrain-vertex interpolation are not inferred from this formula.
