# Observed native one-step comparison and capture artifact

The initial non-axisymmetric R1 step was observed with native counter
`0xffffffff → 0` and compared with `qsa_step.py`. The initial state is stationary
at298.15K. Native positions, recorded force history, geometry, anchor/contact
coefficients and controls are inputs; masses, link coefficients and bulk records
are reconstructed from TGM. This is a conditional single-step comparison,
not independent full-model validation or a loaded equilibrium test.

## Why the first comparison was misleading

The three integration-control flags were zero during snapshots, but visible
model/testing UI fields continued to recompute current forces. A memory read
could therefore see one force-building phase rather than the final force.
In the before snapshot,1933 nodes differed from the actual step's force history
by more than1e-8N; the largest difference was18.45565779659145N. Many entries
were near zero because the force builder had cleared/partially accumulated them.

The step copies current force into node+98/+a0/+a8 before rebuilding force.
Those `previous_force` values persist until the next integration. Reading
them from the after snapshot gives the history actually used by the native
step, even if the UI later recomputes current forces. Using corrupted current
forces as history caused a spurious10% force-correction error and up to
0.007042m/s velocity error. No solver arithmetic change was needed.

`compare_native_qsa_step.py` now prefers after.previous_force. It reports the
before/current-force discrepancy explicitly. It also infers the used force
from native final velocity, mass, dt and recorded history; at this stationary
step that inferred force differs from the recorded initial history by at most
7.602e-15N. Missing recorded history is marked as inconclusive rather than
silently considered an authoritative before-force sample.

## Stable-state protocol and result

After the model/testing UI displays were collapsed, two captures retained
counter0 and had identical force, previous_force, position and velocity arrays
for all28980 nodes. The entire JSON files also had the same SHA256:
`722da1e2184c22d8c2bd4b44fb339673dc283c565524661623fb23a56744a6df`.
See `references/rf2-reconstruction/r1-native-step-capture-stability.json` for
paths, hashes and the exact-array checks. Identical repeated reads are evidence
of stability; they do not make the memory-reading mechanism atomic.

With the recorded native history, reconstructed positions differ by at most
8.326672684688674e-17m and velocities by at most8.908371111095175e-11m/s.
86902 of86940 position components are exactly equal. The reconstructed force
used for integration differs from velocity-inferred native force by at most
2.3592239717373786e-8N, consistent with the existing initial-force residual.
The effective dt is9.495588921914063e-7s and both damping values are0.9994.

The report keeps post-UI current-force comparison separate as a diagnostic;
current-force reads must never be assumed stable merely because the integration
flags are idle. On the collapsed-display capture this diagnostic's largest
force-vector error is4.7284173607962716e-8N (RMS9.6672e-10N), rather than the
spurious18N error observed while current forces were being recomputed.
Final report:
`references/rf2-reconstruction/r1-native-step-comparison.json`.

```powershell
python tyres/tools/compare_native_qsa_step.py tyres/output/reconstruction/r1-native-qsa-step0-20261122/qsa-snapshot.json tyres/output/reconstruction/r1-native-qsa-step1-collapsed-20261122/qsa-snapshot.json tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out references/rf2-reconstruction/r1-native-step-comparison.json
```

Capture and comparison date:2026-11-22. Existing native initialization and force
evidence remains applicable. This result does not validate multiple steps,
automatic timestep calibration, deformed equilibrium, or the inverted-element
fallback.
