# Sport225 rolling lateral belt bending comparison

## Method

Both runs use the same archived 60-point tTool TGM, the same native primitive
library and the same reconstructed Python contact-force phase. The input TGM
and start of each branch are identical. The rigid branch uses the unmodified
contact geometry. The flexible branch shifts the two bristle feet axially in
the contact plane while retaining the existing ground anchors and penetration
depths. Added local velocity includes the change in bend amplitude and the
material's travel through the footprint. Contact admission and pressure
tables remain the same.

The shape comes from the inner reinforcement reference line of the converged
Sport225 QSA cases 0, 7 and 8, test index 2. At ±2,500 N axial force and about
3.18 kN normal load, the odd lateral response was reduced by the least-squares
rigid translation and tilt and by the chord between the patch edges. The
centreline sagitta is about 0.133 mm over a footprint 97.76 mm long. The shape
is applied across the tread width and scales linearly with the previous step's
summed lateral contact force. The velocity from the changing amplitude uses
the previous two samples. This is a quasi-static bend with one integration
step of force delay. It adds no belt inertia, modal damping or load-dependent
shape identification.

The test uses 10 m/s forward speed, 234.10 kPa initial gauge pressure, 353.15 K
initial carcass temperature, zero camber, fixed hub height, and prescribed spin.
Deflection and nominal spin slip are calibrated for about 3.18 kN straight-line
normal reaction and near-zero longitudinal reaction. Heat and wear are off.
From one settled straight state, the lateral hub velocity is stepped to the
value for each of ±0.5° and ±1° without a jump in hub position. Reported slopes
use symmetric force differences. Means use the last full wheel revolution
and the previous revolution is retained for a settling check.

```powershell
python -B tyres/tools/compare_sport225_belt_bending.py --out tyres/output/sport225-belt-bending-ab-check
```

The output contains the per-step force and moment trajectories and a JSON
report with the operating point, artifact hashes and QSA shape. The archived
110-test [QSA fixture](../../tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-full110-20261205.json)
and the [finite tTool TGM](../../tyres/output/qsa-database-comparison-20261213/native-04-resume/native-calculated-from-275.tgm)
are generated local inputs. The [calibration and validation limits](r1-sport225-physical-validation-audit-20261130.md)
apply to any claim of accuracy against a measured Sport225.

## Result

The zero-shape run produced identical force traces and carried state to the
rigid branch for 24 steps. The operating point ran for 1,428 straight warmup
steps and 1,428 steps (595 ms) after each angle step, in each variant. Both
variants started each branch from the same warm state. The mean straight hub
load was 3,181.3 N. The steady normal loads in A and B differed by at most
0.44 N. The difference between the last two turns was below 0.20 N for hub
lateral force in each branch.

| Symmetric angle pair | Lateral force A → B | Cornering stiffness A → B | Aligning moment A → B |
| --- | ---: | ---: | ---: |
| ±0.5° | 203.39 → 200.20 N (−1.57%) | 23.31 → 22.94 kN/rad | 3.2565 → 3.2553 Nm (−0.04%) |
| ±1.0° | 399.27 → 393.03 N (−1.56%) | 22.88 → 22.52 kN/rad | 6.1804 → 6.1762 Nm (−0.07%) |

Each value is the odd response `(negative - positive) / 2` of the hub channel,
averaged over the final turn. The peak absolute pointwise changes in the odd
step responses were 3.46 N and 0.059 Nm at 0.5°, and 6.89 N and 0.139 Nm at 1°.
Normalizing by each rigid reference peak gives 1.58% and 0.81% at 0.5°, and
1.59% and 0.97% at 1°. Linear interpolation to the first 63.2% crossing of
each variant's own final lateral force puts the A/B timing differences below
0.10 ms, under the 0.417 ms sample interval.

Using the observed 23.31 kN/rad rigid slope in the earlier linear brush
calculation predicts approximately −1.61%. The earlier −5.31% estimate assumed
a rigid slope of 80 kN/rad. The measured A/B effect here is specific to the
simulated low-angle, fixed-height, dry-road condition and the prescribed
quasi-static bending shape.

[Run report](../../tyres/output/sport225-belt-bending-ab-20261214/report.json) ·
[Response metrics](../../tyres/output/sport225-belt-bending-ab-20261214/response-summary.json) ·
[Full trajectories](../../tyres/output/sport225-belt-bending-ab-20261214/trajectories.csv)
