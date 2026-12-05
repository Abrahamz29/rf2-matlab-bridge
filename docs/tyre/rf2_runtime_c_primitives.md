# C runtime primitives

Implemented 2026-12-05 in `tyres/tools/native/rf2_runtime_core.h/.c`.
These are standalone allocation-free arithmetic primitives, not a complete
`tyreTest` implementation and not a new physics model.

The public C API provides prepared Runtime52 interpolation (float32 arithmetic),
separate volume-coefficient interpolation (float64 arithmetic), rigid-ring
impulse/drift, ring-to-body force coupling and the four-iteration gas pressure
update. A lookup can request only its four volume coefficients to avoid computing
52 unused values during each gas correction. Immutable tables are validated once
with `rf2_rt_lookup_validate`; the caller owns and retains their memory. Query
checks do not rescan the entire table. Outputs must not alias immutable tables.

The ring and gas primitives preserve the ordered Python equations and mixed
precision. General-angle `sin/cos/acos` and fallback `pow` use the host C runtime;
cross-compiler/CRT or unrestricted native bit parity is not claimed. The build
must disable fast math, FMA contraction and reassociation. The verifier uses the
existing MinGW compiler, rejects warnings and checks disassembly for FMA.

Reproduce with a new output directory:

```powershell
python -B tyres/tools/verify_rf2_runtime_core.py --compiler 'C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe' --out tyres/output/reconstruction/runtime-c-primitives-v3-20261205
```

Verification uses the real R1 Runtime52 table, 60 grid points, 64 interior
queries and two clamped queries, plus a singleton grid and input-rejection
checks. All 7,056 table/volume scalars match Python bitwise. Native-hash-checked
impulse and drift phase captures plus 256 independently carried integration
steps match 9,030 scalars; the captured phases also match native. Real R1
coupling inputs yield 72 Python-identical scalars. The native gas fixture yields
four Python-identical gas fields and zero error in the three compared native
fields. Null-body and disabled-thermal no-op branches are checked. The verifier
records compiler/source/binary hashes in `report.json`.

Native captures in these checks are declared primitive input fixtures, not a
source-only end-to-end solver. Collision/contact admission, brush force/friction,
sector/contact heat and wear, scene initialization and caller mass-center/frame
corrections remain outside this C module. No runtime speed claim or full
`tyreBuild` to `tyreTest` parity follows from these isolated checks.

Local source/evidence references:
- `tyres/reconstruction/lookup_runtime.py`
- `tyres/reconstruction/runtime_rigid_ring.py`
- `tyres/reconstruction/runtime_ring_coupling.py`
- `tyres/reconstruction/runtime_gas_pressure.py`
- `references/rf2-reconstruction/runtime-rigid-integration.md`
- `references/rf2-reconstruction/runtime-ring-coupling.md`
- `references/rf2-reconstruction/runtime-gas-pressure.md`

## Prepared bristle dispatch

`rf2_runtime_bristle.h/.c` adds all six prepared dispatcher outcomes: new
activation, sticking, stick-to-slide, continuing slide, slide-to-stick and
nonpositive-load state clearing. A separate transition primitive computes
micro-deformation history with the native float32 store. Kinetic evaluation
executes hardware RSQRTSS on the current CPU; it does not replace it with an
exact reciprocal square root. The current MXCSR environment is caller-owned.

The dispatcher accepts prepared geometry, tangential springs/dampers,
normal/effective loads and static/kinetic coefficients. For a state transition,
the caller supplies the corresponding `rf2_bristle_load_update` produced from
that branch's material parameters and incoming history. Unused activation and
transition pointers may be null. Missing required transition data is rejected.
No branch invents a material coefficient, contact admission or thermal state.

```powershell
python -B tyres/tools/verify_rf2_runtime_bristle.py --compiler 'C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe' --out tyres/output/reconstruction/runtime-c-bristle-v2-20261205
```

Verification covers all branches with a carried state sequence and 512 seeded
cases, plus 256 separate history-transition cases. A retained real R1 replay
compares C-produced results with Python and then passes those C results into
the existing replay. All 29 retained first-bristle states, anchors, velocity
histories and stored micro-histories agree with the native after-snapshot.
The real fixture exercises sticking, stick-to-slide, sliding and state clearing;
activation and slide-to-stick have synthetic parity coverage in this verifier.
A synthetic two-bristle composition also confirms that replacing both
dispatches preserves the existing ordered thermal caller's result.

This module does not yet port upstream geometry/load/friction preparation,
initial history, collision/removal, or pre/post thermal/wear updates. Therefore
it must not be presented as a complete native two-bristle tyre solver. Exact
force/torque comparisons here are C-to-Python; retained native validation uses
persistent state, anchors and histories because native forces were temporaries.
Sources are the existing `runtime_bristle_activation.py`,
`runtime_bristle_trial.py`, `runtime_bristle_sliding.py` and
`runtime_bristle_dispatch.py` under `tyres/reconstruction`.
