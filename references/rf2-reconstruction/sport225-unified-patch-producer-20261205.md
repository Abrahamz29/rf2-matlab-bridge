# Sport225 PatchV1 producer boundary

Checked 2026-12-05 against retained local ModMode 1.103 captures. The source
TGM and executable identities, profile and nominal deflection spacing agree
across the raw and processed native runs. The replay is
`tyres/tools/replay_sport_patch_case_producer.py`; its machine-readable result
is `tyres/output/reconstruction/sport225-patch-case-producer-replay-v3-20261205.json`.
The two native manifest SHA-256 values are `dee64cb6b7b5ea2c9ecc35b2d5257d4cadb5f8068265c8e0e80cfeff06b8a2a2`
and `cb735f49ee1ec4eff3bb78b83187fd12a5b55010dab2d1a9ed53db46817f4b57`.

`qsa_patch_plane_prepare.prepare_plane_sweep` now generates the ten imposed
plane heights, nominal PatchD spacing and 13 circumferential penetrations per
profile node from one projected structural outer profile. Inverting the first
native prepared sample supplies the projected profile as an **oracle input**;
the computed ten native heights, spacing and 6,370 prepared penetrations then
match exactly. The structural-grid interpolation and orientation producing
that projected profile are not yet source generated in this replay.

`qsa_patch_structural_grid.prepare_patch_from_grid` also consumes completed
LookupV2 structural records in pressure/temperature/squared-speed order,
selects the eleven case coordinates, interpolates the eight corners, orients
thirteen outer sections, and prepares the ten plane tests. The separate
matched one-point structural capture is an **oracle record** in
`replay_sport_patch_grid_setup.py`; its report is
`tyres/output/reconstruction/sport225-patch-grid-setup-replay-v3-20261205.json`.
All 10 plane heights, nominal spacing and 6,370 prepared penetrations match
bitwise. The earlier 1-ulp differences came from using negative angles for
the sections before the midpoint. Native uses wrapped positive global section
indices near `2*pi`; the source projection now does the same. The structural
record itself is native, not source solved.

The source Case0 bridge `tyres/tools/replay_source_case0_patch_setup.py`
loads the completed 20,000-step TGM-built Case0 checkpoint, computes its
196-double outer profile, and passes the profile **without any invented
LookupV2 header** to `prepare_patch_from_profiles`. The result is
`tyres/output/reconstruction/sport225-source-case0-patch-setup-replay-v2-20261205.json`.
Against a separate native Case0 grid and ten native prepared tests, the
source profile differs by at most `2.656347364293765e-12 m`; plane heights
by at most `4.446443213623752e-14 m`; prepared penetrations by at most
`1.208477762304483e-13 m`. Only one of 196 source profile doubles is
bitwise equal. Thus the independent Case0 structural solve now feeds the
Patch plane producer directly, with measurable late-solver drift. The Case0
checkpoint's initial controller/snapshot provenance is partly native; Cases
1-4 and the full LookupV2 header are not supplied by this bridge.

The bridge also writes the source-only 196-double profile file
`tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le`.
The bounded solver accepts this profile-only grid without inventing header
words. With the still-native Case4 controls/history, its first contact-step
checkpoint is `sport225-patch-sourceprofile-step1-20261205.checkpoint` and is
labelled `source_native_seeded` for the grid. The separate
`sport225-sourceprofile-patch-first-force-comparison-20261205.json` confirms
all 35,868 first-force components match native bitwise. This first step does
not establish later contact convergence or a source-only chain.

`qsa_patch_source_setup.prepare_patch_source_test` now combines a TGM, the
completed structural record, three QSA axes and inherited controller scalars
into a fresh full-3D test state. The independent replay
`tyres/output/reconstruction/sport225-patch-source-setup-replay-v3-20261205.json`
uses native Case4 ramp/damping and gas bookkeeping as **explicit oracle
inputs**, but derives pressure, temperature, speed, plane and zero-force
reset from the TGM/grid path. At the native Case5 step entry, all 35,868
position components, all 35,868 velocities, all 35,868 zero forces and all
11,956 masses match bitwise. This closes the isolated source setup for Case0
test0 while inherited history and the structural cell remain native-supplied.

