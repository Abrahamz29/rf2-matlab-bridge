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

`patch_r_from_test_records` now assembles the surrounding 16-double R block
from the same ten tests. Native code first copies doubles0..15 from test0.
It averages the two central state-record `+0xc0` X values in test0 and test9;
for an odd record count both indices are the same. When the test9 midpoint is
larger, the differences of source doubles0 and6 divided by that midpoint
distance become doubles14 and15. Doubles0 and6 are shifted back by
`test0_midpoint * slope`. If the midpoint did not grow, those four copied
fields stay untouched. Only then does the separate volume fit replace
doubles10..13. This is a native conditional linear correction of two R
channels, not a general fit of all16 fields.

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

For the retained R1 TGM, this blend from seven stored PatchR cases reproduces
all 180 LookupV2 header 9..11 words across 60 grid records bitwise. That tests
stored R-to-Lookup arithmetic; it does not generate those R cases from the ten
contact-load tests.
[Grid comparison](../../references/rf2-reconstruction/r1-stored-patch-lookup-volume-blend-20261130.md).

Six tests cover known cubic reconstruction with deliberately corrupted
unselected samples, quadratic fallback, specialized pivot ties, additive
P/T/R case differences, normalization, force-sum operation order and the
conditional PatchR midpoint correction. Native
full-state comparison remains outstanding. Singular normalization and invalid
input shapes are rejected as offline API checks, not native fallback claims.

Sources: retained ModMode `0x14099f260.c` lines1050..1221 and1532..1603,
`0x140ab0270.c`, and `0x1409a4d50.c`. Hashes are recorded in
`references/rf2-reconstruction/qsa_volume_sources.json`.
