# Sport225 Case 4 to Patch Test 0 control carry

Inspected 2026-12-05 using the retained
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c` and
`0x1409917e0.c`, the one-point native Case-4 success packet described in
`sport225-matrix-case4-endstate-crossrun-20261130.md`, and the separate
first Patch Test-0 capture
`tyres/output/reconstruction/sport225-patch-step-20261130-41896`.
No new native process was started.

Native Case-4 setup has global adaptive counter 110400. The Case-4 success
packet has local step counter 12399: 12400 integration steps bring the
global counter to 122800. At that success, ramp is
`0.9051999999999829`, damping is `0.9993807857245779`, and the three
adaptive means are `0.004459460467814661`, `0.004504131169760762`,
`0.004459460467814661` with zero stagnant samples. The separate Patch
Test-0 entry capture has these same values and global counter 122800.

The retained `99f260.c` directly writes QSA ramp `+0x18` only in its
adaptive integration branch at lines 277–312. Its post-success/setup path
has no direct ramp or damping reset. `9917e0.c` has no direct QSA `+0x18`
or `+0x28` write. The matching observed values and counter therefore
support a Case-4-end-state carry into the fresh Patch test, not a new
Patch-specific ramp assignment. This is a static-plus-cross-run inference;
a same-process Case-4-return/Patch-entry packet would establish the exact
handoff directly.

The current independent Patch Test-0 solver uses the earlier native-seeded
controller/history and correctly reports `source_only=false`. Replacing
those inputs with the source Case-4 endpoint requires its genuinely
completed source checkpoint and explicit carry of ramp, damping and
adaptive history.
