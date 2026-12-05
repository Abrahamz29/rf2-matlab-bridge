# R1 warm 256-step V4 source replay (2026-12-05)

## Source correction and provenance

This is a **post-native** correction. The frozen V3/v5 prospective warm
prediction and its 0/256 result remain unchanged. V4 is in
`tyres/tools/runtime_r1_engine_v4.py`; it reuses the V3 TGM/scene initializer
and source-only per-step kernel and adds only two constructor writes:

1. Copy the 32 binary64 `DegradationPerUnitHistory` values from the pinned
   TGM into runtime `+0xb68..+0xc67`. The native constructor copies this
   table in `0x1409ae430.c:1122–1132`. The R1 TGM has `(1,0.985,0.974,…)`;
   V3's neutral header had `(1,0,0,…)`.
2. Set each of the 72×7 contact `+0xf0` histories from the uniform 363.15 K
   start using `min(30.999999,max(0,T−345.15)*1.3333333333333332e-6)`.
   Native `0x1409ae430.c:948,1951` zeros then updates eight sectors;
   `0x14098d510.c:414–424` gives this exact rule. The capture records
   0→63→…→504 updated cells, all initially `2.3999999999999997e-5`.

Both changes are source-produced from TGM and the declared 90 °C scenario.
No native force-entry state is substituted into V4. The isolated first native
force-call diagnostic, `r1-warm256-native-input-force-cache-replay-20261205.json`,
replays 59 contacts with all native dynamic entrance inputs and produces
zero force, torque, packed-state and contact-field error. With just the two
source-produced constructor values, V4's first warm force, torque and pool
are also exact. The positive-history constitutive calculation was not the
missing formula; its source input table was missing.

## Warm 256 results and administrative boundary

`compare_r1_v4_native.py` feeds only the observed hub pose as an external
kinematic boundary. It carries source pool, active contacts, cache, thermal,
gas and ring from one step to the next. Report:
`tyres/output/reconstruction/r1-v4-warm256-source-vs-native-20261205-run1-final.json`.
Strict full physical state is **12/256 exact**. The first mismatch at step 13
is pool 111's active-list/index administration: source removes it; native
retains it. At that step force, torque, gas, ring, both side thermal regions,
cache payload/permutation/count/generation remain exact. Native's first
contact-111 j0 removal check at `0x14098cbd1` reads the opposite j1 stack
slot with value 667 before j1 has been processed in that call. Source uses a
defined zero initial value. Native ASM `0x140989870.asm:1105–1109` starts
`R12=0`; `:1135` and `:2426` write only `[RBP+R12*4−0x38]`, and `:2428`
reads `[RBP+(1−j)*4−0x38]`. The captured first-contact read has `RAX=1`,
`entry_scratch=true`, and value 667. This slot is an uninitialized
implementation detail, not a TGM parameter or a physical tyre property.
V4 does not carry native scratch values or emulate GUI/process stack history.

Across all 256 warm steps with the observed hub boundary, maximum absolute
force vector error is `1.1212580764583514e-9 N`, torque error
`2.8888058109803955e-10 Nm`, gas pressure error
`6.402842700481415e-10 Pa`, gas temperature error
`7.958078640513122e-13 K`, and ring position error
`9.486747031863848e-16 m`. Both 72-cell side thermal regions and cache
payload/generation match bytewise in **256/256** steps, including native
generation `254→255→0`. The complete active contact **sets** agree in
99/256 steps, with at most three extra source contacts. Full per-contact pool
bytes are not equivalent: at step 256, histories agree for 503/504 cells,
thickness for 490/504, and five-temperature vectors for 146/504. These
differences must not be hidden by the small integrated force error.

The independent source-only straight-hub run
`r1-v4-warm256-source-only-straight-20261205-final.json` computes 256 finite
steps from TGM and scenario with no native hub or step input. It has positive
wear on 253 steps and source cache generation zero at step 256. Direct
comparison of its output against native, in
`r1-v4-straight-vs-warm-native256-20261205-final.json`, gives maximum force
error `1.087723516786357e-9 N` and torque error
`2.821759541500936e-10 Nm`. This is a post-capture regression, not another
prospective prediction.

## Cold regressions and scope

The current V4 comparator reports **16/16 strict physical state exact** on
each earlier 25 °C R1 scenario: 50 mm/50% slip, 40 mm/0% slip, and
45 mm/25% slip (`r1-v4-cold{50,04,045}-source-vs-native16-20261205-final.json`
under `tyres/output/reconstruction/`). V4's constructor correction is
validated for this pinned R1 TGM, 72×7 initial history grid and uniform
starting temperature. Other TGM shapes, nonuniform warm starts, terrain
materials, and native stack-residue contact-list choices remain outside this
result.

Root independently reran the warm native-boundary comparison and the
TGM/scene-only straight-hub run: all 256 physical output rows match the
respective agent reports. Root's direct output comparison reproduces
`1.087723516786357e-9 N` and `2.821759541500936e-10 Nm` maxima.
Reports: `r1-v4-warm256-source-vs-native-root-review-20261205.json`,
`r1-v4-warm256-source-only-root-review-20261205.json`, and
`r1-v4-straight-vs-warm-native256-root-review-20261205.json`.
The 256-step scene covers about 0.107 s at 2400 Hz; it is a warm-start
transient branch check, not an endurance warm-up experiment.
