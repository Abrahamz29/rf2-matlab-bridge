# Sport225 QSA matrix: static grid-history audit

Local audit, 2026-11-30. Source: retained Ghidra decompilation
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c` of the unpacked
ModMode analysis PE (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`).
The installed packed executable is SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
This source was used to decide which state must be controlled when comparing
the fresh one-point and two-pressure Sport225 matrices. See also
`qsa-scheduler-global-reset-xrefs-20261130.md` for direct instruction xrefs.

## Proven control-flow connection

In `FUN_14099f260`, the already-initialized test executes 1000 axisymmetric or
100 full-model steps per call through `FUN_1409a3cd0`. The process-global
counter at `0x144d1bfc8` advances for every step. On every fourth step, the
function samples mean residual using `FUN_1409a44c0`; globals
`0x144d1bfb0`, `0x144d1bfb8`, and `0x144d1bfc0` store recent and reference
means, while `0x144d1bfd0` counts stagnant samples. The controlled-reload
observation in the xref note shows these values survive a TGM reload in the
same process.

These globals have a causal route into the next integration steps: sustained
stagnation caps QSA field `+0x18` (time-step ramp) at `0.75`; a sufficiently
large rising residual writes `0.5` to that field. The resumed
`FUN_1409a3cd0` steps use the resulting QSA state. A different earlier grid
point can therefore change the trajectory or termination timing of a later
point, including the last structural case from which the matrix is formed.
This is a **possible numerical effect**, not a measured explanation for the
historical Sport225 matrix discrepancy.

The later code takes baseline ring/geometry observations at test 0, computes
columns from tests 1 through 4 into QSA `+0x2b8` and related offsets, then
passes the 6×6 matrix to `FUN_140ab09e0` six times to pack twelve inverse
values. Those matrix operations read the settled structural outputs; the five
global scheduler addresses are not direct matrix operands in this function.
The historical source record does not carry its solver trajectory or these
global values.

## State that is not carried as prior geometry

For structural tests 0 through 4, the new-test path assigns `lVar6=0` before
`LAB_1409a0524`, allocates an empty temporary position vector and calls
`FUN_1409917e0` to rebuild structural state. The subsequent position
restore/extrapolation branch requires a nonempty vector and is skipped. The
cached geometry path belongs to patch continuation, not to the five structural
matrix tests. Thus no direct previous-pressure start-position reuse is shown
for these tests. Baseline values within the current point remain the offsets
for the four load tests.

## Discriminating measurement and limits

The fresh one-point repeat produced a bitwise-identical 1,760-byte compact
output despite a new PID. The prepared two-pressure run uses one prior
pressure point before the same target condition. If its target matrix changes,
compare the per-test time-step ramp, residual samples, convergence step counts,
and QSA starting state before assigning cause to scheduler history. One prior
point cannot recreate the 28 preceding points of the historical source grid.
If it does not change, that only excludes a detectable effect of this single
prior point under these controlled conditions.

Ghidra pseudocode and the direct xref search do not establish absence of
indirect writes, aliases, other persistent state or loader behavior. The static
path also does not establish physical force accuracy; that needs independent
measurements and runtime force validation.
