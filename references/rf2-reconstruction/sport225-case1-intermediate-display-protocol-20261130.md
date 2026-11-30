# Sport225 Case-1 intermediate display boundary protocol (2026-11-30)

## Question

The independent source and native Case-1 states agree through completed step
1001 but diverge by completed step 5000. Static controller code at retained
`tyres/output/reconstruction/modmode-runtime/0x1407dc350.c:379-384` increments
the display counter at `controller+0x169c` and calls `0x1409a4850` on every
eighth axisymmetric display update. A one-count Case-0-to-Case-1 offset would
move the first display expansion from source step 5000 to native step 4000.

## Bounded native capture

Arm `tyres/tools/capture_rf2_sport_case1_intermediate.py` only on a fresh idle
tTool process loaded with the exact Sport225 one-point `sp1.tgm`. The tool
checks the installed executable/TGM digests, idle geometry, QSA allocation,
structural condition and selected function prologues before emitting `ARMED`.
Only then start one automated run through the tTool UI. The recorder does not
start, stop or alter the solver. It detaches before local Case-1 integration
4001, after capturing completed steps 2000, 3000, 3999 and 4000.

Each selected step has a full 2,104,976-byte packet at integration exit and
the next scheduled entry. Packets include QSA header, scheduler globals and
all 11,956 state records. Metadata includes native UI getter count and
`controller+0x169c` display counter. A focused `0x1409a4850` hook records
the call at Case-1 counter 3999, if observed, including display counter,
thread and QSA symmetry byte before/after. An expansion at an earlier
selected boundary is inferred from the measured counter reaching a multiple
of eight together with the position/velocity rewrite; this narrow hook does
not directly bracket it. The preceding counter 3998 pair isolates the
step-3999 state from the step-4000 display boundary.

Validation binds all packets to one Case-0 success, one Case-1 entry, one
thread and unchanged state/profile allocations. It verifies global scheduler
chronology, packet hashes, pressure/temperature/rotation condition, expected
getter/display-counter increments, and the fields allowed to change between
integration exit and next entry. Position and velocity changes are allowed
only when the measured scheduled display counter is divisible by eight.
The step-4000 hook event must agree with this measured-counter condition;
its absence at step 4000 does not rule out expansion at step 2000.

Example after an independently verified virgin process PID is known:

```powershell
python tyres/tools/capture_rf2_sport_case1_intermediate.py <PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case1-intermediate-display-20261130-run1 --timeout 7200
```

Stop the UI automated run after the recorder reports completion. Compare the
step-4000 exit and scheduled packets with fresh source states at the same
phases before changing the source display counter. This protocol only resolves
the intermediate structural trajectory; it does not validate later Case-1
convergence or lookup generation.
