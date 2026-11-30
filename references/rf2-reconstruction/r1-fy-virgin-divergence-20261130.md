# R1 Fy: first measured growth interval in a virgin native run

Captured 2026-11-30 in ModMode PID 8848, EXE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
with R1 TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The eight bounded native step-entry packets are in ignored
`tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130/`.
Its `manifest.json` SHA-256 is
`706d440d6b8fef6bca4a12bec9f11be9ec587bea0a16b3e5e5d6876b654c456f`;
`observation.json` SHA-256 is
`8d1a6ab960a14ed7e34a1fe6c69c7f304a91acd50cdc1b5a1c94f8db1aca9f73`.
The manifest's embedded observation equals the saved observation, and all
eight raw packet SHA-256 digests recompute to its listed values. The focused
recorder schema suite passed five tests.

The start has all 28,980 node forces and velocities zero, step counter
`UINT32_MAX`, 69 profile nodes × two layers × 210 sections, fixed pressure
101325 Pa absolute, 273.15 K and zero angular speed. The adaptive counter
is 123000 after the preceding baseline/Fx/Mx tests. The starting positions,
masses and controls equal the earlier virgin capture; its native after4 and
after32 position, velocity and force vectors are **bitwise identical** to
this run. Thus the prior after4 and after32 same-state replay results apply
to these native endpoints. This is still one specific EXE/TGM/operating point.

The unchanged `compare_native_fy_trajectory.py` arithmetic used the captured
native start state, profile coefficients and adaptive history, rebuilding
static bulk cells from the TGM. Each newly replayed endpoint was compared
against the matching native packet, not against a different run. Reports are
in ignored `tyres/output/reconstruction/r1-fy-virgin-compare-after{5,8,16,24}-20261130.json`.
The table below predates the native CRT angle correction. The corrected
continuous replay and its much smaller after-4/after-32 errors are documented
in `r1-fy-native-crt-trajectory-20261130.md`.

| After step | Maximum position difference (m) | Maximum velocity difference (m/s) | Maximum assembled-force difference (N) | Worst node |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 9.71e-17 | 9.79e-11 | 5.30e-8 | earlier same native endpoint |
| 5 | 8.78e-17 | 1.43e-10 | 8.56e-8 | 11454 |
| 8 | 2.17e-16 | 3.55e-10 | 3.41e-7 | 11454 |
| 16 | 1.92e-14 | 3.17e-8 | 3.05e-5 | 4208 |
| 24 | 1.97e-12 | 3.23e-6 | 0.00310008 | 4070 |
| 32 | 2.06e-10 | 3.37e-4 | 0.323262 | earlier same native endpoint |

At each newly replayed endpoint, the ramp and adaptive counter match
exactly; damping is exact through step16 and differs by approximately
`2e-16` at step24. For the selected 1 mN material-difference threshold,
the first **observed** crossing is after step24, while after step16 is below
it. The first crossing therefore lies in steps 17–24; the saved packets do
not identify the particular step or force stage. The force difference grows
by approximately 102× from step16 to step24 and 104× from step24 to step32.
Node 11454 is sector 83/profile 0; node 4208 is sector 30/profile 68;
node 4070 is sector 29/profile 68, using 138 state nodes per section.
This localizes the largest differences to the profile ends and is consistent
with the earlier bead-edge amplification diagnosis, but does not establish
which coefficient or operation seeded them. A targeted native force-stage
capture in steps 17–24 is the next discriminating observation.

An earlier eight-packet attempt on reused PID 57124 is **not** this virgin
run. Reloading `r1.tgm` there reset positions, velocities and step counter
but retained the preceding force buffer: its start force max/mean was
82.017358/11.931111 N, exactly the old virgin after1 values, and its
adaptive counter was 868500. Its raw packets are intact, but the standard
virgin replay correctly rejects that start. No values from it are used in
the table or crossing interval.

This is same-state dynamic parity at selected early endpoints. It does not
prove independent TGM-only initialization, source-generated Fy equilibrium,
My completion, a new 6×6 matrix, a lookup grid or physical tyre validity.
