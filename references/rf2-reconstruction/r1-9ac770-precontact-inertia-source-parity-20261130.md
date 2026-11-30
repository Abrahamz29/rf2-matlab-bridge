# R1 `9ac770` lookup-to-collision rigid-state preparation

Replayed 2026-11-30 from the retained same-invocation R1 linked capture
`tyres/output/reconstruction/r1-native-admitted-linked-force-20261129/`,
PID 8848, runtime `0x248d9e41238`, thread 2928. The ModMode SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
stock R1 TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The hashed same-thread barriers are caller entry (`fe9a8634414b912f863aefe78da92f43671102fd01b2fbeaa0d09cfa334cca5a`)
and collision entry (`6eccbfd347ed86185d1ebdf0859565130a1ffc43b494d80bf6f81b06878515c1`).

`tyres/tools/compare_r1_precontact_inertia.py` first validates every linked
barrier and the subsequent native contact-entry packet. A fresh
`build_runtime_table.py` run rebuilt the 52-float lookup grid from the TGM;
its JSON SHA-256 is
`0ab50aa1c61c66a436cf716e47bfbc8e35555f89a59e0151f1bd60a572ed93e5`,
the same as the previously retained source table. The query uses the idle
before-caller gauge pressure `149890.40475058142 Pa`, temperature
`298.15000000000003 K`, and incoming angular-speed squared
`1040.501451312549 rad²/s²`. The incoming angular velocity and momentum
from that idle snapshot match the *same-call* caller-entry packet bitwise.

| Boundary calculation | Bitwise match |
| --- | ---: |
| TGM lookup query → current native Runtime52 | 52/52 float32 |
| First `ab41f0` inertia update → angular velocity at collision entry | 3/3 float64 |
| Second `ab4180` update → principal inertia / reciprocal inertia / world inverse inertia | 3/3 + 3/3 + 6/6 float64 |
| `ab4330` momentum from the retained angular velocity and updated inertia | 3/3 float64 |
| Position, velocity, orientation, inverse mass and rotation counter carried across `9ac770` prefix | 17/17 fields |
| Enabled-path force and torque reset | 6/6 float64 |

The source computes `ab41f0` from the TGM-derived current lookup, prior
cached inertia and incoming momentum/orientation. `ab4180` preserves that
angular velocity but recomputes principal/world inertia after the eight
sector contributions; `ab4330` then recomputes momentum. In this observed
invocation, both the idle prior cache and native contact-entry new cache are
exactly `(0,0,0)`. The principal inertia at collision entry equals source
Runtime52 fields 5–7. Existing `runtime_inertia_update.py` and the exact
`ab4330` multiplication order are used in the comparator.

The report is
`tyres/output/reconstruction/r1-native-admitted-linked-force-20261129/precontact-inertia-comparison-v4.json`,
SHA-256 `d710d1620d34ba2f84d9b14bfb055441f5c45aae0476424b6973adf8e4fc65fb`.
Reproduce with a fresh output name:

```powershell
python tyres/tools/build_runtime_table.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-runtime-table-precontact-repeat.json
python tyres/tools/compare_r1_precontact_inertia.py tyres/output/reconstruction/r1-native-admitted-linked-force-20261129 tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm tyres/output/reconstruction/r1-runtime-table-precontact-repeat.json --out tyres/output/reconstruction/r1-native-admitted-linked-force-20261129/precontact-inertia-comparison-repeat.json
```

This closes the *inertia preparation arithmetic* for this one contact-bearing
R1 state. It does not generate the incoming rigid pose, velocity and momentum
from initial TGM/scenario state. The old cached inertia, pressure and
temperature are from the non-atomic idle snapshot, not an instruction-boundary
packet; the current lookup/cache packet follows collision entry. Their exact
same-call values would require a bounded `9ac770` entry/after-lookup packet
containing the full body, old cache `f70:f80`, lookup `1020:10ef`, pressure,
temperature and eight sector inertia triples. This would distinguish true
same-call input parity from consistency with the idle values and exercise
nonzero sector inertia. The normal `98f150` copied frame has zero lookahead
(`r1-segment-frame-zero-lookahead-20261130.md`); segment endpoints, terrain
candidates, contact persistence and complete force remain separate stages.
