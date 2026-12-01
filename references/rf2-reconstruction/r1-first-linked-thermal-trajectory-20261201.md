# R1: first linked constructor and realtime step

Observed 2026-12-01 in the fresh tTool run
`tyres/output/reconstruction/r1-first-thermal-trajectory-20261201-run1/`.
The executable SHA-256 is `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the loaded R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The recorder bound all 25 packets to runtime `0x1b478944bd8` and thread 54180.
An independent rerun of `validate_directory` accepted their hashes, sizes,
648 grid-pointer identities, allocation stability, and phase order; its
record list equalled the saved manifest. These are native observations from
one process, not a complete source-only thermal replay.

The first constructor-sector entry, before any of the eight `98d510`
calls, has 298.15 K at all five depths of all 648 cells. Comparing its raw
binary64 fields against `initial_thermal_grid(source_thermal_materials(R1),
298.15)` yielded **7,776/7,776 bitwise equal values**: five temperatures,
remaining time, thickness, reciprocal thickness, and four coupling
coefficients per cell. This closes the virgin-grid comparison left open by
`runtime-initial-thermal-grid-20261130.md`, whose later snapshot had already
heated 122 cell vectors.

Each of the eight constructor-sector calls leaves all 3,240 grid
temperatures unchanged and sets exactly 63 more tread-pool timers from zero
to 0.005333333333333333 s. The eight 63-record groups are disjoint, so all
504 pool timers have that value when `9ae430` returns. Each call also changes
its sector-record field at `0x450 + sector*0x60`. The constructor's return
changes additional runtime-header bytes after the eighth nested call; those
side fields have not yet been reproduced from source. Constructor return and
first runtime entry have identical captured payloads.

The first `9ac770` invocation has observed `dt = 1/2400 s`. Its phase stream
is collision entry/exit, contact entry/exit, gas entry/exit, then runtime
return; **no runtime `98d510` sector call** occurs. All 648 cells retain
their full 12-field thermal state throughout this step. The active-contact
count remains zero. Collision changes runtime-header bytes, and contact
processing changes header and prepared-material-buffer bytes, but neither
changes the captured grid or pool. This absence of heat in one zero-contact,
zero-sector step says nothing about a later heating/wear step.

At gas-call entry, volume is 0.02422534039196296 m³, amount is
2.4560436592588992 mol, temperature is 298.15 K, and absolute pressure is
251325.0 Pa. At gas-call exit, volume is 0.02423436026050665 m³,
temperature is 298.1056331063041 K, and pressure is 251194.073425222 Pa;
amount is unchanged. The gas fields remain at these values at runtime return.
Thus the first linked native transition already exercises gas/lookup
feedback even without a sector-temperature update. Its exact source-only
`runtime_gas_pressure` replay remains to be checked with the same call's
lookup and Cp inputs; matching the earlier isolated gas trace would not
establish that link.

Source and reproduction: local retained ModMode listings
`tyres/output/reconstruction/modmode-runtime/0x1409ae430.c`,
`0x1409ac770.c`, `0x14098d510.c`; packet and validator
`tyres/tools/capture_r1_first_thermal_trajectory.py`; source producers
`tyres/reconstruction/runtime_source_thermal.py` and
`runtime_initial_thermal_grid.py`. No external source was used. The packets
read memory ranges sequentially without freezing all threads, so full
process atomicity is not claimed. A second same-process runtime invocation
with an actual sector call and contacts is needed to validate integrated
thermal, wear, and gas feedback.
