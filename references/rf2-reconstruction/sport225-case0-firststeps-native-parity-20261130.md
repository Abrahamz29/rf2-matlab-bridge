# Sport225 case-0 first steps: native/source comparison

**Superseded source comparison:** the divergence reported below used virgin UI
pressure/temperature and omitted two pre-integration force recomputes. The
native packet remains valid. A corrected TGM-grid replay matches all five
captured boundaries bitwise; see
`sport225-case0-entry-recompute-parity-20261130.md`.

Measured 2026-11-30 in a fresh ModMode `+tTool +multiple +trace=2` process
(ephemeral PID 46568), using the installed one-point `pTool/sp1.tgm` and the
single combined read-only recorder. The exact executable and TGM identities
are checked by the recorder and comparator. The retained, ignored packet folder
is `tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568`;
its `manifest.json` SHA-256 is
`4be7da5df79058c0d398dd3653ed5525a98c2e7652dfef359bcbc621aa3a530a`.
The comparator report is
`tyres/output/reconstruction/sport225-case0-firststeps-parity-20261130-pid46568.json`,
SHA-256 `d061d7553ddd3e1666c8c8eb126c6dbd8a27fd55796522b92b02e1caa5241d49`.
All five case-0 phase packets, the three successful early structural cases,
case-5 scheduler boundaries and successful case-5 packet passed the combined
capture's identity, chronology, length and hash checks. The UI automatic run
was stopped after capture.

## First divergence

At entry to the **first** `9a3cd0` call for structural case 0, all 35,868
position and velocity components and all 11,956 masses match the TGM-built
source start bitwise. The source starts with zero current forces, matching the
recorder's earlier idle snapshot. The native call-entry current-force vector
has 294 nonzero rows in sectors 0, 1 and 121; 882 of 35,868 components differ
from the source. The first native row is
`(-102.03849480191118, 112.8167531636596, 3.9454288721212265)` N,
versus source `(0,0,0)` N. The capture does not identify which UI/frame
operation populated these forces between idle snapshot and first integration.
They must not be described as TGM geometry or a completed QSA result.

The native first integration copies all 98 active sector-0 current-force rows
to the `+0x98` previous-force slots, bitwise. Its new sector-0 current forces
remain bitwise equal to the entry forces across all 98 rows; 196 neighboring
force rows change. Inserting the **native** entry and exit forces, masses,
initial zero velocities, native timestep and damping into the recovered
relaxation expression reproduces all 294 active exit velocities **and** all
294 active exit positions bitwise. Thus the pre-entry current-force scratch
is read by the integrator and contributes directly to the first displacement.
This is a diagnostic calculation with native forces as inputs, not a
TGM-only force prediction.

The independent source assembly remains different even if its first-step
previous forces are replaced diagnostically with the native call-entry
forces: for node 0, source assembled `Fx=+20.323985970003307` N while native
exit `Fx=-102.03849480191118` N. With this diagnostic seed, source velocity
and position still differ. The present packet therefore establishes both an
initial-force state mismatch and an assembly-output mismatch. It does not
isolate a material coefficient, bulk cell, link, pressure or anchor error.

At counter 0 exit, the unseeded source/native maximum differences are
`2.0555156177159972e-7` m in position, `0.16736908749101612` m/s in
velocity and `1153.7602816134388` N in current force. The scheduler counters,
ramp and plane offset agree through counter 3; damping first differs at
counter 3. The first sampled mean is `20.623018880483084` N from the source
and `26.429043181345065` N natively. Neither the case-0 equilibrium profile
nor the generated matrix is established by these four steps.

## Next native discriminator

For a future separately authorized fresh run, use one recorder on the same
case-0 invocation and selected caller thread. Bracket the **first**
`0b7280(QSA, pressure, refresh)` call made at `9a3ed1` with full state packets
immediately before and after. Retain the QSA header, scheduler globals,
state/profile pointers, current and previous force vectors, positions,
velocities, masses, bulk records and the exact pressure/refresh arguments.
The pre-call packet distinguishes incoming UI scratch from the assembler's
output; the post-call packet can be compared with the pure source assembler
before relaxation. If still divergent, add one bounded same-invocation packet
after each assembly phase (initial, bulk, links, pressure, anchors, plane) to
locate the first differing force. Gate all packets by executable/TGM hashes,
case ID, mode, call site, thread, step counter and stable allocation pointers.

The existing comparator originally compared in-memory native tuples directly
with their JSON-serialized arrays; it now normalizes that representation before
checking the saved observation and manifest. No native data or source solver
arithmetic was modified for this comparison. Sources: the local combined
packets, `0x1409a3cd0.asm` and `0x1409917e0.c`, the TGM fixture, and the
reconstruction's axisymmetric assembly and relaxation code.
