# R1 Fy: priorities after the native late-run excursion

This is an offline synthesis of the hash-checked native first-32-step capture
(`r1-native-fy-trajectory-parity.md`), its spatial diagnosis
(`r1-fy-alternating-mode-diagnosis.md` and
`r1-fy-edge-amplification-audit.md`), and eight consecutive native 100-step
barriers around QSA steps 722799–723499
(`r1-qsa-fy-batch-progress-v3-findings.md`). The EXE and TGM SHA-256 identities
in those reports match. The early and late captures are different Fy runs, so
they do **not** form one continuous trajectory.

## Evidence and ranked hypotheses

1. **Profile-edge dynamic sensitivity is the best localized lead.** In the
   early native run, neighboring inner-bead sectors develop a 0.512316 N
   tangential-force alternation by step 32. All 383 replay force errors above
   1 mN lie at inner profile nodes 0, 1, 67 or 68. The bead endpoint anchor is
   850 MN/m, and the adjacent circumferential links cross between tension and
   compression by that checkpoint. This supports amplification near stiff
   boundary conditions. It does not prove that the bead anchor, a link branch,
   or any single force producer first seeded the error.
2. **Controller and structural relaxation can sustain large excursions.** In
   the late native run, the exact MAX+MEAN residual rises from 0.170 to
   0.334 N, jumps to 46257 N, then falls to 9.054 N while the QSA time-step
   ramp changes from 0.8544 to 0.5176 (previously mislabeled damping;
   see the corrected `r1-qsa-fy-batch-progress-v3-findings.md`). The spike spans
   at least 700 nodes above 100 N, so it is not explained by one corrupt
   maximum. Every saved barrier misses the
   unchanged 0.01640997 N criterion. This supports a transient oscillation or
   instability, but eight samples cannot prove permanent nonconvergence or
   locate the triggering step within a 100-step batch.
3. **An offline/native implementation difference remains unresolved.** The
   same-state replay agrees through step 4 within 5.30e-8 N maximum force
   error, then differs by 0.3233 N at step 32. Its bulk cells are rebuilt
   from TGM while the starting state is native. A prepared-cell difference,
   floating-point order, or a branch threshold could seed or amplify the
   discrepancy. Neither this difference nor the late native excursion alone
   establishes that the Python solver causes the native test's behavior.

Fixed absolute pressure, zero angular speed and zero contact in the analyzed
first-grid case make pressure drift, centrifugal loading and ground contact
poor leads for this particular Fy relaxation (`r1-fy-residual-diagnosis124-127.md`).
The available snapshots also do not support changing the convergence
threshold, timestep or material parameters to force a matrix result.

## Next discriminating measurement

Use the prepared bounded recorder in `r1-fy-divergence-capture-plan.md` on a
**fresh** R1 first-grid Fy test. Compare native and same-state replay at steps
5, 8, 16, 24 and 32 to find the first divergent interval. Then capture native
force vectors immediately after bulk assembly and at final force assembly for
one step in that interval, with link gaps and edge-node records at profile
0/1/67/68 in sectors 25–32. This separates a force-stage seed from subsequent
stiff-edge amplification. A separate bounded late-run capture with sub-100-step
sampling around a new spike would test the controller mechanism; the existing
late packets cannot reconstruct its trigger.

No completed Fy/My structural observations, new 6×6 compliance matrix or
final tyre force follow from these captures.
