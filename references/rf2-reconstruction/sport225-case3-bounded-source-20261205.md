# Sport225 Case 3: bounded independent full-3D source solve

Started 2026-12-05 from the source-only Case-3 first scheduled state in
`tyres/output/reconstruction/sport225-case3-source-firststep-20261204/`.
That first step is bitwise identical to the linked native entry, integration
exit and scheduled phase across all 11,956 node vectors and 54,000 selected
bulk doubles; see `sport225-case3-source-firststep-parity-20261204.md`.
`tyres/tools/solve_sport_case3_bounded.py` and
`tyres/tools/sport_case3_checkpoint.py` add a wall-time-bounded, resumable
full-state trajectory with hash-bound source code, TGM, executable, first
step, Python runtime and optional compiled-kernel artifacts. Each segment
reads back its checkpoint before reporting success or partial progress.

The compiled backend uses the existing checked `rf2_bulk.dll`,
`rf2_qsa_stages.dll` and `rf2_sse.dll`. Independent runs to local steps 2
and 33 (across the first 32-step rotation refresh) yielded exactly equal
checkpoint node positions, velocities, forces, bulk rotations, contact and
adaptive controls versus the pure Python backend. Both backends gave
`53.91160769546943 N` residual at step 33. Compiled step 33 took about
31 seconds including source setup and checkpointing; pure Python took about
92 seconds. These are backend parity checks, not native long-trajectory
validation.

The compiled source trajectory reached step 3,586 with residual
`1.039760521123044 N`. A wholemesh batch kernel was independently checked
against that per-cell compiled backend at steps 2, 32, 33, 99 and 100:
all 11,956 node forces, positions, velocities, contacts, controls and 58,560
tetrahedral rotations were bitwise equal, including both force getters.
The source trajectory was explicitly migrated at step 3,586 and continued
to step 5,232 with residual `0.36836330123314587 N`.
The unchanged full-state completion threshold is
`0.019311250722447982 N`; these states are partial.
The long-run output is under
`tyres/output/reconstruction/sport225-case3-bounded-segNN-20261205`.
The fresh same-invocation native packet under
`tyres/output/reconstruction/sport225-case3-boundary-success-20261205-run1`
completed Case 3 at 12,400 local steps / global scheduler 110,400, with
residual `0.017985685187355695 N`. It contains the Case-3 same-callback
matrix tail and the following Case-4 setup. The capture was validated offline
with `tyres/tools/validate_rf2_sport_case3_boundary_success.py`; the original
recorder finished before its Python postvalidator hit a missing-import bug.
No second capture was needed.
The Case-4 setup-exit packet still carries the prior test ID 3 with step
`0xffffffff` and display 101; the new test ID is assigned at the next outer
call. The source Case-4 entry checks this observed transition.

The fresh native Case-3 controller integrates 100 steps per call. At the
first boundary, the exit packet has step 99 / scheduler 98,099 and the
scheduled packet has step 99 / scheduler 98,100 after exactly two force-only
getters. `tyres/tools/compare_sport_case3_firstdisplay.py` independently
advanced the source first step to 100 and compared it with both packets.
At the scheduled phase, every force, position, velocity, mass and contact
of all 11,956 nodes is bitwise identical, as are ramp, damping, adaptive
history and residual `97.34978696990719 N`. The integration-exit packet
holds the expected pre-getter force and controller state.

That comparison disproved the old source driver's display-counter update:
native Case-3 display stays 101 through success, whereas old source step 100
reported 102 and step 5,232 reported 153. Display was the only identified
boundary discrepancy; the physical state and controller were exact.
The old source and batch checkpoints remain intact. A new explicit migration
at step 5,232 changed only display 153 to 101, with physical state and
adaptive controller exactly preserved. The new checkpoint is
`sport225-case3-batch-displayfixed-migrated-5232-20261205.checkpoint` and is
bound in checkpoint provenance to the old checkpoint and native manifest
hashes. The migration result separately records the boundary comparison
hash and confirms unchanged physical state and controller.
`solve_sport_case3_batch_displayfixed.py` resumes this lineage, keeping
display 101 and the two getter calls at each nonterminal block. The native
getter count grows from 198 at the first Case-3 step to 444 at success:
246 calls, exactly two for each of the 123 nonterminal 100-step blocks.
The total count supports the repeated cadence; individual intermediate
getter phases were not separately packeted.
No matrix row is emitted by a partial trajectory.

The corrected independent source trajectory completed at local step 12,400,
global scheduler 110,400 and display 101, with residual
`0.017985685187355695 N`. This is the same step, controller state and
residual as the fresh linked native invocation. The reproducible terminal
comparison in `sport225-case3-success-source-comparison-20261205.json`
finds all 11,956 forces, positions, velocities, masses and contact values
bitwise equal, with exactly equal ramp, damping and adaptive history.

`tyres/tools/compare_sport_case3_matrix.py` reconstructs the compliance
prefix through Case 3 from independent source0–3 ring observations, using
the observed native CRT angle/trigonometric behavior. Its report
`sport225-case3-matrix-prefix-comparison-20261205-v2.json` matches 32 of 36
native C doubles bitwise. All eight Fy/Case-3 entries match exactly. The
only differences are the previously documented Fx/Mx words at indices
0, 3, 18 and 21; maximum absolute difference is
`1.0938709212295143e-17`.
The v2 comparison constructs the 49 inner/outer authoring profile pairs
directly from the TGM with `geometry_from_tgm(model)`; all 49 pairs match
the native profile bitwise. Native profile data is used only to compare,
not as an observer input.

Case 4 has separate new source entry, first-step, checkpoint and bounded
solver files. Its entry rejects partial Case-3 reports before creating any
output. A test with the 1,821-step Case-3 checkpoint raised the expected
`Case-3 source checkpoint is not a validated completion` error and left no
Case-4 output directory. After the genuine Case-3 completion, Case 4 was
started; its separate setup/first-step/backend evidence is recorded in
`sport225-case4-source-setup-20261205.md`.

Sources are the pinned local Sport225 TGM, retained ModMode phase packets,
local source solver and hashed local compiled kernels. No external source
was used.
