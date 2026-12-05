# Faster fixed-pressure Patch contact integration

Checked 2026-12-05 against the repository's existing ordered whole-mesh
backend. Sources: `tyres/reconstruction/qsa_force_assembly_batched.py`,
`qsa_initial_forces.py`, `qsa_feedback.py`, `qsa_pressure.py`,
`qsa_relaxation.py`, `native_bulk_batch.py` and
`tyres/tools/native/rf2_{bulk,bulk_batch,qsa_stages}.c`.
No external model assumptions were added.

The eight-step profile
`tyres/output/reconstruction/sport225-patch-batch-profile8-20261205.txt`
showed repeated Python state validation, initial-force/normalizer traversal,
boundary work and relaxation around the already compiled bulk/links/pressure
kernels. `rf2_qsa_fast.c` now includes those existing C kernels unchanged
and evaluates the remaining ordered scalar loops in the same DLL call.
`qsa_fast_backend.py::FastQsaBackend` binds and validates static geometry,
coefficients and ordered bulk connectivity once. Every refreshed tetrahedral
rotation is returned in the ordinary immutable state, preserving complete
checkpoint history. The adaptive controller, convergence criterion, getter
policy and solver scheduling remain the established Python implementations.

The new path is optional and separate. It currently accepts fixed pressure,
current-coordinate load distribution and no intermediate stage snapshots.
It rejects the other modes. Existing running solvers, source files, DLLs and
checkpoints were not overwritten. New checkpoint ancestry must explicitly
record any backend migration.

Build:

```powershell
python -B tyres/tools/build_rf2_qsa_fast.py --compiler 'C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe' --out tyres/output/reconstruction/native/rf2_qsa_fast.dll
```

The build binds all four C source hashes, compiler identity and output hash.
Flags disable fast-math, expression contraction and vectorization; objdump
inspection found no fused multiply-add/subtract. DLL SHA256:
`53b774a8a8930e8c0278da7f49a2123e23a702a6b3cb3adb4038ae9db0eb8df9`.

`verify_sport_patch_fast.py` compares all forces, positions, velocities,
contact magnitudes, 58,560 tetra rotations, controller fields, adaptive
history and getter count at steps 2, 32, 33 and 100:

- Fresh Case0/Test0: all exact; 3.93 times faster for the measured solver
  interval (`sport225-patch-fast-verify100-20261205.json`).
- Resume from the hash-checked step-7600 checkpoint: all exact at 7602,
  7632, 7633 and 7700; 4.18 times faster
  (`sport225-patch-fast-late7600-20261205.json`).

`verify_qsa_fast_load_edges.py` additionally checks positive/negative 5000 N
X/Z patch loads, centrifugal/discrete rotation combined with selected forces
and torques, nonzero position feedback, uint32 counter wrap, rotation refresh
and ramp clipping. All six complete step comparisons are exact
(`sport225-patch-fast-load-edges-20261205.json`). These constructed-state
checks establish backend arithmetic parity; they do not supply a native
Case7–10 trajectory. The source fixture retains its documented native
controller/history ancestry. Timing depends on concurrent machine load.
