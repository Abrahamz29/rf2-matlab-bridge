# Bounded R1 lateral velocity and camber controls

The source-initialized R1 fixed-height runtime accepts `lateral_velocity_m_s` and `camber_deg`. Defaults remain zero. `slip_ratio` accepts signed fractional nominal slip: `-0.25` is nominal braking and `-1` is a locked wheel. The optional target-load and free-rolling modes use the reconstructed dynamic hub controller.

Positive lateral speed translates the hub toward native world +x. Positive longitudinal speed travels toward world -z. Positive camber rotates the wheel x-axis toward world +y. Camber is degrees and the helper uses `Rz(camber)*Rx(spin*t)` with `spin=-V*(1+slip_ratio)/nominal_radius_m`; step 1 has hub time zero. Hub height remains `nominal_radius_m-deflection_m`. Force outputs remain native world xyz. The public MATLAB wrapper is wired through the same helper by `tyre_test_runtime.py`.

The accepted research subset is longitudinal speed 0..50 m/s, lateral speed +/-3 m/s, camber +/-5 degrees, nominal slip -1..1. Nonzero lateral speed/camber requires positive longitudinal speed. Bounds are input admission limits, not a declaration of parity or measured accuracy throughout this domain. The pinned BFGoodrich R1 TGM, dry flat terrain and the existing 2400 Hz source runtime remain the supported scene.

## Evidence and checks

Static unit/sign evidence is preserved in [the setter reference](../../references/rf2-reconstruction/r1-prescribed-motion-setters-20261206/README.md). The source initialization rotates ring orientation, angular velocity, angular momentum and inverse inertia consistently. The exact existing zero-camber helper is retained, preserving its arithmetic and signed zeros.

`verify_r1_prescribed_motion.py` checks the unchanged zero-control path through 16 raw carried states, its final force/torque against the pre-change archive, and eight 32-step source cases: baseline, lateral +/-2 m/s, camber +/-3 degrees, nominal slip -0.25, locked wheel and a mixed case. All passed in `tyres/output/reconstruction/r1-prescribed-motion-source-20261206-v2/report.json`. These include finite-force/torque checks, orthogonality and spin-axis checks, fixed hub height, opposite lateral force signs and reversed longitudinal force under braking. Left/right force symmetry is not assumed.

`verify_tyre_test_runtime.py` with the contact C backend passed all 304 carried-state comparisons and the existing native cold16 fixture after this change. Report: `tyres/output/reconstruction/r1-source-cache-regression-20261206-v2/report.json`. All output arrays and final raw header/pool/sides digests of the four cases additionally match the pre-change archive `tyretest-bridge-parity-20261206-final`. Captured-hub cold16 remains exactly equal in physical state; source prescribed hub rounding gives at most 1.224e-11 N force difference. Existing warm native-state limitations remain unchanged.

`verify_r1_prescribed_long.py` exercises six nonzero cases for 480 steps using the contact C backend and compares the first 32 force/torque samples bitwise with the saved Python source runs.

The [native seven-case comparison](../../references/rf2-reconstruction/r1-fixed-hub-combined-aligned-20261206.json) uses the same fixed height, speed, pressure, temperature and physical scoring window, steps 2–481, in MATLAB and tTool. The cases cover baseline drive, ±2 m/s lateral speed, ±3° camber, braking and combined slip with camber. Across the seven runs, the largest differences in the mean hub forces are 0.000306 N lateral, 0.000216 N vertical and 0.000109 N longitudinal. The native CSV supplies aggregate values. The contact-resultant histories remain available as separate MATLAB outputs.

```powershell
python tyres/tools/compare_rf2_combined_cases.py --native tyres/output/tyre-benchmark-20261206/native-combined --matlab tyres/output/tyre-benchmark-20261206/matlab-combined-hub-aligned.json
```

In the three [active-control cases](../../references/rf2-reconstruction/r1-hub-controls-aligned-20261206.json)
with 2,000 N target load and/or free rolling, the maximum difference in
the mean hub normal force is 0.000142 N. The source run declares hub repair
phase zero. The native internal controlled trajectories are not part of the CSV.

## Contact-cache boundary correction

At camber +3 degrees, step 19 exposed a decoder mistake: the source wrapper expanded the active cache count to encompass initialized stored records, incorrectly turning stale storage into active records. Duplicate primitive records then triggered the deliberately strict native-capture decoder guard.

The source wrapper now preserves the actual active prefix and explicitly enables `source_stored_cache=True`. A matching stored record can be read outside that prefix; fallback searches only the true active prefix and returns its first match in permutation order. Default capture decoding still rejects ambiguous duplicate active records. `test_r1_source_cache_resolution.py` covers direct stored-index resolution, ordered fallback, no stale fallback when the active prefix is empty, and preservation of the capture guard.

The source-only option is passed by `runtime_r1_force_kernel._decode` through `capture_runtime_force_phase.decode_epoch`, `read_runtime_contacts` and `read_runtime_friction_cache`. It changes interpretation of the supplied source memory only; it neither enlarges cache allocation nor rewrites the active count. The current evidence does not justify loosening the default native snapshot guard.
