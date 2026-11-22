# Optional compiled bulk-force kernel

`tyres/tools/native/rf2_bulk.c` translates the already reconstructed ordered
998380/998880/998e90 force evaluation. Geometry/material initialization,
polar rotation refresh, inversion repair, assembly traversal and solver controls
remain in Python. It does not introduce a different finite-element formulation.

Build with `tyres/tools/build_rf2_bulk.py --compiler path/to/gcc.exe --out path/to/new.dll`.
The tested compiler is the existing Octave MinGW GCC. Flags include
`-fno-fast-math -ffp-contract=off -fno-tree-vectorize -msse2 -mno-avx`.
The disassembly check scans the exported routine only, not every helper; compiler flags enforce contraction/reassociation restrictions across the translation unit.
Compiler/source/DLL hashes are recorded beside the DLL; loader verifies the
recorded binary hash and the current shipped C-source hash, rejecting stale builds before loading. Source reference is `qsa_bulk.py` and its retained native
998380/998880/998e90 evidence, not a generic matrix library.

`NativeHexForce` exposes the same hex-force call as Python. It caches packed
immutable reference coordinates and frozen rotation/gradient/material records
in a bounded LRU with strong references; mutable containers are repacked.
Position/current-force vectors remain validated per call. Nonfinite output
raises explicitly. Cache lifetime and ctypes buffers belong to each instance;
no target-process execution is involved.

Validation:100randomdeformedhexes atthree thermal scales (300cases) match exactly,
including nonzero initialforces and refreshed rotations. Whole smallmesh steps
with/without rotation refresh match exactly. Two fullR1 steps match the complete
Python result exactly: all28,980positions/velocities/forces, history, contact,
bulk records and controls. Direct native captured-step comparison retains
identical errors: maximum8.3267e-17m,8.9084e-11m/s; the already documented native
trig differences are unchanged.

R1 concurrent-run timings: rotation-refresh step11.916s→7.207s; ordinary step
8.680s→2.807s. Reports:
`references/rf2-reconstruction/r1-native-bulk-kernel-parity.json` and
`r1-native-step-compiled-bulk-comparison.json`. These are measured step timings,
not promises for a complete structural solve.

Structural CLI opt-in: `--bulk-helper tyres/output/reconstruction/native/rf2_bulk.dll`.
Exact-tested backend selection may change on checkpoint resume while source,
settings and SSE identity remain bound. Checkpoints record bulk DLL hash and the
final report includes build provenance. Current running processes are not
modified; the option applies only to newly launched bounded continuations.
