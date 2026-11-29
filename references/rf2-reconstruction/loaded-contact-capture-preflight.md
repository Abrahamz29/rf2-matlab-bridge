# Reproducible loaded-contact single-step preparation

2026-11-29. Offline evidence only; no UI action, process access or attachment.

## What the retained state proves

`r1-native-force-phase-20261123/before.json` is a successful loaded idle
reference:56active records,54positive candidate depths,35established bristles,
max candidate depth0.017051546772606826m. Ring centerY=0.2828938294772328m,
vertical velocity0.2330819038178639m/s. SampleRate2400, normal test_mode=-2,
pendingSingleStep0 and all captured physics/automation flags0. This was not
strict static equilibrium, but it yielded the independently exact54-contact
force-phase comparison after collision/pruning.

The latest linked-replay before snapshot instead has0contacts, ring centerY
0.30875m and vertical velocity0. Neither elapsed time nor rotational motion is
evidence of ground loading. The two captures use the same sourceTGM hash
df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1.

## UI evidence and bounded preparation

Retained `0x1407e36e0.c` registers **Deflection (m)** in Realtime Test Parameters
with setter7e9380/getter7e93a0, range0..1.5 and step0.001. It also registers
**Goal Load (N)**, callbacks7e9350/7e9370, and read-only **Dynamic Unloaded
Radius (m)**. These are distinct from the QSA-only Surface Height/Load Goal
controls later in that file. The individual setter side effects are not retained
as exports, so an exact final load must not be promised merely from a typed
Deflection or Goal Load value.

Parent/UI procedure for a future coordinated attempt:

1. Confirm R1 filename/profile and exact source identity; keep Run Physics,
   Run Automated and QSA automation off. Use normal realtime mode and2400Hz.
2. Read current Realtime Deflection, Goal Load, Dynamic Unloaded Radius and
   displayed vertical force. If unloaded, change only the explicitly identified
   Realtime Deflection field. A positive0.010m is a conservative initial test
   input, not a native-verified recipe for a specified load. Read the value back.
   Do not use unverified keyboard shortcuts or QSA surface controls.
3. Perform an observed Single Timestep to create/refresh contacts, then stop
   and take the already gated idle snapshot. This is a bootstrap step, not the
   recorded validation step. If no established bristles yet, another explicitly
   observed single step may initialize them; inspect state after each step.
   Avoid continuous unattended running or automatically escalating deflection.
4. Require the offline preflight below to pass. Capture a fresh current snapshot
   immediately before arming, rather than treating old contact state as current.
5. Arm `capture_runtime_linked_phases.py` with `--contact-topology` (optionally
   also `--replay-inputs`) and a fresh output directory. Parent performs exactly
   one Single Timestep, waits for complete/unload/detach and verifies the manifest.
6. Require contacts-enter topology to remain nonempty with positive depths and
   established bristles. Compare collision-leave→sector-leave→contacts-enter
   descriptor hashes/thermal state. Failure to remain loaded is an informative
   invalid test condition, not force-model parity.

## Implemented offline eligibility gate

`tyres/tools/preflight_loaded_contact_capture.py` checks EXE/TGM hashes, idle
flags/controller, positive count<=504, unique in-pool indices, inverse active
ordering, finite positive candidate depth and at least one established bristle.
It reads only a supplied JSON snapshot and performs no native access. Four
mock tests pass. The historical loaded snapshot passes with the counts above;
the latest unloaded linked snapshot fails the nonempty-contact gate.

An exact UI action sequence from unloaded to a target force is not yet proven.
The proposed method is reproducible through measured preflight/postflight
conditions, not assumptions about setter behavior or visual tyre position.

## Observed follow-up on 2026-11-29

The parent reloaded `r1.tgm` in tTool with Run Physics off, changed Realtime
Deflection from 0.01625 m to a read-back 0.03000 m, and used bounded Single
Timestep clicks. The first 0.030 m step produced 18 active contacts with
positive candidate depths (maximum 0.003299730511744925 m), but no established
bristle. After a further bounded series, 17 contacts still had positive depth
and zero established bristles. The strict loaded-force preflight correctly
rejected these snapshots. No target force or steady state was inferred.

A source/profile-gated same-invocation `--contact-topology` capture then found
17 positive-depth contacts in identical order and with identical descriptor
hashes at collision leave, sector leave and contacts enter. Its named force
accumulators did not change during contacts. This establishes nonempty contact
geometry at entry, not force production or retained contacts at exit. Compact
capture provenance: [R1 contact topology](r1-native-linked-contact-topology.json).

The next opt-in capture included contacts leave. Twenty positive-depth active
candidates entered and left the contact phase with identical order, descriptor
hashes and zero packed bristle states. No named persistent force field changed.
The sector phase was not called in this particular single step. This is direct
evidence that candidate depth alone does not establish bristle admission in
this state; the first rejecting branch inside the contact phase remains to be
identified. [Entry/exit capture](r1-native-linked-contact-topology-leave.json).

A measured ring center of Y=0.295 m at Deflection=0.0300 m and the same-epoch
projected depths suggested lowering the ring by about 7.2 mm. The operator
set and read back Deflection=0.0372 m, performed one bounded Single Timestep,
and the idle preflight then passed with 42 active contacts, 42 positive
collision candidate depths and six established bristles. A separately armed
single step captured 42 active contacts and six established bristles at the
contact boundaries; six descriptors and persistent force fields changed in
Contacts. The downstream gas and body-coupling replay remained bitwise exact
(3/3 and 57/57). See [admitted linked capture](r1-native-admitted-linked.json).
This confirms an admitted, force-producing state, not a validated complete
source-to-force simulation.
