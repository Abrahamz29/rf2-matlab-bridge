# Calculated-model runtime admission

Status: 2026-12-06. `tyres/tools/runtime_calculated_model.py` supplies
calculated-data admission and preparation. MATLAB `tyreTest` uses its
semantic equivalence check when the input file differs from the pinned
R1 source.

`prepare_calculated_model(path)` consumes a complete, checksum-valid, finite
LookupV2/PatchV1 TGM. It derives the 52-float lookup rows from that file and
the nine runtime material records from its geometry, source parameters and
eleven Patch cases. It exposes:

- `lookup(gauge_pressure_pa, carcass_temperature_k, rotation_squared,
  contact_load_n=0.)`: prepared structural interpolation, strictly inside the
  stored grid. No R1-specific extrapolation policy is inferred.
- `patch_load(...)`: one bristle's patch half-load, with explicit depth,
  material index, geometry, pressure, temperature, angular velocity and force
  feedback. Pressure is absolute here; lookup pressure above is gauge.
- `material_header(index)`: all 69 binary64 material fields, keyed by byte
  offset. Indices 1–7 are tread; 0 and 8 are sidewalls.
- `brush_material_inputs(initializer_wear_scale=...)`: source-produced
  friction, thermal, wear, area, pressure and damping inputs for the existing
  prepared-contact kernels. This is material preparation, not dynamic-state
  initialization. Wear scale is a caller input and must be explicit.
- `constructor_components(initial_runtime52, initializer_wear_scale=...)`:
  source ring mass/inertias/multipliers/overrides, initial damping and surface/
  history controls. Its 26 scalar outputs match the R1 native constructor;
  nonunit/override branches have source-backed controlled arithmetic tests.
- `report()`: source/semantic hashes, topology and explicit validation limits.

The runtime layout reconstructed so far is seven profile samples, nine
materials, 72 circumferential cells, 504 bristle records and eight thermal
sectors. It is separate from the variable source-node count and QSA
`NumSections`. Producing this layout does not establish a new tyre's native
transient parity. Mirror/inlay geometry remains rejected by the source
material derivation. Both inclination bounds are derived (`-E`, `E+1`); the
existing R1 initializer's lower-bound behavior is deliberately unchanged.

`from_equivalent_r1(path, reference=PINNED_R1, **scene_options)` is a separate
full-runtime identity adapter returning `(scene, state, identity_report)`.
It requires semantic equality of every nonbinary declaration and exact decoded
Lookup/Patch bytes against the checksum-pinned verified reference. It permits
different comments, line endings, BOM and binary chunk wrapping. It invokes
the unchanged verified initializer with its real reference path, then retains
the candidate model and provenance in the returned scene. It neither forges a
file hash nor admits changed physical parameters to that runtime.

The controlled verifier is:

```powershell
python tyres/tools/verify_runtime_calculated_model.py --out tyres/output/reconstruction/runtime-calculated-admission-20261206
```

The rewritten R1 has a different file digest and identical semantic digest,
lookup rows and all material bytes. Cold 16 and warm 32 full carried states
and diagnostic rows compare bitwise. Checksummed NaNs, invalid checksums,
generic out-of-grid queries and changed physical source/payload identity are
rejected. A finite, recomputed-checksum lookup perturbation produces a changed
prepared lookup result, but cannot enter the R1 full-runtime route. This
perturbation is synthetic and is not reported as a structural solve.

Before a genuinely new calculated tyre can run the complete transient loop,
the following remain separate integration/validation tasks:

1. Integrate and validate the new source ring constructor components on a
   different finite tyre. The existing coupled constructor still explicitly
   admits unit mass/inertia multipliers only; its gate is unchanged.
2. Resolve boundary/extrapolation policy, wear scale and initial hub/ring
   rotation phase as sourced or explicit operating inputs. Radius/history are
   now resolved by the new component: radius is `MaxRadiusWithExtension`
   (original default .375 m), history rate depends on that tyre's
   `DegradationCurveParameters` and explicit initializer wear scale.
3. Validate constructor field coverage, material-region mapping, contact and
   thermal topology, sidewall behavior and scheduling on another finite tyre.
   The reusable derivations provide candidate inputs but do not replace this
   native comparison.
4. Require the structural builder's own convergence/provenance report. A
   finite checksummed file proves integrity, not a converged structural solve.

No native Sport225 parity is claimed. Its retained native-calculated output
was rejected by the nonfinite-payload guard in this audit.

Local source evidence and retained binary addresses are recorded in
`references/rf2-reconstruction/calculated-runtime-admission-20261206.md`.
The subsequent constructor component's exact equations, native addresses and
test results are in
`references/rf2-reconstruction/source-runtime-constructor-20261206.md`.
