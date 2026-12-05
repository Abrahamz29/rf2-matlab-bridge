# R1 source material thermal weight 0x98

Checked 2026-12-05 against retained ModMode
`tyres/output/reconstruction/modmode-runtime/0x1409ae430.c:1340–1342`
and the linked R1 sector material packet
`tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1/thermal/028.bin`.
No live process was used. The pinned R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.

Material `+0x98` is the bulk mass weight of one angular cell. For each of
the nine material regions, including both sidewalls, native construction is
`(((width[0]+width[1])*0.5 * bulk_density) * ((arc[0]+arc[1])*0.5)) *
bulk_thickness`. The two widths and arcs come from the TGM-derived region
geometry; density and thickness come from the integrated bulk descriptor.
This is the assignment to `pdVar28[0x13]` in the retained constructor.

The neighboring assignments at `0x1409ae430.c:1343–1350` construct the
removed-material constants: `+0x68` remaining tread depth, `+0xa0` mass
per removed-depth metre, and `+0xa8/+0xb0` axial/radial location at the
depth fraction `(total_thickness − remaining_depth/2)/total_thickness`.
They use the same TGM geometry, scaled inner/outer profile coordinates,
integrated tread density, and prepared inner/outer widths and arcs.

`tyres/reconstruction/runtime_source_sector_weight.py` generates all nine
bulk weights, all 36 removed-material constants and the runtime `+0x3f0`
temperature normalizer. The latter is the
reciprocal of a left-associated sum of each weight multiplied by nine in
each of eight sectors. The checker
`tyres/tools/compare_r1_source_material_98.py` reports 9/9 weights and the
normalizer bitwise equal, plus 36/36 removed-material constants bitwise
equal to the linked native packet:
`tyres/output/reconstruction/r1-source-material-mass-final-20261205.json`.
