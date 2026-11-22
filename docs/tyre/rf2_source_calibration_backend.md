# Concrete source calibration backend

`tyres/tools/calibrate_source_qsa.py` connects the native13-trial schedule in
qsa_calibration to source-derived mass/link initialization, native material
extrapolation, thermal bulk records, source RingAndRim anchor and tread-plane
coefficients, full force assembly and non-axisymmetric integration. There is
no surrogate stability criterion, fitted load response or captured coefficient
substitution.

Each preparation reconstructs geometry/masses/coefficients at the trial's250K,
starts with zero force/velocity history and counter0xffffffff, and retains
carried ramp/damping/patch controls. Trial0 alone performs baseline assembly
without rotation refresh. Each trial then executes two real numerical steps,
refreshing rotations on wrapped counter0, followed by the residual reduction.
The residual is the **sum of force-vector norms**, as verified in9a44c0 assembly:
9a4621 adds toXMM3 and9a4696 movesXMM3 to the return register. The optional
maximum-force output and completion score are different quantities. The tool
records those additional diagnostics without using them for acceptance.

The supplied scenario provides explicit operating controls; its anchor/plane
coefficient placeholder fields are superseded by source reconstruction, stated
in the report. Source fractions/blend remain explicit scenario choices. The
schedule temporarily replaces pressure, temperature, rotation and plane controls
exactly as qsa_calibration specifies and restores saved controls before final
preparation. Final history is zero again and the counter is0xffffffff.

A real four-section run on R1 completed all13 trials and26 steps. It prepared
552 states14 times and produced timestep9.598828126171877e-6s. All13 candidates
were accepted: force-norm sum fell below the reused baseline1599545.441695405N,
with the last residual1599477.5395992505N. Ramp ended at0.0052. Because the
search reached its upper side without a rejected candidate, this result does
not locate a demonstrated stability boundary. Four sections change the mesh;
this is a functioning coarse numerical chain, not the210-section tyre timestep.

Report: `references/rf2-reconstruction/r1_coarse_calibration_20261122.json`.
Reproduce on one line:
`python -B tyres/tools/calibrate_source_qsa.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --settings tyres/scenarios/qsa_source_single_step.json --sections 4 --out REPORT.json`.
Use `--full-source-sections` instead of `--sections 4` for source resolution.

A full 210-section, 28,980-state run has now completed with the explicit
`tyres/scenarios/qsa_calibration_ramp1.json` scenario, which starts ramp at 1.
Its 13 trials and 26 integration steps give 7.297267927734376e-6 s. The stored
native initial-state timestep is 7.304299170703125e-6 s, a difference of about
0.0963%. This is not native calibration parity: the scenario uses transition
blend 0.5 while the native snapshot contains 0.8571428571428571, and controls
at the original native calibration entry were not captured. Do not fit the
remaining discrepancy away. The complete trial history and this limitation
are preserved in
`references/rf2-reconstruction/r1_full_calibration_ramp1_20261122.json`.

The remaining discrepancy was resolved by applying the actual reader9a6550
transition formula to the TGM pair, rather than the scenario's symmetric 0.5
blend. `qsa_calibration_native_transition.json` changes that input to
0.8571428571428571. Repeating all 13 trials at full 210-section resolution now
returns **7.304299170703125e-6 s, exactly equal to the native stored timestep**.
The full trial history is retained in
`references/rf2-reconstruction/r1_full_calibration_native_transition_20261122.json`.
This is agreement of the final calibration scalar with the native capture;
the native per-trial states were not recorded, so trajectory equality is not
claimed. No fitted correction factor was applied. The earlier differing run
is preserved to show which source input explained the discrepancy.

The targeted backend test uses actual R1 preparation, baseline force assembly
and two integration steps. It verifies zero-history reset, SUM versus MAX,
counter wrap, rotation-refresh order and ramp. Native trajectory comparison,
all unsaved-control reset details and the inverted-tetrahedron fallback remain
open; numerical errors propagate rather than manufacturing a calibration.
