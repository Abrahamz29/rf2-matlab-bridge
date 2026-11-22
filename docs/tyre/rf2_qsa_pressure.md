# QSA pressure, positional tether and plane contact

`tyres/reconstruction/qsa_pressure.py` transcribes the three loops following the
axial-link loop of Dedicated `FUN_140097300`. Local source facet:
`tyres/output/reconstruction/0x140097300.c`; same binary SHA-256 and evidence
index as the other Dedicated reconstruction modules. No new external sources.

## Four-triangle pressure contribution

Each current node A supplies three neighbor pointers: B at+0x50, C at+0x58,
D at+0x60. The code computes four cross products in this order:

1. (B-A) x (C-A), added equally to A,B,C.
2. (C-A) x (D-A), added equally to A,C,D.
3. (B-A) x (D-A), added equally to A,B,D.
4. (C-B) x (D-B), added equally to B,C,D.

Each contribution is multiplied by signed pressure/12. This averages the two
quad triangulations; it is not an arbitrary single-diagonal tessellation.
For a planar quad the sum is pressure times oriented area. A warped quad yields
different forces at its four vertices, reproduced by an analytical regression.
The native first layer uses `-param2`; the other visited boundary uses
`state+0x38`. Gas-state derivation and layer/section topology remain caller inputs.

The function accepts existing forces and retains sequential native accumulation.
Degenerate faces produce zero cross-product contributions without normalization.

## Positional tether

The next loop uses node coefficient+0xc8. It linearly interpolates node geometry
at offsets+0xe8/+0xf0 (inner) and+0/+8 (outer) by layer/(layer_count-1), with0 for
a single layer. The second coordinate is revolved into y/z using cosine/sine of
section*2*pi/section_count. Force increment is stiffness*(target-current).
No parameter name such as bead stiffness is asserted until its parser mapping
has been checked. There is no velocity damping in this particular loop.

## Outer-layer plane penalty

The final loop visits the outermost layer. Penetration is
`plane_offset - ((y*ny + x*nx) + z*nz)` in the native arithmetic order.
For positive penetration the stored scalar at node-state+0x90 is
penetration*node-coefficient+0x2c8, and force increments by scalar*normal.
Otherwise the scalar is reset to zero. The supplied normal is not silently
normalized; no tangential/friction behavior appears in this loop.

## Scope and tests

These isolated contributions do not implement preceding helpers that reset and
assemble forces, mesh connectivity, material coefficient derivation or gas
pressure state. They cannot yet independently generate a complete QSA solution.

Seven tests in `tyres/tools/test_qsa_pressure.py` cover planar pressure-area force,
signed pressure/translation invariance, warped-quad per-node forces, force
accumulation, layer/revolution tether geometry, contact/release, and preservation
of the supplied plane normal magnitude. All passed; no live-process comparison.
