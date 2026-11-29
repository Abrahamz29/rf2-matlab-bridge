# Optional compiled full-state QSA stages

The 2026-11-29 profile starts at hash-verified R1 Fy checkpoint 124 (200 full
steps). A normal unprofiled step took 2.545 seconds. Profiling identified
14,280 bulk wrapper calls, 57,330 link calls and 28,560 pressure quads as the
largest costs. The raw profile and its hash are recorded in
`references/rf2-reconstruction/r1-fy-compiled-stages-parity.json`.

`tyres/tools/native/rf2_qsa_stages.c` implements only the existing ordered link
and pressure stages. It preserves section/profile/slot traversal, two-pass
elastic then viscous endpoint additions, four pressure triangles, and the
inner then outer pressure traversal. It changes neither topology nor material
values, forces, timestep, convergence rule, bulk rotation update or observers.
The Python implementations remain the default and reference.

Build the separate DLL with:

```powershell
python tyres/tools/build_rf2_qsa_stages.py --compiler 'C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe' --out tyres/output/reconstruction/native/rf2_qsa_stages.dll
```

The builder refuses to overwrite an existing DLL. It records compiler, source
and DLL hashes and disables fast math, FMA contraction and vectorization.
`NativeQsaStages` checks both current source and DLL hashes before loading.
Finite vectors, dimensions and mutable coefficients are checked on every call;
nonfinite results and coincident link endpoints fail explicitly.

Add this optional argument to the existing structural runner:

```text
--stage-helper tyres/output/reconstruction/native/rf2_qsa_stages.dll
```

Only full-state cases receive this backend. Old checkpoints remain compatible;
the optional exact-tested backend may be selected on resume, while source,
configuration and SSE bindings remain required. Checkpoint metadata records the
stage DLL hash and final reports include its full build manifest. No accelerated
Auto batch has been run; checkpoint 124 remains untouched.

Validation: 20 targeted tests passed, including 64 randomized complete small
steps, transition/bypass/damping cases, refresh steps, invalid inputs, source
hash rejection and checkpoint routing. Three actual R1 one-step comparisons
(two normal, one rotation refresh) returned identical complete StepResults.
All dynamic arrays and assembly snapshots additionally matched float64 bits.

The controlled warm comparison measured 1.863 seconds reference versus 1.406
seconds accelerated (about 25% less). Rotation refresh measured 5.895 versus
4.822 seconds (about 18% less). The first comparison measured 2.850 versus
1.217 seconds, but the reference populated a shared bulk cache first: this is
**not** a controlled cold/cold speedup claim. Full records, hashes and cache
qualifiers are preserved in the report. These are short benchmarks, not evidence
of convergence or native multiframe parity.
