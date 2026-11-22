# Stored lookup to runtime table

Implemented in `tyres/reconstruction/runtime_table.py`, using Dedicated native
functions0x140501be0,0x1404f2cb0,0x1404f43b0 and0x1404f4150. Evidence helpers are
in `tyres/output/reconstruction/dedicated-reader-evidence-next.json`; earlier
core observations are in the existing dedicated evidence bundle/index.

## Reconstructed procedure

1. Compute incoming and reverse outgoing geometry-segment angles. Form the
   normal angle using the positive half-angle and pi/2, including endpoint rules.
2. Find signed angle crossings of +/-RealtimeCamberLimit, wrapping differences
   to[-pi,pi). Choose crossings nearest node-count/3 and2*node-count/3.
3. Clamp fractional boundaries by1e-9 from endpoints. Partition undeformed
   geometry arc length between them into seven equal cells; capture cell centers
   as source segment index and fractional position. The auxiliary material and
   Patch averaging performed by the same native helper is not needed for these
   descriptors and is outside this module.
4. Per condition copy24 source doubles to float32. For each of seven descriptors,
   linearly interpolate four doubles between adjacent source nodes; scale the
   first two coordinates by the explicit two scale inputs. Normalize the last
   two components, or use(0,-1) for zero norm. Cast results to float32.
5. Optional inertia metadata override and subsequent float32 multipliers affect
   fields0..2 and5..7 exactly as in the end of0x140501be0. Original metadata inputs
   are required explicitly when selecting an override.

The result is52 floats per condition. No placeholder padding or arbitrary
seven-node selection is used. Full thermodynamic/material runtime initialization
elsewhere in0x140501be0 is not reproduced by this table builder.

## R1 reproducible numerical report

```powershell
python -B tyres/tools/build_runtime_table.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-runtime52.json
python -B -m unittest discover -s tyres/tools -p test_runtime_table.py -v
```

R1 crossings:18.326270483305116 and49.673729516694884. Selected segment indices:
20,25,29,33,38,42,47; center sample33+0.9999999999999979. There are60 rows and52
columns. First-condition central second coordinate is-0.2872287333011627.
The seven coordinate pairs and normals are symmetric within float32 accuracy.
Eight tests verify equal arc cells, angle crossings, normal fallback/scaling,
inertia adjustments, the real R1 table, and invalid boundaries/indices.

These are numerical self-consistency measurements and static-code comparisons,
not live original-process output matches. The CLI explicitly reports identity
coordinate scales/inertia multipliers and no inertia override; the Python API
accepts explicit settings. The scope is the initial lookup conversion only.
Missing crossings and degenerate geometry are rejected offline rather than
reproducing native sentinel fallback on malformed inputs.


Review hardening: CLI admission now uses `tgm_input.load_tgm().require_valid()`;
Geometry must be a finite three-value tuple, QSA scalar/Realtime tuples are
parsed strictly, output cannot equal the input path, and the report includes
source SHA-256. SizeMultiplier and MassInertiaMultiplier are read explicitly
from the TGM, not assumed to be identity. Reader mapping is Realtime+0x78/+0x80
for SizeMultiplier, +0x58/+0x60/+0x68/+0x70 for mass/inertia multipliers, and
+0/+8/+0x10/+0x18 for TemporaryRingMassInertia. An absent temporary override is
reported as no explicit override; its native constructor default still requires
independent confirmation. Positive explicit inertia triples activate the observed
override branch, using RingInertiaStandard and TotalInertiaStandard metadata.
R1 explicitly declares SizeMultiplier(1,1) and MassInertiaMultiplier(1,1,1,1).
