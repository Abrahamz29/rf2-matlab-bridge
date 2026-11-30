# Source-derived Runtime52 in a force-bearing R1 contact step

Local comparison, 2026-11-30. The R1 TGM is
`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`
(SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).
The exact installed ModMode executable is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The native 40-contact force phase is the linked capture at
`tyres/output/reconstruction/r1-native-admitted-linked-force-20261129/force-phase`.
Its raw entry/exit SHA-256 values are respectively
`8422d539efa9e80e8e34c6356432ac424c625445e3f9c95c254c2396c97edb6f`
and `97cfcf4d9a7a45651a9cb3d6ae6b6506a4b0d03d56dae7fd7011c73a12361da7`.

`build_runtime_table.py` constructed the 52-float per-condition table directly
from the TGM's stored LookupV2, profile geometry and explicit scale settings.
The local JSON table SHA-256 was
`0ab50aa1c61c66a436cf716e47bfbc8e35555f89a59e0151f1bd60a572ed93e5`.
`compare_native_force_source_lookup.py` queried it at 149890.40475058142 Pa
gauge, 298.15000000000003 K and 1040.501451312549 rad²/s² using the captured
**idle-before** pressure, stored carcass temperature and angular velocity. It
replaced the **entire captured Runtime52 vector** in the existing 989870
force-phase replay with this source-derived vector. The local full report is
`tyres/output/reconstruction/r1-native-admitted-source-lookup-preinertia-20261130.json`.

All **52/52 float32 values agree exactly**. The changed 40-contact replay has
zero error in all final force and moment components, active-list membership,
and checked persistent state. This is a controlled source-derived lookup
substitution with bitwise parity at this force-phase boundary.

The correct query epoch is independently supported by the retained ModMode
caller sequence in `runtime-precontact-order.md`: `9ac770` queries Runtime52
with incoming omega; then `ab41f0` changes principal inertia and recomputes
omega before `989870`. A deliberately wrong query from the later force-entry
omega squared (1040.498929285595 rad²/s²) matched only 14/52 float32 values
and caused a maximum 2.70084e-5 N force and 7.76263e-6 Nm moment error. The
pre-inertia omega squared is 1040.501451312549 rad²/s². Pressure is equal at
both observed epochs; the 1.46866e-8 K temperature difference does not change
the 52 float32 results. The angular-velocity timing, not a speculative change
to the interpolation formula, resolves this particular mismatch.

This does **not** independently derive collision/contact geometry, dynamic
state, material initialization from first principles, a full time trajectory,
or a newly solved QSA table. These still enter from native capture or the
original TGM lookup. The previously exact prepared-input force replay remains
the stronger bitwise statement at its own boundary.

Reproduce with the paths above and the local SSE helper:

```powershell
python tyres/tools/build_runtime_table.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-runtime-table-source-overlay-20261130.json
python tyres/tools/compare_native_force_source_lookup.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm tyres/output/reconstruction/r1-runtime-table-source-overlay-20261130.json tyres/output/reconstruction/r1-native-admitted-linked-force-20261129/force-phase tyres/output/reconstruction/native/rf2_sse.dll --out tyres/output/reconstruction/r1-native-admitted-source-lookup-preinertia-20261130.json
```

The tool validates source/TGM/native packet hashes and can be run under a
fresh output name. It does not overwrite the captured inputs.
