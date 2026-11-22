# Source pressure sensitivity initialization

Inspected 2026-11-22: local ModMode exports `1409a6550` reader, `1409ae430` initializer, constructors `1400b3f50`, `1400b4210`, `1400b50d0`, `1400b52b0`, and generic Gaussian solver `140ab09e0`. Files reside under `tyres/output/reconstruction/modmode-runtime/`; binary research verified the normalization fifth argument and table-entry pointer in the initializer assembly.

`runtime_source_pressure.py` resolves source defaults from constructor1400b2580: RubberPressureSensitivityPower=(-0.075,5000,500000,1), table parameters=(75000,0,0), eight table entries=1. A TableParams declaration selects table mode; later Power declarations do not clear that selector. Explicit source lines and SHA256 are retained.

Power mode uses maximum*0.15384615384615385 spacing, a half-step first endpoint, finite-difference slopes, optional normalization and the native first-slope limiter. Table mode uses six centered differences plus the supplied last slope. Each of seven segments constructs the native4x5 augmented matrix with cubic-value and derivative rows, invokes the reconstructed native Gaussian operation sequence, then stores four float32 coefficients. Singular solve falls back to the native linear expression; degenerate zero-distance fallback is rejected offline. No algebraic Hermite replacement or fitted curve is used.

The rational tail preserves the native discriminant and arithmetic sequence, including the constant-limit fallback at half FLT_MAX. Output contains runtime758's28 float32 coefficients and scalar7c8/7cc/7d0, with every source point/slope, matrix, pivot sequence, solution and tail intermediate exposed.

Native R1 capture `r1-native-pressure-source-20261122/qsa-snapshot.json` matches **31/31 binary32 fields exactly**. Full report: `r1-native-source-pressure-comparison.json`. The default power primitive is Python math.pow and is injectable; this single stored-field match does not establish universal native CRT power parity. No actual local source uses table mode, so that branch currently has analytical tests rather than a native tyre capture.

The bounded contact reader captures these31 fields using124 extra bytes and retains finite checks. Verification: `python -m unittest tyres.tools.test_runtime_source_pressure tyres.tools.test_rf2_runtime_contact_snapshot`.
