# Bounded same-invocation R1 segment-frame oracle

Prepared and exercised 2026-11-30. Primary
local sources are the retained ModMode analysis PE, SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`,
and its `0x1409ac770.asm`, `0x14098f150.asm`, and `0x140ab3790.asm`.
The target installed executable/TGM hashes are
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The dependency gap is detailed in `r1-frame-predictor-input-audit-20261130.md`.

`capture_r1_segment_frame.py` takes an idle, exact-source R1 snapshot and
arms one read-only Frida script. Five SHA-bound PE signatures and their live
bytes gate the selected code. The outer `98f150` hook accepts the runtime pointer
only from return address `9acbdb`, the `9ac770` caller. The nested `ab3790`
hook requires the same thread and return address `98f4a6`, immediately after
the frame-drift call. At `ab37fe` it reads the native binary64 duration from
`RSP+0x38`, where the callee just spilled XMM1; `RBX` must still identify the
copied body. The duration is bounded to 0–0.1 seconds. Hook completion
requires the ordered pre/duration/post sequence and stable runtime, thread,
copy pointer and caller return.

Packets are narrowly bounded:

| Phase | Native ranges | Bytes |
| --- | --- | ---: |
| Pre-drift | Runtime+`0xe10` body and 98f150 stack-local copied body, each offsets `0x10..0x157` | 656 |
| Duration | `ab3790` stack spill at `RSP+0x38` | 8 |
| Post-drift | Same stack-local body, offsets `0x10..0x157` | 328 |

The span contains every field of the existing 35-field
`runtime_rigid_ring.RigidRingState`. The Python decoder checks packet hashes,
labels, exact sizes, addresses, body alignment, time domain, same-invocation
identity and completion. `compare_r1_segment_frame.py` checks the runtime-to-
copy state and replays `drift_step` from the copied pre-state and measured
duration, reporting each of the 35 fields and the 12 position/orientation
values separately. It never treats the bracketing idle frame as the predictor
input. The script and bridge only read target memory; instrumentation can
change timing.

The explicit protocol for a later controlled native test is: load the exact
stock R1 TGM in idle tTool, arm the recorder, wait for `ARMED bounded R1
segment-frame recorder`, and trigger one normal single physics step. Use a
fresh output directory:

```powershell
python tyres/tools/capture_r1_segment_frame.py verify-static
python tyres/tools/capture_r1_segment_frame.py capture <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\BFGoodrich_g-ForceR1_205-50-R15x7.tgm' --out tyres/output/reconstruction/r1-segment-frame-<run-id>
python tyres/tools/compare_r1_segment_frame.py tyres/output/reconstruction/r1-segment-frame-<run-id> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\BFGoodrich_g-ForceR1_205-50-R15x7.tgm' --out tyres/output/reconstruction/r1-segment-frame-<run-id>/comparison.json
```

Static PE signature verification, Python/JavaScript syntax and two synthetic
packet tests passed. The first native capture at PID 55912 passed all packet
checks and replayed 35/35 decoded fields exactly, but its native duration
was zero. See `r1-segment-frame-native-20261130.md`. The verified normal
callsite passes equal start/end times to this collision-frame copy, so zero
duration is its expected behavior on a normal tTool step; see
`r1-segment-frame-zero-lookahead-20261130.md`. A separate `ab3790` integration
capture at positive duration matched 41/41 compared scalars. An optional
`--require-positive-dt --max-frame-calls N`
mode skips zero-duration calls within a bounded number of frame invocations.
Its first native trial after one additional single timestep timed out
without a positive-duration packet, as recorded in the native note. The
measured `ab3790` duration is sufficient to replay that helper. The two
separate `98f150` caller time arguments were not captured directly in this
packet, but their selection rule is established by the live code/constant
check for this normal path. This captures a prepared predecessor
state, not its generation from TGM/scenario controls in `9ac770`, nor the
terrain/BVH/contact pipeline after segment generation.
