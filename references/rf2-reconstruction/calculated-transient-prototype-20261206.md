# Calculated transient prototype evidence

Reviewed 2026-12-06. Additive implementation and tests only; no new native run.

| Source | Used for |
| --- | --- |
| `tyres/tools/runtime_r1_engine_v3.py` | Existing source orchestration and sparse consumed-header construction. Only shared constants/material helper imported; pinned from_tgm never called by the new constructor. |
| `tyres/tools/runtime_r1_engine_v4.py` | Complete source degradation table and constructor uniform-temperature history write order. |
| `tyres/tools/runtime_calculated_model.py` | Finite/checksummed candidate admission, candidate lookup and material-bank preparation. |
| `tyres/reconstruction/runtime_source_constructor.py` | Effective ring constants, source MaxRadiusWithExtension and history scale. Native addresses/equations in source-runtime-constructor-20261206.md. |
| `tyres/tools/replay_r1_initial_contact_pool.py` | Source virgin pool, sidewall thermal state and administrative empty cache; no oracle inputs supplied. |
| `tyres/reconstruction/runtime_r1_source_scene.py` | Initial candidate-profile collision tree. |
| `tyres/reconstruction/runtime_ring_initial_state.py` | Explicit ring pose, velocity, mass/inertia and rotation-phase initialization. |
| `tyres/reconstruction/runtime_source_friction.py` | Source WLF/curve preparation and rejection of unresolved nonpositive base-coefficient fallback. |
| `tyres/reconstruction/runtime_gas_pressure.py` | Explicit four-control Cp interpolation; prototype additionally rejects nonpositive results. |
| `tyres/reconstruction/runtime_sector_thermal.py:127` | Existing bounded external temperature 298.15 K; reported as fixed environment. |
| `tyres/reconstruction/runtime_r1_static_descriptors.py` | Flat dry-ground consumed descriptor and startup RGBA 0x63000000. |
| `tyres/tools/runtime_r1_engine.py` | Unchanged coupled step, collision, sector, force, gas and ring orchestration. |
| `tyres/output/reconstruction/runtime-calculated-transient-final-20261206/report.json` | Actual 304 complete-state R1 equality, 32 synthetic changed-model steps, public-gate rejection and factory/policy smoke evidence. |

Byte-level hurdle is explicit: the existing R1 header has lower patch fraction
zero; retained native source 9ae430 writes -E. Source default is used for new
models. R1 parity supplies legacy bounds (0,2) explicitly and reports that
choice; there is no silent byte masking or empirical correction.

The synthetic candidate preserves valid container checksums and all decoded
values finite, but its altered lookup is not a converged structural result.
Passing this test demonstrates actual candidate consumption and coupled
execution, not arbitrary-tyre native numerical agreement. No unsupported
source output is substituted with R1 data.
