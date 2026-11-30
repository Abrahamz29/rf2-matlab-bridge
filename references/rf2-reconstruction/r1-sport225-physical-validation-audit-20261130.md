# R1 and Sport225: physical validation data boundary (2026-11-30)

Read-only inventory of local files under `tyres/` and `references/`, including
ignored `tyres/output/`. This is an inventory, not an experiment. The detailed
R1 channel and duplicate-row audit remains in
`r1-measurement-validation-inventory.md` and
`r1-measurement-inventory-20261129.json`.

| Source | Locally observed content | Evidentiary role |
| --- | --- | --- |
| `tyres/output/reconstruction/r1_baseline_20261122/CustomRealtimeTable.csv` (SHA-256 `4d55e62bcd202ac77bc3ab67ea77d842bd08df288df382f6b450409f22fcb733`) | 6 tTool rows, 3 unloaded and 3 nominally 3725 N | Simulator repeatability and loaded radius/force, not a real tyre measurement. |
| `tyres/output/reconstruction/r1_load_settling_20261122/CustomRealtimeTable.csv` (SHA-256 `a04a7a66396189602e9b6f03051621fc21ba106396c7bdbdea108caed3daeea7`) | 12 rows, 6 repeated baseline prefix and 6 new load/window observations | Three load levels with two saved windows; no continuous time trace. |
| `tyres/output/reconstruction/r1_lateral_velocity_20261122/CustomRealtimeTable.csv` (SHA-256 `2201beb7d0c9cf3cb441261603c8752a7a204d28ee4fdca640f3dbebab3f18f5`) | 19 rows, 12 repeated earlier prefix and 7 new lateral-speed observations | Limited tTool Fy/moment response at one pressure/temperature/load setup; longitudinal slip was nonzero. |
| `tyres/scenarios/ttool/results/something_2026_05_21_23_37_04/CustomRealtimeTable.csv` (SHA-256 `347cbb80abb1b4d83e1b3de6c45b2aae9587beb5c9152625974a7e7fa054bc28`) | 20 tTool rows with no accepted R1 or Sport225 source hash and zero vertical force | Neither tyre's measured load/pressure/temperature validation. |
| `tyres/scenarios/slip_angle_5000N_minus12_to_12deg.csv` and its `_results_template.csv` | 25 scenario/template rows each | Proposed inputs and blank results, not observations. |
| Sport225 native QSA/Patch captures under `tyres/output/reconstruction/sport225-*` | Native solver states, forces, matrix and generated lookup/Patch records | Strong software reconstruction oracles; no external force-rig measurements. |
| `references/rmod-k/site/assets/images__stories__media__downloads__measurements__Date_Measurement_Package_Request_Example.xlsx` | Measurement-package request example | Documentation/template, not a measured R1/Sport225 dataset. |

The three R1 CSVs contain **19 unique tTool test observations** after shared
prefixes are removed. The local inventory contains **no independently measured
R1 or Sport225 force/moment, transient, thermal or wear dataset** with verified
tyre identity and calibration. A stock TGM lookup is a model output, not an
independent observation. Bitwise agreement with tTool establishes software
parity for its specified fixture and boundary, not physical accuracy.

## Smallest useful external validation package

For either tyre, record exact tyre/compound, rim, tread state, inflation
reference and sensor calibration. Measure synchronized actual load, inflation
pressure, carcass/tread and ambient temperatures, wheel speed, effective
rolling radius, slip angle, slip ratio, camber, Fx/Fy/Fz and Mx/My/Mz with
coordinate and sign definitions plus sample timestamps. A minimal steady-state
set has a zero-slip baseline, controlled positive/negative lateral and
longitudinal sweeps through the peak and post-peak at two loads and two
pressures, with settled-window and uncertainty rules. One combined-slip
slice tests coupling. A slip step or cleat event with raw time series tests
transients; a repeated run with recorded temperature and wear/depth history
tests thermal and degradation response. Compare the same conditions first to
the unmodified native model, then to source reconstruction. This separates
physical model error from reconstruction error.

The existing R1 CSVs can already check deterministic tTool repeatability,
three discrete load/deflection points, and a seven-point mixed-slip lateral
response. They cannot establish a pure `Fy(alpha)` curve, relaxation length,
pressure/temperature sensitivity, wear law, or real-tyre fidelity. There is
no comparable Sport225 CSV series in the local inventory.
