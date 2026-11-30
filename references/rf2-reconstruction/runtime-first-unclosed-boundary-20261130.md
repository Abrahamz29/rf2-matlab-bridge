# First unclosed runtime boundary for an independent force trajectory

Audit 2026-11-30 of retained local ModMode static analysis and native R1
comparisons. This is a dependency audit, not another simulator run.

## Define the starting point

A force trajectory needs a TGM, a road/terrain state, an initial tyre and ring
state, controls and a time step. The TGM alone cannot determine a force: it
does not specify which terrain triangle the tyre contacts or the ring's motion.
Here *independent* means those scenario inputs may be supplied, while no
intermediate native contact, segment, BVH or force data is supplied.

## Earliest internal gap at the time of the audit

At TGM load, `9ae430` creates 504 initial segments and calls `aabd70`.
`aabd70`/`aa78b0` constructs the BVH and the two inverse `e00`/`e08`
permutations from **initial** segment geometry. The existing R1 `e00` is a
captured result: 502 of 504 positions differ from identity. The later full
tree capture contains updated segments and AABBs, so it cannot validate a
rebuild of the initial tree. This is the earliest internal operation still
blocking a source/scenario-only collision trajectory. The required same-load
entry/return oracle and byte bounds are specified in
`runtime-bvh-build-provenance.md`; no such paired capture is retained.

Starting one step from a supplied, already prepared native BVH moves the
boundary forward but does not close it. The source Runtime52 lookup, TGM
`BristleLength` and incoming angular-speed magnitude have been substituted
into the 504-segment producer with 3,024/3,024 exact endpoint doubles.
That comparison still supplies the `e00` map, 72 angle pairs and predicted
ring frame from the same native invocation. `ab3790` has a bounded local
implementation, but the V3 capture lacks the pre-copy ring state and both
time arguments needed to verify that frame independently. See
`r1-source-profile-to-segments-20261130.md` and
`runtime-segment-input-provenance.md`.

After segments, `aaac90` broadphase indices, grid sampling/triangle choice,
`aac390` primitive metric, and active-contact persistence still require
source-derived inputs or independent same-invocation oracles. The six-row
bucketing and late-triangle BVH/segment kernels are implemented only from
their prepared boundaries. The exact 40-contact force-phase replay therefore
establishes the downstream equations for that captured phase, not a generated
contact list or a multi-step force trajectory. Source-derived Runtime52 in
that force-bearing step matches all 52 floats, but its collision and cache
state remains native-supplied. See `admitted-force-upstream-gap.md`,
`aab010-bvh-traversal.md` and
`r1-source-runtime52-force-overlay-20261130.md`.

Contact-dependent friction and thermal updates are downstream of contact
production. Their formulas have useful prepared-input replay, but those
tests cannot resolve an earlier missing collision identity or contact depth.
For physical tyre accuracy, independently measured force/moment and thermal
series are a separate requirement from software parity.

## Next bounded oracle

Capture one same-load `aabd70` entry/return pair with the 504 **initial**
48-byte segments, both 504-entry maps, container and bounded returned nodes,
using the exact executable/TGM identity and call guards already stated in
`runtime-bvh-build-provenance.md`. Then implement the float32 bounds,
axis-sort, median-cost and tie behavior and compare nodes, maps and reordered
segments bytewise. Replaying the existing later tree cannot answer this
question because its input geometry belongs to a different epoch.

No native process was launched, attached or modified for this audit.

## Follow-up result, 2026-11-30

A same-load R1 entry/return packet was subsequently captured. Independent
TGM-to-initial-segment replay matches all 3,024 endpoint doubles bitwise;
the BVH builder matches all 495 nodes, 504 reordered segments and both inverse
maps bytewise. See `r1-initial-segments-source-parity-20261130.md` and
`initial-bvh-builder-native-parity-20261130.md`. This closes the initial
segment/BVH boundary for that R1 load. The first updated collision step and
its frame/terrain inputs are now the next unresolved boundary for an
independent force trajectory. The original audit above is retained as a
dated dependency record.

## Current boundary after the subsequent R1 captures

The same-call `98f150→ab3790` recorder subsequently confirmed all 35
prepared rigid-body fields and its returned copy at a measured `+0.0 s`
lookahead. Static caller bytes show that the normal single-step path supplies
equal time bounds, so a positive lookahead is not an expected missing branch
for that path. The separately captured positive-duration `ab3790` helper
matches 41/41 fields. See `r1-segment-frame-native-20261130.md` and
`r1-segment-frame-zero-lookahead-20261130.md`. Those packets are from a
different invocation than the V3 504-segment replay and cannot be pasted
into it as a synthetic same-call trajectory.

The earliest **unverified same-call producer** in a force-bearing runtime
step is now the complete `9ac770` entry-to-collision prefix. Its TGM-derived
Runtime52 and inertia arithmetic matched the retained 40-contact step, but
the old inertia cache, temperature and pressure were read from a bracketing
idle snapshot rather than an instruction-boundary entry packet. A read-only
entry/exit recorder and comparator are prepared in
`r1-9ac770-samecall-oracle-20261130.md`. This is a provenance gap for that
already compared arithmetic, not evidence of a numerical mismatch.

The next **unimplemented source producer** is the same collision call's
terrain/updated-BVH/row-query/contact chain. Its material-height-corrected
49-point grid, updated 504-segment tree and map, six ordered row results,
triangle events and contact-pool state have not been captured together.
Source translations for individual stages cannot establish a generated
40-contact list by combining packets from other calls. The required linked
oracle is specified in `r1-contact-composition-provenance-gate-20261130.md`.
Until that chain and state carry across successive calls are verified, exact
prepared-input force replay is not an independent force trajectory.
