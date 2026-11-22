# Removed-material sector mass and inertia

2026-11-23. Native Mod Mode14098d510 instructions98d569..98dbe0,
retained ASM and hybrid identity in `modmode-evidence-index.json`.

The function zeros seven doubles at sector18/20/28/30/38/40/48, then visits
the first nine angular cells and all seven tread material records in ascending
order. The tenth cell participates in thermal coupling only, not mass sums.
Material base is runtime1248+(treadIndex+1)*1cf8. Contact thickness is read
from runtime708+(cell*7+treadIndex)*108+30. Sidewalls are excluded.

For each tread point:

```
dm = (M68 - remainingThickness30) * Ma0
x = Ma8
y = Mb0 * sinCenter
z = Mb0 * cosCenter
mx = x*dm; my = y*dm; mz = z*dm
xx = x*mx; yy = y*my; zz = z*mz
sector18 = dm + sector18
sector20 = mx + sector20
sector28 = my + sector28
sector30 = mz + sector30
sector38 = (zz+yy) + sector38
sector40 = (zz+xx) + sector40
sector48 = (yy+xx) + sector48
```

Do not replace x*(x*dm) by (x*x)*dm. Native does not clamp dm to zero;
signed thickness differences are preserved. Outputs are removed-material
contributions, not the total tyre mass or full inertia tensor.

Center pair comes from global141645b50+cell*30 hexadecimal, two doubles
(sin,cos). For a relocated image use moduleBase+1645b50+cell*30. This is the
third pair in the existing three-sample geometry table. Its source constructor
uses angle=(double(cell)*6.283185307179586)*0.013888888888888888, followed by
native CRT sin/cos. The disk-backed hybrid does not establish initialized
runtime data; use bounded live pairs for a native comparison. Host-generated
`geometry_sample_pairs(cell)[2]` remains an explicitly weaker alternative.

Implementation: `tyres/reconstruction/runtime_sector_mass.py`. Six analytic
tests cover zero wear, one removed mass, rotated coordinates, tenth-cell
exclusion, signed difference and rejected invalid input.

## Native positive-wear comparison

The R1 pair `r1-native-mass-before-20261123/qsa-snapshot.json` to
`r1-native-mass-after-20261123/qsa-snapshot.json`, under
`tyres/output/reconstruction/`, advances491520→532480 and selects sector0.
All seven fields18..48 match exactly, with19 nonzero removed-material
contributions. Removed mass is1.435974007405831e-7kg. This validates nonzero
first moments and all three diagonal inertia sums, not merely a zero-wear case.

Before SHA256:1409b1c3059cc05baa2340f8a8d9f9afe59cc9a54363dd12c29d296f26d10130.
After SHA256:386862be5de699334893cd49e064e5a4455b33570cb33745643332eb21c6f2f4.
CLI: `tyres/tools/compare_native_sector_mass.py BEFORE AFTER --output REPORT`.
Report: `tyres/output/reconstruction/r1-sector-mass-comparison.json`.
The comparison requires stable prepared materials and captured native center
pairs, exact phase progression, source/controller identity and unique648 input
states. It uses pre-step thickness: subsequent contact abrasion must not be
substituted. Total tyre inertia and the later inertia assembly are not asserted.
