# Source descriptor material area

2026-11-22. Native evidence: ModMode `140995230` descriptor construction and `1409ae430` runtime initialization, local exports under `tyres/output/reconstruction/modmode-runtime/`. The source adapter is `tyres/reconstruction/runtime_source_area.py`.

The adapter reuses `qsa_geometry.geometry_from_tgm`, `runtime_table.find_tread_crossings/select_seven_nodes`, and the existing thermal-region arc-width routines. Descriptor98 is inner-profile arc width and descriptora0 is outer-profile arc width. Both integrate between the same fractional crossings; all seven tread descriptors receive the full respective one-seventh width. Only traversal to the center uses half-width. Radius interpolation uses the selected outer-arc center for both source surfaces, followed by SizeMultiplier's second component. `descriptor_area` preserves the native subtraction/addition sequence before multiplying the resulting outer circumference arc by the width.

Admission requires strict valid source, explicit RealtimeCamberLimit, and no unimplemented Mirror/Inlay expansion. InnerGeometryOverride is supported through the existing source geometry constructor. Python libm rounding remains a limitation. Assembly 995896/99589e confirms multiplication by the double constant 1/7; the shared region-width and sample routines now preserve that operation. Source execution alone is not native descriptor validation.

The retained reader `tyres/output/reconstruction/modmode-runtime/0x1409a6550.c`
recognizes `[MirrorNodesAbove]` as a **section** at lines 306–321 and passes
`ComplementPlyAngles` to `FUN_140997ed0`. Checking assignment keys alone
missed this directive. `source_material_areas` now rejects mirror/inlay
section names as well as matching keys before producing areas. The body of
`FUN_140997ed0` is not in the retained source set, and no mirror TGM/native
descriptor pair is available; a numerical expansion would be conjectural.
The same section-level admission check now protects
`qsa_source_init.initialize_source` and
`runtime_source_thermal.source_thermal_materials`; their source geometry and
thermal outputs must not silently use the unexpanded half-profile.

`sport-source-material-areas.json` records a withheld valid BFGoodrich Sport source and seven symmetric positive areas. `modern-slick-source-material-areas.json` records the actual M 30-65-18x12 Slick S7H 2009 source with both per-unit-area flags enabled, source SHA256, descriptor centers/widths/areas and downstream constants. No native captures of these tyres were used to fit the results.

Verification: `python -m unittest tyres.tools.test_runtime_source_area tyres.tools.test_runtime_source_constants` passes 11 tests, including real legacy and modern sources, explicit modern fixture, missing-camber rejection, source alias order and downstream spring production.

Independent R1 capture now validates all seven descriptor widths (+20), circumferential arcs (+48), their areas and inverse areas (+50):28/28 values match exactly. Report `r1-native-source-areas-20261122.json` contains source traces and the capture hash. Reproduce with `tyres/tools/compare_native_material_areas.py`. This validates R1 initialization; native Sport and modern-Slick comparisons remain outstanding.
