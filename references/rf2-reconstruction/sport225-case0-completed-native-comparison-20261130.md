# Sport225 Case 0: completed source versus native return

Compared 2026-11-30 with
`tyres/tools/compare_sport_case0_completed.py`. The source input is the
corrected, independently relaxed step-20,000 checkpoint and report under
`tyres/output/reconstruction/sport225-case0-corrected-extended-20261130`;
the native input is `early-0.bin` from the fresh combined ModMode capture
`sport225-case0-firststeps-combined-20261130-pid46568`. The executable and
one-point TGM hashes agree, both raw native packet and source checkpoint are
checked against their manifests, and each run's step counter is 19,999 at
the return boundary. They are distinct processes; no native return state
was used as a source iteration seed. The comparison report is ignored at
`tyres/output/reconstruction/sport225-case0-completed-crossrun-v3-20261130.json`
(SHA-256 `c094b07312ab6d5a8ce99772ce32a6ca4d5b50cef590f22aba0d934e5b36d569`).

Both calculations satisfy the same numerical completion test at step 20,000:
source combined force error `0.0001459764799952879 N`, native
`0.00014597656711589103 N`, threshold `0.00019311250722447982 N`.
The native error was recomputed directly from its first 98 stored force
vectors. Thus the source reproduces the native completion **block and gate**,
but the source trajectory is not bitwise identical at completion.

| End-state field | Exact binary64 components | Maximum absolute difference |
| --- | ---: | ---: |
| All 11,956 masses | 11,956 / 11,956 | 0 kg |
| All positions | 654 / 35,868 | `5.656586310465173e-13 m` |
| Active sector-0 positions | 4 / 294 | `7.638334409421077e-14 m` |
| Active sector-0 velocities | 0 / 294 | `1.6978207195320972e-10 m/s` |
| Active sector-0 forces | 0 / 294 | `3.0368852321771556e-8 N` |
| Baseline header 0–8 | 0 / 9 | `1.4652723479002816e-12` (mixed units) |

All node velocities are nonexact (maximum `2.427447590843074e-10 m/s`).
All-node force comparison has 34,986/35,868 exact components; the large
maximum `23989.205276358873 N` belongs to a non-active neighboring-sector
force buffer, not the 98-node convergence sample. Both force arrays have
exactly 294 nonzero rows. The source and native ramps are bitwise equal at
`0.9035999999999831`; the damping differs by `1.2225775947172224e-12`.
Scheduler counter 20,000 and zero stagnation count match exactly, while the
three stored residual means differ slightly.

Reconstructing the nine baseline header fields from the **source** end state
gives no bitwise-equal field, although all differences are small. The X ring
center differs from native by `1.5466313397095172e-15 m`; the X ring
rotation differs by `2.5123968325601685e-16 rad`. Applying the same source
observer to native end-state nodes reproduces its native stored X center
exactly but retains the previously measured tiny X-rotation observer error
(`5.142e-19 rad`); see
`sport225-early-matrix-observer-replay-20261130.md`. The remaining header
differences therefore primarily follow the distinct end-state trajectory,
with a separate rotation-reduction rounding gap.

This result establishes **numerical Case-0 convergence and near end-state
agreement**, not exact Case-0 record or matrix parity. Starting Cases 1–4
from the source controller can be valid as an independent reconstruction, but
their output must be compared against native records with explicit tolerances
and exact-field counts. The earliest post-counter-3 divergence in Case 0 is
still unlocated; a same-run native midpoint state/rotation sample would
separate step arithmetic from later adaptive-control drift.

Reproduce the bounded comparison:

```powershell
python -B tyres/tools/compare_sport_case0_completed.py tyres/output/reconstruction/sport225-case0-corrected-extended-20261130.checkpoint tyres/output/reconstruction/sport225-case0-corrected-extended-20261130.json tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm
```
