# R1d Fy-24: last-bit prepared-link rest length arithmetic

Investigated 2026-11-30. Inputs are the hashed one-point R1d TGM
(`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`),
the retained ModMode analysis PE
(`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
its `tyres/output/reconstruction/modmode-runtime/0x1409917e0.c` and
`0x140997350.c`, and the native profile-inclusive capture at
`tyres/output/reconstruction/r1d-fy24-links-profile-20261130/`.
The native profile bytes have SHA-256
`bcde803ba0d459c8a1ec0834c03e6b1412379635d41d590c684473d8edba3892`.

The original source-prepared 348.15 K profile matched 1,064/1,092 compared
link coefficient doubles. All 28 differences were **rest lengths**; stiffness
and damping already matched bitwise. The rest is the prepared base length
times `pow((current_volume_a+current_volume_b)/
(reference_volume_a+reference_volume_b), 1/3)` in `FUN_1409917e0`.
The native profile saves both volume accumulators per link slot at offsets
`+0x120` and `+0x128`. Comparing those values localized the discrepancy:
546/546 paired reference-volume fields matched, but only 448/546 paired
current-volume fields matched. Recomputing all 273 forward rest lengths with
the **native** volume fields and the unchanged Python `math.pow` matched
273/273 bitwise. `math.cbrt` matched only 175/273 before correction. The
power operation was therefore not the missing operation-order rule.

The native branches use two current-volume expressions. `FUN_140997350.c`
computes `(volume * reference_density) / current_density` with `divsd`
(assembly `0x1409973e3`). In `FUN_1409917e0.c`, the low-angle flag-2 branch
uses this helper for slot 1 and inlined division for slots 0 and 2 (notably
its writes near decompilation lines 561-562 and 592-593). The other inlined
branches form `(volume * reference_density) * (1/current_density)`; examples
are writes near lines 363-364, 480-482 and 622-623. A single-contribution
slot demonstrates the difference: profile 0, slot 3 gives
`0x1.e47d98c992437p-27` with division and the native
`0x1.e47d98c992438p-27` with reciprocal multiplication.

`qsa_source_init.ply_schedule_with_volume_mode` now carries that branch to
`qsa_ply.accumulate_ply`, while `ply_schedule` keeps its existing pair return
shape. With the exact source arithmetic, all 1,092/1,092 compared native
reference/current volume fields match, and all 273/273 forward prepared-link
rest lengths match. The source-only replay from the independently captured
post-bulk state at
`tyres/output/reconstruction/r1d-fy24-links-20261130/` now reproduces
**86,940/86,940 force components bitwise**, maximum error 0 N, across 57,330
link applications. The ignored local report is `link-source-exact-parity.json`
in that capture directory. The profile-inclusive comparator also reports
1,092/1,092 coefficient fields exact after this correction; its updated local
report is `comparison-source-arithmetic.json`.

Reproduce with:

```powershell
python tyres/tools/audit_rf2_link_rest_rounding.py tyres/output/reconstruction/r1d-fy24-links-profile-20261130 --tgm 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1d.tgm'
python tyres/tools/compare_rf2_fy24_link_stage.py tyres/output/reconstruction/r1d-fy24-links-20261130 --tgm 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1d.tgm' --out <fresh-output.json>
```

The targeted ply/source-initializer suite passed 11 tests and 10 subtests.
This establishes these prepared fields and the link force at one R1d Fy test
point. It does not establish every byte of the 49,680-byte profile, all
temperatures/tyres, convergence, or a completed lookup matrix.
