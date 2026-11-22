# Source parameters entering QSA forces

Native evidence mapping is recorded in
[`qsa-source-coefficients.md`](../../references/rf2-reconstruction/qsa-source-coefficients.md).

`RingAndRim` supplies ring mass weight and rim anchor stiffness directly.
The anchor pulls each material point toward its undeformed revolved profile.
Ground contact stiffness is instead prepared from local outer-surface area,
tread Young's modulus at carcass temperature, and tread depth. Bulk expansion
uses density ratios against298.15K, with the cube root converting volume change
to length change.

The solver's base timestep is calibrated by13 bisection trials, each rebuilding
the mesh and executing two force/integration steps under fixed test conditions.
It is not simply the7e-7 reset default. Until that full calibration workflow is
reproduced, comparisons must supply the recorded native base timestep explicitly.
