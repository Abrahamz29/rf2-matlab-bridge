# Sport225 Case 0: corrected bounded source trajectory

Measured 2026-11-30 with `tyres/tools/solve_sport_case0_bounded.py` after
`sport225-case0-entry-recompute-parity-20261130.md` established bit-exact
native/source parity through counter 3. This source run uses the TGM one-point
condition (234100 Pa gauge, 353.15 K, zero rotation squared), two
pre-integration force recomputes and the native-derived adaptive scheduler.
No native state after counter 3 is used as an iteration seed.

Three bounded 300-second invocations, resumed from the same data-only
checkpoint, reached step **7,566**. That report is archived at
`tyres/output/reconstruction/sport225-case0-corrected-bounded-step7566-20261130.json`
(SHA-256 `ede51ed75d1777817209210da79d618979645bddbce5a3567d74671573e90e58`).
The checkpoint manifest SHA-256 at step 7,566 was
`d24de3a095b13a8f2de235acea69b8c57602e9159a120a9d1861d46e6c2114dd`.

The combined force error was 14.2885 N at step 1,000, 3.95998 N at 2,500,
0.0546087 N at 5,000, 0.137888 N at 5,600, 0.0167474 N at 7,000 and
0.0477304 N at 7,500. The final step-7,566 value was 0.0504736 N. The
native completion threshold is 0.00019311250722447982 N, tested only at
1,000-step boundaries. **Case 0 has not converged.** The measured interval
contains excursions, so its early decrease does not predict a completion
step or prove a force-law mismatch.

The earlier 12,000-step run in
`sport225-case0-bounded-source-convergence-20261130.md` used the virgin UI
condition and an unmatched initial force state. Its trajectory and checkpoint
are not a continuation of this corrected run. The corrected checkpoint is
the valid resume line for the current source code and input identity; its
contents change on subsequent bounded continuations.
