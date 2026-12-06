# C sector frame evidence and verification

Reviewed 2026-12-06. Local retained implementation/ASM and native fixtures;
no new UI/native run.

| Source | Use |
| --- | --- |
| `tyres/tools/runtime_r1_engine.py:_sector` | Actual current orchestration boundary: phase from prior header, Cp/gas factor, lagged spin, sector loop and final state writes. |
| `tyres/reconstruction/runtime_thermal_schedule.py` | 9ac770 fixed-point increment `round(dt*98304000)`, phase masking and ordered sector selection. |
| `tyres/reconstruction/runtime_sector_mass.py` | Ordered source mass/first-moment/inertia sums. Retained `modmode-runtime/0x14098d510.asm` includes mass arithmetic at 0x14098d610–0x14098d629. |
| `tyres/reconstruction/runtime_sector_thermal.py` | Complete source thermal update and precise ordering; freeze old inner/outer temperatures, boundary writes, fixed ambient and radiation constant. |
| `tyres/reconstruction/runtime_heat_wear.py:transfer_depth_heat` | Four old-temperature differences before five depth writes. |
| `tyres/reconstruction/runtime_sector_pow.py` | Native float32 log/exp polynomial constants, nearest-even conversion and bit-decomposed exponent. |
| `tyres/output/reconstruction/modmode-runtime/0x14098d510.c` and `.asm` | Retained native sector algorithm underlying the source reconstruction. |
| `tyres/output/reconstruction/runtime-stage-profile-20261206.txt` | Fresh warm64 current hybrid-pool profile; no reuse of older bottleneck measurements. |
| `tyres/output/reconstruction/r1-heldout045-slip25-native16-20261205-run1` | Independent retained native phase/state oracle used after the source carried-state gate. |
| `tyres/output/reconstruction/runtime-c-sector-frame-20261206/report.json` | Actual 304 raw carried states, native16, branch/power/atomicity tests and adapter-inclusive timings. |
| `tyres/output/tyrecore-sector-frame-final-20261206/manifest.json` | Isolated strict compiler command, source hashes and DLL hash. Existing shared core sources not modified. |

The source and native checks cover the established R1 scenes. The kernel uses
explicit materials/angles and state buffers and can be integrated with other
admitted constructors; this does not establish arbitrary-tyre native parity.
Observed stage speed must be separated from noisy whole-hybrid timings and
setup cost. No new structural solve is involved in this milestone.
