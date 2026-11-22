# Executable source-only single-step workflow

Run from the repository root:

```powershell
python tyres/tools/smoke_qsa_source_step.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --settings tyres/scenarios/qsa_source_single_step.json --out tyres/output/reconstruction/r1-source-single-step.json
```

The tool strictly parses the TGM, constructs source inner geometry, initializes
bulk/ply nodal masses and finalized links, constructs all native bulk records
and color groups, assembles initial force history, then performs one complete
non-axisymmetric step. It does not read a simulator snapshot. Source and
settings SHA256 values are recorded; output may not overwrite either input.

The included scenario is an explicit noncontact experiment: reference carcass
temperature298.15K, internal absolute pressure246325Pa and external101325Pa,
no rotation or imposed resultant force, plane offset-0.4m, initial ramp0,
step factor0.13 and base time7e-7s. These settings are experiment inputs, not
automatically inferred simulator state. Native base time can be calibrated and
differ from its reset value; the live capture used a different base time.

Masses, link coefficients and bulk material values come from source. Anchor
stiffness comes from the second `RingAndRim` component; reader9a6550/writer9a97b0
map that component directly to profile+c8, consumed by the anchor loop.
The scenario may explicitly replace anchor stiffness by a scalar or per-profile
array. Plane stiffness may be supplied explicitly or selected as `source_tread`
to use the native source preparation. A null plane
coefficient is admitted only when every pre-step penetration is nonpositive,
so the missing coefficient cannot silently suppress an active force. This is
safe for this single-step workflow; repeated stepping would require another
contact admission check or completed source contact initialization.

`gas` selects either fixed raw pressure or the reconstructed current inner
air-volume calculation with explicit gas amount, temperature and rim volume.
The initial force history is assembled before the step rather than filled with
arbitrary zeros. Material initialization uses native linear extrapolation and
reference/current density thermal scale through `qsa_preparation.py`.
Axisymmetric stepping, equilibrium convergence, native
trajectory validation and the inverted-tetrahedron hardware fallback are not
claimed.

Observed R1 run on2026-11-22:

| Quantity | Result |
|---|---:|
| State nodes | 28,980 |
| Bulk cells / tetrahedra | 14,280 / 142,800 |
| Sequential source mass | 8.409968908207121kg |
| Effective first-step dt | 1.82e-11s |
| Maximum force | 18.088490626724216N |
| Maximum displacement | 2.7755575615628914e-17m |
| Largest momentum/impulse rounding residual | 5.283e-23kg·m/s |

All returned positions, velocities and forces were finite. The very small
displacement reflects the initial ramp and chosen timestep; it is a connection
and arithmetic smoke check, not a meaningful relaxation or convergence test.
Report: `tyres/output/reconstruction/r1-source-single-step.json`.

`python -m unittest tyres.tools.test_smoke_qsa_source_step` passes four tests:
explicit setting admission, per-profile coefficient admission and a complete
source-only run with a temporary four-sector R1 derivative, plus a250K loaded
source-coefficient run. The reduced mesh
is solely a fast integration test, not a substitute for the full-mesh run.

Implementation evidence is collected in the source initialization, bulk,
force assembly and step notes. No new external material formulas are introduced
by this orchestration tool.

For the additional contact smoke, replace the settings file with
`tyres/scenarios/qsa_source_loaded_step.json` and output with
`tyres/output/reconstruction/r1-source-loaded-step.json`. It selects
`source_tread`, normal(0,1,0) and offset-0.28m. The full R1 run produced
101761.03092757346N of initial contact load, a456.5975400500071N peak nodal
force, and a4.996003610813204e-16m maximum displacement; all results were
finite. This is the imposed unrelaxed geometry's initial load, not a calibrated
operating load or an equilibrium result. No native loaded-step comparison is
claimed.
