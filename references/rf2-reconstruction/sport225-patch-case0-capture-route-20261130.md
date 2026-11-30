# Sport225 one-point PatchV1 case 0: same-epoch capture route

Offline preparation, 2026-11-30. Primary local evidence is the retained
ModMode Ghidra export
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`, SHA-256
`428849b4c1896996d6bdd6a348f3b82fc0e8e1f817ce3c22b923895029a688fb`.
The exact installed ModMode executable is SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The input is the previously native-loaded one-point Sport225 diagnostic
`tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm`, SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
It selects the exact original legacy lookup record 28 and one QSA point,
234100 Pa gauge, 353.15 K, zero rotation squared.

## Source boundary and layout

`99f260.c:224–246` maps original automated IDs 0–4 to the one-point five
structural tests. IDs 5–114 enter the contact branch with an internal
`+1000000` tag. The first patch case consists of IDs 5–14; ID 14 is its
tenth test. The branch at lines 629–652 writes one `0xb8`-byte test header
under `QSA+0x3d8` and a vector of 13 `0x20`-byte sample records for each
profile node. At lines 796–1064, successful ID 14 finalization normalizes
the samples by profile area and fills missing values across tests/profile
nodes. Lines 1222–1517 then build the first case's working D vector at
`QSA+0x978`; its expected size is `49*12*13*4=30576` bytes.

The [recorder](../../tyres/tools/capture_rf2_sport_patch_case0.py) hooks
`0x14099f260` only for original automated ID 14 and saves data only on
return value 1, after D construction. This is a same-epoch **processed**
source-record/D capture. It does not observe the ten records before the
area/fallback modifications, nor derive them from TGM geometry.
It saves ten headers, ten full sample vectors, the D float32 vector, live
prepared profile and focused QSA controls. The script gates the installed
executable, exact source TGM, compact lookup bytes, one-point QSA axes,
virgin zero state/scheduler, tTool controller, caller prologue, test ID,
49×2×122 geometry, full-state fixed-pressure mode, ten active headers,
each sample-vector length and D-vector length. The bridge accepts one
bounded packet only. Neither tool starts, controls or stops tTool.

## Future native run

Use a **fresh** ModMode `+tTool +multiple +trace=2` process in the Steam
rFactor 2 root and load a byte-identical `pTool/sp1.tgm`. Confirm the
49-node cross-section, then arm before `Run Automated`:

```powershell
python tyres/tools/capture_rf2_sport_patch_case0.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-onepoint-patch-case0-<run-id> --timeout 7200
```

Wait for `ARMED bounded Sport PatchV1 recorder` before starting the UI run.
Stop the UI after a successful packet. If an earlier test fails convergence,
the recorder times out and produces no valid patch result. The existing
one-point structural case 4 took about 83 seconds; ten further contact
tests have no measured duration yet. The two-hour timeout is only a bound.

The future packet permits direct reconstruction of the thirteen-position
working D with `qsa_patch_d.py` using captured per-test sample doubles at
`+0` and `+0x18` and live `QSA+0x3f0` deflection step. The targeted
`compare_sport_patch_case0.py` performs the float32 bitwise comparison:

```powershell
python tyres/tools/compare_sport_patch_case0.py tyres/output/reconstruction/sport225-onepoint-patch-case0-<run-id> --out tyres/output/reconstruction/sport225-onepoint-patch-case0-<run-id>/comparison.json
```

A successful comparison would validate this isolated D producer
for one case; it would not establish contact-test generation, all eleven
patch cases, on-disk seven-position legacy D or physical tyre force.

## Native result and correction

A fresh one-point Sport225 process (PID 2780) completed case 0 at native
automated ID 14. The bounded packet is
`tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130/`, raw
SHA-256
`2f9f8a537e876a29911bb3991cce5846d26c0500d6adc5303fd5c43e245359b0`.
The native working D vector contains 7644 float32 values, SHA-256
`e25c3766dfe64571c32bb02314dc7a83e42ab075b186d1c5e6d37aa8c8a1fb2a`.
All ten contact-record vectors, the selected 335425 Pa absolute/353.15 K/
zero-rotation condition, and live 0.0031622026918008347 m deflection step
passed decoder gates.

The first replay matched only 240/7644 D floats, with maximum error
821472.75. Inspecting the native first node showed positive D values at
depths 5–11 while the local implementation set all positive depths to zero.
The Ghidra assignment at `99f260.c:1475–1482` caps **only** `local_978`,
the first depth, after each smoothing update. After correcting this one
reconstruction error, replay from the identical captured packet matches
**7644/7644 float32 values bitwise**, maximum error zero. The corrected
report is
`tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130/comparison-clamp-fixed.json`.
Ten targeted Patch-D/packet tests and Python syntax checks pass. The capture
supports the D producer and storage order for this completed case, with
observed processed contact records as input. It does not show how those ten
records arise from TGM geometry, prove the other ten cases, reproduce the
saved legacy seven-sample rows or validate physical force.
