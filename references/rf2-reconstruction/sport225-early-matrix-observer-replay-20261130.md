# Sport225 early matrix reduction from native return states

Checked 2026-11-30 with the retained fresh combined ModMode capture
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568/`
and one-point Sport225 TGM. The local executable and TGM identities are
verified by the capture decoder. `tyres/tools/audit_sport_early_matrix_from_states.py`
checks each early packet against its SHA-256 manifest entry and extracts all
11,956 node positions and masses at successful structural case returns 0–2.
It applies the TGM `RingAndRim` weights and the captured profile's inner/outer
geometry to `observe_ring`, then rebuilds the case-1 and case-2 6×6 matrix
updates with `qsa_compliance`. **Native solved states are inputs**; this does
not independently solve Case 0–2 or validate the full TGM-to-matrix path.

With Python `math.sin/cos`, the baseline X center is bitwise equal to the
stored native baseline. Baseline X rotation differs by
`5.142e-19` rad. The case-1 matrix agrees in 35/36 binary64 words and the
case-2 matrix in 34/36. Only row-major indices 3 and 21 differ: index 3 by
`3.970466940254533e-23`, index 21 by `1.6940658945086007e-21`.
These are very small numerical discrepancies, but they block bitwise matrix
parity. The source matrix orientation and X-center response are confirmed.

As a diagnostic confined to this script's process, substituting the existing
native-CRT sine/cosine helper for section angles leaves case 1 at 35/36 but
improves case 2 to 35/36; index 21 becomes exact. Index 3 and the baseline
rotation remain nonexact. This does **not** prove the remaining cause is CRT
`atan2`: the full observer operation order and exact native ring return values
were not captured. The local retained `0x1400b6840.c` calls the separate
CRT `0x14055df6c` angle routine, so an exact observer comparison or a bounded
native angle-return oracle is the next discriminating step. No production
observer code was changed for this diagnostic.

Reproduce the two finite-state comparisons:

```powershell
python -B tyres/tools/audit_sport_early_matrix_from_states.py tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm
python -B tyres/tools/audit_sport_early_matrix_from_states.py tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --trig crt
```

The next **independent** QSA step still requires a converged corrected
source Case 0. Its end state can then be observed and compared with the native
case-0 header and node profile, before launching Case 1 with the carried
adaptive globals. The current corrected source run has not met that gate.
