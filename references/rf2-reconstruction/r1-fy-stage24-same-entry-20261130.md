# R1 Fy step 24: same-entry bulk and final force

Captured 2026-11-30 from a separate virgin R1 ModMode run at the force
assembly of Fy integration step 24. The bounded raw packets are in ignored
`tyres/output/reconstruction/r1-native-fy-stage24-20261130/`.
The source EXE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
`manifest.json` SHA-256 is
`996bd13ca642dde771d84fbb51cf943dd4b142d2b90b3dc7a2a2a338303f5275`;
`observation.json` SHA-256 is
`d1f41531a3feffab23e2f43c529c8ce139a2485af39bfc78fb037b948654db02`.
The embedded and saved observations agree. The capture validator rechecked
all three raw packet digests, addresses, lengths, stage order, same thread,
same state/profile allocation, mode, load and step counter. Position,
velocity and mass records are unchanged across the three phases.

| Native force phase | Packet SHA-256 | Maximum node-force norm (N) | Mean node-force norm (N) |
| --- | --- | ---: | ---: |
| force entry | `3e9c17dcc383aeb93c16a832f64fa6323091658da4f37021b3d59cfc6a222eee` | 38.613046 | 6.536853 |
| after bulk | `0da4ec626dd81fbfa7ccf2306fc089802df1334b67753c415240b341c6f96453` | 28.248291 | 3.881563 |
| final assembly | `aa3329c411b209455e6f1a267b148b767873802b59e3c72ae084e62210a7e165` | 37.065568 | 6.296290 |

All 86,940 native final force components equal the independent virgin
trajectory capture's `after24` force components **bitwise**, tying the two
instrumented runs to the same force endpoint. This cross-run check reads
each packet's first three float64 values from every 0xb0-byte state record;
it does not use displayed force aggregates.

## Same-entry comparison

The tracked `tyres/tools/compare_native_fy_force_stages.py` calls
`compare_native_fy_trajectory.replay_steps` for the virgin `after24`
endpoint with a pre-step callback. It observes the 24th step call after **23 complete prior
offline steps**, retaining its prepared bulk groups and the rotations
refreshed at step 1. At that force-entry boundary it substitutes the captured
native positions, velocities, masses and QSA feedback/plane controls and
calls `qsa_force_assembly.assemble_forces` with `refresh_rotations=False`.
The native step-24 force assembly likewise does not refresh rotations;
the next periodic refresh is step 33. This avoids initializing tetra rotations
from step-24 positions. The analyzer compares its `bulk_color_7` snapshot
with native post-bulk and its final vector with native final. Its JSON result
is `comparison-stage24-reproduced.json` in the ignored capture directory.
The original one-off `analyze_stage24.py` in that directory is retained as
measurement-analysis provenance. The reusable analyzer accepts the stage
directory, the virgin eight-point trajectory, the exact TGM, and a fresh
output path. Its replay validates that all consumed profile coefficient fields
match across the two native runs, while ignoring unrelated process-specific
bytes. The actual CLI run reproduced the one-off maximum/RMS results exactly:

```powershell
python tyres/tools/compare_native_fy_force_stages.py tyres/output/reconstruction/r1-native-fy-stage24-20261130 tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130 tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-native-fy-stage24-20261130/comparison-stage24-repeat.json
```

The CLI requires a fresh output path for each repetition.

| Boundary | Maximum vector difference (N) | RMS vector difference (N) | Worst node |
| --- | ---: | ---: | ---: |
| Offline propagated prior force versus native force entry | 0.001736547 | 0.0000521263 | 4070, sector 29/profile 68 |
| Same-entry post-bulk | 6.53414e-14 | 1.05230e-15 | 7512 |
| Same-entry final assembly | 2.35922e-8 | 5.87971e-10 | 4209, sector 30/layer 1/profile 0 |
| Ordinary 24-step trajectory final versus native final | 0.003100077 | 0.0000932888 | 4070, sector 29/profile 68 |

At force entry, propagated offline position and velocity differences already
reach `1.10220e-12 m` and `1.81103e-6 m/s` at node 4070. Supplying the
native entry state reduces the final force difference from 3.10 mN to
0.0000236 mN. Thus no millinewton error is introduced by the step-24 bulk or
final force assembly at this same entry. The trajectory error was already
present and grows at the profile edge. The capture does not establish the
first arithmetic seed or whether it arose in an earlier assembly, integration,
floating-point ordering or prepared-cell construction.

The bulk rotation records are reconstructed from the TGM and the preceding
offline trajectory, **not** captured native prepared-cell records. Native
entry state and profile are supplied. This is a narrow same-entry stage test,
not independent TGM-only prediction, Fy convergence, a completed 6×6 matrix
or a physical tyre-force validation. A smaller earlier stage capture, or
native prepared-cell capture at the first divergent step, is needed to
attribute the seed.
