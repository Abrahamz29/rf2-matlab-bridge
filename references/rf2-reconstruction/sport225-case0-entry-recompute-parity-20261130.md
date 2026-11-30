# Sport225 case 0: grid condition and pre-integration force recomputes

Checked 2026-11-30 against the retained fresh ModMode capture
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568/`
and the pinned one-point TGM
`tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm`.
The executable/TGM identities and packet chronology are verified by
`compare_sport_case0_firststeps.py`; the corrected report is
`tyres/output/reconstruction/sport225-case0-firststeps-corrected-20261130.json`
(SHA-256 `26dd390b3f58b8fb312d1465718515d037417311f9a856b0a8b9dadeb746c2c5`).

The earlier source prediction used the virgin tTool UI condition from
`before.json`: 251325 Pa absolute (150000 Pa gauge), 298.15 K. The first
automatic structural case uses the TGM's **grid** point: `GaugePressure=234100`
Pa, `CarcassTemperature=353.15` K, `RotationSquared=0`. The native
`case0_start.bin` QSA header has `+0x48=335425` Pa absolute and
`+0x60=353.15` K, confirming the TGM point; `335425=234100+101325`.
The source settings now derive those three inputs from `TgmInput.axes`.

With the corrected point and TGM-built state, one no-refresh call to
`assemble_axisymmetric` from zero forces matches all 98 sector-0 native entry
force vectors bitwise. Its sector-1 and sector-121 force vectors are half
the native entry values. Carrying the force and contact arrays through a
**second** no-refresh call matches all **11,956/11,956** native `case0_start`
force vectors and plane magnitudes bitwise. A third call with the first-step
rotation refresh matches all **11,956/11,956** native `case0_counter0_exit`
force vectors and plane magnitudes. The non-active neighboring sectors retain
and accumulate contributions while sector 0 is overwritten each call.

The corrected four-step source replay matches the fresh native invocation at
all five captured boundaries: `case0_start`, counter-0 exit and scheduled,
and counter-3 exit and scheduled. At each boundary it matches all
**35,868/35,868** position, velocity and current-force components, all
**11,956** masses, the active previous-force fields when available, and the
captured scheduler/control values bitwise. The comparator reports `exact`.
This closes the previously reported first-step numerical force discrepancy.

The count of two pre-integration recomputes is inferred from force memory and
the source assembly's overwrite/accumulation behavior. `9a44c0` provides a
static UI getter path to `0b7280`, but this capture did not trace the exact
two callers. That question requires a caller-gated native probe only if the
call path itself matters. This result does not establish case-0 convergence,
all five structural cases, Patch records, or physical accuracy. The old
12,000-step source checkpoint was computed from the wrong condition and
initial force state; its migration is now rejected and a new run is required.
