# Native axisymmetric force assembly

Source: ModMode hybrid `1400b7280`, helpers `1400b9d20`, `1400b9a40`,
retrieved2026-11-22. Local pseudocode under tyres/output/reconstruction/modmode-runtime.

Phase order is initial force, bulk, links, pressure, anchors, ground plane.

Step dispatch ASM `1409a3ebb..1409a3ed8` increments counter+4, tests its low
byte with 0x1f, and passes SETZ R8B to either assembler. Both modes therefore
refresh bulk rotations iff the incremented counter is divisible by 32.
Plane controller `1409a4437` sums node+0x90 over the entire state vector,
including inactive slots; no section-count scaling is applied there.

The UI Symmetric Test setter at `1407e79c0` is a decoded label, not a recovered
Ghidra function. Its five instructions tail-call `1409a4850` with
RCX=controller+0x16a8, EDX=input byte and R8B=1. Enabling symmetry simply
writes QSA byte0. Disabling an active symmetric mode first rotates sector0
positions and velocities into every other sector, then calls `1400b71d0`
over all bulk records before writing byte0=0. No geometry rebuild or counter
reset occurs in this setter. This distinction matters for before/after captures.

The controller frame-update `1407dc350` also invokes this broadcast for display:
ASM `1407dce12..1407dce3b` checks QSAbyte0, increments controller+0x169c,
and every eighth update (`TEST byte[counter],7`) calls `9a4850(QSA,0,0)`
before restoring QSAbyte0=1. Third argument zero skips bulk-rotation refresh.
Consequently an idle UI snapshot can contain replicated positions/velocities
in every sector after one symmetric step. This is observer-side propagation,
not evidence that the step integrator writes all sectors.

Only sector0 forces are initialized, at every layer/node. Other sector forces
receive neighbor contributions but are not integrated by the axisymmetric step.

- Initial centrifugal force is Fy=mass*omega*omega*y; Fx/Fz start at zero.
  Unlike full assembly there is no CalcPointAccel finite-difference blend.
  `0b9a40` accumulates the eight inverse normalizers from selected outer-layer
  nodes in sector0 only. Patch fraction is descriptor fraction when edge index
  is0 orNumSections, otherwise1. Global forces and torques carry an additional
  factor1/NumSections. Reference flag uses profile(x,y,0).
- Bulk helper `0b9d20` processes sector0 cells first, then sectorN-1 cells,
  with every inter-layer and node interval. Optional rotation refresh precedes
  each cell force evaluation, as in full assembly. Ten-tetra cell order remains.
- Links visit only inner-layer sector0 nodes. For each node, slot order is
  7,0,1,2,3,4,5; slot6 is excluded. Forces are added to both endpoints with
  opposite signs. Elastic and viscous updates remain separate.
- Pressure cells use the opposite sector order: N-1, then0. Layers are0 and
  last, and all node intervals are visited. The four-triangle quadrilateral
  pressure construction and1/12 factor match full assembly.
- Anchor force acts on all layers of sector0, using reference profile(x,r,0).
  Ground-plane penalties act only on outer-layer sector0 nodes.

The existing integration step subsequently rotates sector0 positions/velocities
into sectors1 andN-1; it does not replicate all sectors. Native loops assume
the normal tyre configuration (multiple sections and two layers); do not infer
safe behavior for degenerate dimensions from these loops.
