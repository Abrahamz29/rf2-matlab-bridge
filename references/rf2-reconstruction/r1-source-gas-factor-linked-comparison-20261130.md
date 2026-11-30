# R1 source molar mass to runtime gas factor

Checked 2026-11-30 against the exact stock R1 TGM (SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`),
retained local ModMode decompilation and assembly in
`tyres/output/reconstruction/modmode-runtime/`, and the same-invocation gas
packet `tyres/output/reconstruction/r1-native-linked-replay-inputs-20261129/`.
The packet's installed ModMode SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

Source route:

1. `0x1400b2580.asm:284-285` initializes descriptor offset `+0x888` from
   binary64 bits `0x3f9daa4fca42aed1`, exactly `0.02897`.
2. `0x1409a6550.c:838` parses `InternalGasMolarMass` into that same descriptor
   field. The R1 `[Realtime]` section has no such assignment, so the
   constructor default applies in this file. Source overrides remain a
   separate, unmeasured branch.
3. `0x1409ae430.asm:2870-2872` divides `1.0` by descriptor offset `+0x888`
   and stores the result at runtime `+0x1268`; the decompilation expresses this
   as `1.0 / local_1520` at `0x1409ae430.c:1771`.

`tyres/reconstruction/runtime_source_gas_factor.py` implements that bounded
producer. The R1 result is `34.51846738004833`, binary64-identical to the
captured runtime field. `tyres/tools/compare_r1_source_gas_factor.py` combines
this source factor with the previously source-produced six Cp samples; all
18 prepared Cp scalars match the native packet, and the same-call gas replay
matches volume, temperature and absolute pressure **3/3 bitwise**. Report:
`tyres/output/reconstruction/r1-source-gas-factor-comparison-20261130.json`.

Reproduce from repository root:

```powershell
python -B tyres/tools/compare_r1_source_gas_factor.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm tyres/output/reconstruction/r1-native-linked-replay-inputs-20261129 --out tyres/output/reconstruction/NEW-r1-source-gas-factor-report.json
```

The comparator and the three changed Python files passed syntax compilation.
Cp extrapolation policy, volume lookup, incoming gas state, and their prior
state updates still come from the captured invocation. This proves one
source-produced factor and one linked gas call, not a source-only multistep
heat/pressure/wear trajectory.

Follow-up: `r1-source-gas-volume-linked-comparison-20261130.md` substitutes
the source-produced Runtime52 volume table in the same captured call.
