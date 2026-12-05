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

The first long compiled segment reached local step 931, cumulative scheduler
98,931, residual `7.45319309348244 N`; the second reached step 1,821,
scheduler 99,821, residual `2.420586838200245 N`. The unchanged full-state
completion threshold is `0.019311250722447982 N`; both are partial.
The long-run output is under
`tyres/output/reconstruction/sport225-case3-bounded-segNN-20261205`.
The separate native Case-3 success packet completed at 12,400 local steps
with residual `0.017985685187355695 N`, but came from a different Case-2
handoff and is a convergence-scale reference, not a phase-matched end state.

The native Case-3 controller integrates 100 steps per call. This source
driver carries the observed post-Case-2 display counter 101, then, after
each nonterminal 100-step block, advances the display counter and performs
two force-only getter observations. Case-1 and Case-2 display/getter phases
and a Case-5 100-step force refresh support that model, but a matched
native intermediate Case-3 boundary has not been captured. The report
labels the policy as a hypothesis. No matrix row is emitted by a partial
trajectory.

Case 4 has separate new source entry, first-step, checkpoint and bounded
solver files. Its entry rejects partial Case-3 reports before creating any
output. A test with the 1,821-step Case-3 checkpoint raised the expected
`Case-3 source checkpoint is not a validated completion` error and left no
Case-4 output directory. Case 4 has not yet been started.

Sources are the pinned local Sport225 TGM, retained ModMode phase packets,
local source solver and hashed local compiled kernels. No external source
was used.
