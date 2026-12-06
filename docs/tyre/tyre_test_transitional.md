# Coupled MATLAB tyreTest (transitional R1 scope)

`tyres/matlab/functions/tyreTest.m` is a callable transient test entry point.
The `native_c_r1_series` backend runs an R1 programme vector in one C call
through `rf2NativeCore.mexw64`. Pass that file as `options.nativeLibrary`.
With `options.preparedSeries`, MATLAB can reuse previously prepared static
data. Set `options.returnTrajectory=false` to return only the native summaries.
[Native series example and timings](tyre_benchmark_20261206.md#r1-mit-vollst%C3%A4ndiger-c-kontaktkraftphase)

The reference and hybrid backends launch one Python process for the programme
vector. They construct the source R1 runtime
from the TGM and carries collision, two-bristle contact, heat, wear, gas and ring
state through all requested steps. It does not read native step/capture output.
The source initializer still uses pinned binary-derived constants and helper
tables already required by `runtime_r1_engine_v4.py`.

The default `python_reference` backend uses the existing complete Python
orchestration. The explicit `hybrid_c_bristle` backend replaces prepared bristle
activation, sticking, sliding, transitions and transition-history arithmetic
with actual C calls. It does not execute the Python dispatcher to produce a
result. Remaining material preparation and coupled physics remain Python.
Detailed C dispatcher stage traces are not returned. Neither backend is a
native-only tTool replacement, a generic tyre engine or a brush-parameter fit.
`native_only` fails explicitly.

The separate `hybrid_c_primitives` backend additionally routes runtime lookup,
the four-iteration gas pressure solve, ring/body spring-damper coupling, and
ring impulse/drift to the verified C primitives. An explicit lookup factory
packs and validates the immutable table once during source initialization;
prepared Cp arrays stay resident as well. Gas queries reuse the same C table.
The engine receives explicit kernel routes; the Python ring-frame wrapper
preserves its mass-center and external-force corrections around the C
integrator. Collision, contact-load/material preparation and thermal/wear
evolution remain Python. `native.kernel_calls` records executed C phases.
The original `hybrid_c_bristle` backend retains its original physics paths.

## Calling MATLAB

```matlab
addpath('tyres/matlab/functions');
tgm = 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm';
programme = struct('steps',16,'deflection_m',.045,'slip_ratio',.25, ...
    'longitudinal_velocity_m_s',20,'gauge_pressure_pa',150000, ...
    'gas_temperature_k',298.15);
options = struct('pythonExecutable', ...
    'C:/Users/Victor/AppData/Local/Python/pythoncore-3.14-64/python.exe', ...
    'backend','hybrid_c_bristle', ...
    'nativeLibrary','tyres/output/tyretest-native-current/rf2_native_core.dll');
[r,bericht] = tyreTest(tgm,programme,options);
plot(r.result.time_s,r.result.force_N);
```

The optional second output `bericht` exposes timings, backend, tested scope,
limitations and model provenance. A one-output call retains the existing
result. Pass a vector of programme structs to run independent cases in
order in one Python process. Each case records its own setup and solver
times. The MATLAB process time covers the complete batch.

```matlab
cases = repmat(programme,1,3);
for k = 1:numel(cases)
    cases(k).lateral_velocity_m_s = 2*(k-2);
    cases(k).camber_deg = 0;
end
options.backend = 'hybrid_c_collision';
[results,berichte] = tyreTest(tgm,cases,options);
```

Configure `pyenv` or supply an existing Python executable for the external
process. A model struct containing `sourceTgm` is also accepted. For a finite
Sport225 build, `options.calculatedPolicy` selects the experimental transient
constructor and validates the calculated TGM against the build's recorded hash.
[Calculated model admission](rf2_calculated_transient_prototype.md)

Use the shared builder for a fresh manifest-verified library:

```powershell
python tyres/tools/build_rf2_native_core.py --compiler "C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe" --out tyres/output/tyretest-native-current
```

The output directory must be new. The adapter checks both the DLL digest and
the current C bristle source/header digests against `manifest.json`; stale or
changed builds fail closed. No files are edited in the source TGM.

## Admitted input and conventions

The verified R1 construction uses TGM SHA256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`
as its primary fixture. Programme fields are `steps`, `nominal_radius_m`, `deflection_m`,
`longitudinal_velocity_m_s`, `lateral_velocity_m_s`, `camber_deg`,
`slip_ratio`, `gauge_pressure_pa`,
`gas_temperature_k`, `thermal_enabled`, `wear_enabled`,
`rigid_ring_enabled`. See [prescribed controls](rf2_r1_prescribed_controls_20261206.md)
for the range, units and force validations. The fixed-height cases use a
prescribed hub speed and prescribed angular velocity.

Defaults are 16 steps, .325 m nominal radius, .045 m UI deflection, 20 m/s,
.25 nominal slip, 150000 Pa gauge, 298.15 K uniform start, with all three
physics flags enabled. Timestep is fixed at 1/2400 s. The prescribed hub height
is .325-.045=.280 m. Positive input speed gives native hub velocity
`(0,0,-20)` m/s and angular velocity `(-20*1.25/.325,0,0)` rad/s.
UI deflection and slip are not measured contact deflection or contact slip.

The optional experimental `goal_load_n` and `free_rolling` controls carry
the dynamic tTool hub state. The default `hub_rotation_counter=0` declares
the source initial repair phase. `hub_reaction` returns the post-coupling
hub forces and moments in addition to the contact resultants. Ground is the
existing dry flat two-triangle R1 scene, material IDs (0,0), flags (7,3),
surface 0, descriptor factors (1,.25,.5,.25,.75,1), and RGBA 0x63000000.
External convection temperature is 298.15 K; the ground-channel calculation
gives 298.1499938964844 K. Gauge pressure uses a 101325 Pa reference.
Thermal reference radius remains the established .375 m.

## Returned data

`result` contains time series of native xyz contact forces (N), contact torque
(Nm), active contacts, gas absolute/gauge pressure, temperature and volume,
ring position, velocity and angular velocity, maximum accumulated local wear
since initialization, and the post-step weighted carcass temperature used by
the next lookup. Forces are x lateral, y upward, +z opposite the prescribed
positive-speed travel. The x torque axis is the spin axis.

`time_s` labels post-step state. Prescribed hub input uses `hub_time_s`, one
timestep earlier. `final_state` includes the complete ring and gas dataclasses
and a header/pool/side-state digest. These are transient results, not
steady-state claims. A fitted Brush model is not produced.

`timing.setup_seconds` and `timing.solve_and_collect_seconds` exclude Python
startup and JSON transport. The solve includes diagnostic collection.
`timing.matlab_process_seconds` includes startup and transport but excludes
MATLAB startup. None is a native tTool runtime measurement. A 2400 Hz numerical
timestep is not evidence that the implementation executes in real time.

## Verification

```powershell
python tyres/tools/verify_tyre_test_runtime.py --dll tyres/output/tyretest-native-20261206/rf2_native_core.dll --out tyres/output/reconstruction/tyretest-bridge-parity-20261206-final
```

This checks every carried state and row bitwise for three cold 16-step cases
and the warm 256-step case (304 steps total), including header, pool, sides,
cache, ring and gas. The cold .045 m/.25-slip case is checked against the
retained native 16-step capture in two modes: exact physical parity with
captured exogenous hub kinematics, and bounded-error parity with independently
prescribed source hub motion. The latter is the production mode.

The old native comparator's `straight_hub_exact` flag compares dataclasses
loaded under different module identities. There are also real source/native
trigonometric differences up to 3.33e-16 in prescribed hub scalar values. With
source hub motion, 3/16 full physical states are bitwise exact; maximum force
error is 1.224e-11 N, torque error 2.902e-12 Nm, gas-pressure error 1.165e-10 Pa
and ring-position error 2.776e-17 m. Captured-hub mode remains 16/16 exact.
The verifier records both modes separately and does not inject native hub
values into the source-hub run.

MATLAB smoke command:

```powershell
& "C:/Program Files/MATLAB/R2025b/bin/matlab.exe" -batch "run('tyres/tools/smoke_tyre_test_matlab.m')"
```

The smoke runs 16 hybrid steps and compares all returned arrays and final state
to the direct runtime report. It also runs 16 primitive-backend steps, compares
both physical outputs and checks the second MATLAB output. It requires the library and parity fixture paths
shown in the script. Existing v4/native warm256 limitations remain: only 12/256
native full physical states were exact because of native contact-removal local
scratch; prior force differences were about 1.1e-9 N. C/reference bit parity
does not remove that native discrepancy or prove endurance/generic coverage.

The standalone cold .045 m/.25-slip run in
`tyres/output/reconstruction/tyretest-cold480-hybrid-20261206.json` completed
480 steps (0.2 s simulated) with 1.004 s setup and 39.122 s solve plus collection
on this workstation. It exercised 21,693 C bristle dispatches and 2,467 history
transitions. This is a functional coupled-runtime result, not a native tTool
speed comparison or a speedup claim. The 480-step native parity gate has not
been established by this report.

## Resident C primitive milestone

The primitive backend passed the same 304-step raw carried-state gate,
including all thermal/wear state and cache bytes, plus the same two native
cold16 comparison modes. Results are in
`tyres/output/reconstruction/tyretest-primitives-parity-20261206/report.json`.
Reproduce with:

```powershell
python tyres/tools/verify_tyre_test_runtime.py --dll tyres/output/tyretest-native-20261206/rf2_native_core.dll --backend hybrid_c_primitives --out tyres/output/reconstruction/tyretest-primitives-parity-20261206
```

Three additional two-step cases with thermal disabled, ring integration
disabled, and all three physics flags disabled were bitwise exact against
Python. C counters confirmed zero internal gas coefficient queries when
thermal was disabled and zero ring integrations when ring dynamics was
disabled. Their report is
`tyres/output/reconstruction/tyretest-primitives-disabled-flags-20261206.json`.
The four archived original-backend result histories and final-state digests
also match the new backend exactly.

The lookup boundary benchmark uses the actual runtime lookup interfaces,
including ctypes marshalling, but excludes initialization. Five alternating
repeats of 128 identical queries gave median 0.1171584 s for the Python boundary
and 0.001020900 s for the resident C boundary (114.76x). All 7,168 compared
scalars were bitwise equal. The gain includes moving table validation out of
each query and omitting unused diagnostic metadata; it is neither a
pure-language comparison nor a whole-solver speedup.

```powershell
python tyres/tools/benchmark_runtime_c_lookup.py --dll tyres/output/tyretest-native-20261206/rf2_native_core.dll --out tyres/output/reconstruction/tyretest-lookup-boundary-benchmark-20261206.json
```

## Prepared contact-load kernel

Select `hybrid_c_patch` with a freshly built library to use the primitive
backend plus C interpolation of each prepared patch half-load. Immutable
float32 material tables are packed once per decoded table. Each query retains
the signed depth, selected contribution lanes, float32 products, ordered
corner sums and original extrapolation limits.

The same 304 carried-state comparisons and the two native cold16 comparison
modes passed. The verification report is
`tyres/output/reconstruction/tyretest-patch-parity-20261206/report.json`.
The [480-step timing benchmark](tyre_benchmark_20261206.md) compares the
MATLAB entry points with tTool under the same prescribed R1 test settings.

## Prepared contact geometry and collision hierarchy

`hybrid_c_contact` adds [contact geometry and damping load](rf2_runtime_c_contact_geometry.md),
moving segment endpoints and refitting of the existing segment BVH to the
C phases. The angle table, slot mapping and BVH topology are validated
once per scene. Collision traversal and admission continue through the
existing runtime. The adapter exposes call counts for the new C phases.

The three cold 16-step cases and warm 256-step case matched every carried
state and reported output from Python. The captured-hub native case
matched 16 of 16 physical steps. In a separate native collision frame all
3,024 endpoint coordinates matched bit for bit, and the complete BVH
refit matched the Python refit byte for byte.

```powershell
python tyres/tools/verify_tyre_test_runtime.py --dll tyres/output/tyrecore-contact-20261206/rf2_native_core.dll --backend hybrid_c_contact --out tyres/output/tyre-benchmark-20261206/verify-contact
```

`hybrid_c_collision` also traverses the BVH and tests the triangles in C.
The C call returns ordered candidates directly to the existing admission
phase. This avoids decoding the segment endpoints and tree into Python
objects on each step. The scene keeps all seven material patch tables and
the source-derived force material values resident for each case. The C
adapter uploads at most seven tables. Both the archived source-state
comparisons and the native cold16 gate are verified by the same tool.

`hybrid_c_pool` keeps the ordered candidate stream in C through
active-pool pruning and admission. Only the resulting pool bytes and
active slots are returned to the existing coupled runtime.

`hybrid_c_thermal` additionally runs the prepared bristle heat/wear and
sector depth-transfer kernels through C. Complete 304-state and native
cold16 checks pass with this backend. The per-contact Python/C adapter
adds packing overhead, so this backend primarily exposes the C phases
for integration into a resident solver. [Heat and wear kernel](rf2_runtime_c_heat_wear.md)
