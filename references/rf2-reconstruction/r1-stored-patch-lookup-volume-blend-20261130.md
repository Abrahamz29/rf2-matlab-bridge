# R1 stored PatchR to LookupV2 volume blend

Audited 2026-11-30 from the retained local R1 TGM
`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`
(SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`)
and retained ModMode source `tyres/output/reconstruction/modmode-runtime/0x14099f260.c`,
approximately lines 1532–1603. The latter supplies the seven-case additive
pressure/temperature/rotation blend and normalization implemented in
`tyres/reconstruction/qsa_volume.py`. No live process or new binary analysis
was used.

`tyres/tools/audit_r1_lookup_volume_blend.py` decodes the seven stored
PatchV1 R cases `MID,LGP,HGP,LCT,HCT,LRS,HRS` and the 60 stored LookupV2
records from the *same* TGM. It verifies the lookup checksum and all eleven
PatchV1 checksum pairs, then feeds each record's gauge pressure, carcass
temperature and rotation-squared grid coordinate into
`lookup_volume_coefficients`. Header 8 is supplied as the already stored
unloaded gas volume; headers 9–11 are independently recomputed from the
stored R[10:14] coefficients.

The generated headers **9–11 match 180/180 stored binary64 words exactly**
across the 5×3×4 grid. Header 8 is preserved in 60/60 records by construction.
Both lower and upper case on each of the three axes are exercised: pressure
case counts 24/36, temperature 20/40, rotation 30/30. The local report is
`tyres/output/reconstruction/r1-stored-patch-lookup-volume-blend-20261130.json`.

The exact midpoint chooses the **upper** case on each axis (`MID <= query`
in the retained `0x14099f260.c` branch). The numerator is then zero, so a
positive, distinct upper-case coordinate contributes zero without changing
the MID coefficients. In this R1 fixture the seven case constants R[10] are
positive and each selected low/high coordinate differs from MID; all 60
queries therefore have defined interpolation fractions and a nonzero blended
normalization denominator. The native source checks positivity of each case
constant before interpolation but has no separate zero check on an admitted
axis-coordinate denominator. Consequently, the 180/180 result does not
validate degenerate custom inputs with a case coordinate equal to MID, nor
the result of a zero blended denominator. The Python translation rejects a
zero final denominator explicitly.
Run:

```powershell
python -B tyres/tools/audit_r1_lookup_volume_blend.py --out <fresh-report.json>
python -B tyres/tools/test_audit_r1_lookup_volume_blend.py
```

The focused real-fixture test passes. This closes the **stored PatchR →
stored LookupV2 header 9–11 arithmetic** for this R1 TGM. It does not
independently generate any of the seven Patch tests, their R coefficients,
the QSA equilibrium or the unloaded volume at header 8. The R1 file's
historical generation provenance is not established by checksum agreement,
and no physical tyre accuracy follows from this serialization match.
