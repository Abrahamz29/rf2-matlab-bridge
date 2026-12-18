# Fresh-source MATLAB tyreBuild

`tyres/matlab/functions/tyreBuild.m` runs actual structural calculations from TGM construction. Its current scope is explicit:

```matlab
addpath('tyres/matlab/functions');
[result, bericht] = tyreBuild('sport225-uncalculated.tgm', ...
    struct('kind','qsa_structure'), ...
    struct('maxSteps',100,'maxSeconds',120));
```

`qsa_structure` accepts a single declared pressure, carcass temperature and squared rotation speed. Use `qsa_grid_structure` for multiple operating points. Both read the profile, materials, layer and section counts, and QSA options from the source TGM. The native structure mesh requires explicit profile nodes, at least two profile nodes and layers, and an even section count of at least four. Mirror and inlay directives require expansion before this initializer can use them. The solver computes from the source definitions and ignores any existing lookup. Explicit resume checks the exact source and its integrity-bound checkpoint. The optional second output collects diagnostics and artifact/source references.

The function invokes `tyres/tools/tyre_build_cli.py` with a JSON request. This dataclass-aware JSON boundary calls the unchanged numerical backend and serializes completed Gaussian reductions correctly. Python orchestration derives constructor controls, mass, gas volume and materials from source, freshly performs all 13 timestep-calibration trials, and initializes structural geometry. The five tests are baseline, axial force, axial torque, transverse force and transverse torque. Test order and adaptive history are serial. Each test rebuilds geometry and retains the preceding ramp/damping and global adaptive history. Cases 0–2 use axisymmetric integration with the ordered C bulk-force kernel; cases 3–4 use the full C force/relaxation backend. Native completion checks remain at 1000/100-step boundaries. An unconverged intermediate state never becomes a compliance or lookup record.

The structural output declares `runtimeReady=false` and engine `transitional_python_orchestration_c_kernels`. `structure_complete` means all five structural cases converged. Its results feed the separate Patch and lookup stages. Comparisons against native results are available for selected source constructions and operating points. Observer and display trigonometry retain the known numerical limitations of the structural pipeline.

Options are `maxSteps` (additional integration steps per call, default 100), `maxSeconds` (default 120), `pythonExecutable`, `outputDirectory`, `resumeCheckpoint`, `axisymmetricEngine` and `axisymmetricLibrary`. The axisymmetric engine defaults to `python`; opt-in `native` keeps Cases0–2 resident in the verified C adapter and preserves their 1000-step checks and display schedule. A time limit is checked between steps/blocks; source preparation/calibration is not interruptible and can exceed a short limit. Requests and results are retained in a new directory under `tyres/output/tyre-build/` by default. Each completed call retains a compressed state, controls/contact/history and a hash manifest beside the result. Resume rebuilds immutable coefficients, checks source/settings/software/runtime/native hashes and restores positions, velocities, forces, bulk rotations, contact, adaptive and display histories. It reuses the authenticated source calibration. `structuralSteps` is cumulative and `invocationSteps` counts this call. Original state files are never overwritten.

`fullStructuralEngine` additionally selects `step` (default) or `block` for Cases3–4. The block mode uses the already verified full C block with zero force getters and caps each call at the next native 100-step boundary. It retains the existing 60000-step per-test adapter ceiling. Both engines preserve the same convergence criterion and serial history. The `bericht` output names the selected engines.

```matlab
[next, bericht] = tyreBuild(result.sourceTgm, struct('kind','qsa_structure'), ...
    struct('resumeCheckpoint',result.checkpointDirectory,'maxSteps',1000));
```

Schema 2 binds the active physics sources and runtime. Exactly two older source-only manifests have explicit legacy admission; other legacy imports fail. `continue_tyre_build.py` runs one process with bounded segments and writes each checkpoint separately plus an atomic `progress.json`. A failed/interrupted segment leaves the preceding checkpoint intact. Resume tests cross a rotation-refresh boundary: 35 steps continuously and 17+18 split produced identical complete dynamic JSON and control bytes. A resumed 100-step trajectory also exactly matches the earlier fresh 100-step reference. Six corruption/provenance/counter rejection checks passed. Reports are under `tyres/output/tyre-build/resume-smoke/`. MATLAB's two-output resume smoke passed.

