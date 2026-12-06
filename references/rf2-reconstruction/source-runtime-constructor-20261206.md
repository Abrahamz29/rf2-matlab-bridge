# Source runtime constructor: ring and surface/history controls

Reviewed and implemented 2026-12-06 using retained local ModMode evidence.
Implementation: `tyres/reconstruction/runtime_source_constructor.py`.
No new native run, no Sport225 runtime identity/parity claim.

## Reader and constructor evidence

- `tyres/output/reconstruction/modmode-runtime/0x1409a6550.c`, lines 402–416:
  `TemporaryRingMassInertia` → source +0/+8/+10/+18;
  `TemporaryRingDamper` → +20..48; `MassInertiaMultiplier` → +58..70;
  `RingStiffnessMultiplier` → +a0..c8.
- Same reader, line 456: `MaxRadiusWithExtension` → source +228.
  Lines 649–650: `DegradationCurveParameters` → +5b8/+5c0.
- `0x1400b2580.c`: default mass/inertia overrides zero; damping ratios .2;
  mass/inertia and stiffness multipliers one; source[0x45]=0x3fd8000000000000
  gives max radius .375; source[0xb7]=0 and source[0xb8]=0x47efffffe0000000
  give degradation threshold zero/history interval float32 maximum.
- `0x1409ae430.asm`, 0x1409b274e–0x1409b27ba: multiply calculated RingMass
  and RingInertiaStandard by source multipliers, then install in ring body.
  0x1409b27bf–0x1409b2820: positive mass override applies independently;
  inertia override applies only if all three components are positive.
- `0x140ab4180.c`: body principal inertia +140/+148/+150; reciprocals
  +f8/+100/+108. Ring body base is runtime +e10.
- `0x1409ae430.asm`, 0x1409b2f52–0x1409b3067: damping arithmetic below;
  0x1409b3070–0x1409b30ba copies the six stiffness multipliers directly.
- Same ASM, 0x1409afabb–0x1409afaed: source maximum radius to runtime +718;
  multiply by 2 then .2 for +720; reciprocal for +728.
- Same ASM, 0x1409b02ea–0x1409b030b: source history threshold → runtime
  +b58; `(initializer_param8 * 0.005333333333333333) / source_history_interval`
  → runtime +b60. `param8` is the same explicit scale used for abrasion tables.
- `0x14098d510.c`, lines 415–420: sector history update consumes runtime
  +b58/+b60; line 584 consumes radius +718. The stored rate is used directly;
  this implementation adds no construction-time dt multiplication.

## Equations and operation order

With source multipliers `u=(um,ux,uy,uz)`, calculated mass `m0`, calculated
principal inertia `J0` and override `o=(om,ox,oy,oz)`:

```text
m = um * m0
J[i] = u[i+1] * J0[i]
if om > 0: m = om
if ox > 0 and oy > 0 and oz > 0: J = (ox,oy,oz)
inverse_m = 1 / m
inverse_J[i] = 1 / J[i]

root_m2 = sqrt(m) * 2
c_translation[i] = ratio[i] * (root_m2 * sqrt(initial52[(12,14,14)[i]]))
c_rotation[i] = ratio[i+3] * (sqrt(initial52[(19,22,22)[i]] * J[i]) * 2)
spring_multiplier = source RingStiffnessMultiplier (six values, copied)

radius = MaxRadiusWithExtension  # source/default; not inferred nominal radius
distance = (radius * 2) * 0.2
inverse_distance = 1 / distance
history_rate = (initializer_wear_scale * 0.005333333333333333) / history_interval
```

Runtime lookup-table transformation is separate: after an all-positive inertia
override rewrites table lanes 0..2 and 5..7, the native constructor subsequently
multiplies those lanes by binary32 inertia multipliers. Effective body override
inertia is not multiplied again. `runtime_table.py` already implements the
table transformation; this new component implements body constants. The
caller supplies the initial binary32 lookup explicitly. The selected damping
lanes 12/14/19/22 are unchanged by these inertia-table transformations.

## Tests and scope

Run:

```powershell
python tyres/tools/verify_runtime_source_constructor.py --out tyres/output/reconstruction/runtime-source-constructor-20261206
```

Report: `tyres/output/reconstruction/runtime-source-constructor-20261206/report.json`.
The verified capture is `r1-linked-ring-wear-20261205-run1/thermal/016.bin`,
SHA256 `d4868f1cf2b92f29f4bc24dc484f126ffab17d25a6dfb9c65652237ff5ae8c5d`.
Manifest/runtime/thread/phase/packet digest are checked. All 26 reconstructed
binary64 fields and initial 52 binary32 lookup values match bitwise. Nine
controlled branch checks exercise nonunit multipliers/overrides and source
controls; eleven invalid/underflow cases are rejected.

Actual Sport225 declarations from
`tyres/output/tyre-build/ttool-sport225-20261206/native-calculated.tgm` yield
threshold 344.15 K and rate 8.888888888888889e-7 for explicit wear scale one,
compared with R1 threshold 345.15 K and rate 1.3333333333333332e-6. Sport225's
nonfinite lookup is neither admitted nor replaced with R1 data. This is a
held-out source-parameter result, not a Sport225 native constructor capture.

The bounded component rejects nonpositive mass/inertia/multipliers, negative
spring/damping ratios, invalid radius/history interval and nonfinite
arithmetic. It does not initialize contact pools, thermal sectors, gas,
collision state or the full transient solver. The existing pinned gate is
unchanged.
