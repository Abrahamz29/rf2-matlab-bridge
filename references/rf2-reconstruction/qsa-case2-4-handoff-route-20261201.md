# QSA structural Cases 2–4: matched handoff route

Inspected 2026-12-01. Static source is the retained installed-ModMode
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c` and `.asm`,
whose capture and executable identity are recorded in
`references/rf2-reconstruction/modmode-runtime-capture.json` (installed PE
SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`).
This is a static control-flow reading combined with the cited native packets;
it is not a new native execution or independent Cases 2–4 solve.

## Established behavior and boundaries

| Case | Load and solver branch | Native evidence already available | Open source requirement |
| --- | --- | --- | --- |
| 2 | `Mx = 12.5 * total_mass`; axisymmetric, 1,000 integration steps per controller call | In one invocation with Cases 0–1, success at 30,000 local steps, cumulative adaptive counter 98,000; matrix entries 18 and 21 become final values | Reproduce its fresh initialization, entry force/getter state, trajectory and success from the same Case-1 source handoff |
| 3 | `Fy = 40 * total_mass`; full 3D, 100 steps per call | Separate native success at 12,400 local steps and global counter 109,400; solved-node observer gives all eight Fy/Fz matrix entries bitwise | Reproduce first full-state force/integration step and complete trajectory from the same Case-2 branch |
| 4 | `My = 12.5 * total_mass`; full 3D, 100 steps per call | Two native solved-node packets give all eight My/Mz matrix entries bitwise via the source observer | Reproduce its solve, then the six native matrix inversions and compact record from source states |

The load slots and symmetry switch are direct in `0x14099f260.c:1747` and
`:1919–2005`; `param_2 < 3` sets the axisymmetric flag. On an already
initialized case, `:256–323` performs a fixed batch and then checks
`FUN_1409a46b0`; only the success branch at `:336–567` writes the record and
matrix. The initial setup calls `FUN_1409917e0` at `0x1409a05d7`; integration
is at `0x1409a09b7`, and the progress check at `0x1409a0b17`. The structural
cases each rebuild initial geometry; the patch-only cache restore/extrapolation
branch does not apply to Cases 0–4 (`qsa-automated-transition-audit.md`).

Case 2 writes row-major `C[3,0]` and `C[3,3]` using the baseline X position
and X rotation (`0x14099f260.c:466–474`). Case 3 writes Fy row indices
7, 8, 10, 11 and derives the Fz row by sign/axis permutation (`:475–490`).
Case 4 analogously writes My/Mz indices 25, 26, 28, 29, 31, 32, 34, 35
(`:491–505`). Each successful structural perturbation also performs six
linear solves and refreshes the twelve compact inverse values (`:513–567`);
the Case-4 success then enters the post-structural path. These are storage and
reduction facts; the unknown is source-only convergence to the required node
states.

## Decisive next matched measurement

Use the *same* one-point Sport225 TGM and installed PE hash as the verified
Case-1 counter-22 run. Keep a single fresh native process/invocation sequence
through Cases 1–4, rather than combining the existing Case-2, Case-3 and
Case-4 packets from different processes. At each transition capture:

1. the preceding successful `99f260` return (test ID, local step, stored-force
   completion metric, QSA header/matrix, global adaptive history, display
   counter, and all node position/velocity/force triples);
2. the following `9917e0` setup exit **before** `99f260` assigns the new test
   index at `0x14099f260.c:2501` (select by requested test argument and
   invocation/thread, not by the still-old QSA `+0x258` field);
3. any UI getter calls between setup and first `9a3cd0` integration entry,
   including whether `9a44c0(..., recompute=1, ...)` invokes force assembly;
4. the first integration entry/exit and the first scheduled return, then
   a bounded midpoint and genuine successful return for each new case.

For Case 3, compare the **entire** 11,956-node force/position/velocity state
at the first full-state step, not only the 98 active-sector rows used by
Cases 0–2. Preserve the global adaptive history and display counter across
case boundaries. The native `99f260` controller does not prove a reset there;
the measured Case-1 source/native match through 5,000 steps required the
counter-22 display phase and two force-only UI getter calls after each
1,000-step display update. Such calls must be measured anew for Cases 2–4.

The first source/native mismatch should be localized in this order: setup
positions/mass and load slots; getter-induced stored forces; first assembled
force; first integrated position/velocity; global scheduler and display phase;
completion decision; ring observers; matrix entries; inverse and compact
serialization. A Case-4 matrix that matches when fed **native solved nodes**
does not validate the independent structural dynamics.

## Packet anchors and limits

- `sport225-case1-counter22-getter5000-source-parity-20261201.md`: matched
  source/native Case-1 trajectory through step 5,000, including forces and
  scheduler history. The later linked Case-1 convergence and remaining
  microscopic state differences are documented in
  `sport225-case1-source-success-and-native-oracle-limit-20261201.md`.
- `sport225-case2-native-entry-comparison-20261201.md`: the fresh source
  Case-2 initializer matches all native node rows and 54,000 selected bulk
  values at the same-process pre-step boundary; two old-ID getter calls and
  the display 70→71 transition were measured.
- `sport225-case2-native-firststep-comparison-20261204.md`: the first
  independent Case-2 integration matches every node force, velocity,
  position, mass and contact row bitwise at entry, exit and scheduling, plus
  all 54,000 decoded values in 144 selected bulk cells. Its residual is
  exactly 182.08096521710706 N in native and source. Later convergence is
  still open.
- `sport225-early-structural-native-result-20261130.md`: one native
  invocation through Case 2, including success gates and cumulative counter.
- `sport225-case3-fy-linked-native-result-20261130.md` and
  `sport225-case3-fy-matrix-observer-parity-20261130.md`: Case-3 native
  completion and solved-node matrix reduction from a separate run.
- `sport225-case4-my-matrix-observer-parity-20261130.md`: two separate
  Case-4 solved-node reductions; neither supplies a matched Case-2→4
  source trajectory.

## Follow-up, 2026-12-04

Case 2 now has an independent converged source trajectory from the validated
Case-1 checkpoint. Source and the new linked native branch both succeed at
30,000 local/global 98,000/display 100 with exactly equal residual. All
stored forces and active position/velocity rows match bitwise. Source
Case-0/2 observer values for C[3,0] and C[3,3] differ by 1.09e-17 and
-1.78e-18 from the captured native matrix; their source-state contribution
is not yet localized. See
`sport225-case2-source-success-and-matrix-20261204.md`.

A subsequent same-process capture now includes Case-2 matrix bytes and
Case-3 setup, first full-3D integration entry/exit and the next scheduled
entry; see `sport225-case3-linked-native-firststep-20261204.md`.
The independent source Case-3 initializer reads only a validated converged
Case-2 source checkpoint. These are the new handoff anchors for the full-3D
trajectory; the original audit above records the earlier open state.

All inputs and cited packets are local project artifacts. No external source
was used for this note.