`migrate_tyre_build_checkpoint.py` explicitly authenticates predecessor software against commit `45bad6f` or `083a6af` (selected using `--reference-commit`) and requires unchanged physical sources/runtime/native kernels before copying state and controls byte-for-byte into a fresh manifest for the selected engines. It does not weaken ordinary resume admission. From a real Case1 checkpoint, the migrated C path and Python path produced identical complete dynamic/control bytes over 1007 steps crossing a convergence boundary, then another 1000 steps including full display expansion at counter40. Evidence: `tyres/output/tyre-build/native-dispatch-smoke/`. The actual continuation was restarted from the preserved 72001-step checkpoint after this gate; the first native 10000-step segment took 5.69 s including rebuilding and checkpoint writing. The MATLAB opt-in native two-output resume smoke also passed. All timings here are local workflow measurements, not claimed native tTool speedups.

A real Case3 100-step comparison verified the full C block against per-step continuation for all positions/velocities/forces, tetra rotations, contact, adaptive history, ramp and damping. Computation times were 7.785 s versus 0.725 s in that correctness run. The actual dispatcher also matched complete serialized dynamic/control bytes over 107 steps and a 37+70 split. Evidence: `native-dispatch-smoke/full-block-gate.json` and `tyres/output/tyre-build/full-dispatch-smoke/`. The second explicit migration copied the retained Case3 step5985 state (global97985) unchanged into `full-block-transition-20261206`; the durable job then continued with both fast engines. No intermediate state was declared converged to perform either migration.

Prerequisites are a Python interpreter with the repository's reconstruction dependencies and hash-verified `rf2_bulk.dll`, `rf2_bulk_batch.dll`, and `rf2_qsa_fast.dll` plus their build manifests in `tyres/output/reconstruction/native/`. Build them with the existing `tyres/tools/build_rf2_bulk.py`, `build_rf2_bulk_batch.py`, and `build_rf2_qsa_fast.py` tools. MATLAB is an orchestrating entry point; this version is not an all-C build MEX.

Verified on 2026-12-06: the uncalculated-input CLI smoke ran 100 fresh structural steps in 28.48 s including 23.62 s of fresh calibration. Timestep was 1.2281333718750003e-6 s. A 1000-step run took 37.88 s including calibration. At both lengths all full position/velocity/force hashes, ramp, damping, adaptive history and available completion metrics exactly matched the previously verified source-only trajectories. This is post-computation comparison, not a loaded seed. The MATLAB R2025b entry point executed four fresh steps with exact state hashes; its code analyzer and scope/option admission checks passed. These timings are local reconstruction timings, not a native tTool speedup measurement. Reports are under `tyres/output/tyre-build/dev-smoke/` and the MATLAB-generated job directory recorded in its console output.

A longer fresh run completed Case 0 at 22000 steps and then initialized Case 1 and integrated one step. Calibration plus computation took 306.61 s, excluding checkpoint serialization. The completed Case 0 ring observation, header 0–11, solved profile and completion metrics exactly match the previously verified source-only 22000-step state. Case 1 begins with fresh geometry and carries adaptive-history counter 22000, ramp 1 and damping 0.9994903308425611; after its first step the counter is 22001. See `dev-smoke/result22001.json`, its checkpoint and `verified22000_observation.json`. This proves the source-generated handoff into the next test, not completion of the remaining four tests. Current reports distinguish `computeSeconds` from `elapsedSeconds`, which also includes checkpoint writing.

Independent first-step admission checks also exercised fresh Cases 3 and 4 through the full C backend: all 11956 positions, velocities and forces remained finite with the intended 452.45002889791925 N transverse force or 141.39063403059978 Nm transverse torque. `dev-smoke/full_cases_first_step.json` records these checks. They do not replace the missing serial convergence/native comparison. `tyres/tools/verify_tyre_build_fresh.py` performs the post-computation digest comparison for bounded Case 0 results and never feeds its reference into the solver.

