# Sport225 Case-1 late drift bracket: recorder protocol

Prepared 2026-12-01; no native run has yet used this third plan.
`tyres/tools/capture_rf2_sport_case1_late_bracket.py` reuses the pinned
intermediate Frida hooks and bridge, with its own strict validator. The
existing 4,000- and 20,000-step plans remain separately admitted and their
retained captures still pass their offline validators.

Arm a **fresh idle** tTool process with the exact one-point `sp1.tgm` loaded:

```powershell
python tyres/tools/capture_rf2_sport_case1_late_bracket.py <fresh-PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/<fresh-output> --timeout 7200
```

Wait for `ARMED Sport Case-1 intermediate recorder` before starting one
automated run. The hook rejects a Case-0 completion other than 20,000 steps
and a Case-1 entry display counter other than 22. It captures integration
exit and the following scheduled state at local Case-1 steps 10,000,
10,001, 10,100, 11,000, 12,000, 14,000, 16,000 and 18,000, then detaches
before integration 18,001. After a successful recorder exit, stop the
automated run and close only the owned process.

Each selected packet retains the QSA header (including ramp and damping),
global scheduler history, all 11,956 node state records (force, velocity,
position, mass, contact and previous-force slots), the controller display
counter and cumulative UI getter count. This plan also appends all 0xbf8-byte
bulk-cell records from circumferential sections 0, 1 and 121: 144 cells or
441,216 bytes per packet. Case-0 success and Case-1 entry retain the base
state packet. The validator checks selected-bulk allocation identity,
packet/phase hashes, thread and state allocation identity, getter/display
sequence and the 10,000/18,000 display expansions. Bulk bytes are retained
for later structural-state comparison; this protocol alone does not assert
source/native bulk parity.

Source checkpoints should be produced from the validated 10,000-step source
state at the same steps. Compare the full state and selected bulk at every
phase before assigning a drift cause. The retained 20,000-step native run
first shows force/residual divergence at the sampled 18,000-step point, while
velocity parity was already lost by 10,000. This plan brackets the **force
and residual** divergence; it cannot retrospectively prove the first
full-state divergence.

Inputs and cited facts are local retained native packets, source checkpoints
and installed executable/TGM identity. No external source was used.
