# R1 linked ring and positive abrasion capture, 2026-12-05

New recorder: `tyres/tools/capture_r1_linked_wear.py`, with the prior four
observers plus `capture_r1_linked_wear_motion.js` in one Frida script and one
runtime/thread. It attaches only while the pinned ModMode process is idle with
a **non-R1** tyre. Its first four streams reproduce the established Run3
constructor → first terrain/BVH/ordered admission → first force → two thermal
steps. The fifth stream continues for at most 16 runtime steps.

The fifth stream reads, without target calls or target-memory writes:

- Material descriptor records 0 and 1 (`0xf0` bytes each), plus default RGBA
  (`4` bytes), at **first force entry**. The descriptor base comes from the
  verified global terrain-material pointer. The first terrain packet already
  contains primitive flags, IDs, and vertex geometry. Thus the force cache
  no longer needs force-leave descriptor values as replay inputs.
- Runtime/ring state at each step's entry/leave; full contact pool, active
  vector and full updated segment vector at collision entry/leave; full pool,
  active vector, cache permutation and bounded cache allocation at force
  entry/leave; runtime/thermal pool and both side regions at gas entry/leave.
  A positive abrasion event is a finite decrease in any of the
  504 contact thickness doubles (`pool record +0x30`).
- `988a30` coupled-body and ring state on entry/leave, and the frame-tail
  `9acd39`/`9ad088` state plus the caller's exact three-double external
  acceleration pointer from `RBP+0x7f`.

The observer stops after the first positive removal **and one following
force/ring step**. If none appears by step 16, it reports
`no_positive_wear_bound`; if removal first appears at step 16, it reports
`positive_wear_no_followup_bound`. Both are bounded observations, not a
positive-feedback validation. The maximum is 192 motion packets and about
40 MB of motion raw payload; each individual packet is capped at 250 kB.
The existing thermal stream has its own 512-packet and 250-kB caps. All
packets carry runtime, callback thread, step, sequence and SHA-256.

Suggested finite sliding stimulus: Realtime Deflection `0.0500 m`, with
`FreeRolling=0` and a long-speed/rotation pair producing approximately 50%
positive longitudinal slip. For example, 20 m/s and about 92.31 rad/s gives
`(omega*0.325/20)-1 ≈ 0.50` using the stated nominal radius 0.325 m.
The tTool's actual **displayed Slip Ratio (%)**, Long Vel and Rot Angular must
be read back: its runtime slip convention may use another radius, so 50% is a
targeted stimulus, not a guaranteed internal slip value. The original R1 TGM
must remain unchanged. `0.05 m` is a deliberate stronger-load case than
Run3's `0.0372 m`, which produced 123.6 N and no wear; it is not assumed to
produce a specified force. Abort the UI run if the readbacks or contact
geometry are implausible.

Arm from a new output directory only after the clean non-R1 idle preflight:

```powershell
python tyres/tools/capture_r1_linked_wear.py 17392 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1.tgm' --out tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1 --timeout 300
```

The PID is only the prepared instance on this date; substitute it if the
process changes. Wait for all five `ARMED` signals before loading R1, setting
the controls and enabling Run Physics. Recorder arrival/validation, not the
UI toggle, marks success. The parent controls the native process and UI.

The pre-hook signature set includes the prior 22 runtime/terrain signatures
and three new motion-tail signatures at RVAs `988a30`, `9acd39`, `9ad088`
from retained unpacked analysis PE SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
The packed shipping file's section bytes are not valid live-code signatures.
Python/Node syntax and generated-script parsing have been checked; a live
fifth-stream capture is not yet validated. Hook installation can alter timing.

For ring-frame replay, the motion phase body slice ends at body offset `0x150`,
eight bytes before the third principal-inertia double ends. The same step's
complete runtime-entry and runtime-leave headers include that byte range;
`compare_r1_linked_ring_frame.py` uses it only after confirming the two copies
are identical. The recorder also does not hook native drift-dt spill
`ab37fe`: the bounded replay uses the preflight controller's `1/SampleRate`
and labels this as an input assumption. These points remain explicit in the
ring comparison report.

Local sources: pinned R1 TGM, Run3 raw capture, retained ModMode analysis PE,
`capture_ring_frame_phase.js`, `capture_runtime_replay_inputs.js`, and source
modules in `tyres/reconstruction/`. No external source used.
