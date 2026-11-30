# Sport225 two-pressure matrix-history diagnostic

Offline preparation on 2026-11-30. The source TGM is
`tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm`
(SHA-256 `aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171`).
`tyres/tools/build_sport225_two_pressure_legacy.py` retains source QSA
pressure points 160,000 and 234,100 Pa gauge, fixes temperature at 353.15 K
and rotation squared at zero, and keeps source legacy LookupData records 16
and 28 in that order. It alters only the three QSA axis lists in the source
prefix and serializes those two **original 15,872-byte records byte-for-byte**
in legacy `Bin=` transport. Source record SHA-256 values are
`c2eff05592b6d7aca6bf17f00d5168e5447d0ba7c5fa82d0f4bf35dec654c29c`
and `d04e0f95987b7796d3b37a0b16c9c718b21064021014cc3ffa5f50e766d44068`.
The legacy checksum is omitted because the exact ModMode legacy loader does
not consume it; see `sport225-onepoint-legacy-build-20261130.md`.

Output:
`tyres/scenarios/qsa_matrix_validation/sport225_two_pressure_legacy.tgm`
(SHA-256 `da607e2cc322d0a0ea0f6919a793de55035c3be4f2f2a299220ae2145d6a79ed`).
The two compact native input records together have SHA-256
`bfd257fb74bbcfbbcff778f5acf2bf66f7a2e95ab69510ee1bdb7bc246294fa2`.
Its second compact input record exactly equals the original source record 28
used in the successful one-point diagnostic (SHA-256
`1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`).
The container schema finds two expected and actual legacy records. A targeted
test independently decodes both and compares them with the original source
slices, then checks all three QSA axes.

## Exact native run

Use a **fresh** ModMode process, started from the installed Steam rFactor 2
root with `+tTool +multiple +trace=2`, executable SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
Install a byte-identical copy as `pTool/sp2.tgm`, load it in that process and
confirm the 49-node cross-section. Do not reuse a tTool process after a QSA
run or TGM reload: global adaptive scheduler fields can persist even when
local QSA flags and step counter reset (see
`qsa-scheduler-global-reset-xrefs-20261130.md`).

Before `Run Automated`, arm the bounded recorder against the exact fresh PID:

```powershell
python tyres/tools/capture_rf2_sport_two_pressure_matrix.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp2.tgm' --out tyres/output/reconstruction/sport225-two-pressure-matrix-<run-id> --timeout 7200
```

The recorder checks source/TGM hashes, the virgin zero-force/velocity state,
49×2×122 geometry, zero stable adaptive scheduler, both live pressure-axis
values, the sole temperature/rotation axes, and both complete preloaded
compact lookup records before printing `ARMED`. Only then start `Run
Automated` in that exact window. Its native hook ignores the first point's
case 4 and records only a **successful completed case 9**, the final matrix
case of the second pressure point at 335,425 Pa absolute, 353.15 K and zero
rotation. Stop the automated UI once the packet is saved. A timeout or failed
convergence is not a valid matrix observation.

After capture, run:

```powershell
python tyres/tools/audit_native_qsa_matrix.py tyres/output/reconstruction/sport225-two-pressure-matrix-<run-id>
python tyres/tools/compare_sport_two_pressure_matrix.py tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130 tyres/output/reconstruction/sport225-two-pressure-matrix-<run-id>
```

The comparator requires both packets' raw/manifest/observation binding,
virgin before-snapshots, the same exact ModMode executable and target legacy
input record, different PIDs, the same physical target condition and geometry.
It reports changes in all 36 matrix values, twelve inverse fields, 24 header
values and 196 node fields, plus byte equality of the 1,760-byte output
record. Bitwise equality would show that **one preceding pressure point**
does not change this result under these controls; a difference would isolate
a grid-history effect to investigate further. Neither outcome recreates the
28 prior points of the historical 60-point grid or proves physical force
accuracy.

Offline checks: three new targeted Python tests, three Node case-selection
tests, Python syntax compilation and JavaScript syntax check passed. Native
loading, ten-case convergence and case-9 comparison were subsequently
completed as described below.

## Native case 9 result and bounded interpretation

The derived TGM was loaded and the bounded recorder captured completed native
case 9 at grid index 1 in fresh PID 38420. Output:
`tyres/output/reconstruction/sport225-two-pressure-native-matrix-20261130/`,
raw packet SHA-256
`17a845d7bb1f257e772895b5310c1849a00135fc5222fc44690954daeafe3cfe`.
The captured condition is 335,425 Pa absolute, 353.15 K, zero rotation and
11,956 state nodes. The independent six-column matrix inverse reproduces
all twelve native stored inverse fields exactly; the maximum matrix identity
residual is `1.1102230246251565e-16`.

The comparison tool accepted the original one-point PID 52016 and new
two-pressure PID 38420, both with virgin scheduler snapshots, the same
ModMode executable, identical 49×2×122 geometry/mass and the **same target
input record** SHA-256 `1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`.
Its verified output is:

| Output group | Values compared | Changed | Maximum absolute difference |
|---|---:|---:|---:|
| Compliance matrix C | 36 | 4 | `1.738759033841787e-08` |
| Packed inverse K | 12 | 4 | `1695.7411024269531` |
| Compact header | 24 | 13 | `1695.7411024269531` |
| Per-node compact fields | 196 | 196 | `1.548295685049883e-06` |

Only the longitudinal/rotation block C[0,0], C[0,3], C[3,0] and C[3,3]
changed; the other 32 matrix values match bitwise. The new compact output
record SHA-256 is
`229962dfd6df7dada9f6050f0cba1bd45ca2d0fbae41d798f1d3cefa3228ca53`,
versus one-point `42d050535d19d8713ac51840808d93b2d55385dab06f1e6ac967a7a352c09375`.
The target baseline X moved from `9.876542536343862e-06` m to
`9.885295144502065e-06` m, while the historical source record has
`9.841845639279197e-06` m.

This demonstrates that adding one preceding original pressure point to an
otherwise exact target-record diagnostic changes the newly computed target
matrix and node output in the installed executable. It is evidence for a
grid-context/history dependence, **not** proof that the process-global
adaptive scheduler specifically caused the difference. Ghidra's direct
scheduler references and measured cross-reload persistence are detailed in
`qsa-scheduler-global-reset-xrefs-20261130.md`; other grid-dependent state
or control flow remains possible. The additional point also does not fully
explain the historical record: K[2] is unchanged at `1963656.2638354788`
in both new runs, while source record 28 stores `2026659.3415856913`.
Recreating the historical path requires a longer controlled grid run or a
direct isolation of the global scheduler state. The result does not validate
physical tyre force.
