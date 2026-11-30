# Sport225 Patch case 0: load/volume input parity

Checked 2026-11-30 from the retained local native captures
`tyres/output/reconstruction/sport225-patch-raw-20261130-18132/` and
`tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130/`.
The two manifests agree on executable, one-point TGM and compact-lookup
SHA-256 values; initial outer profile coordinates also agree. The new
`tyres/tools/compare_sport_patch_volume_inputs.py` validates each packet
against its manifest and extracts test-header doubles at `+0x88` (summed
contact normal load, N) and `+0x90` (gas volume, m³). The native source of
these fields and the selection of four fit rows are documented in
`docs/tyre/rf2_qsa_volume_pipeline.md`.

Across separate native invocations, all **20/20 float64 load/volume words**
for tests 5–14 match bitwise. The local specialized four-row solver selects
tests 5, 7, 9 and 11 and returns status 0. Its candidate PatchR doubles
10–13 are `(0.031778938350467724, -1.4371105769011006e-08,
-2.9996121798516688e-12, -3.7955806891366486e-17)` in m³ and powers
of N. Re-fitting either native run gives bitwise-equal source coefficients.

Reproduce the check:

```powershell
python -B tyres/tools/compare_sport_patch_volume_inputs.py tyres/output/reconstruction/sport225-patch-raw-20261130-18132 tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130
```

This validates input reproducibility and the source fit on those inputs. A
native final PatchR coefficient block was not captured, and the nonlinear
contact tests remain native observations rather than independent TGM solutions.
