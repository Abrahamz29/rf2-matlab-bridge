# R1 warm 256-step prospective check (2026-12-05)

## Purpose and input

This check exercises R1's warm degradation and contact-cache generation wrap
without changing the V3 source engine. The source prediction uses the pinned
R1 TGM (`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`),
45 mm deflection, 20 m/s longitudinal speed, 25% slip, 150 kPa gauge pressure,
363.15 K initial gas temperature, all three physics flags on, flat two-triangle
terrain, and a prescribed straight hub trajectory at 2400 Hz. Hub motion is an
external test boundary. No native step result or capture setup is a source
input.

The prospective source prediction is
`tyres/output/reconstruction/r1-v3-warm256-source-prediction-20261205-frozen-v5.json`.
It binds every loaded local Python source module, the pinned PE/log/SSE
resources, and the 256-step comparator by SHA-256. The byte-verified source
archive is `tyres/output/reconstruction/r1-v3-warm256-frozen-v5-sources-20261205.zip`.
Prediction SHA-256: `e71719029f5b3800af5d4b8087c607af3069f3750fd6e45ce41233e92b22e4e8`.
Archive SHA-256: `58befd268c8adacfadb42123e2645168b30da8c005a1adfa0414203137850947`.
The archive was reread and all 109 source-module hashes were checked.
Earlier v2-v4 prediction files were preparation artifacts before the final
comparator corrections and are not the prospective acceptance version.

## Source preflight

The independent V3 source engine completed all 256 steps with finite force,
torque, gas and ring state. It produced positive wear on 253 steps, first
positive history at step 2, and a source cache generation of zero at step 256
after the 8-bit wrap. The source predicted maximum history was
`0.0004800503222220334`. This is a source behavior check, not yet native
validation of warm degradation or generation wrap.

## Native recorder plan

New files `tyres/tools/capture_r1_linked_256.py`,
`capture_r1_linked_256_motion.js`, and `capture_r1_linked_256_bridge.mjs` reuse
the signed five-observer constructor-gated bundle. They require a separate
idle, non-R1 tTool and arm before R1 is loaded. The operator sets the warm
operating point above, verifies UI readback, then enables physics. The
Realtime **Temperature** start input should read 90.00 °C before R1 is
loaded and again after loading; it is the intended 363.15 K initial runtime
gas temperature. Realtime pressure must read 150 kPa, deflection 0.045 m,
longitudinal velocity 20 m/s, slip ratio 25%, rotation about 76.92 rad/s
(25 m/s), Free Rolling off, Thermodynamics/Wear/Rigid Ring on, and 2400 Hz.
The QSA `Air Cavity Temp` and `Carcass Temp` outputs are not this Realtime
start input. The first force-entry observer checks runtime gas temperature
at `+0x12c0` equals 363.15 K and fails immediately otherwise.
The
read-only motion observer stops after exactly 256 completed steps and emits
five ordered packets per step: post-prolog force entry scratch, force leave
pool/cache/header, gas leave header/thermal sides, coupling hub input, and
runtime leave header/ring body. It also checks one collision, force, gas and
coupling call and two frame callbacks per step. The 1,280 packet ceiling,
250 kB packet limit, 504 contact bound, cache capacity bound, and scratch
read limit of 512 per step are enforced before writing output. First-call
terrain, triangle admission, thermal and force streams remain linked in the
same Frida session. No target memory is written.

The independent comparator `tyres/tools/compare_r1_v3_warm256.py` verifies
the final prospective hashes before using the capture. It feeds observed hub
motion as an explicitly external boundary, compares all physical contact
pool bytes, active contacts, cache payload/permutation/active count/generation,
left and right thermal regions, gas, ring, force and torque, and separately
reports direct frozen straight-hub force/torque error. Native pointers are
relocated to pool indices for active-contact comparison; address bytes are
not treated as tyre physics.

## Native result (run1; prospective v5 remains frozen)

Root ran the separate warm tTool instance after the v5 archive and captured
`tyres/output/reconstruction/r1-v3-warm256-native-20261205-run1`. Its manifest
confirms exactly 256 steps and 1,280 ordered packets, and the first force
entry contains the required 363.15 K runtime gas temperature. UI readback
confirmed the declared operating point. The unchanged comparator report is
`tyres/output/reconstruction/r1-v3-warm256-source-vs-native-20261205-run1.json`:
**0/256 fully exact physical steps**, first failure at step 1. This is a
failed prospective test; it must not be relabeled as an independent pass by a
later model correction. Direct frozen straight-hub force error is
`6.34343786032332e-6 N` at step 1 and reaches `0.5877129468739296 N` over
the run; the maximum torque error is `0.1650082517356359 Nm`. Native and
source first positive wear both occur at step 4.

The first pool discrepancy is all 504 contact records at `+0xf0`, each native
history value `2.3999999999999997e-5` versus source zero. The constructor's
eight captured sector updates each write 63 more histories (0→63→…→504),
before the first runtime step. Retained `0x14098d510.c:414–424` computes
`min(30.999999, max(0,T−b58)*b60+old_history)` with `T=363.15 K`,
`b58=345.15 K`, and `b60=1.3333333333333332e-6`. An in-memory diagnostic
seeding these 504 values from that formula gives **125240/125240** first-step
physical pool bytes, but leaves a `0.0004165524184145397 N` force difference.
That diagnostic is not part of v5 and does not establish a corrected force
model. The first native 66,744-byte material block matches the TGM source
allocation bytewise, and the first force Runtime52 matches the source 52
float32 values. Additional warm force arithmetic remains to be isolated.

The cache generation itself **does wrap**: the first stored record in the
native permutation is generation 254, 255, 0 at steps 254–256, matching the
source generation sequence and complete cache-record payload bytes. Native
active cache count `dd2` is zero at step 256; the frozen comparator therefore
reports `generation_wrap_256_exact=false` conservatively because it requires
an active record to read a generation. This does not negate the separate
record-byte observation. The source final maximum history is
`0.0004800503222220334`; native reaches `0.0005040503240343689`.

The recorder, comparator, prediction, source archive and this failure note
are now held fixed for the milestone. Later source repairs require a new
engine version and new reports while preserving this v5 result.

## Invocation after fresh idle sp1 preflight

```powershell
python tyres/tools/capture_r1_linked_256.py <owned-tTool-PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1.tgm' --out tyres/output/reconstruction/r1-v3-warm256-native-20261205-run1 --timeout 1200
```

Wait for the five-observer `ARMED` message before loading R1. The source
comparison, only after a complete native manifest exists, is:

```powershell
python tyres/tools/compare_r1_v3_warm256.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm tyres/output/reconstruction/r1-v3-warm256-native-20261205-run1 tyres/output/reconstruction/r1-v3-warm256-source-prediction-20261205-frozen-v5.json --out tyres/output/reconstruction/r1-v3-warm256-source-vs-native-20261205-run1.json
```
