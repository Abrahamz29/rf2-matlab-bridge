# R1 V3 segment frame: exact missing predictor inputs

Audited 2026-11-30 from retained, source-identical R1 captures and ModMode
`0x1409ac770.c`, `0x14098f150.c`, `0x140ab3790.c` in
`tyres/output/reconstruction/modmode-runtime/`. No native process was
started. The V3 segment invocation is
`tyres/output/reconstruction/r1-native-segment-producer-v3-20261129/`, PID
57124, runtime `0x1da5336fd58`, thread 59716. Its input packet SHA-256 is
`a15c19b21d75fac2ac212b25e43a0f9cdc3aba0ccfa6d2cf5a67b93f9af3b97d`.

The V3 `producer_input.bin` captures the **post-`ab3790` predicted frame**:
three position and nine orientation doubles from the 98f150 stack local.
The bracketing idle `before.json` contains a ring center and three axes;
transposing those axes into the row-major matrix yields **12/12 bitwise
equal** frame doubles. This explains why the source-profile/angle/e00 overlay
can use that snapshot and still match all 3,024 updated endpoint doubles
(see `r1-updated-segment-source-overlay-20261130.md`). Equality in this
one step does not prove a general zero lookahead interval.

The current `runtime_rigid_ring.drift_step` implements `ab3790` for a
**prepared 35-field state** and an explicit duration. To check the V3 frame
producer at its own call boundary, the retained V3 data is missing:

| Needed at 98f150→ab3790 | Retained V3 evidence |
| --- | --- |
| Full pre-copy Runtime+`0xe10` rigid state immediately after 9ac770's force/center corrections | Only the bracketing center, axes and angular velocity (15 of 35 state scalars), not the call-entry body |
| Drift interval `param_3-param_2` for this 98f150 invocation, or both time arguments | Neither is captured in the V3 packet |
| Predicted frame at `ab3790` return | Captured 12 doubles, usable as the comparison oracle |

The older `r1-native-rigid-phase-20261123` and
`r1-native-ring-frame-20261123` captures contain a full rigid body and
observed `dt=0.0004166666666666667`, but belong to PID 51180 and runtime
`0x2b7f9916208`. They prove their own impulse/drift branch, not the V3
98f150 copy. Reusing their body or dt for PID 57124 would join different
states and cannot establish V3 frame parity.

Static order matters. `9ac770.c:93–116` interpolates the runtime profile and
applies `ab41f0`/`ab4180` center corrections to Runtime+`0xe10` before the
98f150 call at `:128–132`. Inside 98f150, `0b1560` copies that body and
`ab3790` advances the copy by `param_3-param_2` (`98f150.c:226–227`). A
source-only frame from the TGM therefore also requires the incoming rigid
state, scenario forces and the preceding time evolution; the TGM alone does
not specify the V3 deflected ring pose. The snapshot's 12-field equality is
an observed state relation, not that derivation.

The smallest decisive same-invocation recorder should arm one selected
98f150 call with the existing V3 source/TGM/thread/frame gates. At entry,
record Runtime+`0xe10` body fields required by `RigidRingState` (position,
velocity, orientation, momentum, angular velocity, inverse mass, principal
and inverse principal inertias, inverse world inertia and rotation counter)
after 9ac770's corrections. Record `param_2` and `param_3` at 98f150 entry
and the actual binary64 duration at `ab3790+0x6e`, then record the stack
local's 12 predicted frame doubles after the call. Verify that copied body,
duration and return belong to one thread and call stack, and compare
`drift_step` output bitwise. Existing 98f150 output capture can remain the
segment oracle. A later terrain/collision capture must separately cover
`aac590`, `aab9d0`, `aaac90` and candidate admission; the frame recorder
cannot determine road triangles or contacts.
