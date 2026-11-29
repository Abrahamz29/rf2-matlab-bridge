# One-invocation persistent runtime observations

2026-11-29. Input: `tyres/output/reconstruction/r1-native-linked-phases-20261129`.
All14 raw barriers were freshly decoded and checked against manifest hashes,
source/TGM identity, thread/runtime identity, exact named ranges and ordering.
Offline tool: `tyres/tools/analyze_native_linked_phases.py`; detailed report:
`tyres/output/reconstruction/r1-native-linked-analysis-20261129.json`.
Compact manifest/raw hashes and phase counts:
`references/rf2-reconstruction/r1-native-linked-phase-capture.json`.
No new process attachment or raw-file changes occurred during this analysis.

The observed sequence is caller, collision, one sector, contacts, gas,
coupling, frame, caller return. Between-phase bytes agree exactly wherever no
intervening caller preparation is expected. Selected changes:

| Phase | Observed persistent change |
| --- | --- |
| Caller preparation | Prior forceX/torqueX reset to zero; carcass temperature12d0 changes by3.29e-10K |
| Collision | No change in captured persistent ring/sector/gas ranges |
| Sector3 | Gas temperature12c0 +3.67e-10K; sector50 changes; sector58 resets to zero |
| Contacts | No change in captured ring force/torque/sector/gas ranges |
| Gas | Volume12b0 -2.3713e-13m³; temperature12c0 +1.1662e-9K; pressure12c8 +3.7505e-6Pa |
| Coupling | ForceX becomes -3.63718e-6N; torqueX becomes 4.09119e-4Nm; all eight sector58 receive approximately6.38923e-13J |
| Frame | Position, velocityX, rotation, momentumX, omegaX, inverse inertia and rotation counter change |

Mass and sector first moments remain unchanged throughout. Identical captured
bytes in collision/contact phases do not prove absent contact-pool changes:
that pool is outside this bounded recorder. Coupling's equal energy increments
are consistent with the implemented eight-sector addition; subtraction of
stored doubles naturally gives slightly different last bits across sectors.

`runtime_ring_frame` reproduces41/41 captured outputs exactly when supplied
controller dt1/2400s and external acceleration(0,0,0). This is **conditional
consistency**, not independent validation of those inputs: this linked recorder
did not observe actual dt or argument7. The earlier separately gated frame
capture did capture them and validated its own invocation independently.

The coupling module cannot be independently replayed from these bytes: external
body state/pointer,12lookup coefficients, stiffness/damping multipliers and
prior damping power are absent. Similarly the gas module requires Cp/volume
tables, gas quantity/heat-ratio inputs and incoming rotation epoch not all
included here. No values were inferred from expected outputs to fill these
missing inputs. This capture establishes connected phase order and persistent
effects, not complete numerical parity of the whole runtime step.
