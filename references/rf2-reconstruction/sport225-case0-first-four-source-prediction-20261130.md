# Sport225 structural case-0 first-four-step source prediction

Executed 2026-11-30 with
`tyres/tools/predict_sport_case0_first4.py` against virgin native
`tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/before.json`
(SHA-256 `63f71b2672daa309a13392ea41c9460e10a2e5d3f0f57aba2c45baad1e108259`)
and the Sport225 one-point TGM (SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`).
The exact installed ModMode executable identity in the idle snapshot is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

The TGM-built structural initializer reproduces **11,956/11,956** native
position, velocity, force and mass rows bitwise at the idle boundary. Its
left-to-right TotalMass sum matches the native cached
`11.311250722447982` kg; see `sport225-native-total-mass-order-20261130.md`.
From that state, the source runs four axisymmetric `9a3cd0` steps and
the `99f260` adaptive update after each. The global scheduler begins at
zero, advances to counters 1, 2, 3, 4, and samples force residual at the
fourth step. The predicted first-sample mean norm is
`20.623018880483084` N; previous and reference mean then equal that value,
previous-previous mean and stagnation count remain zero. Ramp stays `1.0`.

The result file is
`tyres/output/reconstruction/sport225-case0-first4-source-final-20261130.json`,
SHA-256 `305491d7cd74af045306978da667b77eca4a84530cbaa14c27f85d2f25f45aca`.
The predictor source SHA-256 at this run was
`518e1c4f21b0bc8642b9849a83bcfcae86bfbb147d0128bcdf9c72cb0eadf446`.
It records full position/velocity/force hashes and control/global values at
counters 0–3. The final 4-step computation took 5.46 seconds. The script has a
120-second upper deadline, exact TGM/executable/idle/scheduler gates, and
rejects a nonmatching TGM-built start.

**Boundary:** The native packet is pre-automated only. No native case-0
integration-exit, post-scheduler, or successful case-0 packet was used to
validate these four predicted states. The prepared one-session structural
recorder must supply a same-invocation early oracle before any numerical
case-0 step parity claim. The code paths used are `qsa_automated.py`,
`qsa_axisymmetric.py`, `qsa_convergence.py`, and
`qsa_source_state.py`. No external source was used.

`tyres/tools/compare_sport_case0_firststeps.py` is ready for that oracle.
With `--partial`, it validates the five atomically written native stage
packets while the longer native run is still active. Without that flag, it
also validates the completed observation and all stage, early, success, and
case-0 packet hashes in the shared manifest. It then reruns the source
prediction from the captured virgin `before.json`.
At `case0_start`, `case0_counter0_exit/scheduled` and
`case0_counter3_exit/scheduled` it compares all node positions, velocities,
forces and masses bitwise; active previous-force slots, ramp, damping,
plane offset and five process-global scheduler fields are checked as well.
It reports a mismatch rather than promoting an unobserved stage to parity.
The source boundary hook was executed in exactly that phase order with global
counters `0,0,1,3,4`; previous-force slices have 98 active-sector nodes.
Three synthetic offset, signed-zero, and partial packet checks pass. No native
packet of this new format had been recorded when this note was written.
