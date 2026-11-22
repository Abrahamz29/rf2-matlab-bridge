# Load-to-volume polynomial generation

`tyres/reconstruction/qsa_volume.py` implements the observed native pipeline.
The independent variable is **summed contact normal force in newtons**, not
deflection. ModMode1409a4d50 sums state-node+0x90 sequentially. Automated test
records, stride0xb8, retain this load at+0x88 and gas volume at+0x90.

For each PatchR case,14099f260 selects records `case*10+[0,2,4,6]`. Their
augmented rows are `[1,F,F*F,F*(F*F),V]`. Specialized solver140ab0270 produces
four coefficients copied into PatchR doubles10..13 (case state+0x448..460).
This exact four-point interpolation is not a fitted constitutive substitute.
The solver's second pivot prefers its last candidate when lower candidates
tie above the incumbent. Generic gaussian_solver is consequently not reused.
Arithmetic is subtraction of products, not the generic solver's negative-add.
The modified matrix and selected pivots remain observable.

Before solving, native code clears all coefficients. If test0 load is below
test9 load, it installs a quadratic fallback:
`a=(V9-V0)/(F9*F9-F0*F0)` and `(V0-a*F0*F0,0,a,0)`.
A failed cubic solve preserves that fallback. fit_patch_volume exposes both
fallback and attempted cubic rows/result; it requires all ten test records.

Lookup generation starts with the MID PatchR coefficients. For each of P,T,R,
it selects the lower case when query<MID or the upper case otherwise. Only a
case with positive constant coefficient contributes. The contribution is
`(case_coeff-MID_coeff)*(query_axis-MID_axis)/(case_axis-MID_axis)`.
Pressure, temperature and rotation contributions are added in that order;
they are differences from MID, not successive pairwise interpolation.
No extrapolation clamp is introduced. If MID's constant is nonpositive,
header9..11 stay zero.

Finally, header8 retains its previously generated unloaded volume. Divide it
by the blended constant coefficient, and multiply blended coefficients1..3
by this ratio to populate header9..11. Thus the four entries describe
`V(F)=header8+header9*F+header10*F²+header11*F³`, with coefficient units
m³, m³/N, m³/N², m³/N³. Rotation case coordinates are passed unchanged;
this API does not silently square or convert them.

Four tests cover known cubic reconstruction with deliberately corrupted
unselected samples, quadratic fallback, specialized pivot ties, additive
P/T/R case differences, normalization and force-sum operation order. Native
full-state comparison remains outstanding. Singular normalization and invalid
input shapes are rejected as offline API checks, not native fallback claims.

Sources: retained ModMode `0x14099f260.c` lines1050..1221 and1532..1603,
`0x140ab0270.c`, and `0x1409a4d50.c`. Hashes are recorded in
`references/rf2-reconstruction/qsa_volume_sources.json`.
