# Native R1 Fy trajectory, same-state replay

Captured 2026-11-29 from rFactor 2 ModMode executable SHA256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
with R1 TGM SHA256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The bounded recorder and its gate are described in
`r1-native-fy-trajectory-capture-plan.md`. The raw capture is in the ignored
`tyres/output/reconstruction/r1-native-fy-trajectory-20261129/`, with
`manifest.json`, `observation.json`, `before.json` and four packet pairs.
The source for the replay is `tyres/tools/compare_native_fy_trajectory.py`.
The compact checkpoint differences are saved in
`r1-native-fy-trajectory-comparison.json`.

| Phase (before next step) | Step counter | Raw packet SHA256 |
|---|---:|---|
| start | UINT32_MAX | `07e720c56675402ae434802eeb7f4df966ae7cbc78377713417bb152c0ba3685` |
| after1 | 0 | `c67d881a2e43699385d66b5077588c911335a12ec8fbd4dde6c852a78c8f7364` |
| after4 | 3 | `95fd7cbdacf4a66779de9e778cf27a0cdabc8fcc28ac8519ca6db0a00ea281f7` |
| after32 | 31 | `58109ef9a211234fb36132aed76c93a9a81b2c5de0646db289efd7009c7435d5` |

The first native state is the full 69-node × 2-layer × 210-section Fy test
(28,980 state nodes). It has zero velocity and force. Pressure is held at
101325 Pa absolute, carcass temperature is 273.15 K, angular speed is zero,
and the selected Y force is 336.39875632828483 N. The source TGM generates
bulk material cells at this operating point. The replay deliberately starts
with **captured native** positions, mass, profile/link/plane coefficients,
control values, damping and adaptive history. This isolates dynamic stepping
from static initialization.

The recorder sampled native step-entry epochs, after the automatic controller
has finished its preceding update. At the next entry, the node's current
force at offset +0 is the assembled force from the previous step. Offset +0x98
is its earlier force history; comparing the newly assembled force to +0x98
would be a phase error. The offline replay evaluates the same force stage,
integrates the state, then applies the automatic adaptive update after each
step. It compares all 86,940 components of each position, velocity and force
vector at the selected checkpoints.

| Endpoint | Maximum position difference | Maximum velocity difference | Maximum assembled-force difference | Controller |
|---|---:|---:|---:|---|
| after1 | 8.33e-17 m | 8.91e-11 m/s | 2.36e-8 N | ramp 1.0 and damping 0.9994 exact |
| after4 | 9.71e-17 m | 9.79e-11 m/s | 5.30e-8 N | ramp 1.0 and damping 0.9991292879420941 exact; adaptive counter 123004 exact |
| after32 | 2.06e-10 m | 3.37e-4 m/s | 0.3233 N | ramp 1.0, adaptive counter 123032 exact; damping differs by 8.1e-15 |

At after4, the adaptive mean is 10.364497360218612 N native versus
10.364497360219564 N offline, a difference of 9.52e-13 N. The starting
adaptive counter is 123000; the first update is at step four. Through this
checkpoint there is no material first-step or four-step divergence. At
after32, the largest force-vector difference is 0.3232623548353841 N at
node 4070; the full-vector RMS difference is 0.00992598292889376 N. The
native adaptive mean is 4.425234133126569 N and the offline mean is
4.425273286038377 N (difference 3.91529e-5 N). The first **observed**
material divergence therefore lies between the after4 and after32 captures.
Those two endpoints cannot identify which intervening step introduced it.
The source may be a prepared static-cell difference, order of floating-point
operations, or a dynamic branch; the current evidence does not select one.
Because the source code receives native state/profile values and rebuilds bulk
cells from TGM, even the early close agreement is a same-state phase result,
not a TGM-only prediction.

The native after32 state remains far from equilibrium: maximum plus mean
node-force norm is 28.897341073371635 N, versus the first-case unchanged
threshold of about 0.01641 N. This does not establish why the separately
continued offline Fy case still has a 21.20547 N residual at step 600.

The replay supplies part of the native starting state and covers selected
endpoints of a single Fy case. It does not establish source-generated full
equilibrium, completion of Fy/My, a newly calculated 6×6 matrix, lookup-grid
parity or physical tyre validity.
