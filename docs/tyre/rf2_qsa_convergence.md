# Native QSA completion metric

`tyres/reconstruction/qsa_convergence.py` follows ModMode
`0x1409a46b0` and `0x1409a44c0`. Local evidence:
`tyres/output/reconstruction/modmode-runtime/0x1409a46b0.c`,
`0x1409a44c0.c` and importantly `0x1409a44c0.asm`.
The latter restores the accumulated sum hidden by Ghidra's SQRTPD return-type
artifact: ADDSD XMM3,XMM0 at0x1409a4621, optional section multiplication at
0x1409a4692, and MOVAPS XMM0,XMM3 at0x1409a4696 return the sum.

For force vectors in native traversal order, compute individual Euclidean norms,
their maximum and sequential sum. In axisymmetric mode only the active sector
is scanned; its sum is multiplied by section count while the maximum is not.
Mean force norm always divides by the full allocated state count,
`(state_end-state_start)/0xb0`, including other sectors.

`error = max_force_norm + scaled_force_sum/full_state_count`

`threshold = (TotalMass + 8) * (0.00001 if axisymmetric else 0.001)`

Return100 when error<=threshold; otherwise return
`sqrt(threshold/error)*100`. The score is a convergence indicator, not elapsed
runtime percentage. It is separate from the previously implemented sum-only
residual primitive and cannot be replaced by RMS or maximum alone.

The API returns all intermediate quantities and validates that the supplied
active-force count covers the declared full-state count after axisymmetric
replication. It does not rebuild forces or implement a complete equilibrium
solver. Nonfinite states, invalid counts and negative mass are rejected offline.

Five tests cover analytical full-mode values, axisymmetric denominator/scaling,
equivalent replicated full-state errors, zero/equality completion and invalid
input. The strict axisymmetric threshold lowers progress by roughly a factor10
for the same unsaturated error. Original-process convergence capture is pending.
