# R1 Fy trajectory after source-based CRT angle correction

Replayed 2026-11-30 from the virgin native R1 Fy `start` packet, using the
source-rebuilt bulk cells, captured native initial dynamic state/profile and
controls, and the updated `qsa_pressure.anchor_force` path through
`qsa_native_crt_trig.sin_cos`. The ModMode EXE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The native start packet SHA-256 is
`e1ece74a60eed7774103c65302383cb580815a6323b2b53347bebd466c38656e`.
The independent angle-output parity is documented in
`r1-native-crt-trig-parity-20261130.md`.

The same-entry first-step force replay now matches **86,940/86,940** native
components bitwise without substituting a captured angle table. The separate
first-step integrator audit with native forces remains bitwise exact. The
full source-bulk replay still has small nonzero differences after the bulk
stage (maximum `6.549826576191286e-14 N` at step 1); consequently this is
not a claim of wholly bitwise TGM-only prediction.

| Native endpoint | Old max force difference | CRT max force difference | CRT max position difference | CRT max velocity difference |
| ---: | ---: | ---: | ---: | ---: |
| after 4 steps | `5.30e-8 N` | `6.456443271496568e-14 N` | `2.3643304104935463e-21 m` | `1.898265158476089e-15 m/s` |
| after 32 steps | `0.323262 N` | `4.011471968444169e-14 N` | `1.0689489619900266e-19 m` | `1.3962323086525258e-14 m/s` |

The after-4 report is
`tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130/after4-native-crt-20261130.json`
(SHA-256 `4e6056214cef40ad3c5379acc888945b87a8baddc8bc7b72005796647c51e2de`);
the after-32 report is the corresponding `after32-native-crt-20261130.json`
(SHA-256 `82b147658510d39cc15fbfb6a7a805d6097072ba7791c15bcd5b013d0f23be80`).
Both reports and raw packets are retained locally under ignored
`tyres/output/reconstruction/`. The raw native `after4` and `after32` packet
hashes are respectively
`bb6c906ca45ce238050fcfce57cb65a52eacd357ff97628845f7fe20217819b2`
and `dec5a3e1b2cf3ff23ac4972ab4ce6425f1361312cd2ffcfc36fa63f42c38b46e`.
The earlier uncorrected endpoint comparison is in
`r1-fy-virgin-divergence-20261130.md`.

Reproduce each endpoint with `compare_native_fy_trajectory.py`, the exact
cached R1 TGM and a fresh output filename, using `--steps 4` or `--steps 32`.
The comparator verifies packet and source identities and reports force,
position, velocity and adaptive-history differences. The 32-step replay is
continuous; only the two saved endpoints above are asserted here. The
native initial dynamic state and prepared profile remain supplied inputs;
unobserved later QSA stages, Fy convergence, My, the complete 6×6 matrix,
lookup generation and physical tyre validation remain open.
