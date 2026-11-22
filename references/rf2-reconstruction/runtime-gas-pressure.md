# Runtime gas pressure/volume iteration

2026-11-22. Mod Mode1409894d0,1400b32f0,1400b94e0 C+ASM retained under
`tyres/output/reconstruction/modmode-runtime/`; evidence checkpoint213 in
`modmode-evidence-index.json`. Instruction review confirms the following order.

Thermal disabled: return without update. Otherwise save V0=R12b0, T0=R12c0,
carcass temperature=R12d0, load=R12d8, rotation-squared=function argument.
P0=((R12b8*8.31447215)*T0)/V0; reciprocalP0=1/P0; writeR12c8=P0.
Save gasConstantTerm=R1268*8.31447215.

Exactly four iterations:

1. Interpolate Cp at (T0+currentT)*0.5, using axis1270 and values1298.
2. gamma=(Cp+gasConstantTerm)/Cp; exponent=-1/gamma.
3. Interpolate four volume coefficients at(currentP-101325,carcassT,rotation²).
   V(P)=((c3*load+c2)*load+c1)*load+c0.
   residual=V(P)-nativePower(reciprocalP0*currentP,exponent)*V0.
4. Repeat at Pplus=currentP+1. deltaResidual=(V(Pplus)-
   nativePower(Pplus*reciprocalP0,exponent)*V0)-residual.
   currentP=currentP-residual/deltaResidual; storeR12c8.
5. currentT=nativePower(currentP*reciprocalP0,(1-gamma)*exponent)*T0;
   storeR12c0.

Finally interpolate at finalP and store V(finalP) toR12b0. No native convergence
or denominator guard is observed; offline guards must be labelled explicitly.

## Native power0b32f0

Let x=base-1. If abs(x)<0.00072 and abs(exponent)<10 (strict bounds):
z=((1-(0.5-(1/3-(0.25-x*0.2)*x)*x)*x)*x)*exponent;
return ((((z*(1/120)+1/24)*z+1/6)*z+0.5)*z+1)*z+1.
Each operation is binary64 in the written order; no FMA. Outside this branch:
base>=0 uses CRT pow(base,exponent), negative base returns -pow(-base,exponent).
The latter is a sign-preserving extension, not standard negative-base pow.
Host libm equivalence is unproven; near-one polynomial admits direct replay.

## Volume lookup descriptor

Descriptor is embedded atR10f0. Three axes at+40/+68/+90 correspond to
R1130/1158/1180; each is vector of16byte (x,inverseStep) records followed by
four float boundary-policy values. Node count+b8=R11a8, float table pointer
+c0=R11b0. Record stride bytes=(nodeCount+6)*16, ordinarily208 for seven nodes.
Four coefficients are float32 at record20/24/28/2c, widened before multiplying
double corner weights. Corner order000,001,010,011,100,101,110,111 matches
existing `lookup_runtime.interpolate_coefficients`; runtime52 interpolation's
float32 weights must not substitute here.

`gas_state.py` provides initialization constants and a state dataclass only;
it does not implement this pressure/volume time update.

## Caller epochs and implementation review

`runtime_gas_pressure.py` was reviewed against the retained ASM: polynomial,
Cp midpoint, Horner volume and Newton subtraction groupings agree.
Caller9ac770 computes rotation squared at9ac85a..87d from incoming ef0/ef8/f00,
before inertia updates; callee-saved XMM9 is passed at9acd21 to9894d0 after
989870 and before988a30. Do not substitute the later angular velocity.
Carcass temperature12d0 was formed at frame start from old sector50 values,
before sector heat updates. Gas T0 is the post-sector temperature at9894d0 entry.
Each Cp midpoint uses this frozen T0 plus the current Newton temperature.
Load12d8 is reset at989bc3 and accumulated at98b487 from the undamped patch
half-load after its MAXSD lower-bound selection, before damping/history.
# Native validation, 2026-11-23

`tyres/reconstruction/runtime_gas_pressure.py` implements the exact four
pressure corrections and the near-unity power polynomial. Six targeted tests
cover equilibrium, adiabatic compression, prepared Cp boundaries, power branch
selection, disabled thermodynamics and invalid input rejection.

Four actual R1 SingleTimestep comparisons reproduce volume, gas temperature and
absolute pressure exactly. The second includes a selected thermal sector and
450 matching cell temperatures. The third selects a sector with active contacts;
285 temperatures outside the contact set also match. The fourth enters sector0
with phase491520 to532480 and matches310 independent temperatures. All 240 source volume coefficients were checked
against the captured prepared table. Every power call in these comparisons
takes the near-unity polynomial, so host CRT differences do not affect these
results. Full iteration traces and artifact hashes are recorded in
`r1-native-gas-pressure-comparison.json`.

Run `tyres/tools/compare_native_gas_pressure.py BEFORE AFTER SOURCE_TABLE --out REPORT`.
The contact-normal load sum is still captured from the post-contact intermediate
12d8. This validates sector heat plus the pressure solver conditionally on that
sum, not independent contact topology or a complete source-only time step.
