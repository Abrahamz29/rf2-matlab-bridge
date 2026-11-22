# Automatic structural-test scheduling

Source: ModMode analysis hybrid, `14099f260` C and ASM; `1409a44c0`,
`1409a46b0`, `1409a3cd0`. Inspected 2026-11-22. Original executable unchanged.

Structural tests 0..4 each rebuild through `9917e0`. At `9a0521` the temporary
saved-position count is zero. The sole jump directly to `9a0524` is
`9a0492`, inside the patch continuation branch, where the count is the full
state count. Only that nonempty temporary enables subsequent position restore
or `2*last-previous` extrapolation. Structural tests do not inherit baseline
positions through this cache. The preparation call is `9a05d7`.

On a new test, byte 0 is `test<3`, counter +4 is UINT32_MAX, byte +20 is one,
constant-pressure flag +40 is one, pressure +48 is the tested gauge pressure
plus 101325, temperature +60 is the tested temperature, angular speed +68 is
the square root of tested rotation-squared. Initialization returns without
executing the subsequent relaxation batch. Current global test ID is +258.

An already initialized test runs exactly 1000 axisymmetric or 100 full steps
per invocation, then checks completion. Each `9a3cd0` increases ramp +18 by
0.0002, capped at one. Every fourth step (global counter 144d1bfc8), scheduler
observes SUM(force norms)/full-state-count. Axisymmetric SUM is multiplied by
section count; MAX is not. ASM `9a4621/4692/4696` confirms SUM return and
`9a4670` the optional MAX output.

The controller compares the observation with its previous two observations.
If current >1000 and both consecutive changes increase, ramp becomes 0.5.
If baseline <=0 or current/baseline <=0.995 or >=1.005, stagnation count resets
and baseline becomes current. Otherwise count increments. At count >=
`uint32(CVTSD2SI(max(0,1-userDTMultiplier)*1000)+25)`, ramp becomes
`min(ramp,0.75)`. `9a0aba` uses CVTSD2SI, hence the current MXCSR rounding
mode, not truncation. Controller globals are not reset by this function.

Neither controller nor completion recomputes forces: controller explicitly
zeros R8D at `9a09fa` before `44c0`; completion `46b0` also passes recompute=0.
The final batch criterion uses the force buffers produced by the latest step,
not a fresh assembly at its newly integrated positions. Progress is
100 when `MAX+SUM/fullcount <= (TotalMass+8)*epsilon`, epsilon 1e-5 in
axisymmetry and 0.001 otherwise. Under 100 returns without storing results.
This distinction matters for matching native stopping iteration and output.