For reproducible native timing, use the same singleton construction and initial constructor scenario (`sport225-case0-idle-scenario-source-20261205.json`), fresh process/global adaptive history, identical calibration and structural test scope, and compare actual completion/steps. The full tTool automated suite includes Patch cases and must not be compared to this partial structural workload.

## First Patch transition

`tyres/tools/tyre_build_patch_start.py` accepts a completed five-test structural report and its verified checkpoint. It rejects an incomplete predecessor. It uses the solved Case0 profile's 196 doubles directly; Patch plane preparation accepts profile-only records, so the still-missing H9–11 volume words are not fabricated. The terminal Case4 ramp/damping and global adaptive history enter a fresh full-mesh Patch Case0/Test0. This entry handles only the first test; the separate warm successor and durable driver below use the preceding genuine terminal positions and the native previous-position cache.

The bounded first-test operation uses the unchanged C4/V7 block and two force getters at each nonconverged 100-step boundary, retains a real Patch checkpoint and can resume that test. Production admission and its structural ancestry remain distinct from the unit comparator: the latter used a genuinely source-solved profile plus explicitly declared constructor controls/zero history, and its 100-step result exactly matched the existing Fast backend for full positions, velocities, forces, tetra rotations, contact, history, completion and two getter calls. It did not pretend the declared controller was a completed Case4 predecessor. Evidence: `tyres/output/tyre-build/patch-start-smoke/report.json`.

The durable driver's `--patch-start-steps` option defaults to 100 and invokes this gate only after actual `structure_complete`. Zero disables it. A driver already running when this hook was added must finish or restart at a durable boundary to load the new code. A first Patch test, even converged, is still not the complete Patch sweep or a runtime-ready tyre.

## Completed source structure and durable Patch succession

The complete fresh structural result is retained in `tyres/output/tyre-build/recovered-complete-structure-20261206/result.json`. Cases0–4 converged at 22000, 48000, 22000, 12400 and 12400 steps (116800 total). Both the source-generated observations and compliance inverse are retained. The final state was recovered from a complete checkpoint after the old CLI failed to serialize a reduction dataclass; recovery added zero numerical steps. The new JSON boundary fixes that output failure. A subsequent whole MATLAB run reproduced the complete structural observations, residuals, matrix and digest. These are reconstructed-source results, not a general native-tTool equivalence certificate.

Actual MID Patch tests0 and1 converged in 13700 and 13400 steps. Their reports are `fresh-patch0-test0-20261206/result.json` and `fresh-patch0-test1-cont-20261206/result.json` under the same output root. Test1 resumed its own authenticated partial state and inherited Test0's genuine terminal positions. No saved native solver state or precomputed lookup was an input.

`tyres/tools/tyre_build_patch_warm.py` prepares each next test in the native 11-case, 10-test schedule. Test0 uses fresh geometry, Test1 restores the latest terminal positions, and Tests2–9 extrapolate twice the latest minus the previous genuine terminal positions. The two predecessors must match their recorded report/checkpoint hashes, case/test order, source identities, structural lineage and force-based completion metric. Adaptive history, ramp and damping remain serial; velocities and other freshly constructed state follow the existing source initializer. Cases7–10 use the verified fixed-force preparation. Every report carries the common MID/Test0 deflection spacing separately from its own nominal plane spacing.

`tyres/tools/tyre_build_patch_resident_runner.py` uses that unchanged initializer and the verified C resident workspace. Its reports additionally bind the workspace adapter, runner, binary and manifest. They keep the old source-map identities so existing C4 predecessors remain readable, while resident predecessor and resume preflight verifies the extra identity. Changing execution engines for an existing partial test is rejected. The actual source Test2 entry matched the C4 path byte-for-byte over 100 steps for every dynamic field and full control bytes (excluding only the intentionally different provenance settings hash). Evidence: `fresh-patch0-test2-resident-20261206/comparison.json`.

