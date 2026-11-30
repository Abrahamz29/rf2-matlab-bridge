# Sport225 QSA TotalMass addition order

Checked 2026-11-30 against the virgin one-point native snapshot
`tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/before.json`
(SHA-256 `63f71b2672daa309a13392ea41c9460e10a2e5d3f0f57aba2c45baad1e108259`)
and TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The retained ModMode analysis PE has SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.

The TGM-based structural case-0 initializer produces all 35,868 position,
35,868 velocity and 11,956 mass components bitwise equal to the native
**idle pre-automated** snapshot. This is an initialization consistency
check, not a native case-0 step or convergence comparison. Its controls
are the expected static case-0 values (axisymmetric, counter `UINT32_MAX`,
ramp 1, damping 0.99, plane offset -2 m). The native successful case-0
return has not yet been captured.

At the virgin snapshot the five adaptive scheduler fields are zero.
Static `0x14099f260.c:256-319` increments the global counter after each
`0x1409a3cd0` call and samples residuals only when that counter is
divisible by four. Thus a source case-0 replay can seed that history and
predict its first sample after four integrations. The current native data
do not include a same-invocation case-0 integration-exit packet, so there
is no numerical first-step or first-sample parity claim. The prepared
early-structural recorder is the next native boundary.

Native `FUN_1409a59b0` at `0x1409a59b0..0x1409a5a09` zeroes XMM0 and
uses `addsd node+0x48` in ascending node-record order. The call at
`0x140995150` stores XMM0 at QSA `+0xa88`. Repeating that left-associative
addition over the TGM-built masses yields the native cached TotalMass
**bitwise**, `11.311250722447982` kg. Python 3.14.3 `sum(masses)` produces
`11.311250722448076` kg from those same doubles. The difference is
`9.414691248821327e-14` kg. Native axisymmetric convergence tolerance is
`0.00019311250722447982` N; using built-in `sum` instead produces
`0.00019311250722448076` N. The equivalent full-mode tolerances are
`0.019311250722447982` and `0.019311250722448076` N.

`qsa_automated.py` and `qsa_structural_pipeline.py` already use explicit
left-to-right addition. The Sport225 case-5 start-to-512 and scheduler
comparators used Python `sum` for their completion metrics; they now call
`native_total_mass`. That scalar only enters the completion threshold,
progress and success flag in `completion_metric`. The scheduler's
`mean_force_norm` is computed from forces and node count, so this correction
does **not** explain the measured 0-to-512 position/velocity drift. It
does prevent a false near-threshold convergence decision in future
comparisons.

Source use: local native snapshot and retained ModMode disassembly for the
addition order; `qsa_convergence.py` and the Sport225 source initializer
for the executable comparison. No external source was used.
