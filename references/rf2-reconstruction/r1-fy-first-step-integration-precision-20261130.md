# R1 Fy first-step integration precision

Audited 2026-11-30 using the virgin `start` and `after1` native packets in
`tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130/`.
Their SHA-256 values are `e1ece74a60eed7774103c65302383cb580815a6323b2b53347bebd466c38656e`
and `9fbfb66d939d68b0bcb2cbf15f2c63bb102a0f8dfee5d48e99bcf07799d7570a`.
The source executable and TGM digests are recorded in
`r1-fy-virgin-divergence-20261130.md`. The audit is implemented by
`tyres/tools/audit_fy_first_step_integration.py`; its packet reader verifies
both raw SHA-256 values before decoding the state records.

The native `0x1409a3cd0` decompilation in
`tyres/output/reconstruction/modmode-runtime/0x1409a3cd0.c` shows the
integrator order. The audit takes **native** force components from `after1`,
initial positions, velocities, force history and masses from `start`, and
computes `dt = (step_factor * time_scale) * ramp` followed by
`factor = (1 / mass) * dt`,
`velocity = damping * old_velocity + (force + (force - old_force) * 0.1) * factor`,
and `position = dt * velocity + old_position`. The start's velocity, force
and prior force are zero; its old-force history is copied correctly in all
86,940 components. The computed `dt` is `9.495588921914063e-7 s`, and the
end ramp is exactly 1.

| Native first-step field | Exact float64 components | Maximum difference |
| --- | ---: | ---: |
| velocity | 86,940 / 86,940 | 0 m/s |
| position | 86,940 / 86,940 | 0 m |

The first-step native integration is therefore reproduced **bitwise when
given native assembled forces**. The prior same-start offline replay differs
from the native assembled force by up to `2.36e-8 N` and from the native
velocity by up to `8.91e-11 m/s`; see
`r1-native-fy-trajectory-parity.md`. This locates the earliest *observed*
arithmetic difference upstream of the integrator, within force preparation
or assembly. Candidate operations include static bulk-cell preparation and
floating-point ordering in force accumulation; this audit does not identify
the first differing assembly instruction. It also cannot exclude additional
feedback or preparation differences in later steps. The step-24 same-entry
force audit in `r1-fy-stage24-same-entry-20261130.md` bounds late force
assembly but does not resolve the early seed.
