# QSA feedback and matrix solver source note

Inspected 2026-11-22: local ModMode binary decompilation artifacts in
`tyres/output/reconstruction/modmode-runtime/`, exported by the project's
binary-research agent. No external web source was used for these formulas.

- `0x140991540.c` with `0x1409a5260.c`, `0x1409a5160.c`, `0x140997250.c`,
  `0x140997150.c`, `0x14055d75c.c`: feedback, automatic width and acos.
- `0x140987ac0.c/.asm`, `0x1400b9ea0.c`, `0x140991460.c`,
  `0x14055eed0.c`, `0x14055e720.c`: initial forces, normalization, selection
  and reference-angle distinction; sine/cosine identities inferred from code.
- `0x140ab09e0.c/.asm`, `0x1400e13d0.c`, `0x1400e14c0.c`,
  `0x1400e15d0.c`: Gaussian solver, row-tail swap/scale/elimination.
- Bulk chain `0x140998100.c`, `0x140998380.c`, `0x140998610.c`,
  `0x140998710.c`, `0x140998880.c`, `0x140998e90.c`, `0x140999fd0.c`,
  `0x1409993b0.c`, `0x14099a5f0.c`, `0x1400b5ed0.c`, `0x1400b97e0.c`,
  `0x140999720.c`, corresponding available assembly and
  `tetrahedron-topology.json`: native signed mass, material initialization,
  geometry maps, polar rotation and forces. See `docs/tyre/rf2_qsa_bulk.md`.
- `0x1400b82e0.c`, `0x1400ba210.c`, `0x1409917e0.c`: complete force-phase
  order and eight-color bulk grouping, used by `qsa_force_assembly.py`.
- `0x1409a3cd0.c`, `0x1409a5b20.c`: non-axisymmetric step ordering, gas
  pressure,32-step bulk refresh, force history and post-step load control;
  used by `qsa_step.py` with the separately reconstructed volume primitive.

Used to implement the corresponding Python reference primitives and tests,
with operation-order evidence documented in `docs/tyre/rf2_qsa_feedback.md`,
`rf2_qsa_initial_forces.md`, and `rf2_gaussian_solver.md`. Static reconstruction
does not establish complete solver equivalence or tyre-model validation.
