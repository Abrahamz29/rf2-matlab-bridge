# Sport225 case 0: exact first bulk traversal (static)

The historical ~122 N entry-force difference below came from a source replay
at the virgin UI condition. It is closed by the TGM-grid replay and two
pre-integration recomputes; see
`sport225-case0-entry-recompute-parity-20261130.md`. The traversal count and
static call order remain applicable.

Inspected 2026-11-30 from retained local ModMode decompilation:
`tyres/output/reconstruction/modmode-runtime/0x1400b7280.c`,
`0x1400b9d20.c`, `0x140998610.c`, and `0x140998380.c`.
This is static control-flow evidence; no new native force observation was made.

At `0b7280`, the current-force overwrite across sector 0 completes before the
single call to `0b9d20(param_1,param_3)`. At `0b9d20`, the outer index begins
at zero and advances by `sections-1`. For the captured 122-section Sport225
case, it visits sectors **0 then 121** and stops. For each sector it visits
the one layer boundary (`layers-1 = 1`) and profile spans 0 through 47
(`profiles-1 = 48`). That is **96 prepared hexahedral cells**. The cell address
is `QSA.bulk_base + (((layers-1)*sector + layer)*(profiles-1) + profile)*0xbf8`.
For each cell, `998610` visits all ten tetrahedra and refreshes rotations
only if `param_3 != 0`; then `998380` visits the same ten tetrahedra and
accumulates forces. Thus a refreshed first call executes 960 rotation updates
and 960 tetrahedral force evaluations. A non-refresh call still evaluates all
960 tetrahedral forces. This matches the broad traversal in
`tyres/reconstruction/qsa_axisymmetric.py:assemble_axisymmetric`.

The `after_bulk` probe proposed in
`sport225-case0-first-force-phases-protocol-20261130.md` therefore contains
the sector-0 overwrite plus precisely these 96 cell force evaluations. It
does **not** include the subsequent seven-slot links, pressure, anchors or
plane penalty. The existing ~122 N node-0 entry-force difference precedes
this call, so it cannot be attributed to bulk evaluation. A separate
native/source force difference after assembly remains unlocalized without
same-call phase snapshots. Prepared cell parity has been observed only for
cells 0, 24 and 5832; it does not prove all 96 force inputs or the force
kernel equivalent.
