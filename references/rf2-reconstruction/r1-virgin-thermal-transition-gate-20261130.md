# R1 thermal state: initializer to first runtime update

Audited 2026-11-30 from retained local ModMode listings
`tyres/output/reconstruction/modmode-runtime/0x1409ae430.c`,
`0x1409ac770.c` and `0x14098d510.c`, plus the existing
`runtime-initial-thermal-grid-20261130.md`, `runtime-sector-thermal.md`,
`thermal-wear-completion-audit-20261130.md` and saved R1 sector/linked captures.
No new native process, binary inspection or external source was used.

The source now constructs the 72×9 initial thermal records with source-backed
thickness, reciprocal and four transfer coefficients. **Before `9ae430`
returns, it calls `98d510` eight times** from `0x1409ae430.c:1928–1954`.
The retained ASM at `0x1409b26c2..0x1409b26e3` copies its zeroed `XMM13`
into `XMM2/XMM3` and stack slots `+0x20/+0x30`; it does not establish every
formal parameter in the decompiler's seven-argument signature. The caller
also builds the eight ten-index
sector records. The source translation has not replayed these constructor
calls, so its uniform five-temperature vector describes the initial field
writes, not a proven return state. The later R1 snapshot
matches all 648 of each static field, but 122 five-temperature vectors have
already changed; it is not a virgin post-`9ae430` packet. The existing
`runtime_sector_thermal.py` reproduces one captured sector update when the
complete **pre-update** 90 cell states, ten angular indices, gas and material
inputs are supplied. These two separate checks cannot be chained into an
independently validated first runtime step: no retained capture links the
initializer's output to that sector call in the same invocation.

The first `9ac770` call can run `98f150` collision preparation **before**
thermal sector processing. Its sector loop then computes a target phase from
the actual `dt` and may call `98d510` zero, once or multiple times (retained
`0x1409ac770.c:134–160`). A single selected-sector snapshot therefore does
not establish the whole first update. Every nested call must be ordered and
associated with the same runtime pointer/thread; one call's gas temperature
and cell outputs become the next call's inputs. Contact force processing
`989870` follows the sector loop, then gas/pressure processing `9894d0`.

## Minimal linked native oracle

For one fresh R1 load, record the exact TGM/executable hashes, the initializer
temperature argument, a packet immediately **before the first constructor
`98d510` call**, and one **after `9ae430` returns** and before any runtime
update. Capture each of the eight constructor sector calls' entry/exit
identity and affected-state hashes to show whether these constructor calls
change thermal fields. These packets need all 648 ordered thermal records
(five temperatures, timer, thickness, reciprocal and four couplings), the 504 tread-pool records'
explicitly initialized fields (including history `f0` and grip `f8`) and
pool/active-list indices, gas
`12b8/12c0/12c8`, flags `13d0/13d1`, sector phase `3f8`, the eight ten-index
sector lists at `400+sector*60`, plus the material and Cp-table identities.
The source already initializes gas amount from the declared volume, gauge
pressure and Kelvin temperature; retain its native value to check the same
scenario and operation order (`tyres/reconstruction/gas_state.py`,
`0x1409ae430.c:1886–1888`).

At the **first** `9ac770` entry, record actual `dt`, frame/run identity,
thermal phase, angular velocity, gas and contact state. Capture the full
thermal grid and active contact list again immediately before the first
`98d510` call, after collision preparation. At each `98d510` entry and exit,
retain its sector argument, fixed interval, incoming gas temperature and gas
factor, selected ten-cell records, sector fields `18..58`, flags, and exact
material/Cp inputs. Include a zero-call case explicitly in the run manifest.
Finally capture the grid, pool, gas and phase after the sector loop and after
`989870/9894d0` separately. Hash and check each packet, pointer, thread,
chronology and source identity before comparing values.

First compare source construction to the pre-constructor-sector packet, then
account for all eight initialization calls before comparing the post-return
state. Compare the collision boundary without substituting later state. Replay **all**
selected sectors in caller order with `thermal_sector_schedule` and
`update_sector_thermal`, carrying the source-produced grid and gas state
between calls. Only after that compare contact heat/wear and pressure across
two successive steps. A mismatch should be attributed to its first measured
phase, not inferred from the later idle snapshot. Independent real-tyre
temperature/wear measurements remain a separate physical-validity gate.
