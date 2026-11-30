# R1 Fy TGM-to-native initial geometry and mass parity

Compared 2026-11-30 against the fresh R1 Fy `start` packet from
`tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130/`.
The native packet SHA-256 is
`e1ece74a60eed7774103c65302383cb580815a6323b2b53347bebd466c38656e`;
the installed ModMode EXE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the strict R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The captured Fy start header gives `273.15 K`, 210 sections, two layers and
69 profile nodes, or 28,980 state nodes. The source initializer was run from
that TGM at the same temperature. Packet/hash validation precedes the
comparison; native values are used only as reference outputs.

Both the section mesh construction in `qsa_initialization.build_mesh` and
the profile-neighbor vectors in `qsa_source_init.initialize_source` now use
`qsa_native_crt_trig.sin_cos`. That routine is independently compared with
210 native first-Fy angle pairs and a separate 72-pair table in
`r1-native-crt-trig-parity-20261130.md`.

| Initial field | Former host `math.sin/cos` exact | CRT exact | CRT maximum error |
| --- | ---: | ---: | ---: |
| Position coordinates | 86,204 / 86,940 | **86,940 / 86,940** | 0 m |
| Node masses | 26,886 / 28,980 | **28,980 / 28,980** | 0 kg |
| Total mass by the reconstructed ring observer | — | exact | 0 kg |

The host-math position differences were confined to sections
25, 30, 83, 95, 140 and 175, exactly the six previously measured native
anchor-angle differences. Their maximum node-position norm was
`5.551115123125783e-17 m`; the largest mass difference was
`8.673617379884035e-19 kg`. With the CRT path the reconstructed total
mass observer and native declared mass both read `8.409968908207121 kg`.
A naive sequential `sum` over all 28,980 masses gives
`8.409968908207658 kg`; this reduction order is different from the native
ring observer and must not be used as an apparent mass-model error.

The same **start-epoch** native profile bytes, not the earlier idle preflight
profile, were used for a separate source-link check. Tension, compression,
damping and reference-volume sums are each exact in 546/546 checked slots.
The link rest length is exact in 526/546, with maximum difference
`1.734723475976807e-18 m`. The current-volume sum is exact in 471/546,
with maximum difference `6.617444900424222e-24` in its stored units.
Those residuals remain; the profile as a whole is **not** bitwise exact.
The idle preflight profile was prepared at 298.15 K and must not be compared
directly with the 273.15 K Fy packet.

The reproducible audit is `tyres/tools/audit_fy_source_start.py`. Its saved
report is under ignored
`tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130/source-start-crt-final-20261130.json`
with SHA-256
`a89fa3cfc08f44a2f1c6b1c5826c806303d980add002e2825cdac413cc3d5711`.
Run the tool with the virgin capture, exact cached R1 TGM and a fresh `--out`
path. The focused initialization and CRT tests pass (13 tests and 296
subtests). This establishes TGM-only position and mass parity at one R1
source/temperature/geometry, not source-only Fy force history, equilibrium,
the complete compliance matrix, runtime contact or physical tyre accuracy.
