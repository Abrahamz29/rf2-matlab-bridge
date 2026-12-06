# Calculated-model runtime admission evidence

Reviewed 2026-12-06. Local retained source/evidence only; no new native run.

| Source | Use |
| --- | --- |
| `tyres/reconstruction/runtime_table.py` | Variable source profile to seven runtime samples and 52-float records; size/inertia transformations. |
| `tyres/reconstruction/runtime_r1_material_allocation.py` | Nine material records, stride 0x1cf8, header 0x228, 1716 Patch floats per record. |
| `tyres/reconstruction/runtime_r1_material_headers.py` | All 69 doubles derived from source thermal, area, spring, friction and damping data. |
| `tyres/reconstruction/runtime_r1_patch_material_tables.py` and `runtime_r1_patch_sidewalls.py` | Candidate geometry-specific tread/sidewall Patch tables; MID and ten difference cases, float32 order. |
| `tyres/reconstruction/runtime_force_phase.py` | Reusable source friction/thermal/wear/normal-load inputs; initializer wear scale remains explicit. |
| `tyres/reconstruction/runtime_source_area.py` | Source arc-region mapping, explicit camber boundary; rejects unsupported mirror/inlay expansion. |
| `tyres/reconstruction/runtime_patch_axis_controls.py` | Candidate Patch R headers determine pressure/temperature/speed/feedback axes. |
| `tyres/output/reconstruction/modmode-runtime/0x1409ae430.clean.c:1155` | Constructor stores lower inclination bound `-E`, upper `E+1`; ASM stores at 0x1409b04de and 0x1409b04ec. Used only in new prepared interface. |
| `tyres/tools/compare_r1_initial_ring_constants.py:18` | Existing initial coupled-ring constructor is unit-multiplier-only; not a generic proof. |
| `tyres/tools/runtime_r1_engine_v3.py` and `tyres/reconstruction/runtime_r1_scenario.py` | Current pinned identity gate, explicit R1 scene/thermal/boundary parameters and constructor order. Gate left unchanged. |
| `tyres/tools/tgm_container_schema.py` and `tgm_container_writer.py` | Container dimensions, byte checksums and re-encoding. Finite checks are additional admission requirements. |
| `tyres/output/reconstruction/runtime-calculated-admission-20261206/report.json` | Actual 48-state equivalence, changed-digest identity and negative admission checks. |

This evidence supports generic prepared inputs and a strict equivalent-R1
identity route. It does not establish arbitrary-tyre initialization, structural
convergence or new-tyre native force parity. The controlled finite perturbation
is explicitly synthetic; actual structural outputs must retain builder proof.
