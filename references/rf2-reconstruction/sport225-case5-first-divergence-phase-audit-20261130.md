# Sport225 Case 5: phase gate for the first source divergence

Reviewed 2026-11-30. Inputs are the validated same-invocation native packets
`tyres/output/reconstruction/sport225-case5-counter127-native-20261130`, the
conditional source report
`tyres/output/reconstruction/sport225-case5-counter127-conditional-comparison-20261130.json`,
and retained local ModMode decompilation `tyres/output/reconstruction/modmode-runtime/0x1409a3cd0.c`.
The source order is `tyres/reconstruction/qsa_step.py` and
`tyres/reconstruction/qsa_force_assembly.py`. No new native process or binary
analysis was used here.

## What the existing packets actually exclude

Step 97 exit and scheduled match in all four 35,868-word node vectors and
527,040 persisted rotation words. Step 112 already differs in position,
velocity, current force and **previous force**; the first divergent
integration is therefore in 98–111, conditional on the cross-run control
differences recorded in the source report. At 112 and 127, rotations remain
527,040/527,040 exact. `9a3cd0` requests a rotation refresh only when
`(step_counter & 31) == 0`: the nearby refreshes are 96 and 128. The first
difference in 98–111 is consequently in a non-refresh step, and the rotation
difference observed at 128 follows an already divergent node trajectory.

The source-start and new native run differ in plane offset by
`-4.908320438978819e-8 m`. With native plane normal `(0,1,0)`, the minimum
outer-layer `y - plane_offset` from all 5,978 outer nodes is positive at each
observed exit: 1.2587858177364186 mm (97), 1.2322664355025048 mm (112),
1.2038274187443077 mm (127), and 1.201865490051246 mm (128). Zero outer
nodes penetrate the plane at those four observations. Thus the offset
difference cannot change the plane-penalty branch **at those observed states**;
the intervening steps have not been captured, so this is not a formal
exclusion for every step. The gas condition is fixed pressure, so the source
wrapper does not recompute air volume in this Case 5 path. The absolute
adaptive-counter epoch differs by 1000, a multiple of four, while the step-97
mean/history and relative sampling phase match.

These checks narrow plausible locations but do not identify a causing
operation. A same-state compiled hexahedron force replay was exact at native
step 538 when historical rotations and the pre-bulk force vector were
provided (`sport225-step538-bulk-native-parity-20261130.md`). It supports the
bulk arithmetic but does not prove the full force assembly or its inputs at
the first divergent step. Damping and adaptive history at step 112 differ,
which can be downstream effects of an earlier force or velocity difference.

The evidence supports this **investigation order**, not a probability claim:
first distinguish initial-force/bulk/remaining force assembly from integration
at the first divergent step; then inspect auto-damping and velocity arithmetic
if force assembly is exact; then inspect the four-step scheduler if both force
and integration are exact. A rotation refresh in 98–111 is ruled out by the
counter gate. Plane penalty, variable gas pressure and a changed scheduler
sampling phase have no support at the observed boundaries for the reasons
above.

## Smallest phase oracle after the step is bracketed

First identify the last exact step within 97–111 with the prepared bounded
node/rotation recorder. For the following first divergent step, retain one
linked, same-thread, read-only call with:

1. Integration entry: QSA controls, adaptive globals, complete node state
   including old and current force, plus a digest of persisted rotations.
2. After initial-force overwrite, immediately before `0ba210`: complete
   force vector. This separates initialization/feedback from bulk evaluation.
3. Immediately after `0ba210`: complete force vector. The rotations should
   remain unchanged because the step is not a 32-step refresh.
4. Force-assembly exit (`0b82e0`) and integration exit (`9a3cd0`): complete
   force, position and velocity vectors, damping, ramp and plane contact sums.
5. The following automated scheduler entry: global counter and three mean
   history values, to distinguish integration from the four-step update.

Compare each captured phase to source replay **from the preceding exact
state**, with no intermediate native state substitutions. If the first mismatch
is between post-bulk and assembly exit, add the existing inner-link, boundary
pressure, anchor and plane stage snapshots. If it is inside bulk, capture the
first differing color/cell with prepared records and its eight input/output
node forces. If assembly exit matches but integration exit differs, inspect
the maximum-speed/damping reduction and velocity update order. This sequence
tests a cause at the first divergent operation instead of attributing it from
the late step-112 residual.
