# R1 gas Cp source substitution at a linked native gas call

Checked 2026-11-30 against local R1 TGM
`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`
(SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`),
installed ModMode (SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`),
and the retained same-invocation packet
`tyres/output/reconstruction/r1-native-linked-replay-inputs-20261129/`.
Source code: `tyres/reconstruction/runtime_source_gas_cp.py`,
`tyres/tools/compare_r1_source_gas_cp.py`, and the optional source-Cp input in
`tyres/tools/replay_native_linked_gas_coupling.py`.

The six declared `InternalGasSpecificHeatAtConstantVolume` pairs produce the
six native prepared Cp values and six axis temperatures. Computing each
nonterminal inverse interval as `1/(T[i+1]-T[i])`, with terminal inverse zero,
also matches the captured prepared axis. All **18 binary64 scalars match
bitwise**. The gas replay with these TGM-produced Cp samples yields native
volume, temperature and absolute pressure **3/3 bitwise exact** for this one
gas call. The captured call uses the near-unity polynomial pressure-power
branch. The full report is
`tyres/output/reconstruction/r1-source-gas-cp-comparison-20261130.json`.

Reproduce from repository root:

```text
python -B tyres/tools/compare_r1_source_gas_cp.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm tyres/output/reconstruction/r1-native-linked-replay-inputs-20261129 --out tyres/output/reconstruction/NEW-r1-source-gas-cp-report.json
```

The Cp extrapolation policy, gas factor at runtime offset `0x1268`, volume
lookup and incoming gas state still come from the same native packet. Thus
this substitutes one source-produced input; it does not establish a
source-only pressure trajectory or wear/thermal evolution. A next source
substitution should identify the constructor producer of gas factor `0x1268`
and verify it against the captured value `34.51846738004833`. The retained
`0x1409ae430.c:1771` writes its reciprocal from a local value, but that
captured reciprocal is `0.02897`. The decompilation alone does not establish
the local value's origin. The first
independent multistep thermal comparison still needs an initializer-to-first-
runtime thermal capture as described in
`r1-virgin-thermal-transition-gate-20261130.md`.

Follow-up: `r1-source-gas-factor-linked-comparison-20261130.md` identifies
that constructor default and reproduces the captured gas factor exactly.