The durable driver is `tyres/tools/continue_tyre_build_patch.py`. It computes every test; it neither substitutes equivalence certificates for solves nor promotes unconverged partial states. Each bounded segment writes a separate report/checkpoint and atomically updates `progress.json`. A restart supplies its `previousCompletedReport` as `--previous-report` and its optional `resumeReport` as `--resume-report`, with a new output directory. The current backend stops honestly if a test reaches its 60000-step ceiling without convergence. The overall time limit bounds integration segments; validation/preparation/checkpoint writes can add time beyond that limit.

```powershell
python tyres/tools/continue_tyre_build_patch.py `
  --structural-result tyres/output/tyre-build/recovered-complete-structure-20261206/result.json `
  --tgm tyres/output/tyre-build/dev-smoke/sport225-uncalculated.tgm `
  --previous-report tyres/output/tyre-build/fresh-patch0-test1-cont-20261206/result.json `
  --resume-report tyres/output/tyre-build/fresh-patch0-test2-resident-20261206/result.json `
  --out tyres/output/tyre-build/new-patch-continuation `
  --engine resident --library tyres/output/tyrecore-calculated-20261206/rf2_native_core.dll `
  --segment-steps 10000 --segment-seconds 120 --total-seconds 7200
```

## MATLAB full-sweep entry point

```matlab
options = struct('nativeLibrary',nativeLibrary,'maxSeconds',21600);
[model,bericht] = tyreBuild(uncalculatedTgm,struct('kind','qsa_full'),options);
```

`nativeLibrary` is the DLL from the shared C builder. This mode defaults
to the resident axisymmetric engine and the full structural block engine.
It performs the five structural cases, then runs the first Patch test and
the resident warm sweep. The default total budget is six hours, including
the structural stage. It records intermediate outputs in the MATLAB job
directory. A bounded result can be continued by passing
`options.resumeFull=model.resultFile` with the same TGM and DLL.

`tyre_build_patch_observation.py` follows the completed predecessor chain
and checks its source, solver, raw checkpoint, convergence and workspace
identities. It generates each Patch R/D dataset after its ten actual tests.
When all 110 are present, the C encoder writes the calculated TGM and
round-trips the payload. This prepares a diagnostic lookup when the source has
one value on each QSA axis. A diagnostic singleton export retains
`runtimeReady=false`.

## Structural grids

`qsa_grid_structure` solves the five structural tests at every combination
of the three TGM axes. Rotation squared changes fastest, then carcass
temperature, then gauge pressure. The controller calibrates once. Each test
starts from fresh geometry and inherits the adaptive history, ramp and
damping. The first axisymmetric test enters at display counter one. The
counter carries across grid points, and the first display expansion occurs
at step 7000. Each nonterminal controller boundary includes the two force
evaluations used by the next step. MATLAB reports this schedule in
`report.structuralController`.

```matlab
options = struct('nativeLibrary',nativeLibrary,'maxSeconds',1800);
[structure,report] = tyreBuild(uncalculatedTgm, ...
    struct('kind','qsa_grid_structure'),options);
