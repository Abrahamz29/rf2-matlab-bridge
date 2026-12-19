# TreadSim surrogates

The two models approximate the steady-state MATLAB outputs of Pacejka's
`TreadSim.m` and de Hoogh's `ftreadsim.m`. The originals and their provenance
are recorded in [the source notes](../../references/treadsim_original_sources.md).
The surrogate returns `Fx` and `Fy` in N, `Mz` in Nm, and pneumatic trail in m.
Each model retains its original output signs. Match sign conventions before
comparing the two models.

The selected numerical settings are stored with each artifact. Physical and
operating inputs are listed in
[the Pacejka schema](../../tyres/surrogates/treadsim/pacejka.json) and
[the de Hoogh schema](../../tyres/surrogates/treadsim/de_hoogh.json). The supported
domain is finite. Pacejka accepts signed turn slip `aphit = a/R`. De Hoogh
accepts signed curvature `1/R` in inverse metres and gauge inflation pressure
in Pa. The released artifact evaluates de Hoogh with `picture = 0`.

| Setting | Pacejka | De Hoogh |
|---|---:|---:|
| Bristle rows | 3 | 3 |
| Bristles along the contact length | 128 | 90 |
| Belt elements | | 360 |
| Carcass iterations | 12 for compliant, 1 for rigid | Up to 60 |

Pacejka's 128-element setting was compared with 160 elements. Over the five
tested tyre profiles the largest curve errors, divided by the peak absolute
reference component, were 0.08% for Fx, 0.64% for Fy and 0.70% for Mz.
Increasing the iteration count from 12 to 13 changed all 847 structured curve
points by less than 0.1% of their force or moment scales. Over 4,096 broad
points, 99.93% met that limit.

De Hoogh's 90/3/360 setting was compared with 180/3/720 over 108 nominal-tyre
points. The peak-normalized differences were 0.32% for Fx, 0.52% for Fy and
0.54% for Mz. The 15, 30, 120 and 50,000 iteration caps gave identical forces
and moments across the 256 broad convergence test points.

The Pacejka reference uses zero traction at the last contact node when the
normal pressure there is zero and the source division yields a nonfinite
traction value. This follows the force bound at zero pressure and preserves
all previously finite force and moment rows in the source comparison.

For Pacejka, the surrogate evaluates the source's final lateral-offset and
rigid-carcass moment corrections analytically. The de Hoogh network estimates
the aligning moment of the uniform belt translation from Fx, Fy and the
distributed lateral stiffness, then learns the remaining moment. The
lateral displacement in the reference uses the prior iterate's force. Using
the final force as the baseline leaves that iteration difference for the
network to learn.

The de Hoogh networks use dimensionless groups from the reference equations.
The source uses slip angle and ply steer through their sum. For the regular
left-to-right reflection, slip angle, camber and path curvature change sign
together. The networks preserve even Fx and odd Fy and Mz under that
reflection. An analytical axial traction calculation is used by one member
of the ensemble and is exact on the pure longitudinal axis. It evaluates a
prefix minimum of the local friction limits without solving for the belt.
The surrogate retains all 21 external physical and operating inputs.

The accelerated training references were compared with the MATLAB adapters
over 513 Pacejka and 597 de Hoogh points. The Pacejka differences were below
`1.4e-12 N` and `3e-14 Nm`. The de Hoogh differences were below
`0.00051 N` and `0.0092 Nm`. The surrogate validation points and curves
were generated in MATLAB.

## Validation results

The Pacejka network used 262,144 training points and was evaluated against
4,096 independent MATLAB points and 65 curves. For 90% of the curves with a
usable component peak, the maximum pointwise error relative to that peak was
at most 1.42% for Fx, 2.87% for Fy and 3.46% for Mz.

Two independent MATLAB qualification sets each contain 62 complete curves
and 1,024 evaluated operating points. P90 is the 90th percentile across
curves of the maximum pointwise error divided by the peak absolute
reference value of that component.

