# Native QSA observations

`tyres/reconstruction/qsa_observers.py` reduces supplied native state positions
and masses to ring center, ring inertia, total center/inertia and ring rotation.
`observe_ring` returns `qsa_compliance.RingObservation` directly. It does not
generate masses or solve structural equilibrium.

The flat layout is `((section*layers+layer)*profile_count+profile)`. State
positions are native offsets 0x30/38/40, mass is 0x48, and the repeated profile
ring factor is node+0xc0. Native1409a56b0 computes center using factor*mass;
1409a5380 computes diagonal inertia about that center using identical weights.
1409a5a20 uses all state masses without profile factors for total center;
1409a5860 computes diagonal inertia about that total center. Weighted sums
and denominator are exposed by the center result.

Rotation1400b6840 is three independently weighted projected angle differences,
not a quaternion or a rigid-body fit. Native reference positions interpolate
between node+e8/f0 and node+0/8 with layer/(layers-1), or zero for one layer.
Section angle is `(section*2*pi)*(1/sections)`, yielding reference `(x,r*cos,r*sin)`.
Current positions have the native ring center subtracted. Reference positions
do not have an additional center subtraction.

Retained assembly confirms six atan2 calls at 0x1400b6b19/29/3d/4d/60/75:
reference `(z,y),(x,z),(y,x)`, followed by current arguments in the same order.
The helper14055df6c is atan2;14055eed0 is sin and14055e720 is cos. This resolves
the incomplete Ghidra pseudocode ABI. Each current-minus-reference difference
is wrapped once into [-pi,pi). For each projection, average current/reference
projected radii, square that average, and multiply by factor*state mass. The
result is the weighted sum of angle differences divided by the weight sum.
All reference positions, wrapped differences and reduction sums are retained.

Five tests cover repeated profile weights across layers/sections, analytic
inertias, translation invariance, total center, an imposed axial rotation,
RingObservation integration, and rejected invalid domains. Run
`python -B -m unittest discover -s tyres/tools -p test_qsa_observers.py`.

Native full-state comparison remains outstanding. Python/libm trigonometry is
not asserted bit-identical to the executable's math library. Zero denominators,
negative masses, nonfinite inputs and inconsistent dimensions are rejected as
offline API admission rules, not claimed native fallback behavior. Ring factors
retain their supplied sign. See source hashes in
`references/rf2-reconstruction/qsa_observers_sources.json`.
