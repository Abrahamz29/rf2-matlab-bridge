# Sport225 Patch case 5: same-invocation early-state parity

Inspected 2026-11-30. This is a local native/source comparison, without an
external source. The native packet directory is
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568`.
Its manifest binds ModMode SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and one-point Sport225 TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The seven case-5 stages and successful ID-5 return have one native thread
(`20368`), QSA allocation (`0x2443aba1040`) and profile allocation
(`0x243e72b57e0`). The capture is read-only and was validated by
`capture_rf2_sport_combined_firststeps.py`.

The source is the typed payload in
`tyres/output/reconstruction/sport225-case5-source-counter32-checkpoint-20261130/payload.bin`,
SHA-256 `26b7206c6134592040b25cb93e4dfd086eae2bdef18055f0afd63cee75b05f30`.
It is the TGM-built replay after counter 32, previously shown to be exactly
resumable through counter 512. Its earlier all-module source fingerprint is a
checkpoint-format version boundary and is **not** accepted by the current
resume loader. For this retrospective diagnostic, the payload digest and
typed field offsets were checked directly; no deserialization or continuation
from this old checkpoint occurred.

## Counter 32 comparison

Each native `counter32_exit.bin` and `counter32_scheduled.bin` consists of a
`0x2a0` QSA header, `0x30` scheduler globals and 11,956 records of `0xb0`
bytes. For node `i`, absolute packet offsets are `0x2d0 + i*0xb0 + 0x30`
for position, `+0x18` for velocity, `+0x00` for **current force**, and
`+0x98` for **previous force**, each three binary64 values. The source
checkpoint stores 11,956 contiguous three-double vectors for each of
position, velocity and current force, beginning after its 100-byte prefix
and scalar block.

| Field at native counter 32 | Exact source/native binary64 words |
| --- | ---: |
| Position, both native phases | 35,868 / 35,868 |
| Velocity, both native phases | 35,868 / 35,868 |
| Current force `+0x00`, both native phases | 35,868 / 35,868 |

The source and native scheduled ramp are both `0.9117999999999822`; damping
is `0.997287036205402`, plane offset is `-0.3163563045299788` m, and the
global counter is `122833`. The three scheduler history doubles match exactly:
previous mean `18.051372172352117`, previous-previous mean
`18.951386339666236`, reference mean `18.051372172352117`; stagnant samples
are zero. Native scheduling changes the global counter from `122832` to
`122833` without changing the state vector between the exit and scheduled
packets.

The native `+0x98` vector is the force **from the preceding integration**,
copied before counter 32 assembles its new force. Comparing it to the source
checkpoint's *current* force gives 0/35,868 exact words and is not a parity
test for the same quantity. The old native case-5 `step_entry.bin` from
PID 41896 and this fresh run's `start.bin` have 35,868/35,868 exact words
for each position, velocity, current force and previous force, establishing
identical observed starts across those two runs.

At counter 0 the native post-scheduler global counter is `122801`, and at
counter 3 it is `122804`; their ramps, damping and sampled mean at counter 3
(`27.99981334149425` N) equal the earlier source replay diagnostics. This
does not substitute for an unsaved full source state at counters 0 and 3;
the full node-state parity above is proved specifically at counter 32.

## Successful return and remaining boundary

The same invocation returned successfully from ID 5 at local step `13699`.
It retained the full 11,956-node state and scheduler, with plane offset
`-0.3163563045299788` m, ramp `1.0`, damping `0.9993911436767599`,
global counter `136500`, and mean history `0.0027359384275170125` N.
The 20,384-byte saved record-sample block matches the earlier independent
PID-18132 ID-5 post-normalization block **byte for byte** (SHA-256
`4d074f6736ab4b0bdd15545e7dba1f8e336c29d8e6aee5f19629256989d58ec7`).
All 637 sampled outer nodes in that older packet find a matching position in
the new full state; for these 637 nodes, all 1,911 position, 1,911 velocity,
1,911 current-force and 1,911 previous-force binary64 words are exact.
Other scratch bytes in the complete node records and some temporary-header
bytes differ, so neither whole record nor temporary-header equality is
claimed.

The earlier source replay from counter 0 to 512 differed from an independent
native pre-bulk counter-512 packet by up to `3.6171793462158597e-6` m in
position, `0.02720325694020942` m/s in velocity and `0.003857313295630327`
N in previous force. This historical comparison crossed a phase boundary:
the source was **after** step-512 integration, the native packet **before**
that integration. A later audit shows the old native positions and velocities
are bitwise identical to a new native counter-511 scheduled state; see
`sport225-step512-cross-run-phase-audit-20261130.md`. The new same-invocation observation establishes exact
source/native state **through counter 32** and a reproducible native success
record. It has no native intermediate state between 32 and 512, nor a
counter-512 packet from this same invocation. A first divergent operation
within `(32, 512]` is therefore a plausible target, not an observed exact
step. A next native oracle should capture selected post-integration states
and cell rotations at one or more counters after 32 in a single invocation.

The subsequent PID-32156 selected-midpoint oracle has now done that state
capture (without cell rotations): source and native are bitwise exact through
counter 64 and first differ at selected counter 128. The first divergent
step is confined to 65–128; see
`sport225-case5-midpoint-native-comparison-20261130.md`.