| Model | First de Hoogh qualification P90 Fx / Fy / Mz | New de Hoogh qualification P90 Fx / Fy / Mz |
|---|---:|---:|
| Previous de Hoogh surrogate | 2.81% / 8.94% / 16.27% | 4.11% / 6.46% / 14.91% |
| Reflection and axial correction of previous weights | 1.33% / 2.33% / 3.69% | 2.27% / 2.57% / 5.51% |
| Factored network with the original 393,216 rows | 0.47% / 0.87% / 1.84% | 0.78% / 0.80% / 3.27% |
| Same architecture with 262,144 additional rows | 1.25% / 1.69% / 5.28% | 1.43% / 1.79% / 7.22% |
| Wider network with the axial baseline and 655,360 rows | 0.65% / 0.98% / 2.94% | 0.69% / 0.80% / 4.46% |
| Tuned two-member ensemble | **0.39% / 0.66% / 2.71%** | **0.54% / 0.70% / 3.08%** |

The physical inputs and output basis brought the largest improvement.
The same architecture yielded larger qualification errors with more
samples. The wider axial member and the baseline factored
member complement one another. We selected the pair and the output weights
on 71 separate tuning curves. The first member's weights are 0.70 for Fx,
0.55 for Fy and 0.35 for Mz. On the new qualification, the 90th percentiles
of the maximum absolute curve errors were 7.54 N, 7.06 N and 4.21 Nm.

One combined-slip de Hoogh reference curve has a narrow false-convergence
band near `kappa = -0.024`. The source's combined Fx, Fy and Mz stopping
quantity can cancel after two iterations even as Fy changes by over 1 kN.
Increasing the iteration cap does not move that boundary. The raw comparison
includes the affected point. The earlier networks represented the smooth response
through this solver artifact.

## Evaluate a curve

From the repository root, use a Python environment with NumPy and Numba and
load a precision artifact from `output/treadsim-surrogates`. Earlier network-only
artifacts require NumPy.

```python
import numpy as np
from tyres.surrogates.treadsim.model import TreadSimSurrogate

model = TreadSimSurrogate("de_hoogh")
alpha = np.linspace(-12, 12, 241)
fx, fy, mz, trail = model.curve(
    "alphadeg", alpha, Fz=4000, Pinfl=220000, kappa=0.07, curvature=0
).T
```

Use `predict` for named batches and `curve` to sweep any supported input.
Pneumatic trail is calculated as `-Mz/Fy`. The curve omits values where
`abs(Fy) < 0.05 * Fz` because small force errors make the quotient unreliable.

## Train and validate an artifact

Reference generation uses NumPy, SciPy and MATLAB. The portable training
reference also uses Numba. Training uses PyTorch and can run on a CUDA GPU.
Prediction with the precision artifacts requires NumPy, Numba and the saved
weights.

```powershell
python -m tyres.surrogates.treadsim.dataset de_hoogh --backend portable --matlab-validation --workers 6 --train-size 196608 --val-size 8192 --curve-profiles 40 --curve-steps 121
python -m tyres.surrogates.treadsim.train <dataset.npz>
```

Use `pacejka` with `--train-size 262144` to reproduce the other dataset.
The first command prints the path to the completed dataset. For Pacejka use
`--width 512 --depth 6 --epochs 200 --batch-size 4096 --cuda-graph`.
`--backend matlab` uses the MATLAB reference for every sample.
`--numeric NAME=VALUE` changes the fixed solver settings for a new training run.

For de Hoogh, supplement the original dataset using the dataset command
with `--append-small-slip <original-dataset> --train-size 196608 --seed 58721`.
That produces the 393,216-row dataset used by both members. Use their
completed file paths in the commands below.