`qsa_patch_contact_solver.advance_patch_contact` adds bounded full-3D source
steps, adaptive scheduler updates and a completion check at each 100-step
block. `patch_contact_checkpoint.py` preserves the full dynamic state,
per-node contact magnitudes, history and step count with hashes bound to TGM,
structural packet, inherited controls and implementation files. The narrow
`verify_sport_patch_bounded.py` run wrote
`tyres/output/reconstruction/sport225-patch-contact-split2-v6-20261205.json`.
Its source first-step force matches all 35,868 native components bitwise.
Direct two steps and a one-step checkpoint plus resumed second step produce
equal logical states, contact vectors and adaptive histories. Neither the
two-step trajectory nor the test has converged; the 10×11 contact-test grid
remains uncomputed. The split check uses native Case4 inherited controls and
adaptive history as explicit oracle inputs.

`tyres/tools/solve_patch_contact_bounded.py` is the executable entry point for
one Patch test. It reads a raw little-endian solved structural grid, derives
the QSA axes and test forces from the TGM, and consumes explicit inherited
controller/history JSON. Its checkpoint is bound to the exact case, test,
plane, TGM, grid, inherited inputs, runtime and active source files. Origin
flags for grid, controls and history are mandatory; `source_only` is true only
when all three are declared source-generated. The retained native-oracle
one-step and resumed two-step smoke outputs are
`tyres/output/reconstruction/sport225-patch-cli-step1-v5-20261205.json` and
`.../sport225-patch-cli-step2-v5-20261205.json`; both correctly report
`source_only=false`.

Cases 7-10 use the lateral and longitudinal test-force magnitudes that native
`99f260` reads from QSA `+0x270/+0x278` and writes to **patch-force** fields
`+0xb8/+0xc0`. These are forces, not position-feedback targets `+0x98/+0xa0`.
The installed `9a6550` parser sets the magnitudes from `LateralTestForce` and
`LongitudinalTestForce`; `9ac190` initializes both to 5000 N. The source
settings now parse the TGM scalars/defaults, apply the signs to `patch_force`,
and leave `target_x/target_z` zero. Full source test initialization rejects
Cases 7-10 until the native pre-step automatic-width state for a nonzero
patch force is validated. This prevents a false 5000-metre target and the
resulting enormous feedback force.

`qsa_patch_case_producer.produce_patch_case` accepts ten explicitly completed
contact-test states. It projects solved outer positions and contact scalars,
computes profile area, reverse-test fallback, cross-profile fill, PatchD and
PatchR. The replay supplies the ten **native solved** outer states, prepared
samples, test headers and load/volume pairs. Native raw fields 0-2 match
6,370/6,370 each, processed records match 25,480/25,480 double fields, and
the entire PatchD float32 payload matches byte for byte (SHA-256
`e25c3766dfe64571c32bb02314dc7a83e42ab075b186d1c5e6d37aa8c8a1fb2a`).
Only final PatchR field 0 is present in the retained processed capture; it
matches bitwise. PatchR fields 1-15 are calculated, but lack a final native
same-case comparison.

The smallest missing independent producer is the structural-grid-to-contact
transition followed by the ten nonlinear contact solves per case. In
particular, a source trajectory must provide the interpolated and oriented
13-section outer projections, complete full-3D node states, plane controls,
contact scalar at each outer node `+0x90`, cavity load/volume and the success
gate. Native `FUN_1409917e0` in retained
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c` enters the
contact solve at line 2412; its post-success record write is lines 629-793.
The retained Case0 raw packets establish the required output shape, while
Case3/4 source solves and the remaining contact trajectory belong to separate
work. This replay is a formula and serialization validation, **not** a
source-only TGM-to-PatchV1 generation or a completed LookupV2 grid.

For a final native PatchR check, capture all 128 bytes at QSA `+0x3f8` after
successful contact ID 14 and after PatchR/−D write, together with the ten
`0xb8` test headers and their `+0xa0` vectors. The existing
`tyres/tools/capture_rf2_sport_patch_r_final.py` prepares this hook; no new
native run was started for this note.
