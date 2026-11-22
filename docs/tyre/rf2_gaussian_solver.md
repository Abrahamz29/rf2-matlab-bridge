# Native Gaussian row solver

`tyres/reconstruction/gaussian_solver.py` reconstructs ModMode
`FUN_140ab09e0`; it accepts an n by n+1 augmented matrix, including the
six-dimensional systems used by the tyre reconstruction. This is a linear
solver primitive, not a complete structural solver or a physical validation.

Local evidence is in `tyres/output/reconstruction/modmode-runtime/`:
`0x140ab09e0.c`, `0x140ab09e0.asm`, and helpers `0x1400e13d0.c`
(swap), `0x1400e14c0.c` (scale), `0x1400e15d0.c` (add scaled row).
These are local binary-analysis artifacts, inspected on 2026-11-22.

At pivot k the native routine selects the earliest row with maximum absolute
column-k entry. It swaps columns k through n inclusive, scales only k+1
through n by the reciprocal pivot, then updates the same tail of each lower
row with `pivot_row * -lower_pivot + lower_row`. The diagonal and already
eliminated columns retain their original/stale values. Back substitution visits
rows descending and columns ascending, storing each RHS subtraction separately.
There is no tolerance: an exactly zero pivot returns -1. Success returns zero.

The Python API copies input and returns the solution, mutated matrix, pivot
choices and status. Shape and finite-input rejection are explicit offline
guards absent from the native pointer API. Binary64 multiply and add are
separate operations; no matrix inverse, FMA, or summation rearrangement is used.
Native exception flags, NaN payload propagation and processor denormal modes
are outside the reference implementation's contract.

Validation: `python -m unittest tyres.tools.test_gaussian_solver` passes six
tests covering an asymmetric six-dimensional system with known solution,
pivoting/ties, partial row swaps, exact singularity, very small nonzero pivot,
sequential cancellation, empty input and wrapper guards. This verifies the
transcribed arithmetic against analytical cases and static code, not a live
instrumented comparison with the executable.