```powershell
python -m tyres.surrogates.treadsim.de_hoogh_design --size 262144 --seed 80173 --workers 7 --output extra.npz
python -m tyres.surrogates.treadsim.de_hoogh_design --size 16384 --seed 80817 --workers 4 --output tune.npz
python -m tyres.surrogates.treadsim.train_de_hoogh <dataset.npz> --artifacts factored-base --width 384 --depth 6 --tune-extra tune.npz
python -m tyres.surrogates.treadsim.train_de_hoogh <dataset.npz> --artifacts factored-axial --width 512 --depth 7 --extra extra.npz --tune-extra tune.npz --axial-anchor
python -m tyres.surrogates.treadsim.combine_de_hoogh factored-base/de_hoogh.npz factored-axial/de_hoogh.npz output/treadsim-surrogates/de_hoogh.npz --weights 0.70 0.55 0.35
```

The new qualification uses the dataset command with `--backend matlab
--train-size 8 --val-size 2048 --curve-profiles 42 --curve-steps 121
--seed 67431`. The selection uses separate held-out portable-reference
curves from seed 62091.

The validation report gives point errors and per-curve maximum absolute
force or moment error divided by the peak absolute reference value of that
component in the same curve. Curves with near-zero reference peaks do not
receive a percentage for that component. Validation compares against TreadSim
calculations across the design domain.

## Precision models

The precision target uses one tenth of the previous de Hoogh qualification
P90 for each component. The thresholds are 0.054049% for Fx, 0.070479% for Fy
and 0.307672% for Mz, applied to both models. Qualification uses the archived
MATLAB source with the numerical settings listed above, including the original
de Hoogh stopping rule. Each component's denominator is the reference peak
on the same curve. The same near-zero-peak limits apply throughout.

| MATLAB qualification | P90 Fx | P90 Fy | P90 Mz |
|---|---:|---:|---:|
| Target for each model | 0.054049% | 0.070479% | 0.307672% |
| Pacejka precision, 67 new curves | 0.000188% | 0.005789% | 0.006037% |
| De Hoogh precision, 62 new curves | 0.000041% | 0.000172% | 0.001918% |

The new qualification sets use MATLAB dataset seeds 914231 for Pacejka and
701143 for de Hoogh, with 42 sampled profiles and 121 points per curve.
The totals include 25 structured Pacejka curves and 20 structured de Hoogh
curves. Both precision artifacts also pass the target on their earlier
qualification sets. In the new de Hoogh
set the network handles 13 of 7,502 curve points. The maximum curve errors
reach 0.155% for Fx, 0.888% for Fy and 1.986% for Mz. The new Pacejka maximum
for Fy is 0.147%. The P90 thresholds describe the distribution across curves.

The full results, including the point and curve breakdown and timings, are in
`output/treadsim-surrogates/pacejka_precision_validation.json` and
`output/treadsim-surrogates/de_hoogh_precision_validation.json`.

The Pacejka precision artifact estimates the two-component carcass state. A
32-element contact sensitivity and a compact SiLU network correct a forecast
from three local traction projections. The resulting state drives one final
128-element traction projection. The rigid carcass uses a single projection.
The training fit used 666,009 samples with 16,384 separate synthetic tuning
points. The historical validation rows and the new MATLAB curves were reserved
for evaluation.

The de Hoogh precision artifact condenses the free portion of the 360-element
belt at the ends of the contact region. The reduced system retains the 90
contact nodes and a two-degree-of-freedom border. At prediction it applies
the source stopping rule within a 10-contact-pass budget, then uses a trained
network for rows that need more passes. The network was refined on 266,240 new
curve points and 131,072 earlier training points. Its checkpoint was selected
on 224 distinct tuning curves. The budget limits the work per prediction and
the reduced belt retains the original load dependence and early-stop branches.

