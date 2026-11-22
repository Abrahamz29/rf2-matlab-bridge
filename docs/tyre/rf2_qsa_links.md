# Axial structural link contribution

Source: Dedicated `FUN_140097300`, first four-neighbor loop; binary identity
and retained native observations are in the Dedicated evidence index.
`tyres/reconstruction/qsa_links.py` reproduces this isolated contribution.

For separation vector d, length L and unit direction n, the elastic force is
f(L-L0)*n. Positive extension uses the tension stiffness, negative extension
uses compression stiffness. With transitions enabled, the slope begins at the
explicit blended stiffness and transitions to the corresponding endpoint
stiffness. Beyond the transition, the force is linear with a continuity offset.
The link damping is `dot(v_b-v_a,n)*c*n`. Opposite increments are applied to the
two endpoints. The implementation returns increments; the native routine adds
elastic and damping terms separately to existing node accumulators. Full-network
bitwise accumulation equivalence has not been established.

Native coefficient references relative to the loop's `pdVar16` are rest length
at double index -2, tension/compression stiffness at -1/0, a transition-bypass
byte at index 1 and damping at index 2. Transition fractions are supplied from
state offsets 0x130 and 0x138; the blend comes from 0x140. Their construction
from TGM material fields is still unresolved. Caller-supplied coefficients must
not be represented as recovered physical material parameters.

This does not include the remaining force contributions, pressure loading,
contact constraints, network topology or material initialization. It cannot
generate a tyre lookup table by itself.

Five tests cover tension/compression, transition continuity, equal-and-opposite
forces, rigid translation and invalid coefficients. Run:
`python -B -m unittest discover -s tyres/tools -p test_qsa_links.py -v`.
# Native accumulation order

`accumulate_link` additionally preserves the ModMode `1400b82e0` two-pass
updates: elastic contribution is added/subtracted at both endpoints before
the viscous contribution. Adding `link_force`'s combined vector to existing
forces is mathematically equivalent but can round differently. A cancellation
test distinguishes these paths. Mesh traversal and all other forces remain
outside this helper.

