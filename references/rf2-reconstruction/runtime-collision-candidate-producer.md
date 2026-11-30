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
grid vertex/normal-Y preparation and independent
late triangle producer aab010. The latter receives vertex positions at
terrain98 allocation + vertexIndex*40hex +18hex and emits64byte records:
uint32 pool index0, depth double8, point doubles10/18/20, normal28/30/38.
On 2026-11-29 REA reported no open app; no new target was opened or attached.
All equations above were recovered from retained evidence.

## Primitive choice and same-invocation preparation

The first-branch selector at990f12..990ff3 is now implemented as
`select_primitive` with an explicit supplied aac390 metric. Initialize selected
to first and best to DBL_MAX. If second is nonnull and differs from first,
measure first when nonnull, measure second, and replace on strict smaller.
For a nonnull third different from both first and second, lazily measure the
selected primitive when best still equals DBL_MAX, then measure third and
replace on strict smaller. Equality retains the earlier selection. Duplicate
identities avoid calls. The finite prepared-input aac390 metric is now
implemented separately in `tyres/reconstruction/runtime_terrain_distance.py`;
see `r1-aac390-xz-triangle-metric-20261130.md`. Seven geometry/selector tests pass.

Prepared-only `tyres/tools/capture_runtime_linked_phases.js` observes one matching
9ac770 invocation and same-thread entry/leave barriers for collision, any
thermal sectors, contacts, gas, coupling and frame tail. It captures only named
persistent sector/rigid/gas fields, not complete contact replay inputs. A host
must still source/profile-gate the runtime/base, persist bytes, validate messages,
and supply timeout/unload/detach before execution. No runner or live attach is
performed by this preparation. `runtime_phase_order.py` checks nesting, ordering,
completion and runtime/thread identity; four synthetic tests pass. The JS
passes syntax validation. This establishes no new native parity.

The executable host wrapper is now prepared as
`tyres/tools/capture_runtime_linked_phases.py` with a separate Node bridge.
It reuses the existing exact-EXE/TGM/profile gate and obtains runtime/base from
that gated process snapshot, requires idle normal single-step mode, and checks
the TGM hash before and after recording. Six exact named ranges total1173bytes
per barrier; at most64 barriers. The bridge checks event order, thread/runtime,
nesting and byte budgets while recording; Python independently checks exact
range addresses/offsets/sizes and phase completion before writing the manifest.
Raw and metadata files are written via exclusive temporary files and atomic
rename; no success manifest is created for incomplete capture. The bridge has
a 1..60second timeout and unload/detach in finally. No live run was performed.

Invocation after a separately reviewed tTool launch:

```
python tyres/tools/capture_runtime_linked_phases.py PID TYRE.tgm --out FRESH_DIRECTORY --timeout 60
```

Eight synthetic tests (host payload/persistence and phase ordering) pass, as do
both JavaScript syntax checks. This recorder provides connected phase evidence;
it deliberately does not yet capture all contact-grid state for full replay,
and reports controller dt as metadata rather than claiming observed native dt.
