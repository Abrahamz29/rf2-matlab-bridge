# Automated QSA transition audit

Local source: `tyres/output/reconstruction/modmode-runtime/0x14099f260.c`,
ModMode hybrid evidence, inspected2026-11-22. This note records integration
requirements; it does not claim the bounded relaxation driver implements Auto.

For the already initialized test id (state+0x258 equals requested id), the
function runs1000 axisymmetric or100 full steps, then checks9a46b0 progress.
It returns0 without storing results when progress<100. A completed test stores
results and returns1. The caller advances the requested test id; initialization
occurs on the following call when the ids differ.

Every fourth step, a separate global counter samples scaled force sum divided
by the full state count. If mean>1000 and two successive comparisons increase,
ramp+0x18 is assigned0.5. A residual ratio strictly between0.995 and1.005 increments
a stagnation counter; otherwise reference residual is replaced and counterzeroed.
At ROUND(max(0,1-userDTMultiplier)*1000)+25 stagnant samples, ramp is capped0.75.
These controls are distinct from automatic velocity damping and the convergence
criterion. Global histories require explicit ownership/reset semantics before an
exact multi-test scheduler can be claimed.

Test order within one pressure/temperature/rotation condition:
0 unloaded,1 forceX,2 momentX,3 forceY,4 momentY. Initialization sets symmetry
true only for indices0..2, resetsstepcounterFFFFFFFF, enables autodamping,
sets ambient pressure101325 and fixed pressure(gaugeaxis+101325), temperature
fromitsaxis, angularspeed=sqrt(RotationSquared). Force amplitude40*TotalMass,
torque12.5*TotalMass. Other selected load slots are zeroed. Cases3/4 require the
full solver, not the active-sector assembler.

After baseline convergence, header0..2 receives total inertia about totalcenter;
header3 ringcenterX;4 ringrotationX;5..7 ringinertia;8 axisymmetricairvolume;
9..11 zero. Outerlayer sectorzero positions supply source nodeX/Y and the
angle-weighted normal stencil supplies the two stored normal components.
Four structural tests then supply the measured ring displacements/angles for
20 matrix entries and the native six-solve inverse packing. These primitives
already exist independently; a converged state must be expanded appropriately
before whole-allocation inertia/rotation observation.

New-test initialization invokes9917e0, resetting forces/velocities and rebuilding
material state. Saved positions may then be restored or extrapolated as
2*latest-previous if state+0x298 and cachedvector dimensions identify the previous
sequential test (tail of99f260). This cache selection needs a dedicated reviewed
adapter; simply changing loads on an existing state would skip native reset and
reuse rules. Gas mole count is recomputed from volume*pressure/(T*R) when the
new test selects variable pressure.

Refined control-flow audit: do not apply the position-cache tail to structural
cases0..4. They fall through `lVar6=0` immediately before `LAB_1409a0524`, creating
an empty temporary position vector. Therefore9917e0 rebuilds initial positions
and the later `pdVar21 != pdVar31` restore/extrapolation block is skipped. The
sole explicit jump to that label is inside the patch-continuation branch when
its patch index is nonzero; that branch sets lVar6 to full state count. Thus the
five structural solves each start from rebuilt source geometry. Baseline results
are reused as observation offsets, not as the next structural test's geometry.
This refinement supersedes any broad reading of the earlier cache paragraph.
