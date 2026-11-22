# One connected non-axisymmetric QSA step

`tyres/reconstruction/qsa_step.py` connects the prepared force assembler and
relaxation kernel according to ModMode `0x1409a3cd0`. This is one explicit
non-axisymmetric step, not a completed material initializer, UI scheduler,
automatic test driver or validated complete tyre solver.

`StepState` carries mutable native state as immutable Python values: positions,
velocities, old forces, masses, prepared bulk groups, ramp, uint32 step counter,
damping, plane offset, patch forces and patch-width setting. `assembly_inputs`
supplies the static geometry, dimensions, prepared link/anchor/contact data and
external-load settings. Dynamic values cannot also be supplied in that mapping.

The native sequence is preserved:

1. Advance ramp by0.0002, capped at1.
2. If QSA+40 fixed-pressure flag is set, use QSA+48 unchanged. Otherwise evaluate
   current pre-integration gas volume (`9a5b20`) and pressure
   `(moles * 8.31447215 * temperature) / volume`, with moles at+50 and T at+58.
   No gauge-to-absolute conversion is inferred inside this step.
3. Copy every old force vector to the force-history input before force assembly.
4. Increment uint32 step counter. Refresh bulk rotations precisely when the new
   counter's low five bits are zero, including uint32 wraparound.
5. Run the full-sector force assembly. Its feedback can update patch loads and
   width; these values and the updated bulk rotations carry into the new state.
6. Optionally update velocity-based damping from pre-integration velocities;
   integrate using `(step_factor * time_scale) * updated_ramp` and the native
   0.1 force-history correction. Both time parameters must be supplied explicitly.
7. Sum contact magnitudes produced during force assembly and update the plane
   load controller. This uses the old-position contact result, not a fresh
   penetration evaluation after integration.

The returned `StepResult` exposes old-force history, gas pressure/volume,
effective dt, refresh decision, contact sum, all requested assembly stages and
the next `StepState`. Nonpositive gas volume and nonfinite parameters are
offline admission errors; native unguarded exceptional arithmetic is not
represented as a successful step. The assembled contact array follows normal
initialized state: inner-layer contact slots remain zero.

This function does not implement axisymmetric stepping or frame-time scheduling.
The distinct UI real-time/automated flags and iteration-count-per-frame settings
belong to the external caller. The native reset initializes QSA+8 to7e-7 seconds,
but other writers were not exhaustively excluded, so the API has no implicit
timestep default.

Evidence inspected2026-11-22: local
`tyres/output/reconstruction/modmode-runtime/0x1409a3cd0.c`, `0x1409a5b20.c`,
the force-assembly sources and reset evidence from the binary-research agent.
`qsa_air_volume.py` separately documents the inner-surface integration and
explicit rim-volume subtraction.

`python -m unittest tyres.tools.test_qsa_step` passes five tests: force-history
capture and dt, every32-step refresh and counter wrap, pre-move gas volume,
automatic damping/contact-controller ordering, and admission errors. These are
connected analytical tests. A subsequent recorded-history native comparison
of the stationary initial R1 step is documented in `rf2_native_step_validation.md`.
It agrees to8.327e-17m in position and8.909e-11m/s in velocity under its stated
native-input conditions; loaded and multi-step trajectories remain unvalidated.
