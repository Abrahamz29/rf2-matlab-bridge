# Native R1 one-point Fy-24 pressure and anchor partition

Measured 2026-11-30 in one native ModMode force call, using the separate
three-phase recorder. Raw directory:
`tyres/output/reconstruction/r1d-fy24-pressure-anchor-20261130/`.
The installed executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the diagnostic R1 TGM SHA-256 is
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`.
The same-call packets are 69×2×210 state records each, with raw SHA-256:

| Boundary | SHA-256 |
| --- | --- |
| After links, before pressure (`0xb88c1`) | `eb410b1bf4657dc3d7317cb5c9d3da1c37a3496c0fc7c6948dcbd6435097da5e` |
| After pressure, before anchor (`0xb8dfc`) | `c5b95e8fdaedadd98a08857de66a442e4186460a180cb0cf99f117174bde0993` |
| After anchor, before plane (`0xb9015`) | `bd7528cc9a97c643ed77c0ae1077fb5e62346ea83f8141ef1af1e6fbd299368f` |

Decoder checks confirmed one Fy step-24 force call, the same thread and state
allocation, exact packet hashes/budgets, and bit-identical non-force state
bytes across all three boundaries. The **native pressure increment** is
`pre_anchor - pre_pressure`: mean vector norm 8.658009440085882 N across all
nodes, maximum 22.870612393393998 N. The separate **native anchor increment**
is `post_anchor - pre_anchor`: mean vector norm 1.346251126355291 N, maximum
54.140015605131886 N. These are structural node forces, not summed tyre-road
force or a converged Fy result.

## Independent pressure-quad replay

`tyres/tools/compare_rf2_fy24_pressure_stage.py` loads the source TGM and
replays `qsa_pressure.pressure_quad` over all 210 sections, two boundary layers
and 68 profile intervals (28,560 quads) from the **native pre-pressure
positions and forces**. The diagnostic TGM has one `GaugePressure=210000` Pa
point. With external pressure 101325 Pa and constant-pressure mode from the
virgin QSA snapshot, the selected absolute inner pressure is 311325 Pa; the
outer boundary uses 101325 Pa. The same 311325-Pa condition was independently
observed in the earlier one-point QSA matrix packet
(`qsa-pre-fy-native-capture-route-20261130.md`). ModMode `9a3cd0` passes
QSA+0x48 into `0b82e0` in constant-pressure mode; the pressure loop applies
its negative to the inner layer and QSA+0x38 to the outer layer.

All **86,940/86,940** resulting force components match the native
pre-anchor packet bitwise; maximum component/vector error and RMS error are
zero. The full local comparison report is
`tyres/output/reconstruction/r1d-fy24-pressure-quad-source-axis-20261130.json`
(SHA-256 `29853cba88fbe7bcd9a5672cfe9f677521fe574233b31d47df4b16ee4ac6f7ec`).
The eight existing pressure-kernel tests and three new recorder-decoder tests
passed; the real packet comparison is the numerical acceptance check.

The virgin idle snapshot still showed QSA+0x48 = 251325 Pa, *before* the
automated one-point case selected its pressure. Using that stale value gives
only the 43,470 outer-layer components exactly and up to 3.9757332981699385 N
inner component error. The one-point source axis plus external pressure gives
the correct selected condition. The selected QSA+0x48 value was not included
in the three stage packets, so its same-step memory value is inferred from
the source/known scheduler condition and tested by full force parity, rather
than directly read at this boundary.

At endpoint state 22839 (section 165, outer layer, profile node 0), the
pre-pressure force is `(21.1062192620, 10.8685301977, -47.3248149546) N`.
Pressure changes it by `(-2.0166130260, -0.0964664611, +0.4226472067) N`
(2.06268-N norm). The anchor then adds
`(-19.8408381440, -11.2726227398, +49.0959306668) N`
(54.14002-N norm), leaving a 2.37224-N pre-plane residual. Thus this large
opposing term is already present before pressure at this node; the pressure
increment is comparatively small in this one step. This does not identify
which earlier link/bulk/initial term causes the Fy convergence problem.

Reproduce offline, with a fresh report filename:

```powershell
python tyres/tools/compare_rf2_fy24_pressure_stage.py tyres/output/reconstruction/r1d-fy24-pressure-anchor-20261130 --tgm tyres/scenarios/qsa_matrix_validation/r1_onepoint_matching_lookup.tgm --out tyres/output/reconstruction/r1d-fy24-pressure-quad-source-axis-<repeat>.json
```

This proves one native pressure stage at a selected diagnostic state. The
time evolution, link/bulk partition, plane correction, Fy convergence,
complete 6×6 matrix and independent physical tyre-force validity remain open.
