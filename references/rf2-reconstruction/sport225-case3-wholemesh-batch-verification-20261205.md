# Sport225 Case3 whole-mesh bulk batch verification

Checked 2026-12-05 without a new native process. The optional DLL
`tyres/output/reconstruction/native/rf2_bulk_batch.dll` has SHA-256
`242cdd9c0484c997fc5457acb593647272c97dd763ad29ca4882194673278d14`.
Its build manifest hashes both `rf2_bulk_batch.c` and the included
`rf2_bulk.c`; the Python adapter verifies those hashes and the DLL before use.
No established source solver or checkpoint module was edited for this test.

`tyres/tools/verify_sport_case3_batch_kernel.py` starts at the retained,
native-validated source Case3 first step. It runs the established compiled
per-cell bulk/stage path and the new whole-mesh bulk path from identical
states. The full report
`tyres/output/reconstruction/sport225-case3-batch-verify100-20261205.json`
shows bitwise equality at steps 2, 32, 33, 99 and 100 and after each of the
two force-only getters at the nonterminal 100-step boundary. At every check,
all forces, positions, velocities, contact magnitudes, controller scalars,
adaptive history and 58,560 tetra rotation records agree. Local step 33
exercises rotation refresh (`state.step_counter=32`); local step 32 has no
refresh. The report's `all_exact` is true. This is source-to-source
backend parity, not a native Case3 step100 comparison; the getter cadence is
still a source policy carried from earlier cases.

A second test starts from the already saved genuine compiled Case3 checkpoint
at local step 2702, then compares both backends through step 2721. The report
`tyres/output/reconstruction/sport225-case3-batch-verify2702-to2721-20261205.json`
is exact at steps 2703, 2720 and 2721; step 2721 refreshes rotations. This
checks a late deformed trajectory, not only the near-initial state.

The focused repeat
`tyres/output/reconstruction/sport225-case3-batch-verify33-v2-20261205.json`
measured 32 steps: 17.46 s in the established compiled step functions and
9.66 s in the batch step functions, a 1.81× step-function speedup on this
machine. Total comparison wall time was 41.53 s including shared setup,
convergence calculations and exact comparisons. It does not predict full
110-test run time.

`tyres/tools/verify_sport_case3_batch_edges.py` deliberately uses two real
Case3 cells separated by empty color groups 1-3 and followed by empty groups
5-7. The result
`tyres/output/reconstruction/sport225-case3-batch-edge-verification-20261205.json`
has bitwise-equal forces, refreshed rotations and all eight color snapshots.
Swapping two positions in one cell triggers eight hardware RSQRTSS calls in
the Python mirror branch; the C batch branch then matches its rotations and
forces bitwise. This tests a constructed inverted tetrahedron, not a normal
Case3 state. A valid complete QSA mesh always contains a color-0 cell, so an
initial empty color-0 group is outside the admitted whole-mesh input shape.

The batch backend is suitable for the structure agent's checkpoint migration
once its new adapter/source hashes are bound into that checkpoint. The old
compiled checkpoints must retain their original source hash and backend
identity. The Case7-10 Patch setup remains separate and guarded pending
native pre-step width validation.
