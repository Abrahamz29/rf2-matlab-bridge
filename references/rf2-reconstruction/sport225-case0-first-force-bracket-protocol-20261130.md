# Sport225 case 0: first force assembly bracket

Prepared 2026-11-30 from the installed ModMode executable, retained
`tyres/output/reconstruction/modmode-runtime/0x1409a3cd0.asm`, the successful
same-invocation Sport225 first-step packet, and existing read-only Frida
recorder patterns. No new native run was made for this protocol.

The first case-0 native call enters with TGM-built positions, velocities and
masses, but 294 node rows already have current force scratch. The first
integration consumes that scratch, while the subsequent source force assembly
also differs from native. The prepared
`tyres/tools/capture_rf2_sport_case0_force_bracket.py` brackets the first
axisymmetric force function `0x1400b7280` within the automated first
`0x1409a3cd0` step. Its call instruction is at RVA `0x9a3ed1` and its return
address is RVA `0x9a3ed6`; RVA `0x9a3edd` belongs to the full-mode force call
and must not be used for this case. Native code sets refresh from
`(new_step & 31) == 0` and passes pressure in XMM1. The recorder checks the
first call's refresh flag `1` and exact eight pressure-register bytes.

The fresh idle gate checks the exact EXE and one-point TGM hashes, QSA
dimensions 49×2×122, original compact lookup, stopped UI flags, step counter
`0xffffffff`, zero stable scheduler history, and zero velocity/previous-force
state. Current-force scratch is deliberately permitted at idle. After the
recorder prints `ARMED`, start `Run Automated` in that same tTool window.
It records two bounded, hash-labelled packets around **one** force call:
QSA header, scheduler globals, every 0xb0-byte node record, total mass and
profile. It checks case ID 0, axisymmetric mode, caller return address,
thread, allocation pointers, pressure, refresh, and unchanged position,
velocity, mass and previous-force fields across the call. The recorder never
presses tTool controls or writes to the process.

For a separately authorized fresh run, use a new output folder and the new
process ID:

```powershell
python -B tyres/tools/capture_rf2_sport_case0_force_bracket.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case0-first-force-bracket-<run-id> --timeout 600
```

Once both packets are captured, stop the automated tTool run. The result
establishes a same-call force boundary, not a completed QSA matrix. If the
source force still differs at the `pre`→`post` boundary, the next measurement
should isolate initial/bulk/link/pressure/anchor/plane stages and their
prepared cell inputs in that same invocation. A separate `9a44c0` UI
convergence-criteria getter can call `0b7280` with return RVA `0x9a4522`
while idle; this recorder deliberately ignores that caller. The origin of
the pre-step scratch remains to be measured.

Verification before any native run: two synthetic packet tests pass,
Python compiles, and both JavaScript files pass `node --check`. The code
signatures are checked against the loaded executable text at attach time.
