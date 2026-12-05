# Warm R1 first-step input boundary (2026-12-05)

This is a post-capture diagnosis of
`tyres/output/reconstruction/r1-v3-warm256-native-20261205-run1` against the
archived prospective v5 prediction. It does not modify or validate v5.

## Native constructor history producer

`thermal/000..015` capture eight calls to native `0x14098d510`, each covering
63 contact cells. The number of cells with positive pool `+0xf0` rises
0→63→126→189→252→315→378→441→504. All 504 then contain
`2.3999999999999997e-5` at constructor leave and at first force leave.
Retained `0x1409ae430.c:948` initially writes zero; `:1951` invokes the
sector function; `0x14098d510.c:414–424` writes
`min(30.999999,max(0,T−history_origin)*history_rate+old_history)` when wear is
enabled. Here `T=363.15 K`, origin `345.15 K`, rate
`1.3333333333333332e-6`, yielding the captured value. V3 misses this warm
constructor tick because its `initial_pool()` leaves all histories zero.

The immutable prospective comparison reports 0/256 fully exact steps.
Replaying only step 1 with a temporary in-memory pool seeded by the static
formula makes every compared physical pool byte exact (125240/125240), but
force error is still `0.0004165524184145397 N` and torque error remains.
Uncorrected v5 force error is `6.34343786032332e-6 N` at step 1. This
counterfactual does not establish a correct warm force law. It separates the
constructor state omission from a still-open positive-history force path.

## Other first-force inputs

The native first-force `nine materials` block (66,744 bytes) is identical to
`build_material_allocation()` from the pinned TGM. The 52 float32 Runtime52
entries at first force leave are identical to the source result. Initial gas
volume, amount, 363.15 K temperature, 251325 Pa absolute pressure,
`+0x718=0.375`, `+0xb58=345.15`, and `+0xb60=1.3333333333333332e-6` also
match. The initialized left and right thermal regions each match 6912/6912
bytes at constructor leave. Source and native first-force active counts are
both 59. Thus these are not the first-step discrepancy.

V3 leaves a wider group of Realtime header values neutral where the native
constructor writes TGM values. Examples: `+0x7d8=0.1` from
`TerrainWeightOnContactTemperature` (TGM line 1710, `0x1409ae430.c:995`),
`+0x730=−0.09` from `MarbleEffectOnEffectiveLoad` (TGM line 1709,
`0x1409ae430.c:964`), and adhesion relaxation `+0x748/+0x750` from the
first static/sliding diffusive adhesion values (`:978–986`). These fields
have native force consumers such as `0x140989870.c:958` for `+0x7d8`, but an
in-memory diagnostic overlay of the native `+0x720..+0x9a0` block does not
change step-1 force. Their contribution in later warm steps remains open.
The overlay is a classification experiment, not a source producer or a parity
claim.

## Cache wrap

Native force-leave cache record generation in the first permutation record
is 254, 255, 0 at steps 254, 255, 256. The source matches this sequence and
the complete 384-byte cache allocation matches every native step. `dd2=0`
at step 256, so the frozen comparator's active-record-only
`generation_wrap_256_exact=false` expresses lack of an active witness, while
the stored-record bytes provide a direct separate wrap witness.
