# Corrected Sport225 Case-0 residual excursion

Audited 2026-11-30 from the corrected source report
`tyres/output/reconstruction/sport225-case0-corrected-bounded-step7566-20261130.json`
at step 7,566 (SHA-256
`ede51ed75d1777817209210da79d618979645bddbce5a3567d74671573e90e58`).
The exact native/source comparison through step 3 is documented in
`sport225-case0-entry-recompute-parity-20261130.md`. This audit uses no new
native sample and does not attribute the late source trajectory to ModMode.

At step 5,000 the combined stored-force error is 0.054608701 N. It rises at
every 100-step sample through 5,600 to 0.137887819 N. Throughout that rise,
the ramp is **1.0**, and the sampled stagnation count is at most one through
5,600. Therefore the adaptive ramp clamp did **not initiate** the first
excursion. The auto-damping value grows from 0.998609969 at 5,000 to
0.999181890 at 5,600, consistent with the source rule that lower maximum
speed weakens damping. This is correlation, not proof that damping caused
the force excursion.

At 5,800 the ramp remains 1.0 and the stagnation count is 22. At 5,900 the
ramp is 0.7636, after which it increases by 0.02 per 100 steps up to 0.9836
at 7,000. This matches a clamp to 0.75 followed by the step update of
+0.0002, as implemented in `qsa_automated.adaptive_update` and
`qsa_relaxation.relaxation_step`. The 100-step report does not preserve the
exact clamp step or every intermediate reset. At 7,000 the error reaches
0.016747351 N; it rises again to 0.047730376 N by 7,500 after ramp reaches
1.0, while damping stays about 0.999155374.

The current evidence supports an evolving source relaxation trajectory with
at least two error excursions. It does not establish a periodic orbit, a
wrong force law, or native divergence after step 3. A discriminating offline
next check is to record *every step* over one later falling/rising interval:
combined error, active maximum-force node and vector, maximum velocity,
damping, ramp, stagnation count and the 32-step rotation-refresh flag. If the
same node dominates across the turn, inspect that node's individual bulk,
link and pressure stage contributions. Native comparison still requires a
matched same-step capture; a source-only trend cannot prove native parity.
