# Contact load reconstruction

`tyres/reconstruction/runtime_contact_load.py` implements the bounded prepared-input stages from native ModMode989870. Evidence and exact instruction locations are recorded in `references/rf2-reconstruction/runtime-contact-load.md`.

`patch_weights` selects five signed condition branches and rounds each double product once to float32 before its upper cap. `patch_half_load` reads a caller-supplied 1716-float material table, exposes all four corners and their individually float32-rounded contributions, and applies the native bilinear interpolation and extrapolation bounds. A new nonpenetrating contact returns the native negative-FLT_MAX sentinel without touching the table. Table construction and collision admission are separate work.

`normal_contact_load` computes velocity at the projected point from ring translation and angular velocity, projects into the contact basis, computes normal damping, and preserves negative resultant loads. Only new contacts with negative load bypass dispatch; established contact handling remains state-dependent. Diagnostic sums are returned as increments rather than silently mutating global state.

`source_normal_damping_from_tgm` supplies material220 and runtime1260 from strict source geometry, the middle source damper, area flag, seven VerticalDampingMultiplier values and HystereticVerticalDamperPerUnitArea. Constructor defaults are zero hysteretic coefficient and seven multipliers of one. The runtime scalar retains the final eligible write from tread material3. This wrapper introduces no captured coefficients.

The bounded snapshot reader adds only ring linear velocity, runtime1260 and seven material220 values (88 bytes), with no patch-table bulk read. `compare_native_normal_damping.py` compares the eight initialization outputs under source-hash and idle-state gates. Targeted tests cover condition caps, interpolation/extrapolation, sentinel admission, projected velocity, negative load and center-material overwrite order.

The composite comparison `compare_native_contact_load.py` additionally uses opt-in patch tables and pre-step angular momentum/cached inertia. It first requires all 52 updated lookup values to match an independent source-table query. Lookup uses old angular velocity; patch lookup and normal velocity use the reconstructed post-lookup inertia update. Ring pose, translation and contact histories remain from the pre-step capture.

On the controlled R1 `r1-native-patch-inertia-before/after-20261122` pair, both accumulated diagnostics match exactly: patch half-load sum 4420.297577515236 N and damped load sum 4335.378974150392 N. One hundred bristles pass the contact gate. The initial comparison without the inertia update showed a measurable residual; no fitted correction was introduced. Evidence: `references/rf2-reconstruction/r1-native-contact-load-inertia-comparison.json`, with hash-linked complete intermediate trace.

Collision topology still changes across the step (68 to65 records, two new and five removed, 26 changed plane constants). The aggregate matches despite these differences; this result does not establish general collision-admission equivalence or validate an entire runtime force/thermal trajectory.

Patch tables are now separately opt-in via capture option
`--runtime-contacts --runtime-patch-tables`: seven fixed-size1716-float tables
plus named interpolation controls and diagnostic sums. The shared source/hash,
idle and total-read-budget gates remain active. The normal source initialization
comparison matches8/8 binary64 fields on the captured R1 tyre.

The force phase does not use the same angular velocity as the lookup query.
`runtime_inertia_update.force_phase_angular_velocity` subtracts old material
inertia f70/f78/f80 from updated lookup fields5..7, constructs the inverse world
inertia with native arithmetic order, then multiplies by the retained angular
momentum f20/f28/f30. It exposes the principal and reciprocal inertias, world
matrix and resulting angular velocity. The later native inertia update preserves
this velocity. This helper is not a complete rigid-ring time integrator.
Evidence: `references/rf2-reconstruction/runtime-precontact-order.md`.

Collision processing also updates contact planes and can add/remove contacts
before the force phase. Therefore an idle-before snapshot alone does not prove
the contact topology or plane constants used during a step. Composite reports
retain topology changes and residuals; they must not label a pre-contact-state
replay as complete native force validation.

Two consecutive controlled R1 steps now test the composite calculation. First,
patch load4420.297577515236N and damped load4335.378974150392N match exactly.
Next, damped load4015.602785278921N matches exactly; patch load differs by
-9.094947017729282e-13N (reconstructed4085.952110791184N). Both updated52-field
lookups independently match exactly. Reports retain the changing contact
topology and reconstruction boundaries:
`references/rf2-reconstruction/r1-native-contact-load-inertia-comparison.json`
and `r1-native-contact-load-inertia-second-comparison.json`.
