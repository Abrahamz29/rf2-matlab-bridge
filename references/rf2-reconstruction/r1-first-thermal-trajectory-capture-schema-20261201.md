# R1 first thermal trajectory: native capture schema

Status: capture design, 2026-12-01. No new native observation or source-model parity is claimed. This narrows the gap identified in `r1-virgin-thermal-transition-gate-20261130.md`, `r1-constructor-thermal-projection-audit-20261130.md`, and `linked-thermal-gas-audit.md`. Addresses below are ModMode RVAs from retained local `tyres/output/reconstruction/modmode-runtime/0x1409ae430.c`, `0x1409ac770.c`, and `0x14098d510.c`.

## One linked invocation

Hook constructor `9ae430` and retain its runtime pointer/thread. Capture the full state just after its eight nested `98d510` calls and before `9ae430` returns. Also record each constructor `98d510` entry and exit, its sector argument and exact call arguments, to verify the assumed zero timestep and prove whether the five temperatures change. Do not infer the constructor return from the later R1 idle snapshot: 122 temperature vectors have already changed there.

For the same runtime pointer, capture the **first** `9ac770` entry with actual `dt`, then every nested `98d510` entry and exit in caller order, including a zero-call case. Capture before/after `98f150` collision preparation, before/after `989870` contact processing, and before/after `9894d0` gas processing. Keep thread, pointer, invocation ID, hook nesting and monotonic sequence for every packet. A sector entry must consume the preceding packet's output; a later snapshot cannot replace it.

## State payload at each boundary

- All 72×9 thermal cells, ordered by native index: five temperatures, timer, thickness, reciprocal, and four transfer coefficients (`0x00..0x58` of each record). Preserve raw binary64 bytes and hash the whole ordered block.
- All 504 tread-pool records' initialized/evolving fields, especially remaining depth, history `+f0`, wear-grip factor `+f8`, timers, and active/free-list indices. Preserve the active contact list and the contact-to-pool identities before and after collision/contact phases.
- Gas volume/amount/temperature/pressure at `+12b8/+12c0/+12c8` and the associated pressure field, flags `+13d0/+13d1`, sector phase `+3f8`, all eight ten-index sector lists at `+400 + sector*0x60`, and sector heat/accumulator fields including `+58`. Record angular speed, radius `+718`, emissivity `+1250`, gas factor `+1268`, and history inputs `+b58/+b60` at the consuming call.
- Prepared thermal material and gas-Cp table identities and hashes, sector arguments, fixed interval, and incoming gas temperature/factor. Record the exact executable and TGM hashes, initial Kelvin argument and scenario inputs.

## Admission and first comparison

Reject a run with a changed runtime pointer, missing/duplicated phase, unknown hook order, incomplete grid/pool, or mismatched hashes. First compare source `initial_thermal_grid` to the constructor temperature projection; then verify the eight constructor calls and side fields. Replay all first-runtime sectors in order with `thermal_sector_schedule` and `update_sector_thermal`, carrying the produced grid and gas state. Only then compare contact heat/wear and gas/pressure across the first and second runtime calls. The existing 1173-byte linked barrier cannot make this comparison because it omits the 648-cell grid, 504-record pool and relevant call arguments.
