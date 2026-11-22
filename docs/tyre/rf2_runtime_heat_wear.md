# Native depth transfer and wear update

`runtime_heat_wear.py` implements prepared helpers ModMode1400b2380 and
1400b2210. Its state retains five temperatures, thickness at+0x30, reciprocal
at+0x38 and four coupling coefficients at+0x40..58. Material coefficients are
explicit offset-named inputs; no default material or wear-energy relation is
fabricated.

The transfer helper computes all four adjacent temperature differences from
the old five-temperature vector, multiplies each by the supplied timestep,
then performs the native subtract/add updates. Output includes differences,
scaled differences, updated temperatures and changes. These differences are
not independently labelled joules. Capacity-weighted energy is conserved only
when the supplied pairs satisfy
C0*M178=C1*S40, C1*S48=C2*S50, C2*S58=C3*M1a0 and C3*M1a8=C4*M1b0.
The analytic test supplies such capacities; no universal conservation of the
unweighted temperature sum is claimed.

The wear helper caps requested removal first by old thickness, then byM88.
Native code adds no lower clamp. It updates T4 from oldT3, T3 from oldT2 and
T2 from oldT1. The latter uses `removal*OLD reciprocal` multiplied first, as
confirmed by assembly; current thickness is then reflected in the refreshed
reciprocal1/(thickness+FLT_MIN). Four updated coupling coefficients use the
reciprocal or its square and are capped at23.4375. Requested/used removal,
mix fraction and uncapped coefficients remain exposed. Negative removal is
preserved as native arithmetic, not interpreted as a physical wear model.

Four tests cover consistent-capacity energy accounting, old-state ordering,
old reciprocal use, both removal caps, exhausted thickness, coupling caps,
negative input behavior and nonfinite rejection. Native exceptional arithmetic
outside finite admitted inputs/intermediates is not emulated.

Caller989870 uses a half timestep for this internal depth-transfer invocation,
and interleaves heating, gas exchange and wear under separate thermal/wear
flags. These two helpers are deliberately separate; they do not establish a
complete thermal/wear time-step ordering or calibration. Native trajectory
comparison remains open. Source hashes are in
`references/rf2-reconstruction/runtime_heat_wear_sources.json`.
