# Bounded source initialization of the 648 thermal cells

Reviewed 2026-11-30 from the retained local ModMode decompilation
`tyres/output/reconstruction/modmode-runtime/0x1409ae430.c`, lines 1727-1765,
and the existing R1 capture
`tyres/output/reconstruction/r1-native-sector-full-before-20261122/qsa-snapshot.json`.
No new process observation was made. The TGM source is the captured R1 file
`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`
(SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).

`tyres/reconstruction/runtime_initial_thermal_grid.py` builds the ordered
72 angular cells by nine transverse material groups from the existing
`runtime_source_thermal.source_thermal_materials` producer and an explicit
initial Kelvin temperature argument. Native `9ae430` writes five copies of
that argument, zero remaining time, source field `0x68` as remaining thickness,
its reciprocal with exact `FLT_MIN`, and four capped couplings. The second and
third couplings use the squared reciprocal. The cap is 23.4375. This function
models the **initial field writes**, before `9ae430` itself calls `98d510`
eight times at `0x1409ae430.c:1928–1954`. It does not model those calls or
initialize contact depth objects, gas state, history, thermal flags or the
sector schedule. Its five-temperature vector is a pre-call construction, not
a demonstrated post-`9ae430` return state.

The focused native comparison found exact binary64 equality for thickness,
reciprocal and all four coefficients in **648/648** captured cells. With the
explicit observed temperature argument `348.04999999999995 K`, **526/648**
five-temperature vectors still equal the initial uniform vector. The other
122 vectors had changed by the time this capture was taken, so this is not a
virgin 648-temperature comparison or a temperature-source proof. The capture
already contains nonzero tread-cell timers and heat changes. The comparison
also checked angular/material ordering. Two focused tests pass with
`python -m unittest tyres.tools.test_runtime_initial_thermal_grid -v`.

For an independent cold-to-running replay, obtain a same-call virgin runtime
capture both before the first constructor `98d510` call and after `9ae430`
returns, including the passed initial temperature,
all 648 cells, contact pool/depth states, gas state, timers/history, flags and
the first selected sector. Then compare successive steps without replacing
the constructed state with captured intermediate values. Current capture
supports the static cell-field construction and a subset of unchanged
temperatures only.
