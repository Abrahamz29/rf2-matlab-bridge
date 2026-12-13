# Slick 1975 locale repair, 2026-12-13

| Artifact | SHA-256 |
|---|---|
| [Archived TGM](../../tyres/input/tgm/G_9.2-20.0-13x10_Soft_Slick_1975.tgm) | `f668b0a5ab53669901c858c9e0ac989e11a25af2fd3905bbbd91ea3296d1f75f` |
| [Source workbook](<../../input/TGM Gen V0.33 - GY F1 1975 Front copy.ods>) | `7ba6fe06babe28b47c7eb5ed08a869b271f198c396b1fea27f6b04187ab9057a` |
| Recovered source-only TGM | `c3b4ff755dacd8443f82c534589b6cdb361c54065aea18c28f8b09ecb53e6def` |

The [repair utility](../../tyres/tools/repair_slick1975_locale.py) reads both tracked sources by hash. It changes 5,162 decimal comma bytes in 1,349 declarations, preserving digits, signs, exponent tokens and field separators. It writes a new TGM and verifies its fixed hash and source admission. The original 75-node, two-layer, 238-section mesh and all pressure, temperature and squared-speed values remain in the source.

The 74 six-token geometry records have only one partition into three fields. At the center of the profile the original integer zero is followed by two localized decimals. The existing physical field bounds and tuple widths yield one partition for the 150 `BulkMaterial` rows. When a declaration has multiple possible partitions, its exact text must occur in a workbook formula's cached output. The restored boundaries must agree with the typed numeric cells. For scientific notation in the third material field, the utility keeps the stored token and uses the surrounding typed values to identify its boundaries. For example, `Construction!C31` joins a distinct density of `1161.5` with the stored modulus token `2e9`. Re-evaluating the workbook changes the display of some values and therefore cannot directly replace those values in the archived TGM.

```powershell
python -B tyres/tools/repair_slick1975_locale.py --out tyres/output/slick1975-repaired-source.tgm
```

The recovered source passes strict parsing and Patch sweep admission on its original 5 × 3 × 4 raster. Source preparation evaluated gas heat capacity at all six declared temperatures and computed all nine thermal regions. The archived `LookupV2` has a valid CRC and a length of 174,720 bytes. The declared 75-node, 60-point raster requires 155,520 bytes. The repaired source omits `LookupV2` and `PatchV1` for the fresh build. This repair verifies the source format. Full convergence, lookup generation and force and moment comparison require separate runs.
