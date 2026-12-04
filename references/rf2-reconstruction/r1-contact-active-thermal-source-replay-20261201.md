# R1: first contact-active thermal sector and gas, linked native/source replay

Observed 2026-12-01 in the same-process 35-packet capture
`tyres/output/reconstruction/r1-contact-active-thermal-20261201-run1/`.
The logical-cell and wear-field delta report is
`tyres/output/reconstruction/r1-contact-active-thermal-20261201-analysis-v3.json`,
made with `tyres/tools/analyze_r1_contact_thermal_trajectory.py`.
The post-run Python validator initially rejected a change of all five
thermal-allocation pointers between constructor return (packet 16) and first
runtime entry (packet 17). Inspection showed each constructor allocation is
stable across packets 0–16 and each runtime allocation stable across 17–34.
The validator now checks these epochs separately and records every changed
pointer in the manifest. All 648 logical cells retain their 12 initial
binary64 fields across the allocation transition, **7,776/7,776 exact**.
The same TGM-derived virgin grid also matches packet 0 at 7,776/7,776 fields.
The raw range/pointer-grid/hash checks pass for every packet. Executable
SHA-256 is `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The captured 60×52 prepared volume table has SHA-256
`5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518`,
equal to the TGM-derived table.

The first runtime step begins with zero active contacts; collision reports 41,
and the contact phase leaves 41. Its contact phase changes the five
temperature depths and remaining timer at three tread cells: angular cell 18,
materials 3–5. The largest T3 change is about `0.000213381779 K`. The second
runtime step starts with 41 active contacts and collision reports 43. It calls
sector 1, whose ten angular cells are 9–18, with thermal and wear flags on and
43 active contacts. The sector itself changes T0 in 86 cells and T1 in 18;
no T2–T4 or thickness changes at that boundary. The sector gas temperature
changes from `298.11280701866616 K` to `298.11281651578196 K`. The following
contact phase again changes cells (18,3–5). The gas phase finally changes
volume from `0.02423290147428014` to `0.0242329923861862 m³`, gas
temperature to `298.1123694182575 K`, and absolute pressure to
`251213.9290899628 Pa`. No tread thickness, history `+0xf0`, or wear-grip
`+0xf8` field changes in the measured sector/contact pairs. Enabled wear is
therefore **not** evidence of a positive wear increment in this run.

The exact-source sector comparison is
`tyres/output/reconstruction/r1-contact-active-sector-source-comparison-20261201-v2.json`,
made with `tyres/tools/compare_r1_contact_sector_source.py`. Of the 21 material
fields per group used by `runtime_sector_thermal`, **180/180** fields are
reproduced from the pinned TGM and match their current native packet bitwise;
the nine `+0x98` material weights remain captured. With the captured current
cells, timers, histories, sector heat, Cp boundary policy and control state,
the source
sector matches **450/450 temperatures, 70/70 timers, 70/70 histories, 90/90
thickness/reciprocal pairs, 90/90 coupling quadruples**, sector weighted
temperature, heat reset and gas-temperature output bitwise. It must use the
angular velocity at runtime **step entry** (magnitude
`32.20636943816293 rad/s`). Substituting the later sector-entry angular
velocity yields only 369/450 exact temperatures and a different gas result.
The sector replay now verifies the TGM-derived 18 Cp scalars and gas factor
bitwise against the same-sector packet before using them. The four-float Cp
boundary policy still comes from that packet. This establishes the relevant
angular-velocity input epoch rather than a fitted correction.

The subsequent gas replay is
`tyres/output/reconstruction/r1-contact-active-gas-source-comparison-20261201.json`,
made with `tyres/tools/compare_r1_contact_gas_source.py`. Current-process
volume axes and all 3,120 prepared float32 table values match the TGM-derived
table. Source Cp axis/values (18 binary64 fields) and the source molar-mass
factor match the current gas-entry packet. Nine source volume queries reproduce
the native gas-leave **volume, amount, temperature and pressure 4/4 bitwise**.

This is the first linked native observation and exact bounded replay of a
contact-active sector followed by gas. The preceding collision, contact
admission, force/bristle heat and incoming rigid/gas state are still supplied
by the native packets; full source-only multistep thermal/wear dynamics remain
open. The packets are sequential reads of multiple allocations, so full
thread-atomicity is not claimed. A nonzero active-contact list is also not a
count of force-bearing bristles.

Reproduce from repository root:

```powershell
python -B tyres/tools/test_capture_r1_contact_thermal_trajectory.py
python -B tyres/tools/analyze_r1_contact_thermal_trajectory.py tyres/output/reconstruction/r1-contact-active-thermal-20261201-run1
python -B tyres/tools/compare_r1_contact_sector_source.py tyres/output/reconstruction/r1-contact-active-thermal-20261201-run1
python -B tyres/tools/compare_r1_contact_gas_source.py tyres/output/reconstruction/r1-contact-active-thermal-20261201-run1
```

Sources are the pinned local R1 TGM, the retained ModMode phase packets and
local source modules. No external source was used.