```

Each axis is specified with repeated assignments in the TGM. The measured
grid used 234100 and 245100 Pa gauge, 353.15 and 363.15 K, and 0 and
1600 rad²/s². The structural preparation cache shares fixed-temperature
geometry and topology across compatible tests. The C scheduler advances
each prepared test through its native convergence and display boundaries.
`report.structuralPreparationCache` records reuse, and
`report.structuralTiming` reports preparation, integration, observation and
checkpoint time for the invocation.
The checkpoint carries the source, library and solver identities and can
resume within a test or on a grid boundary through `options.resumeCheckpoint`.
Checkpoints produced with a different controller schedule require their
original version of the solver. With the corrected schedule, 7000 direct
steps plus 509 resumed steps returned the same state digest as 7509 direct
steps. The split preserves the first display expansion and force evaluations.
MATLAB returned identical state digests for eight direct steps and four plus
four resumed steps. A separate true-grid test also resumed immediately
after the fifth test at the first point and reproduced the next point's
first converged observation from the uninterrupted run.

A `qsa_full` request for a finite grid continues with 110 resident Patch
tests in native order. It needs at least two values on each structural axis.
To start from an existing grid solve, pass its result file as
`options.resumeFull`. The Patch session admits the structural grid once,
keeps the last two authenticated terminal deformations in memory and resets
the C workspace for each successor. The C arena retains its allocations
across the reset. Partial and terminal checkpoints are still persisted with
their original provenance. A fresh process verifies them before resuming.
`full.progress.json` links the most recent terminal and partial result and
reports the per-phase times and native workspace create/reset counts.
The Patch session reuses fresh-state templates at the three sweep
temperatures. It binds the current plane, gas and controller values for each
test. The geometry and material tables remain resident. Within a native
colour group, separate cells write separate vertices. Workers assemble those
cells in parallel and synchronize before the next group. Finite grids use
four workers by default in the non-axisymmetric structural cases and the
Patch solver. Set `options.structureWorkers` and `options.patchWorkers` to
tune each phase independently. A single worker executes the same cells in
order. Worker counts can change when continuing a checkpoint with the same
verified solver build. On Windows x64, the current regular native library
supports up to 64 workers per phase. Previous libraries report or retain
their original limits. Ultra-Fast accepts up to eight workers.
The MinGW x64 worker kernel selects AVX2 when the processor and Windows
support it. The SSE2 path remains available on older Intel and AMD systems.
The measured RTX 3060 prototype took longer than the six-worker CPU solver
once it was coupled back into the integration loop.
Patch checkpoints buffer JSON before gzip compression at level 3. The same
decoder reads both compression levels and reconstructs the original values.
Repeated mesh bindings share packed read-only coefficients and copy initial
rotation records into each test's own workspace. The reference-grid runner
can continue verified V6 checkpoints from the previous packing implementation
when the source TGM, numerical backend and native library match.
[CPU timings and parity checks](../../references/rf2-reconstruction/sport225-cpu-acceleration-20261206.md)
The final C reducer needs all 110 converged observations to write the
calculated TGM and Runtime52 table. A finite lookup reports
`lookupReady=true`. Coupled transient support is tracked by `runtimeReady`.
For a QSA-only source without a `[Realtime]` section, Runtime52 conversion
uses the native neutral size and inertia scales in memory. The exported TGM
retains its QSA-only declarations.

A four-worker, 12,300-step Patch test measured 0.788 s for checkpoint writing
and observation with the ordinary writer and 0.107 s with the native writer.
The physical state, controls and observation were identical. Continuing from
step 12,250 produced the same compressed state, control and manifest as the
uninterrupted run.
[Patch writer comparison](../../tyres/output/perf-qsa-43s-io/production/regular-v6-verified/with-without-sidecar.json)

The regular C worker team also partitions the link and pressure contributions
by target sector. Each node receives contributions in their original order,
including across the circumferential seam. A one-worker run continues to use
the serial force path. Patch parity tests cover refresh and getter boundaries,
disk resume, and SSE2 and AVX2 builds.

For `qsa_full`, `options.solveMode='fast'` uses the optional native source
mesh and calibration library. It starts with the same C integration and
checks as the default `reference` mode. Both can use the native checkpoint and
observation writer when it is available. NumPy is needed for the fast
preparation path. Source geometry or material parameters outside the native
preparation's capabilities use the ordinary preparation.

```matlab
opts = struct('nativeLibrary', nativeDll, 'solveMode', 'fast', ...
              'structureWorkers', 6, 'patchWorkers', 6);
