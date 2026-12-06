# Finite calculated-tyre transient prototype

Status: 2026-12-06. `tyres/tools/runtime_calculated_transient.py` constructs a
complete coupled scene and carried state directly from a candidate finite TGM.
It does not call the pinned R1 initializer, substitute the R1 model or change
the existing public R1 admission gate. It is an experimental constructor for
the existing bounded source-reconstructed runtime, not a generic native-parity
claim or a completed native-only implementation.

MATLAB accepts the same experimental policy through `tyreTest`. A completed
finite `tyreBuild` artifact supplies `calculatedTgm` and its checked file
hash. The example uses explicit limits for the Cp curve:

```matlab
limit = double(realmax('single'));
policy = struct('cp_boundary_policy',[1,-limit,1,limit], ...
    'initializer_wear_scale',1,'rotation_counter',0);
options = struct('nativeLibrary',nativeLibrary,'calculatedPolicy',policy);
[result,report] = tyreTest(calculatedModel,programme,options);
```

Set programme pressure, initial temperature, rim speed and nominal radius
for the candidate grid. With the C backend, dynamics use the bounded C
lookup and the checked Python gas correction. Each gas pressure probe
also uses the bounded C lookup. `calculatedPolicy` enables the experiment
for either a finite TGM path or a completed calculated build artifact.
When a MATLAB call passes several programmes, the Python process prepares
the finite TGM lookup and PatchV1 material bank once. Each case builds a fresh
dynamic state and verifies the TGM checksum before using those tables.

```python
from runtime_calculated_transient import (
    InitializationPolicy, R1OperatingPoint, from_calculated_tgm,
    prescribed_hub_motion, advance,
)

point = R1OperatingPoint(
    nominal_radius_m=0.325, deflection_m=0.045,
    longitudinal_velocity_m_s=20.0, slip_ratio=0.25,
    gauge_pressure_pa=150000.0, gas_temperature_k=298.15,
)
policy = InitializationPolicy(
    cp_boundary_policy=(1.0, -3.4028234663852886e38,
                        1.0, 3.4028234663852886e38),
    initializer_wear_scale=1.0,
    rotation_counter=0,
)
scene, state, report = from_calculated_tgm(
    candidate_path, scenario=point, policy=policy,
)
hub = prescribed_hub_motion(scene, state.step + 1, scene.force.dt)
state, row = advance(scene, state, hub, scene.force.dt)
```

The operating-point type is reused as a bounded input container. Set the
candidate's nominal radius, motion, pressure and uniform initial temperature
explicitly. Its legacy thermal-radius/history defaults are replaced by
candidate source-derived values. The Cp boundary tuple is an explicit caller
policy; the example supplies linear extrapolation with float32 limits, not
an independently inferred policy for an arbitrary tyre.

Preparation includes the candidate lookup, all nine materials, 504 contact
states, 72-cell sidewalls, eight thermal sectors, gas/Cp, empty friction cache,
collision tree, ring mass/inertias/damping, prescribed hub state and warm-start
degradation history. Wear scale reaches both history and the force-phase wear
tables. Candidate provenance remains attached to the force scene and report.

`lookup_factory=None` optionally accepts a prepared lookup backend factory.
It receives `prepared.lookup_document`; its returned callable must accept the
three-value query. A finite/in-grid wrapper remains active around that callable.
The default is the source Python query. No structural extrapolation is
admitted, including later gas Newton probes outside the stored axes.

The prototype requires complete finite/checksummed LookupV2/PatchV1 data,
source-calculated ring metadata and source fields accepted by the shared
material constructors. Unsupported mirror/inlay expansion remains rejected.
It currently admits 2400 Hz, dry surface/material zero, flat ground at Y=0,
the existing prescribed-motion limits, and the reconstructed 72×7 contact
layout. The external sector temperature remains 298.15 K and terrain RGBA
remains 0x63000000. Other surface tables or environment controls are not
silently treated as implemented.

WLF uses candidate source/default construction; a zero denominator or
nonfinite shift raises in the contact kernel. Cp controls must be finite and
exactly float32; nonpositive extrapolated Cp is rejected at evaluation time.
Source friction fallback coefficients without independent initializer inputs
are rejected by the existing source resolver. Arithmetic guards remain active
through the runtime.

There is a deliberate distinction in patch boundary policy. The source
constructor gives `(-InclinationExtrapolation, E+1)`, normally `(-1,2)`.
The existing sparse R1 implementation leaves its lower bound zero. New-model
default uses the source value. Exact R1 regression therefore explicitly passes
`patch_fraction_bounds=(0.,2.)`; that is reported as a caller experiment and
never presented as the native source default. All other state bytes compare
without normalization or tolerance. The header is the shared engine's sparse
consumed layout, not a complete native object image.

Verification:

```powershell
python tyres/tools/verify_runtime_calculated_transient.py --out tyres/output/reconstruction/runtime-calculated-transient-final-20261206
```

The final report establishes:

- Complete initial state and carried state/row bit equality for three cold
  16-step R1 cases and the warm 256-step case: 304 total carried steps.
- A finite synthetic fixture changes every lookup record's stiffness lane 12
  by 1.015, mass/inertia multipliers to `(1.03,1.02,0.99,1.01)`, maximum radius
  to .41 and degradation parameters to `(344.15,6000)`. It runs 32 finite steps
  with different forces at all 32, candidate provenance and source bounds.
- The original public R1 constructor still rejects that changed candidate.
  Out-of-grid queries and invalid Cp policies are rejected.
- The optional factory route preserves initial and one-step state/row bits;
  factory out-of-grid, unsupported surface and negative extrapolated Cp tests
  are rejected.
- The explicitly changed fixture produces identical carried state digests
  and transient output for 32 steps with the Python, C pool and C friction
  backends. MATLAB accepted the path and the same artifact with its checked
  hash, and rejected a different recorded hash.

The eight-point Sport225 workflow also produced a finite TGM in 40 structure
and 110 patch tests. MATLAB ran three 64-step programmes against the produced
artifact and checked its source hash. The Python and C backends reproduced the
carried state hashes, forces and moments bitwise. An additional comparison
fed the actual tTool-exported TGM into the same reconstructed runtime.
Three separate 64-step programmes also ran in the native rFactor 2 transient
solver after reloading the same finished TGM. The largest component difference
in the mean hub reactions was 0.000147 N for force and 0.000059 Nm for torque.
[Direct native Sport225 comparison](../../references/rf2-reconstruction/sport225-native-transient-20261206.json)

Source dependencies and evidence are recorded in
`references/rf2-reconstruction/calculated-transient-prototype-20261206.md`.
