# Sport225 case 0: first force-assembly call and possible UI force write

Inspected 2026-11-30 from retained installed-ModMode `.text` and hybrid
decompilation under `tyres/output/reconstruction/modmode-runtime/`, chiefly
`0x14099f260.c`, `0x1409a3cd0.asm/.c`, `0x1400b7280.c`,
`0x1409a44c0.asm/.c`, and `0x1407e7a50.c`. The installed executable has
SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The hybrid analysis image has a different file hash; addresses below are
normalized RVAs in the same captured code. This is static control-flow
evidence, not an observed UI call trace.

## Order at a new structural test

`99f260` calls `9917e0` when the requested structural case differs from
QSA `+0x258`. The initializer resets node current/previous forces and
velocities and rebuilds geometry, masses and prepared material state.
Structural cases 0–4 take the empty temporary-position-vector path at
`9a0524`; they do not restore the Patch continuation's cached positions.
After initialization, `99f260` returns to its caller. A later invocation
with matching case ID enters its 1,000-step axisymmetric block. This
separation permits a UI property read between initialization and the first
integration call.

At the first `9a3cd0` entry, the observed case-0 packet has step counter
`0xffffffff`, zero velocities, exact source-built positions and masses,
but nonzero current forces at 294 nodes in sectors 0, 1 and 121
(`sport225-case0-firststeps-native-parity-20261130.md`). In `9a3cd0.asm`,
the active-sector force vectors at record `+0x00/+0x08/+0x10` are copied
bitwise to `+0x98/+0xa0/+0xa8` at `9a3e35..9a3e4e` **before** any new
assembly. The function then increments QSA `+0x04` at `9a3ebb`, tests
the low five bits at `9a3ebe`, passes rotation-refresh in `R8B` at
`9a3ec2`, pressure in `XMM1` at `9a3ec6`, and QSA in `RCX` at `9a3ec9`.
Axisymmetric mode calls `0b7280` at `9a3ed1` and returns at `9a3ed6`;
`9a3edd` is the **full-mode** `0b82e0` return site. The captured installed
`.text` prologue at RVA `0x0b7280` is
`488bc4f20f114810555657415441` (14 bytes). First-step wraparound
`0xffffffff→0` makes the refresh argument true.

`0b7280` first overwrites current forces for the 98 sector-0 nodes with
centrifugal and selected-load terms. It then calls `0b9d20` for cells
adjacent to sectors 0 and 121, adds seven-slot inner links, pressure on
sectors 121 and 0, anchors, and the outer-sector-0 plane penalty. These
phases can write current-force records in sectors 0, 1 and 121 without
integrating their neighboring positions. The source counterpart is
`tyres/reconstruction/qsa_axisymmetric.py:assemble_axisymmetric`.

## Possible pre-step writer

The tTool Convergence Criteria getter `7e7a50.c` calls
`9a44c0(QSA,QSA.byte0,recalculate=1,null)`. When the recalculate flag
is set, `9a44c0.asm` computes pressure and calls the same axisymmetric
`0b7280` at `9a451d`, with `R8D=0` (no rotation refresh), returning at
`9a4522`. This recalculates **current-force memory without an integration
step**. Its write footprint is consistent with the 294 nonzero native
entry rows. The earlier idle snapshot had zero force; the new packet
establishes a write after that snapshot and before first integration.
No hook in the current packet identifies its caller, so attributing those
exact bytes to this getter remains a hypothesis. A future recorder can
distinguish getter-origin `0b7280` calls (return `9a4522`) from first-step
calls (return `9a3ed6`) in one invocation and capture pre/post current forces.

The source step currently copies prior current force into its active
previous-force slots, then assembles. The observed nonzero entry force
must be supplied or independently reproduced to match the first movement.
Even when it is supplied diagnostically, the source first assembly differs;
phase-level native capture is still required before changing coefficients.
