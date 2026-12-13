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

Calibration initialization details: `1409917e0` zeroes all node forces,
velocities and previous-force vectors, rebuilds positions/masses/neighbors,
and sets the uint32 step counter to0xffffffff. It does not reset ramp or
damping. Ramp therefore carries through the26 trial steps, and adaptive
damping can override the wrapper's initial0.9 value.

Material extrapolation matters at the250K calibration condition. Node
constructor `1400b18c0` initializes bulk/tread axis options to float32
(1,-FLT_MAX,1,+FLT_MAX); the ply temporary axis in `1409a6550` uses the same
options. `1400b3410` therefore extrapolates linearly outside the material
temperature range, rather than clamping to its endpoints. FLT_MAX is
3.4028234663852886e38. A generic clamped MaterialTable must explicitly receive
these native options in source-to-QSA preparation.

On 2026-12-13, the archived ModMode TGM reader `0x1409a6550.c` was checked
for negative compression multipliers. Each of the BulkMaterial, TreadMaterial
and PlyMaterial readers sets a negative fifth field to `1.0` before adding the
row to its material table. The archived tTool default `model_full.tgm` uses
this default. The project initializer read the negative tokens literally and
rejected the resulting negative ply coefficients. `normalize_tgm_material_defaults`
applies the reader rule to a fresh cold-build copy. The normalized default
source retains its mesh and axes and reconstructs the saved total mass of
9.85065440655145 kg bit for bit. The source has no Realtime section.

The first calibration trial alone recomputes forces before the two steps,
using `1409a44c0(...,recalculate=1)`. Therefore its first step saves a nonzero
previous force; later trials start with preparation's zero forces. Residual
recalculation passes rotation-refresh=false (assembly9a450f zeroes R8D).
Actual first steps increment0xffffffff to0 and refresh bulk rotations.

The tTool `Convergence Criteria` getter `1407e7a50` also recalculates forces
on UI refresh, even when simulation iterations are disabled. The `Peak
Criteria` getter `1407e7a10` does not. This explains nonzero captured forces
in the initialized idle mesh; idle flags establish absence of integration,
not absolute immutability of every force field during a read.

Reader `1409a6550` also derives the transition blending coefficient QSA+0x140:
compression=first PlyCompressionTensionTransition input(+0x138),
tension=second input(+0x130), denominator=max(1e-99,tension-compression),
blend=(-1/denominator)*compression. It is not a universal0.5 constant.

`1409a44c0` returns the SUM of force norms, optionally scaled by section count
in axisymmetric mode; its optional output pointer receives MAX. Assembly
9a4621 accumulates XMM3,9a4670 writes the maximum to the output pointer,
and9a4696 moves XMM3 into return register XMM0. Calibration uses the sum.

The UI `Perform One Iteration` callback `1407e7610` calls `1409a3cd0` exactly
once with QSA's byte0 axisymmetry flag, increments controller+0x23a0, then
sets controller+0x16a0 iterations-per-frame to zero. No other state transform
occurs in this callback.
