# Sport225 Case-0 baseline LookupV2 header from solved nodes

Audited 2026-11-30 from the retained same-invocation native packet
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568/early-0.bin`
and its validated metadata, the one-point Sport225 TGM
`tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm`, and
retained local ModMode reductions represented by
`tyres/reconstruction/qsa_observers.py` (`1409a56b0`, `1409a5380`,
`1409a5860`) and `qsa_air_volume.py` (`1409a5b20`). No new native process,
binary analysis or external source was used.

`tyres/tools/audit_sport_case0_header0_8_from_state.py` verifies the native
packet/TGM hashes and decodes all 11,956 solved node positions and masses.
It recomputes total diagonal inertia (header 0–2), ring center X (3), ring
diagonal inertia (5–7), and unloaded signed inner-surface volume minus the
captured rim volume (8). All **8/8 binary64 words** match the native
Case-0 LookupV2 record exactly. The report is
`tyres/output/reconstruction/sport225-case0-native-state-header0-8-20261130.json`.
For scale, header 3 is `9.876542536343862e-6 m` and header 8 is
`0.03177822622734247 m³`.

Header 4 is the X ring rotation, previously reproduced bitwise from these
native solved nodes with the bounded native CRT atan branch in
`sport225-ring-crt-atan-matrix-parity-20261130.md`. This audit deliberately
does not substitute the native stored header 4 as a computed value. The
independent TGM-built Case-0 endpoint has a small measured drift and does
**not** produce an entirely bitwise equal baseline header
(`sport225-case0-completed-native-comparison-20261130.md`). Thus this result
closes the eight observer/serialization relations at a native solved-state
boundary, not equilibrium generation from the TGM.

Run:

```powershell
python -B -m unittest tyres.tools.test_audit_sport_case0_header0_8_from_state -v
python -B tyres/tools/audit_sport_case0_header0_8_from_state.py --out <fresh-report.json>
```

The focused real-fixture test passes. Header 12–23 inversion and the 196
profile words have separate bounded native-state parity reports; no full
independent LookupV2 record or physical tyre accuracy is inferred here.
