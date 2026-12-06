# Finite-time structural sector collocation

The measured benefit from evaluating fewer hexahedra was **1.18× for lateral force and 1.27× for lateral torque**, over 800 real native steps per A/B. The complete sequential force and torque cases at one stationary Sport225 point changed the inverse stiffness diagonal by at most 0.361%. A second construction spent 90.75% of its first 400 force steps on the full mesh and never reached the physical endpoint in that window. These measurements do not establish an eight-point run time or a generally acceptable error bound. This is a source-only experiment dated 2026-12-06. [Numerical results and hashes](result.json)

## What ran

The first three axisymmetric tests use the archived regular results and controller carry. The lateral force and torque cases use the normal source calibration, source load ramp, 32-step rotation refresh, 100-step convergence boundary, two original force evaluations at that boundary, and final raw ring observer. The torque test in the coupled run takes ramp, damping and adaptive history from the *candidate* force endpoint. Each test constructs its geometry through the same structural pipeline entry as the regular computation.

On each 32-step interval, the candidate samples pairs of sectors spaced around the circumference. It interpolates same-parity **increments** of nodal force, position and velocity from four neighboring pairs after rotating vectors into the local radial/tangential frame. At Sport225, it samples 32 of 122 sectors, plus one distinct pair to estimate error. On R1, it samples 54 of 210 sectors, plus one pair. This implementation was tested on even periodic meshes at zero speed. A dynamic skip for small or odd meshes, contact, and arbitrary nonperiodic construction has not been validated.

The candidate retains every native hex touching any sampled or monitored sector, with original coloring and ordering. The other force terms still run on the full mesh. It recomputes the whole step and returns to regular evaluation through the next refresh when the held-out pair's maximum force error exceeds `0.1 × native stopping tolerance + 0.0001 × pair peak nodal force`. It also runs the final eight steps of each 100-step block on the whole mesh. Both constants are experimental. A second implementation evaluated every hex before applying the same projection. On both Sport225 400-step trials it exactly reproduced the compact candidate's raw position/velocity digests, ring observations and all controller markers. [Native hook](hook.h) · [Isolated build](build.py)

## Physical endpoints

The Sport225 reference point used 234,100 Pa gauge, 353.15 K and zero rotation. Its native combined-force threshold was 0.01931125 N. The full sequential trial gave the following results. Cell-work fractions include failed compact attempts and their full recomputations and exclude the two independent boundary force evaluations.

| Load | Regular → candidate steps | Regular → candidate terminal force error | Max center / rotation difference | Computed hex fraction per candidate integration step |
|---|---:|---:|---:|---:|
| Lateral force | 12,400 → 12,600 | 0.017986 → 0.014616 N | 0.834 µm / 0.235 µrad | 58.01% |
| Lateral torque | 12,400 → 12,400 | 0.014251 → 0.014674 N | 0.0475 µm / 1.723 µrad | 60.00% |

With zero-based row/column indices, `K[1,1]` and `K[2,2]` changed by −0.36084%, and `K[4,4]` and `K[5,5]` by +0.05742%. The latter two increased from 47,245.44 to 47,272.57 Nm/rad. The exact upstream tests determine `C[3,0]`, which remained 5.262657077345896e−8 m/Nm. The full six-by-six compliance and inverse matrices, raw observations and terminal marker errors are recorded. This experiment provides no speedup for those upstream axisymmetric tests. A force-only projection experiment degraded `K[4,4]` by 0.61744% and its one-pair monitor missed 632 and 1,317 global threshold exceedances on accepted steps. [Complete endpoint comparison](result.json)

## Timing attribution

The six-worker local baseline compiles the original full-mesh C file under exactly the same transitive native sources and strict GCC options as the compact candidate. Its complete state digests, ring and entire controller sequence matched those of the regularly admitted archived core over both 800-step workloads. Every timing starts from the same original state. Measurements cover integration and the native boundary callbacks, excluding Python setup, calibration and final ring extraction. Another job was active. Two repetitions and the short horizon limit the precision.

| Load | Regular runs, s | Compact runs, s | Ratio of medians |
|---|---|---|---:|
| Lateral force | 0.8780, 0.8919 | 0.7774, 0.7196 | 1.182× |
| Lateral torque | 0.9026, 0.9460 | 0.7203, 0.7322 | 1.273× |

The preliminary cross-version ratios of 1.705× and 1.946× also include other native optimizations and host variance. The full finite-endpoint trajectories established the physical outcomes, while the paired intervals estimate throughput. [Timing order and samples](check.py) · [Measurements](result.json)

## Independent sectors on the second construction

Seven known-good regular intervals through step 984 compared every omitted sector with the sampled projection. On Sport225, 0/45 omitted pairs violated the local criterion in each of seven force and seven torque intervals. The largest nodal errors were 0.0000560 N and 0.000993 N. On R1, a 210-sector, 69-node profile at 210,000 Pa gauge, 348.15 K and zero rotation, the first interval ended with 0/78 exceeding pairs. Each of the remaining six intervals had **78/78**. The largest error was 3,806 N at step 80, with relative RMS error 4.623. In a separate closed-loop R1 run at the same physical point the monitor rejected 12 intervals, accepted 37 steps and used full evaluation for 363/400, including mandatory refresh and boundary steps. At step 400 the regular and candidate combined forces were 22.6772 and 22.3473 N against a 0.016410 N limit. A complete R1 endpoint and inverse have not been measured. [Held-out sector assay](assay.py)

One pair detects a failure at every one of those six observed R1 intervals because every omitted pair exceeded the bound. A localized future defect changes the sampling requirement. If precisely one of 78 omitted pairs is bad at a particular instant and sampling is uniform without replacement, 75 distinct pairs give at least a 95% chance of detection and all 78 are needed for 99%. The corresponding counts on the 45-pair mesh are 43 and 45. The implemented monitor rotates deterministically, so it has no such probability guarantee. A broader test would need independent complete lateral force/torque trajectories at rotating and nonrotating pressure and temperature points, together with full omitted-sector checks along accepted candidate trajectories and raw six-DOF/inverse comparisons. The measured failure distribution leaves open whether adaptive local refinement could retain a useful reduction on another construction.

## Reproduce

Use the project Python environment with NumPy, Windows x64 GCC and the two archived regular structural reports, their source TGMs and the authenticated native library/sidecars. Run this command from the repository root.

```powershell
python -B references/rf2-reconstruction/qsa-finite-sector-collocation-20261206/reproduce.py
```

The short run compiles an original and an instrumented local DLL in a fresh ignored subfolder of `tyres/output`, then verifies both 400-step projection/oracle comparisons and the regular/candidate R1 checkpoints against the recorded data. Add `--full` for the regular holdouts, paired timings and complete sequential Sport225 endpoints. The runner verifies recorded input and native source hashes; proprietary source files and compiled binaries stay in their original locations. The primary and alternate report paths, measured core SHA-256, native include-source hashes, and the original source TGMs are listed in the result. Override paths with `RF2_SECTOR_REF`, `RF2_SECTOR_ALT_REF`, `RF2_SECTOR_CORE`, `RF2_SECTOR_NATIVE`, `RF2_SECTOR_SOURCE_DIR` or `RF2_SECTOR_CC` as needed. [Reproducer](reproduce.py) · [Input and output identities](result.json)
