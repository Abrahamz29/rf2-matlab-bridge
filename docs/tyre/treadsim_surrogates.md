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
rigid-carcass moment corrections analytically. For de Hoogh, it estimates
the aligning moment of the uniform belt translation from Fx, Fy and the
distributed lateral stiffness, then learns the remaining moment. The
lateral displacement in the reference uses the prior iterate's force. Using
the final force as the baseline leaves that iteration difference for the
network to learn.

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

The de Hoogh network used 393,216 training points, including 196,608 extra
points for small and near-pure slip. Its additional MATLAB qualification
evaluated 1,024 separate points and 62 complete curves. The 90th percentiles
of the peak-normalized curve errors were 2.81% for Fx, 8.94% for Fy and
16.27% for Mz. The median curve errors were 0.61%, 0.72% and 1.72%,
respectively. Across the separate points, 95% of the absolute errors were
at most 54.4 N for Fx, 54.1 N for Fy and 31.6 Nm for Mz.

For an amplitude check, the de Hoogh qualification curves with reference
peaks of at least 200 N for forces and 30 Nm for moments had 90th-percentile
errors of 2.30% for Fx, 2.63% for Fy and 3.42% for Mz. Below those peaks,
the median maximum absolute errors were 6.87 N, 11.47 N and 0.74 Nm.

One combined-slip de Hoogh reference curve has a narrow false-convergence
band near `kappa = -0.024`. The source's combined Fx, Fy and Mz stopping
quantity can cancel after two iterations even as Fy changes by over 1 kN.
Increasing the iteration cap does not move that boundary. The raw comparison
includes the affected point. The smooth parts of that reference curve can be
compared separately.

## Evaluate a curve

From the repository root, use a Python environment with NumPy and load a trained
artifact from `output/treadsim-surrogates`.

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
Prediction only requires NumPy and the saved weights.

```powershell
python -m tyres.surrogates.treadsim.dataset de_hoogh --backend portable --matlab-validation --workers 6 --train-size 196608 --val-size 8192 --curve-profiles 40 --curve-steps 121
python -m tyres.surrogates.treadsim.train <dataset.npz>
```

Use `pacejka` with `--train-size 262144` to reproduce the other dataset.
The first command prints the path to the completed dataset. For Pacejka use
`--width 512 --depth 6 --epochs 200 --batch-size 4096 --cuda-graph`.
For the first de Hoogh fit use
`--width 384 --depth 5 --epochs 140 --batch-size 4096`.
`--backend matlab` uses the MATLAB reference for every sample.
`--numeric NAME=VALUE` changes the fixed solver settings for a new training run.

For the released de Hoogh weights, supplement the original training dataset
with `--append-small-slip <original-dataset> --train-size 196608 --seed 58721`.
Starting from the first fit, train on the supplemented dataset with
`--init-weights <first-fit> --learning-rate 0.0007 --epochs 185 --patience 70 --batch-size 4096 --cuda-graph --full-precision`.
Repeat from those weights with `--learning-rate 0.00033 --epochs 140` and add
`--small-signal`. Use a separate artifact directory for each intermediate fit.

The validation report gives point errors and per-curve maximum absolute
force or moment error divided by the peak absolute reference value of that
component in the same curve. Curves with near-zero reference peaks do not
receive a percentage for that component. Validation compares against TreadSim
calculations across the design domain.
