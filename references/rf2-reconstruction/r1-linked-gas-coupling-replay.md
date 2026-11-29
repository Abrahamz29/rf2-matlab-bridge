# Same-invocation gas and nonnull-body coupling replay

2026-11-29. Source capture:
`tyres/output/reconstruction/r1-native-linked-replay-inputs-20261129`.
Offline comparator: `tyres/tools/replay_native_linked_gas_coupling.py`.
Detailed report: `tyres/output/reconstruction/r1-native-linked-gas-coupling-comparison.json`.

All base barriers and supplementary raw inputs are freshly decoded, bounded,
checked against source/TGM/runtime/thread identity and bound to manifest hashes.
Prepared Cp/volume inputs are unchanged across gas entry/leave; body identity
and spring/damper/lookup constants remain stable through coupling. Actual dt
comes from the native spill. Incoming rotationSquared uses caller-entry omega,
while gas temperature/load and carcass temperature use the gas-entry epoch.

Results without model edits or fitted corrections:

- Gas volume, temperature and absolute pressure: **3/3 bitwise exact**.
- Nonnull-body coupling: **57/57 scalars bitwise exact**, including both ring and body
  fields, eight sector heat values and damping power.
- No first divergence was found.
- Gas-leave and coupling-entry rigid fields agree exactly, preserving the
  observed same-invocation phase connection.

The modules are reused directly: `runtime_gas_pressure` with captured Cp and
prepared-volume interpolation, then `runtime_ring_coupling` with the actual
native body and coefficients. Twenty-three targeted module/schema tests also pass.
This validates these phases for the captured inputs, not a source-only tyre
simulation; earlier contact and sector outputs remain captured intermediates.
Host CRT power/trigonometry retain their general-case limitations despite the
exact result for this invocation. No new attachment or raw-file edit occurred.
