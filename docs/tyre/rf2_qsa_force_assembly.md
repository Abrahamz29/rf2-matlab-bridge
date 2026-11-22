# Ordered native force assembly

`tyres/reconstruction/qsa_force_assembly.py` composes prepared primitives in
the ModMode `0x1400b82e0` sequence. It accepts current positions, velocities,
masses, reference geometry, fully prepared bulk records and link coefficients.
It does not infer material coefficients or claim a complete QSA solver.

The sequence is:

1. Feedback/automatic width (`991540`), selection (`991460`), distribution
   reciprocals (`0b9ea0`) and per-state initial forces (`987ac0`).
2. Bulk groups (`0ba210`) in colors 0 through 7, optionally updating rotations
   (`998610`) before evaluating each cell (`998380`).
3. Inner-layer links: section ascending, profile ascending, first four
   neighbour slots. Elastic and viscous updates remain separate via
   `accumulate_link`.
4. Boundary pressure: section ascending, inner layer then outer layer,
   profile 0 through N-2. Inner uses negative supplied inner pressure;
   outer uses supplied outer pressure. Intermediate layers receive no pressure.
5. Positional anchors: section, profile, then layer; zero stiffness skips.
6. Plane contact: section then profile, outer layer only. Return the resulting
   scalar contact magnitudes separately from vector forces.

The native pressure factor multiplies by `0.08333333333333333`; replacing this
with division by 12 can change the last bit. The pressure primitive now retains
that multiply and has a regression case exposing the distinction.

`group_bulk_cells` follows the end of `9917e0`: cells are inserted in
section/layer/profile order into color
`(profile & 1) + 2*(layer & 1) + 4*(section & 1)`.
The assembler validates complete cell coverage, correct node ordering and
insertion order. Native processing parallelizes within each color; the reference
serializes these disjoint cells. The offline entry point requires even section
count at least four, because odd periodic counts can make same-color cells
overlap and expose native scheduling-dependent accumulation. It also requires
at least two layers: the decompiled boundary loop advances by layers-1.
These admission guards are explicitly offline policy.

`ForceAssemblyResult` contains final forces, plane magnitudes, feedback,
selection, reciprocals and updated bulk records. By default its `stages` map
captures initial forces, each bulk color, links, pressure, anchors and final
contact, allowing the intermediate calculations to be inspected. Disable
`capture_stages` for large arrays if copies are unnecessary.

Evidence inspected 2026-11-22:
`tyres/output/reconstruction/modmode-runtime/0x1400b82e0.c`,
`0x1400ba210.c`, and `0x1409917e0.c` (color grouping near its final loops),
plus the primitive evidence referenced by the other QSA reconstruction notes.
This path assembles all sectors; axisymmetric reduced assembly is not silently
substituted.

`python -m unittest tyres.tools.test_qsa_force_assembly tyres.tools.test_qsa_pressure`
passes twelve tests, including four prepared-chain tests: unloaded real
geometric cells, exact stage sequence, complete color grouping, selected-force
resultant and final plane additions. These use analytical synthetic geometry;
live executable parity and completed tyre material initialization remain separate.

## Native initial-state comparison (2026-11-22)

`tyres/tools/compare_native_qsa_forces.py --source-initialization` now compares
all 28,980 R1 state forces against the idle-verified native snapshot. Masses,
ply link coefficients and all 142,800 tetrahedral material records are rebuilt
from the strict TGM. Native positions, anchor stiffness and explicit controls
remain inputs. All velocities are zero and every point is outside the plane,
so the contact stiffness branch is inactive; the tool rejects other states.

Maximum force-vector error is 2.3592239273284576e-8 N, RMS error
5.87971433122182e-10 N, against a native peak of 18.455657796702873 N.
The report records source, snapshot and implementation hashes:
`references/rf2-reconstruction/r1-native-force-comparison.json`.
This is a native initial-state force comparison, not a deformed equilibrium,
time-step or complete runtime tyre-model validation.

Reproduction (one line):
`python tyres/tools/compare_native_qsa_forces.py tyres/output/reconstruction/r1-native-qsa-idleverified-20261122/qsa-snapshot.json tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --source-initialization --out REPORT.json`.
