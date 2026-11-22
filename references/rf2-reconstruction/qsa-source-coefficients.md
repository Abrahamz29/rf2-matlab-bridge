# QSA source coefficient mapping

Source: authorized ModMode hybrid analysis, 2026-11-22; see
`modmode-evidence-index.json` checkpoint135 for reader/preparation/force evidence.

`1409a6550` reads `RingAndRim` directly into profile+0xc0/+0xc8;
`1409a97b0` writes those fields in the same order. The first is the ring
mass weight used by observers; the second is anchor stiffness. `1400b82e0`
adds stiffness*(reference-position minus current-position) at every layer and
section. Reference x/r interpolates inner to outer by layer/(layers-1), or
zero fraction for one layer, then revolves r using sector angle.

`1409917e0` initializes profile+0x2c8, the ground-plane penalty stiffness,
from outer-layer sector0 geometry. Sum magnitudes of cross products of
neighbor displacement pairs (0,1),(1,2),...,(7,0), then
(0,2),(2,4),(4,6),(6,0), skipping pairs with missing neighbors. This sum is
multiplied by 1/12, then tread Young's modulus at current carcass temperature,
then divided by TreadDepth (profile+0x78). The write only happens for positive
depth; nonpositive depth retains the prior field. Assembly994430..994447
confirms that multiplication/division order. Force assembly applies this
coefficient only to penetrated outer-layer nodes along the plane normal.

Bulk thermal expansion uses material densities at reference298.15K and at
QSA+0x60 current carcass temperature. The reference constant at14100b580 and
the XMM2 argument at9921ba establish298.15K independently of decompiler ABI.
For each adjacent-profile pair, average each density separately. Thermal
scale is pow(mean-reference/mean-current,1/3), or1 when mean-current is zero.
The ten tetrahedra each receive half the mean current Young's modulus and
the mean current Poisson ratio (`1409917e0`→`140998710`→`140999fd0`).

Reset `1409ac190` initializes QSA+8 base timestep to7e-7 seconds. Wrapper
`140996bd0` subsequently calibrates it with13 bisection trials between1e-11
and1e-5 seconds. For each trial it rebuilds the mesh at fixed pressure600,
carcass temperature250K, angular speed400rad/s and full-sector mode. It sets
damping0.9 and plane normal(0,1,0), offset0.95*min(0,outer-profile-Y).
The first trial establishes the initial force residual; each trial executes
two native steps. If its final residual is at least the baseline, lower the
upper timestep bound; otherwise raise the lower bound. The final base timestep
is0.96*lower bound. Saved controls are restored and the mesh rebuilt.
QSA+0x10 UserDTMultiplier and +0x20 adaptive-damping flag are not overwritten
in this wrapper. Actual step dt=(base_dt*UserDTMultiplier)*ramp
(`1409a3cd0`). A faithful calibration therefore needs the complete native
force/preparation chain and those control inputs, not a fitted timestep.
