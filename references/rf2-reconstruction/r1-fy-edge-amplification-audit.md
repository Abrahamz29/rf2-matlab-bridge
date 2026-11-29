# Fy edge amplification audit

2026-11-29. Bounded offline check of the retained R1 native Fy packet reports
`r1-native-fy-trajectory-comparison.json`, `r1-native-fy-alternating-mode.json`,
and the static force assembly in `tyres/reconstruction/qsa_force_assembly.py`.
The packet hashes and EXE/TGM identities are recorded in those reports. No
process was attached and no tTool controls were changed for this audit.
The EXE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.

The first material replay difference is between the native `after4` and
`after32` entries. The largest offline/native force-vector difference rises
from 5.301044969e-8 N to 0.323262355 N: factor 6.098087e6 over 28 steps, or
`(0.323262355 / 5.301044969e-8)^(1/28) = 1.74714` per step if growth were
geometric. Independently, the
native-only largest adjacent-sector tangential-force difference at inner bead
node 68 rises from 6.278297704e-8 N to 0.512316282 N: factor 8.160115e6, or
`(0.512316282 / 6.278297704e-8)^(1/28) = 1.76541` per step. These factors
are descriptive endpoint ratios;
the intervening growth need not be smooth or geometric.

The similar scales, concentration of 383 force errors above 1 mN entirely in
profile nodes 0, 1, 67 and 68, the 850 MN/m bead-anchor stiffness and the
observed tension/compression split across seven of fourteen circumferential
links make amplification of an initially tiny perturbation a concrete
**inference**. It is not evidence that the offline implementation is exactly
equivalent throughout steps 5–32. A static bulk-cell mismatch, accumulation
order, or branch threshold could seed or augment the difference. Native force
stage vectors are absent at the first divergent step, so no individual force
producer can yet be blamed or cleared.

The replay uses captured native positions, profile, coefficients and controls
at start, with source-generated bulk cells. Its first four steps already have
maximum force differences below 5.31e-8 N. Comparing the `after32` force at
entry against an assembly at the *after32 position* would mix epochs: the
stored force is from the preceding integration step. A decisive test needs
native entry snapshots for steps 5, 8, 16 and 24, followed by same-state force
stage captures immediately before the first divergent integration step. That
test should compare bulk, link, pressure and anchor outputs in native order,
particularly nodes 0/1/67/68 in sectors 25–32.