The first de Hoogh precision experiments used pure networks. On the previous
qualification, the strongest single fine-tuned network reduced P90 to
0.300% for Fx, 0.320% for Fy and 1.499% for Mz. The source combines Fx, Fy and
Mz in its stopping condition, so tiny changes in the inputs can change the
step at which a curve terminates. One tested boundary changed Mz by 36.0 Nm
across a 7.1 µN load interval. The raw qualification includes these branches.

### Reproduce the precision artifacts

Use the base Pacejka dataset and the factored-base de Hoogh checkpoint from
the training commands above. Package the precision weights to a separate
directory while comparing them against the archived MATLAB outputs.

```powershell
python -m tyres.surrogates.treadsim.pacejka_precision_train states --base-dataset <pacejka-dataset.npz> --output pacejka-states.npz
python -m tyres.surrogates.treadsim.pacejka_precision_train fit --states pacejka-states.npz --output pacejka-precision-network.npz
python -m tyres.surrogates.treadsim.pack_precision pacejka pacejka-precision-network.npz <artifacts>
python -m tyres.surrogates.treadsim.de_hoogh_precision_data --curves 4096 --steps 65 --seed 206377 --output de-hoogh-fit.npz
python -m tyres.surrogates.treadsim.de_hoogh_precision_data --curves 224 --steps 93 --seed 307227 --output de-hoogh-tune.npz
python -m tyres.surrogates.treadsim.train_de_hoogh_precision --initial factored-base/de_hoogh.npz --regular <de-hoogh-dataset.npz> --curves de-hoogh-fit.npz --tune de-hoogh-tune.npz --epochs 190 --artifacts de-hoogh-refined
python -m tyres.surrogates.treadsim.pack_precision de_hoogh de-hoogh-refined/de_hoogh.npz <artifacts> --contact-budget 10
```

## Full-range Sobol qualification

The Sobol qualification samples the released physical input ranges at the saved
numerical settings. For each model it uses 65,536 scrambled Sobol points in
the interior, separate samples on every continuous min/max face, 512 corner
combinations and 2,048 small-slip points. It also sweeps the active continuous
inputs at 512 full-range Sobol profiles, with 121 points per curve. The rigid
and compliant Pacejka options are both represented in the point and curve sets.

Use the peak-normalized curve P90 values to assess the precision target. For
isolated points the report scales force errors by `Fz * mu` and moment errors
by `Fz * mu * a`, using the corresponding model's friction and contact scales.
It also reports absolute errors and trail errors in millimetres where the
side-force guard permits the quotient. The portable reference uses the full
archived iteration settings. The native run compares a nested Sobol sample
and stress cases directly against the MATLAB adapters. The `worst` run checks
the largest errors from the portable study in MATLAB, including points from
the worst peak-normalized curves.

```powershell
foreach ($model in @('pacejka', 'de_hoogh')) {
    python -m tyres.surrogates.treadsim.sobol_validation $model portable
    python -m tyres.surrogates.treadsim.sobol_validation $model native
    python -m tyres.surrogates.treadsim.sobol_validation $model worst
}
```

Each run saves a report and predictions under
`output/treadsim-surrogates/sobol-validation`. The run key includes the
sequence settings and the hashes of the checked surrogate and original.

With seed `58120837`, all force and moment results were finite on 133,248
Pacejka points and 132,736 de Hoogh points. The force and moment P90 targets
passed in both sets of 512 curves.

| Sobol qualification | P90 Fx | P90 Fy | P90 Mz |
|---|---:|---:|---:|
| Pacejka | 0.00000133% | 0.00000795% | 0.00001837% |
| De Hoogh | 0.00002753% | 0.00004432% | 0.00594620% |

The target was exceeded on 1, 2 and 1 Pacejka curves for Fx, Fy and Mz,
and on 4, 5 and 5 de Hoogh curves, respectively. The largest errors were
88.99% of the reference peak for Pacejka Fy and 140.93% for de Hoogh Mz.
The large Pacejka errors occur in the compliant carcass branch. At small
slip the original iterations can oscillate, making the final state sensitive
to the finite iteration count. De Hoogh's largest errors concentrate where
the original needs more than ten contact iterations and the deployed hybrid
uses the network. The P90 result supports the typical curve agreement. The
observed tails defeat a guarantee for individual points over the whole box.

