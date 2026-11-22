# Prepared input production for bristle dispatch

`runtime_bristle_inputs.py` adds the proven stages immediately before bristle
dispatch, retaining unknown coefficient producer names as native offsets.

The spring/damper producer uses max(1,previous runtimef88) before resetting the
counter. Four pressure/temperature/rotation-squared affine records atf90,fb0,
fe0,1000 are evaluated in native order and lower-bounded by0.01*their base.
The first pair contributes contact-count divided by affine stiffness, while
the second pair contributes inverse affine stiffness times material1d8.
Their sums give inverse springs1f8/208; reciprocals give1f0/200. Dampers210/218
are reciprocals of contactCount*runtimefd0/fd8+material1e0/1e8. Intermediate
affine values, bounded values, compliance components and counter reset are
returned. Formula grouping is backed by assembly989f35..98a17c.

Initial history branches are explicit. State0 resets stored float32 history
to zero and computes provisional half-relaxation. State1 relaxes toward the
static material/curve/adhesion target; state2 toward the kinetic target. If
history exceeds normal load, normal load, its heating input and its auxiliary
normal term are all suppressed. Equality still increments the native contact
counter. Effective load is exposed before and after multiplication by the
prepared area weight. Thermal prephase must consume the before-area value;
pressure/friction preparation consumes the after-area value.

Surface factors come from explicit static/kinetic/sliding-energy triples. Only
surface index0 with nonzero local17e0 interpolates between entries0 and1;
no blend clamp is invented. Proven pressure correction and coefficient mixing
then produce common material keywords accepted by the dispatcher. Log-speed
and temperature curve coordinates come directly from LogSpeedResult. The
transition-history reset value is exposed separately for BristleState, rather
than silently overwriting it before the caller has processed thermal stages.

Prepared relaxation is min(1,dt*rate), with no lower clamp. Binary tracing
identifies runtime748/750 rates as ln2/max(1e-9,first Static/SlidingDiffusiveAdhesion
entry); this module consumes explicit rates and does not guess source mappings.

Four tests cover state-specific history, normal-term suppression/equality,
area scaling, surface-index interpolation, affine spring/damper production,
relaxation bounds and the pressure/mixing→dispatcher material interface.
This is not the full terrain/grip producer or contact admission pipeline.
CoefficientsB, adhesion scales, area weights, basis/velocities and normal force
are still explicit. Source evidence resides in retained140989870 C/assembly,
runtime-friction-preprocessing.md and runtime_bristle_trial_sources.json.

The prepared terrain/grip stage is now connected separately in
`runtime_contact_friction.py`: fixed-point vertex channels, wetness/groove
terms, area weighting, temperature/degradation and adhesion scales. Its
`mix_inputs` directly feeds the interface above. Runtime pressure coefficients
are now generated from TGM source by `runtime_source_pressure.py`, including
the native seven4x5 Gaussian constructions. R1 matches all31 captured float32
fields. See `rf2_runtime_contact_friction.md` and
`references/rf2-reconstruction/runtime-source-pressure.md`. Contact admission
and a complete native bristle-force trajectory are still separate requirements.
# Native intermediate comparison,2026-11-22

An idle capture before one `Run Single Timestep` action supplied the previous
contact counter85, gauge pressure212957.2967043639Pa, eight segment temperatures,
temperature scale, angular velocity, affine coefficients and prepared material
constants. The reconstructed mean temperature348.15000000000003K equals the
native stored mean after the step. Squared angular velocity was
5129.344085596847rad²/s². The new contact counter81 was not substituted for
the previous counter.

For all seven materials, both springs, both spring reciprocals and both dampers
match the post-step native values exactly:42/42 values, maximum absolute
difference0. These are independently captured outputs; none was used as an
input to `prepare_spring_damping`. This establishes one prepared-coefficient
production case, not TGM-derived constants or complete contact force parity.

Report: `references/rf2-reconstruction/r1-native-bristle-material-20261122.json`.
Reproduce with `tyres/tools/compare_native_bristle_material.py` and the
`r1-native-material-before-20261122` / `r1-native-material-after-20261122`
snapshot directories under `tyres/output/reconstruction`.

The source-driven follow-up now supplies all coefficient constants from the
actual R1 TGM and proven constructor defaults. All39 source constants match
the capture exactly (16 affine entries, two global damper reciprocals and21
per-material entries). Their resulting42 post-step coefficients also match
exactly. Only dynamic pressure, temperatures, angular velocity and previous
contact count remain native inputs. R1 uses legacy non-area flags; no invented
area is supplied. Per-unit-area tyres still require their source descriptors
to be connected before this particular comparison can run.

Run the same comparison with `--source-tgm` and the R1 path. Full source
assignment provenance and hashes are retained in
`references/rf2-reconstruction/r1-source-to-native-bristle-material-20261122.json`.
