# Sport225 Case 3: independent first full-3D source step

Observed 2026-12-04. The independent Case-2 source trajectory converged at
local step 30,000, global scheduler 98,000. From that completed checkpoint,
`capture_source_sport_case3_entry.py` prepared a fresh full-3D Case-3
structure from the pinned TGM, carrying only native-defined controls. Its
entry manifest SHA-256 is
`6132c8e4f22135d6824624d8a5c6172117b9d574750eac1fe88caf1d3d3f772a`.
`capture_source_sport_case3_firststep.py` loaded that entry with hash and
settings checks, performed one `nonaxisymmetric_step` over all 11,956 nodes,
then the global adaptive scheduler update. The source-only output is
`tyres/output/reconstruction/sport225-case3-source-firststep-20261204/`.

`compare_sport_case3_firststep.py` revalidated the complete same-invocation
native capture at
`tyres/output/reconstruction/sport225-case3-linked-firststep-20261204-run1/`
and compared its entry, integration exit and scheduled next-step packets.
It normalized the extended native 0x3d8-byte Case-3 header to the established
0x2a0-byte state comparator layout without changing the state bytes. The
ignored report is
`tyres/output/reconstruction/sport225-case3-firststep-source-comparison-20261204-v2.json`.
The source first-step output manifest SHA-256 is
`e7c8499742e17aebacbcbad29619529d5280cb81ec9ba4d788e94bff73e5d550`.
The replay and comparator script SHA-256 values are respectively
`ee8cac318690607bc44e6a404b94d41fd9d05b7c0152cf5feadd4dd852f37260`
and `5ad2a49686cc82057224cc7f35808a901d2c435b81fd69a4c7e328899f3329d2`.

At **each of the three phases**, all 11,956 force, velocity, position,
mass, plane-contact and previous-force rows match bitwise. All 54,000 decoded
double values in 144 selected bulk cells match bitwise, including tetra
rotations. Ramp, damping, all five scheduler fields and step counters agree.
The first integration exit and scheduled state both have force convergence
error `182.08090931677563 N` in native and source; both mark it incomplete.
Global scheduler advances from 98,000 to 98,001 after the step.

The preceding UI chronology is separately observed: native Case-2 success
has display 100 and 196 getter calls. Case-3 setup has display 101 and 198
getters; the two added calls still carry Test ID 2, step 29,999 and scheduler
98,000. No new Case-3 getter occurs before its first integration. The source
entry retains display 100 as the completed Case-2 value and does not model
the intervening UI tick. The exact Case-3 dynamic entry demonstrates that
this display handoff does not alter the prepared structural state at the
measured boundary.

This verifies the first full-3D Case-3 source step, not Case-3 convergence,
all 5,856 bulk cells, later rotation-refresh branches, or the complete
6×6 matrix. The selected bulk sample covers sections 0, 1 and 121.
No native dynamic state was substituted into the source step.

Reproduce from repository root:

```powershell
python -B tyres/tools/capture_source_sport_case3_firststep.py --out tyres/output/reconstruction/NEW-case3-source-firststep
python -B tyres/tools/compare_sport_case3_firststep.py --source tyres/output/reconstruction/NEW-case3-source-firststep --out tyres/output/reconstruction/NEW-case3-firststep-comparison.json
```

Sources: local pinned Sport225 TGM, native ModMode packets and local source
implementation. No external source was used.
Both CLI help commands, the source replay, comparator and Python syntax check
completed successfully.
