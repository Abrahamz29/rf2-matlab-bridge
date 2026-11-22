# Source-driven mass and link initialization

`qsa_source_init.initialize_source` now connects strict TGM input to inner
geometry, eight directional ply slots, structural mesh, ten-tetrahedron bulk
mass integration, displaced inner-layer bulk mass and paired finalized links.
The native snapshot is never an input to initialization; the separate audit
uses it only as comparison ground truth.

For each inner profile node, eight neighbor vectors follow the native stencil.
The projected-width helper9976f0 produces eight geometric weights. Four angle
boundaries are `atan2(L2,L0)`, `atan2(L2,-L4)`, `atan2(L6,L4)`,
`atan2(L6,-L0)`; missing L2 or L6 uses L0. Their argument order was checked
against9917e0 assembly. Ply degrees convert with0.017453292519943295.
Flags bit2 distributes along directions0→1→2→3→4; bit1 along4→5→6→7→0.
Each interval linearly divides its contributions between neighboring direction
weights. The native0,pi/2,pi branch boundaries and flag order are retained.

Material rows are sampled at298.15K for reference density, and at the requested
current temperature for stiffness, compression and expanded volume. PlyParams
and following PlyMaterial declarations retain source sequence. Geometry and
materials come from the strict parser, not parsed lookup payloads.

Bulk mass uses the existing native ten-tetrahedron topology in section, layer,
profile order. Reference bulk density is the mean of adjacent profile samples.
Each state mass starts at FLT_MIN. Only layer0 receives the native replacement
`mass=(1-ply_volume/bulk_node_volume*DisplaceBulkMassWithPly)*mass+ply_mass`.
No global mass rescaling is introduced. Opposite ply slots are paired with
the adjacent profile and reduced-mass critical damping; rest lengths receive
the native cube-root reference/current-volume factor.

Comparison with the idle-verified R1 capture gives:

| Field | Exact comparisons | Maximum absolute difference |
|---|---:|---:|
| Final tension stiffness |546/546|0|
| Final compression stiffness |546/546|0|
| Damping |546/546|0|
| Reference slot volume sum |546/546|0|
| Current slot volume sum |440/546|6.6174e-24|
| State mass |26886/28980|8.6736e-19kg|

All transition flags match. Sequential total mass is exactly the stored
8.409968908207121kg. Details, source/capture hashes and comparison positions
are in `references/rf2-reconstruction/r1_source_initialization_20261122.json`.
Reproduce with `python -B tyres/tools/compare_source_qsa_initialization.py
tyres/output/reconstruction/r1-native-qsa-idleverified-20261122/qsa-snapshot.json
--out REPORT.json` on one line. Five focused tests cover angle/flags boundaries,
the independent R1 mass/link result, invalid dimensions/temperature/directives,
reversed endpoint ordering of paired rest lengths, and a real bulk-material
row extrapolated below its axis at250K.

Limits: current code consolidates inlined9917e0 ply formulas through997350;
current-volume last-bit differences are measured rather than hidden. Python
libm is not a bit-identical replacement for target transcendental functions.
The validated source has explicit69 nodes and2 layers. Mirror directives and
single-layer bulk initialization are explicitly rejected. Source initialization
uses the native material helper with linear extrapolation and float32 bounds
`(1,-FLT_MAX,1,+FLT_MAX)`, recovered from constructors0b18c0/reader9a6550.
The general MaterialTable API still defaults to clamping. The tread radial spring field
profile+2c8 and native bulk record construction are not outputs of this module.
These results validate initialized masses and links on R1, not structural
equilibrium, force history or the whole tyre model.

Sources: retained ModMode9917e0,997350,9976f0 and9917e0 assembly; source hashes
are recorded in qsa_ply_sources.json. Geometry, material interpolation and bulk
mass helper evidence are documented with their corresponding modules.
