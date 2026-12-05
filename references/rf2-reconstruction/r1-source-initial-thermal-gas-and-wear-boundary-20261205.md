# R1 source initial thermal/gas seed and positive-wear boundary

`tyres/tools/audit_r1_source_initial_thermal_gas.py` independently constructs
the initial 72×9×12 thermal fields and four gas fields for the pinned R1 tTool
scenario. The source inputs are the R1 TGM's material constants and generated
60×52 runtime table, plus the constructor arguments **150,000 Pa gauge** and
**298.15 K**. The initial stationary/unloaded condition is declared as
rotation squared 0 and contact load 0 N; the constructor packet confirms the
zero load. The source runtime-table artifact has SHA-256
`5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518`,
equal to the prepared native table. The virgin thermal fields match the
same-process constructor packet **7,776/7,776 bitwise**. Volume interpolation
gives `0.02422534039196296 m³`; `initialize_gas` then gives
`2.4560436592588992 mol`, `298.15 K`, and `251325 Pa` absolute: **4/4
bitwise** against constructor return. Output:
`tyres/output/reconstruction/r1-source-initial-thermal-gas-audit-20261205.json`.

This establishes an independently generated initial thermal/gas state for
the stated scenario. The constructor's eight sector calls still determine
timers, history and sector side fields; subsequent contact creation, bristle
heating, abrasion, ring motion and gas pressure feedback require the dynamic
trajectory. The two-step R1 contact-active capture exhibits no positive
thickness/history/wear-grip increment. Its 41 carried contact thermal fields
persist exactly from first contact return to second sector entry.

An earlier isolated native R1 wear-step-5 comparison has a genuine positive
removal: pool 11, bristle 0 requested and used
`3.0946078424081984e-09 m`, with source and native thickness, reciprocal,
four couplings, temperatures, timer and wear grip equal. The source replay
matched 40/40 compared bristle states across 20 eligible contacts, while
excluding sector-affected contacts and unsupported contact management. This
validates the bounded abrasion arithmetic, **not** a source-only multistep
wear trajectory. To test its force feedback, a same-thread positive-abrasion
two-step run needs contact entry/leave plus the next contact entry, complete
pool/thermal grid, cache and terrain descriptors, gas/sector boundaries and
the running force. A known sliding condition or a bounded wait-until-positive
wear trigger is needed; merely enabling Wear does not create abrasion.

Local sources: pinned R1 TGM; generated table and native packets under
`tyres/output/reconstruction/`; `runtime_initial_thermal_grid.py`,
`gas_state.py`, `lookup_runtime.py`, `runtime_heat_wear.py`, and
`references/rf2-reconstruction/r1-native-positive-wear-comparison.json`.
No external source was used.
