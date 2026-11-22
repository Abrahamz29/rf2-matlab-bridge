# First-bristle native replay

`runtime_first_bristle.replay_first_bristle` composes geometry, patch lookup, projected velocity/normal damping, fixed-point terrain interpolation, WLF/log speed, initial adhesion history, pressure correction, coefficient mixing and the existing state dispatcher. It requires the complete captured packed-state byte for the whole-contact gate; first-bristle state alone cannot establish that gate. Thermal updates are omitted because first-bristle friction curves were frozen before the thermal prephase; this does not permit extending the same shortcut to bristle1.

`compare_native_first_bristle.py` reconstructs springs, normal damping, adhesion, rates, curves and pressure coefficients from the TGM. It uses source-validated updated lookup52 and the pre-step momentum/inertia update, captured terrain/cache state, and the actual CPU RSQRTSS helper. The timestep is read from the verified controller SingleTimestep field; no assumed nominal rate or TimeMult scaling is used.

The R1 `r1-native-bristle0-before/after-20261122` pair reproduces28 retained first bristles exactly in persistent state code, all three anchor coordinates, both saved tangent velocities and float32 microhistory. Branches are23 sticking,3 stick-to-slide and2 continuing slide. Full trace is hash-linked by `references/rf2-reconstruction/r1-native-first-bristle-comparison.json`.

This pair does not validate activation, slide-to-stick, contact removal or second-bristle thermal evolution. Other rows remain explicitly skipped or unsupported:15 negative new loads,11 whole-contact gates,3 missing/unresolved post associations,1 nonpositive established load. Native force vectors are stack temporaries and were not directly captured; exact persistent outputs do not constitute complete force-trajectory validation.

Verification: `python -m unittest tyres.tools.test_runtime_first_bristle` plus the recorded native replay. The synthetic tests cover a complete sticking chain, invalid timestep and a first-inactive/second-active packed-state gate case.