Direct MATLAB runs confirmed both mechanisms. In a targeted Pacejka case,
MATLAB returned Fy = −5,277 N and the surrogate returned +1,292 N. The full
contact replay matched MATLAB and showed alternating lateral force as the
elastic state iterated. In a de Hoogh case at 7,322 N load, 1.547 bar and
−0.581% longitudinal slip, MATLAB returned Fy = −9,387 N and the surrogate
returned +817 N. The full de Hoogh reference reached the 60-step cap. The
targeted MATLAB comparisons are saved with the respective Sobol reports.

## Direct native Sobol training data

The `sobol_training_data` command evaluates independent training and tuning
sequences through the original MATLAB source adapters. The initial run uses
1,048,576 full-range points, 262,144 small-slip points and 131,072 face or
edge points per model for training. A different sequence supplies 28,672
tuning points across the same three groups. Every group varies the tyre
structure across the released limits. The Sobol qualification sets above
remain available for a separate final evaluation.

The full-range sequence varies the 26 Pacejka inputs and the 21 de Hoogh
inputs exposed by their artifacts. Inflation pressure is an explicit input
of de Hoogh. Each model retains its configured reference discretization and
termination rule. MATLAB receives the binary input shards and evaluates a
local snapshot of the archived program through the normal point adapter.
Completed shards contain `[Fx, Fy, Mz, trail]` and the input rows used for
the corresponding labels. The manifest records the source and adapter
hashes, sample counts, feature bounds, numerical settings and Sobol seed.

```powershell
python -m tyres.surrogates.treadsim.sobol_training_data pacejka --workers 2
python -m tyres.surrogates.treadsim.sobol_training_data de_hoogh --workers 4
```

The output is under `tyres/cache/treadsim-surrogates/sobol-training/v1`.
An interrupted run resumes from the completed shards with the same command.
An independent larger run can use a new `--run-id`, seed and sample powers.

### Native Sobol Pacejka release

The native fit uses 825,752 compliant carcass points and 17,614 separate
compliant tuning points. The rigid carcass still uses its single original
contact projection. For compliant inputs, a learned correction handles the
usual response and a calibrated guard can replay the remaining finite
carcass updates from the third contact projection. The fit and guard were
selected against the separate native tuning block.

On the frozen 133,248-point qualification, the guard used 566 replays
(0.425%). Every comparable peak on the 512 curves met its error target.
P90 Fx/Fy/Mz was 0.0000253% / 0.0000580% / 0.0000454%. The corresponding
maxima were 0.009379% / 0.012970% / 0.033243%. On the 196 direct MATLAB
points selected for severe errors in the prior release, the largest errors
were 0.299 N, 0.541 N and 0.0890 Nm. Disabling the guard in that same check
increased the largest Fy error to 5,256 N.

The `pacejka_native` module prepares the native shards, fits the network
and evaluates its checkpoint. Package a selected checkpoint with
`pack_precision pacejka <native-network.npz> <artifacts> --native-sobol`.
The release reports and standalone native checkpoint are under
`output/treadsim-surrogates/native-sobol-candidates/pacejka`.

### Native Sobol de Hoogh training and reduced reference

The signed de Hoogh network was fitted on all 1,441,792 native training
labels and selected on 28,672 independent tuning labels. The selected
checkpoint came from full-data epoch 54 of 100. The clean
checkpoint and comparisons are under `output/treadsim-surrogates/sobol-training/v1/de_hoogh_candidate_clean`.
The network command is `python -m tyres.surrogates.treadsim.train_de_hoogh_sobol fit --help`.

