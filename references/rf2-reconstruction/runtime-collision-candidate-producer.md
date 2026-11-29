# First grid-cell collision candidate producer

2026-11-29. Source: retained Mod Mode `0x14098f150.c/.asm` under
`tyres/output/reconstruction/modmode-runtime`; ASM990c06..990f09.
Implementation: `tyres/reconstruction/runtime_collision_candidate_producer.py`.

Runtime df8 points to records of six doubles, stride30hex: segment start at
0/8/10, end at18/20/28. The earlier broadphase aaac90 returns uint32 record
indices. Six temporary buckets subdivide their Z range before two triangle
tests per terrain cell. Runtime e08 maps segment index through uint16 to a
pool record; pool708 stride108hex. These are distinct indices, not the same
array. The prepared function emits geometry only, leaving membership changes
to the caller.

Given already-subtracted triangle edges a,b, native normal X is
b.y*a.z-b.z*a.y, Z is b.x*a.y-b.y*a.x; Y is a coefficient prepared earlier
for the terrain grid. The plane value uses (nx*origin.x+ny*origin.y)+nz*origin.z.
End dot uses Y+X+Z, start dot X+Y+Z. Accept only endDot<=plane<=startDot,
then t=(startDot-plane)/(startDot-endDot). Interpolate intersection with the
individual ASM grouping. Cell X/Z bounds are inclusive. The diagonal gate
uses x+z or x-z; sum selects <= for triangle0 and >= for triangle1, while
difference reverses those senses. Equality belongs to both triangle tests.

Normalize using reciprocal sqrt((ny*ny+nx*nx)+nz*nz), then multiply components.
Depth is ((intersection.y-end.y)*ny+(intersection.x-end.x)*nx)+
(intersection.z-end.z)*nz. Stored plane is (ny*y+x*nx)+nz*z.
Native lazily caches the normal per triangle; recomputing it from identical
inputs has no dependency on pool state. Admission precedes strict greater-depth
replacement, just as in the late branch. The first branch then chooses among
up to three primitive pointers using aac390; that selection is not implemented
by this geometric producer.

Five analytic tests cover oriented crossing/depth, diagonal partition and
equality, cell bounds and explicit degenerate rejection. No native numerical
comparison exists for this producer yet. Coplanar zero-denominator and
nonfinite inputs are explicitly outside its finite prepared domain.

Remaining upstream work: terrain sampling aac590, broadphase aaac90, exact
grid vertex/normal-Y preparation, primitive-distance aac390 and independent
late triangle producer aab010. The latter receives vertex positions at
terrain98 allocation + vertexIndex*40hex +18hex and emits64byte records:
uint32 pool index0, depth double8, point doubles10/18/20, normal28/30/38.
On 2026-11-29 REA reported no open app; no new target was opened or attached.
All equations above were recovered from retained evidence.
