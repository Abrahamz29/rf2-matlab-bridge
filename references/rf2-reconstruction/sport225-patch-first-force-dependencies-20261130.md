# Sport225 Patch first force call: executable dependency map (2026-11-30)

## Evidence

Static native order: retained `tyres/output/reconstruction/modmode-runtime/0x1400b82e0.c`, `0x1409a3cd0.c`, `0x1409a44c0.asm`, `0x1409a46b0.c`. Offline implementations: `tyres/reconstruction/qsa_force_assembly.py`, `qsa_step.py`, `qsa_source_state.py`, `qsa_preparation.py`, and their imported primitives. Native Sport packet: ignored `tyres/output/reconstruction/sport225-patch-raw-20261130-18132/`, documented in `sport225-patch-raw-native-parity-20261130.md`. Source TGM `tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm` has the packet's SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`. The analysis PE and installed image identities are distinguished in `patch-solver-static-control-flow-20261130.md`.

## Same-state executable path

For **one full-mode force call** from a completely prepared state, the existing entry point is:

```python
from tyres.reconstruction.qsa_force_assembly import assemble_forces

result = assemble_forces(
    positions, velocities, masses, inner_geometry, outer_geometry,
    layers=2, sections=122, bulk_groups=prepared_bulk_groups,
    link_coefficients=prepared_links, anchor_stiffness=profile_anchor,
    plane_stiffness=profile_plane, plane_normal=(0.0, 1.0, 0.0),
    plane_offset=selected_plane, inner_pressure=selected_inner_absolute_pa,
    outer_pressure=101325.0, target_x=target_x, target_z=target_z,
    patch_force=patch_force, width_parameter=width_parameter,
    angular_speed=angular_speed, rotational_blend=rotational_blend,
    selected_force=selected_force, selected_torque=selected_torque,
    reference_geometry=reference_geometry, refresh_rotations=(step_counter & 31) == 0,
    capture_stages=True,
)
# result.stages: initial, bulk_color_0..7, inner_links,
#                boundary_pressure, anchors, outer_plane.
# result.plane_magnitudes is the outer-node +0x90 contact load.
```

The actual `FUN_1409a3cd0` first increments its 32-bit step counter, so `step_counter` in the `refresh_rotations` expression above is the **post-increment** value. `qsa_step.nonaxisymmetric_step` handles that ordering, gas pressure, integration and optional plane-height control if its full `StepState`, `GasSettings`, and explicit QSA time controls are supplied.

| Native stage | Existing source function | Required current/prepared data | Evidence status |
|---|---|---|---|
| `991540` feedback, `991460` selection, `0b9ea0` reciprocals, `987ac0` initial force | `qsa_feedback.feedback_prepare`; `qsa_initial_forces.*` | All node positions/velocities/masses, selected force/torque and QSA feedback controls | Implemented; same-entry R1 end-to-end force checks only, no Sport Patch stage packet. |
| `0ba210` eight-color bulk (`998610`, `998380`) | `qsa_bulk.*`, grouped by `qsa_force_assembly.group_bulk_cells` | Every current node position, cell reference positions, thermal/material records and prior cell rotations; refresh cadence | Source-rebuilt R1 first-Fy same-entry bulk max error `6.55e-14 N`; only 15 of 14,280 R1 prepared cells checked bytewise. Sport uses 122 sections and needs its own check. |
| Inlined four-slot inner links | `qsa_links.accumulate_link` | Inner-node positions/velocities, four prepared link slots/profile, QSA transition controls | Formula and order present; no Sport same-call isolation. |
| Inlined boundary pressure quads | `qsa_pressure.pressure_quad` | All inner/outer boundary positions, selected absolute gas pressure, outer ambient pressure | R1 diagnostic same-step pressure stage matched all 86,940 components bitwise; Sport pressure mode/value must be read at its force entry. |
| Inlined positional anchors | `qsa_pressure.anchor_force` | All current positions, profile `+0xc8` stiffness, reference geometry, section angle | Implemented; R1 same-entry final force remains up to `2.359e-8 N` from native, with anchor/angle arithmetic a suspected last-bit source, not proven here. |
| Inlined plane penalty | `qsa_pressure.plane_penalty` | Final outer-node positions, selected plane normal/offset, profile `+0x2c8` stiffness | Formula explicit: positive depth times stiffness, stored at node `+0x90`, added along normal. Raw Sport sample copies node `+0x90` exactly; independent load has not been produced. |

## What the Sport packet can and cannot seed

The run has `49` profile nodes, `2` layers and `122` sections: **11,956** state records. At each pre/post boundary the Patch recorder retains 13 outer sections, **637** records, plus QSA controls `+0x30..+0xef`, contact controls, raw header and samples. It does **not** retain the other 11,319 state records (including every inner node), all current force/velocity/mass/history values across the mesh, the complete prepared cell records and rotations, or QSA `+0x08..+0x28` step/ramp/damping controls. The pre packet is after `9917e0` initialization but follows earlier automated structural tests; the separate `before.json` is an idle state before the automated sequence, so replacing the pre-solve state with those idle nodes would silently change the force problem. `before.json` does contain all idle states and selected profile data; it is useful for validating source initialization, not a same-entry Patch force oracle.

The retained pre controls include selected operating point and plane. The ten tests' pre/post plane values agree, so the target-load controller did not move the plane in these captured solves; this observation alone does not disclose the `QSA+0x90` value at every integration step. The one-point Sport TGM can regenerate reference geometry, profile material/link coefficients and source bulk cells via `qsa_source_init.initialize_source` and `qsa_preparation.source_bulk_groups/source_plane_coefficients`. It cannot substitute for the full **current** state and prior rotations after the earlier tests without replaying those tests and checking the resulting state.

## Minimum next numerical comparison

Capture a single Sport test's first full-mode `FUN_1400b82e0` entry, post-`0ba210`, and return from the **same** call, with all 11,956 `0xb0`-byte state records; QSA `+0x00..+0x140`, all 49 `0x2d0`-byte profile records; prepared-cell rotation/reference/material records or a verified source rebuild; and process-global cadence state. The complete state block alone is 2,104,256 bytes. Check executable/TGM hashes, selected test/case, caller return address (`0x1409a3edd` for the `9a3cd0` call), thread, step counter and buffers. Rebuild cells from the exact TGM and compare entry fields before evaluating the stages. A same-entry post-bulk/final comparison isolates the first-force gap; if only final differs, the already proven R1 pressure-stage method can partition links/pressure/anchors/plane.

No new numerical code was added: `assemble_forces`, `nonaxisymmetric_step` and `completion_metric` already encode the complete static full-mode path. Adding another calculator before a complete Sport first-step state and stage oracle would duplicate the existing implementation without testing the unknown boundary.
