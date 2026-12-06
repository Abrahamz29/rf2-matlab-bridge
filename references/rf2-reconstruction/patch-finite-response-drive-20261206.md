# Finite Patch response and driving forces

The Sport225 static-continuation build passed its C convergence check on all 110 Patch tests. Across 21 driving programmes its contact force still differed from the regular C build by up to 30.18 N. Swapping the two builds' independently checksummed fields isolated this difference to the PatchV1 D tables of local contact load density. This experiment used revision `d64cbf7` and the existing calculated-tyre runtime on Windows x64. [Driving programmes](../../tyres/scenarios/qsa_matrix_validation/sport225_full_build_drive_comparison_21.json)

## Which fields affect driving

The input TGM and prescribed 2,400 Hz programmes were identical across trials. Each diagnostic TGM exchanged the specified calculated fields from the two completed builds, retained their matching checksums and went through the normal calculated-model reader and `hybrid_c_force` backend. Differences below are maximum absolute components against the regular build over 2,688 samples.

| Calculated input changed | Contact force (N) | Contact moment (Nm) | Hub force (N) | Hub moment (Nm) |
|---|---:|---:|---:|---:|
| Complete static-continuation build | 30.1816 | 9.4293 | 9.4240 | 2.4312 |
| Structural LookupV2 only | 0.0208 | 0.0034 | 0.0242 | 0.0018 |
| All 11 Patch R records only | 0 | 0 | 0 | 0 |
| All 11 Patch D records only | 30.1839 | 9.4300 | 9.4240 | 2.4307 |
| MID Patch block only | 33.6889 | 10.5464 | 10.4196 | 2.6147 |
| Four tangential Patch blocks only | 27.4947 | 8.5961 | 7.8262 | 2.2082 |

Across 110 observations, the two solvers produced the same active mask at all 49 × 13 observed outer-node positions per test. Maximum local reaction differences were 0.0296 N over the ten MID tests and 0.1949 N overall. The Patch producer divides nodal reaction by the surface area assigned to each node and constructs load-density samples across ten deflections. The runtime prepares material tables from D. In the 21 trajectories, 24 of 2,688 samples differed by over 5 N in at least one contact-force component and six exceeded 20 N. The RMS difference across all 8,064 scalar contact-force components was 1.0330 N. Only one of the six largest excursions occurred at a sample with different active runtime contact membership. [Patch producer](../../tyres/reconstruction/qsa_patch_case_producer.py) · [Area and contact density](../../tyres/reconstruction/qsa_patch_test_area.py) · [Runtime preparation](../../tyres/tools/runtime_calculated_model.py)

## Finite-time endpoint experiment

The regular C integrator accepts the first hundred-step boundary at which maximum plus mean nodal residual meets the source threshold. Its first positive longitudinal endpoint retained 0.01635 m/s maximum particle speed and 0.01861 N residual. This finite-time state affects both ring orientation and local contact reaction. For PFZ, the change in circumferential ring angle between the first and last deflection spans 0.04402656 m of deflection. The first test contributed an angular error of +9.1282e−5 rad at static equilibrium and the last +1.9832e−8 rad. This explains the different PFZ[14] slopes. [Ordinary integrator](../../tyres/tools/native/rf2_qsa_patch_workspace.c) · [R reduction](../../tyres/reconstruction/qsa_volume.py)

The experimental integrator took 800 genuine C steps from each prescribed input, formed 24 mass-weighted modes of the target force Jacobian around a separately calculated static solution and projected the native velocity-dependent forces and adaptive update. It reevaluated the nonlinear target force every 50 model steps. At its first estimated crossing it applied a constrained correction to the unresolved modes, then ran a separate ordinary 100-step C confirmation with the source controller history. The model never reads the regular target endpoint during prediction. The warm highest-deflection fixture does use the regular predecessor. Cold runtime of the complete chain and behaviour on another construction remain unmeasured.

| Target | Regular steps | Model steps to predicted crossing | Maximum nodal position error, static → transient (µm) |
|---|---:|---:|---:|
| First positive longitudinal (PFZ) | 13,500 | 11,900 | 38.23 → 12.74 |
| First negative longitudinal (NFZ) | 13,500 | 12,000 | 38.18 → 12.10 |
| Last positive longitudinal (PFZ) | 14,200 | 6,100 | 0.73 → 15.71 |
| First MID | 13,500 | 11,500 | 3.46 → 13.59 |

All four predictions passed C100. PFZ[14] moved from −0.00337466 to −0.00104822, closer to the regular −0.00130176. Replacing just this coefficient had zero effect on every checked force and moment. Recalculating D with the four predicted contact fields raised the maximum driving contact-force difference to 32.32 N. The unchanged observation records reproduced the original candidate D bytes before substitution. A second trial handed control to ordinary nonlinear C when the projected residual reached twice the original threshold. It used another 2,000–3,000 genuine C steps on three targets and raised the maximum driving difference to 33.10 N. An independent 64-mode trial estimated 13,000 steps for first PFZ and 7,700 for last PFZ, with normal reaction errors of −0.115 and −1.765 N. Including its tangent and C verification, the two individual 64-mode runs took 15.24 and 12.00 s on the shared machine, starting from already computed static equilibria.

The modest angular improvement establishes an observable finite-time effect. The contact-density and driving comparisons rule out adopting either transient approximation as a replacement for the regular C trajectory on this evidence.

## Reproduction

The regular calculated TGM SHA-256 is `3d948709422c7de12aeed8bf69bceeafde2db120365b5566192f3f8cbd1b258a`. The independently solved static-continuation TGM is `9b16357b64cd95c361861029694f5cb0dc3fdcb6a4c02f7963d9a9a2fedf0a35`. The paired input reports are in `tyres/output/target43-reference-3e2bc9e/jobs/tpb743bbfc_44ba_48d3_8a19_02cd167ec614/result.json` and `tyres/output/qsa-continuation-live-e18fe97/result.json`.

To reproduce the driving attribution with these inputs, keep the regular TGM source, combine its LookupV2 and PatchV1 fields with the selected fields of the continuation TGM, and carry the first checksum with R and the second with D for each Patch case. Run every listed programme on both TGMs at its original initial conditions and compare XYZ contact and hub histories. The local ignored experiment directory `tyres/output/patch-finite-response` contains the exact commands in `README.md`, the mode probes `modal_eigen.py`, `modal_tail.py` and `modal_spectrum.py`, and the driving scripts/results `drive_fields.py` / `drive-fields.json`, `drive_split.py` / `drive-split.json` and `drive_transient.py` / `drive-transient.json`. These local scripts require the matching native and archived job fixtures. [Runtime comparison implementation](../../tyres/tools/verify_qsa_full_pair.py)