| De Hoogh candidate on 512 Sobol curves | P90 Fx | P90 Fy | P90 Mz |
|---|---:|---:|---:|
| Native-network output | 2.79872% | 2.95253% | 6.95621% |
| Reduced belt within 10 steps, then native network | 0.00002753% | 0.00004432% | 0.005946% |
| Reduced belt within 24 steps, then native network | 0.00002537% | 0.00004160% | 0.005657% |
| Reduced reference through the full source cap | 0.00002490% | 0.00004160% | 0.005234% |

The direct learned output exceeds the curve targets for all three quantities.
The aggregate P90 of the 10- and 24-step candidates also reflects the large
number of curves solved within their physical budget. At 24 steps, the
network handled 69 of 61,952 curve points and two of the 512 curves still
exceeded the target. On the 245 worst native points, that hybrid had 33
side-force sign errors where the absolute reference Fy was at least 50 N.

The separate reduced reference variant applies the original termination
rule through the 60-step source cap while retaining the condensed belt. It
returned finite loads on all 132,736 independent Sobol points. All
comparable maxima over the 512 curves met the peak-normalized targets.
Its P90 Fx/Fy/Mz was 0.00002490% / 0.00004160% / 0.00523369%, and its
worst peaks were 0.00013093% / 0.00079148% / 0.285418%. The 245 targeted
MATLAB points had maximum absolute differences of 4.905 N, 9.090 N and
1.384 Nm. The instrumented check found no material sign reversals.

The de Hoogh release uses this reduced calculation through the source cap.
It also bundles the fitted network. The qualification points all returned
loads through the belt and contact equations. The standalone checkpoint
continues to expose the direct network output for comparison.

At oscillatory points the archived 60th step can amplify differences in
input rounding and arithmetic order. In one low-slip example, changing
Fz by one representable floating-point increment changed the full portable
reference Fy by 1.36 N at its 60th step. Package the release with
`pack_precision de_hoogh <native-network.npz> <artifacts> --native-sobol --contact-budget 60`.
The tested package and the comparison of the two physics controls are under
`output/treadsim-surrogates/native-sobol-candidates/de_hoogh`.

## Extended width, load and pressure

The public input bounds now cover these combinations at the selected
discretizations. Width means twice the model's contact half-width `b`.

| Input | Pacejka | De Hoogh |
|---|---:|---:|
| Full contact width `2*b` | 110–400 mm | 135–400 mm |
| Normal load `Fz` | 1,000–15,000 N | 800–15,000 N |
| Gauge pressure `Pinfl` | No source input | 130,000–400,000 Pa |

Existing weights keep their embedded fitted domain for feature encoding and
evaluation. Outside it, the public API evaluates the Pacejka reference
contact model or the full de Hoogh belt through its original stopping rule.
The full belt avoids additional sensitivity from condensation in oscillating
high-load cases. Trail uses the same side-force
guard throughout. The expanded domain remains a model input range. A load
rating still depends on the individual tyre and its use.

For new native Sobol runs, the small-slip stratum gives slightly more weight
to low loads for narrow contacts and high loads for wide contacts. The main
Sobol stratum retains the full box. Use a new run ID such as `v2` so that
the original MATLAB labels and their narrower fitted domain are preserved.

A separate binary MATLAB qualification evaluated 5,672 Pacejka points
and 6,704 de Hoogh points, including the updated endpoints and combined
high-load cases. Both original functions returned finite forces and moments
on every sampled row. The Pacejka reference reproduced the sampled MATLAB
values to rounding. On the 48 de Hoogh curves, the full-belt reference had
peak-normalized P90 Fx/Fy/Mz errors of 0.00121% / 0.00201% / 0.00332%.
It reduced the worst sampled Fy discrepancy from 69.94 N with the condensed
belt to 21.69 N. One Fy curve reached 0.117% of its reference peak. The
full-belt and condensed comparisons are saved under
`output/treadsim-surrogates/extended-range-native-study`.