[model, report] = tyreBuild(sourceTgm, struct('kind', 'qsa_full'), opts);
```

The frozen Sport225 baseline for this mode finished the cold MATLAB build
in 1,091.472 seconds with six workers per phase. It matched the regular
reference in the exports, the Patch endpoints and all 21 driving
programmes.
[Frozen fast baseline](../../references/rf2-reconstruction/qsa-fast-baseline-20261206.md)

For a full Windows build, set `options.physicalCores` to constrain the
solver process to the available logical processors of that many physical
cores. One logical processor per core is selected first, then SMT
siblings if a phase needs them. MATLAB's interactive process keeps its
original affinity. For six cores and twelve threads on the Ryzen 7 5800X,
use the following options with a current native library.

```matlab
opts = struct('nativeLibrary', nativeDll, 'solveMode', 'fast', ...
              'physicalCores', 6, 'structureWorkers', 12, 'patchWorkers', 12);
[model, report] = tyreBuild(sourceTgm, struct('kind', 'qsa_full'), opts);
```

The report includes the logical processor mask and both worker budgets.
The [Windows cold benchmark](../../tyres/tools/benchmark_qsa_fast.py)
accepts `--physical-cores`, `--workers` and an optional
`--structure-workers` override. It launches MATLAB and the solver with
the same affinity and reduced priority.

On a finite grid, `options.maxSteps` accepts up to 10,000,000 additional
structure steps. A new regular Fast build allows up to 1,200,000 steps per
axisymmetric structural test by default. `options.axisymmetricStepLimit`
sets an explicit limit from 60,000 to 4,800,000. A regular Fast structure
checkpoint can resume with an explicitly increased limit. For a full-mesh structural
test that reaches 60,000 steps above tolerance, Fast continues from the
current state with half the calibrated timestep. At 120,000 steps it can
continue with a quarter of that timestep through step 300,000. A Fast
structure capped by the previous 180,000-step limit can resume at the
quarter timestep. Each new
test starts with the calibrated timestep. Both retries use the original
convergence threshold and 100-step check cadence.

A regular Fast `resumeFull` can set `options.structureResumeTimeScaleFactor`
in `(0.25, 1]` for an active Fy or My test at a verified 100-step gate from
step 120,000 onwards. The factor applies from that checkpoint
through the rest of the active test. The next test starts its usual timestep
schedule. The structural report and checkpoint identity record the test,
starting step, and factor under `structuralTimeScaleOverrides`. Omit the
option on later resumes to inherit the recorded choice. The test uses the same
convergence threshold and ordinarily allows 300,000 steps. When setting the
factor, `options.structureResumeStepLimit` can extend the active test to a
multiple of 100 between 300,100 and 10,000,000 steps. The checkpoint must
precede the chosen limit. The override records that limit for the active test
and subsequent resumes of that test.

A resumed build inherits the recorded recovery policy and axis limit.
The report records `structuralRecovery` and the `structuralTimeScaleFactor`
for each full-mesh test completed during a retry. A new Fast Patch phase
uses the smallest timestep factor accepted on the completed structural
grid and records a reduced factor as `patchTimeScaleFactor`. A resumed Patch
phase uses the factor bound to its checkpoints. For a new Fast Patch phase,
`options.patchTimeScaleFactor` can set an independently tested factor in
`(0, 1]`. The checkpoint records that choice as `patchTimeScaleOverride`.
Fast allows 300,000 steps for the four fixed tangential load cases NFX,
PFX, NFZ and PFZ. The other seven cases have a limit of 180,000 steps.
Fast checkpoints record the applicable limit as `patchStepLimit` in the
checkpoint provenance. Every case uses the original convergence threshold.

An unconverged Fast Patch run can resume from its full report if its
checkpoint has steps remaining under the current limit.

The default reference mode uses 60,000 steps per case. Its axisymmetric
limit can also be raised explicitly.

For a finite grid in `reference` or `fast`, setting
`opts.patchCaseParallel = true` allows two Patch cases from the same tyre
to run concurrently. They use the regular
native integrator with the requested Patch workers divided between them.
The next case starts from the source mesh. The live predecessor must
produce the same C state and controller at the eight-step checkpoint
before any provisional result is written. Later tests are checked at
their start. A mismatch runs the affected case from the regular predecessor.
Published V6 checkpoints retain their original order and absolute adaptive
counters. With one worker, without native terminal capture, or on a grid
that exceeds the parallel state buffer, the ordinary path is used.
`report.patchCaseScheduling` shows reused tests, verification steps and
any rejected cases. The timings for individual tests can overlap. Use
`report.fullBuildSeconds` for the overall wall time.
[Verification of parallel Patch cases](../../references/rf2-reconstruction/qsa-patch-case-parallel-20261206.md)

`solveModeRequested`, `solveModeEffective` and `solveModeFallbackReason`
describe the selected workflow in the MATLAB output. A singleton or an
unavailable dependency selects `reference`. A finite PatchV1 lookup requires
at least two distinct values on each structural axis and an even section
count of at least 14. The native worker kernel uses Windows x64 SSE2 or AVX2
on supported Intel and AMD CPUs. GPU execution has no production backend.
Resume a fast build with the same solver sources and Python dependencies.

The explicit experimental option `opts.solveMode = 'ultra_fast'` uses
structural and Patch equilibrium candidates and confirms each candidate
with the regular C convergence check. The inputs come from the requested
TGM mesh, materials and loads. An unavailable candidate uses the regular
C integrator. A singleton uses the reference workflow. The report
records the effective mode, the accepted and fallback Patch tests and
the sum of the native confirmation and integration steps. With identical
R1 inputs, an earlier equilibrium experiment changed coupling term C30 by
55.88% relative to the regular controller.
[Ultra-Fast experiment and result comparison](../../references/rf2-reconstruction/qsa-ultra-fast-20261206.md)

With `ultra_fast`, `opts.patchCaseParallel = true` starts private
processes during structural preparation. They take the next independent
tangential load row in foreground order once the structure and first
Patch endpoint are authenticated. The foreground checks the target
equation and performs the usual C confirmation in the original sequence.
Specify `opts.patchPrefetchWorkers` to reserve one to four lanes from the
`opts.patchWorkers` budget. An eight-lane build with short confirmation
defaults to three background lanes. Other builds default to up to two,
with at least one lane reserved for the foreground. Late proposals use a
bounded wait or the regular solver. `report.patchCaseScheduling` records
proposal availability, waits, rejections and accepted proposals.
[Worker comparisons and critical path](../../references/rf2-reconstruction/qsa-ultra-critical-path-20261212.md)

Set `RF2_ULTRA_TIMELINE=1` before starting MATLAB to generate
`timeline/chrome-trace.json` and `timeline/critical-path.json` next
to the final build report. To use the historical CRT atan tables after
the Steam update, set `RF2_QSA_ATAN_ARCHIVE` to the verified read-only
`modmode.analysis.pe` capture.
[Captured binary and provenance](../../references/rf2-reconstruction/modmode-runtime-capture.json)

On Windows x64, Ultra-Fast can load an optional source-mass library during
structural preparation. It accumulates the same tetrahedral contributions in
the same order as the Python source constructor. If the library or the native
mesh layout is unavailable, the Python constructor is used.

`opts.shortPatchConfirmation = true` is an experimental Ultra-Fast option.
It defaults to `false`. With the optional short-test encoder, predicted
Patch cases can finish after 20 or 40 native steps when the sampled residuals
and a fresh force evaluation pass the regular force threshold. The usual
100-step confirmation remains available in the same workspace. Use
`report.shortPatchConfirmationEffective` to check availability. A completed
shortened checkpoint requires its matching encoder for re-export. Resume
with the original option and native libraries. The shorter confirmation can
change the exported values.
[Full-grid and driving comparisons](../../references/rf2-reconstruction/qsa-ultra-analytic-tangent-20261206.md)

The separate `python -m tyres.tools.run_qsa_continuation_experiment`
command times a candidate Patch build for independent validation. The
candidate uses the admitted mesh and loads, confirms every proposed
endpoint with the regular C controller, and uses regular integration
after a rejected proposal or when the sparse solver is unavailable.
The experimental report counts spent native steps and records the
requested policy. [Experimental comparison](../../references/rf2-reconstruction/qsa-patch-continuation-validation-20261206.md)

A cold MATLAB R1 comparison through the first 1,000 integration steps took
69.53 s with reference preparation and 7.09 s with native preparation. All
13 calibration trials and the position, velocity, force and adaptive-state
digests matched. A fresh MATLAB invocation continued the native-preparation
checkpoint to 2,000 cumulative steps. These timings cover a bounded initial
part of the R1 grid.

A separate cold comparison at one R1 operating point completed the three
axisymmetric cases in 83.06 s with reference preparation and 19.89 s with
native preparation. Each run took 91,000 regular C steps. The observations
matched, and the checkpoint state remained byte-identical after continuing
each one through the first 200 non-axisymmetric steps. The full tyre build
has a separate runtime budget.
[Comparison and checkpoint verification](../../references/rf2-reconstruction/qsa-native-structure-across-constructions-20261206.md)

The axisymmetric C integration reuses unchanged material and inactive-sector
values for the duration of a block. Three R1 cases with the original 91,000
steps took 11.96 s and 5.77 s in matched native trials. Position, force,
controller and observation data remained bit-identical.
[Axisymmetric integration checks](../../references/rf2-reconstruction/qsa-axis-iteration-cost-20261206.md)

The eight-point verification grid completed all 40 structural tests.
The first MID Patch test converged using those eight computed profiles
and their terminal adaptive history. For a completed native and source
TGM on the same grid, the comparison command checks both payloads and
reports every LookupV2 record, PatchV1 R/D case, and standard mass/inertia
entry.

```powershell
python tyres/tools/compare_calculated_grid_native.py --actual path/to/source-calculated.tgm --native path/to/native-calculated.tgm --out path/to/comparison.json
```

For two completed source builds, `verify_qsa_full_pair.py` verifies that the
source and grid agree, authenticates the complete Patch progression, and
regenerates both exports from each build's observations. The report lists
errors for each physical quantity and packed compliance component. An explicit
`--drive-suite` also runs the specified transient programmes on both models.
The recorded Sport225 suite contains the 21 programmes used in the original
comparison. [Sport225 comparison inputs](../../tyres/scenarios/qsa_matrix_validation/sport225_full_build_drive_comparison_21.json)

```powershell
python tyres/tools/verify_qsa_full_pair.py --reference path/to/reference/result.json --candidate path/to/candidate/result.json --library path/to/rf2_native_core.dll --out path/to/pair.json
```

The native scheduler and measured checkpoints are documented in the
[Sport225 structural grid evidence](../../references/rf2-reconstruction/sport225-grid-structure-resident-20261206.md).

The optimized structural path reproduced all five first-point observations
and their 122800 steps exactly. The combined library's C scheduling and
arena reset matched separate creation in four 100-step Patch cases. The
prepared bulk terms reduced a paired 500-step Patch median from 2.071 s to
1.951 s. [Bounded optimization measurements](../../references/rf2-reconstruction/sport225-resident-optimizations-20261206.json)

Four workers reduced the paired 300-step median from 1.274 s to 0.731 s.
An independent combined-library test reproduced four 300-step cases
bitwise, including signed tangential loads, rotations and getter calls.
Thirteen Patch initializations also matched bitwise, with a compatible
preparation-cache hit taking a median of 1.67 ms versus 5.64 s for a fresh
preparation. [Parallel solver and preparation checks](../../references/rf2-reconstruction/sport225-parallel-patch-20261206.json)

The full four-worker MATLAB build completed all 150 tests in 4,510.10 s.
It produced the same calculated TGM and Runtime52 bytes as the serial
corrected-control reference. All 110 Patch checkpoints matched numerically,
and the 84,084 exported Patch-D values matched tTool bitwise. The native run
took 2,563.26 to 2,584.51 s. [Full timing, convergence and transient check](../../references/rf2-reconstruction/sport225-parallel-full-20261206.json)
