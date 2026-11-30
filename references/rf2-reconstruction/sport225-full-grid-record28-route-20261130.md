# Sport225 original-grid record 28 native matrix route

Offline preparation, 2026-11-30. The input is the **unchanged original**
`tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm`
(SHA-256 `aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171`).
Its QSA axes are 5 pressures × 3 temperatures × 4 squared rotations. The
target is pressure index 2 (234,100 Pa gauge), temperature index 1 (353.15 K)
and rotation index 0 (zero), hence zero-based record
`(2*3+1)*4+0=28`. The last of its five structural cases is automated test
`28*5+4=144`. The 60 original legacy records occupy 952,320 decoded bytes.
After the native legacy-reader compaction, all 60 records occupy 105,600
bytes, SHA-256
`51f7b6e49686aec84ee460c5edfea2ac1640ab82ed8187488abab4eb73efbc83`.
Target input record 28 is 1,760 bytes, SHA-256
`1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`,
identical to the target inputs of the completed one- and two-pressure
diagnostics. These are local source/codec facts, not native run results.

## Bounded recorder and native start

`tyres/tools/capture_rf2_sport_full_grid_matrix.py` is read-only and
explicitly opt-in. It does not launch, load, stop or modify tTool. Its
pre-attach gates require exact installed ModMode SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
the unchanged source TGM, 49×2×122 state geometry, virgin zero
force/velocity, step counter `0xffffffff`, disabled UI run flags and stable
all-zero process-global adaptive scheduler. The live hook checks **all**
five/three/four QSA axis values, the full 105,600-byte compact preloaded
lookup, source profile, exact case 144, state allocation and full-state fixed
pressure. It emits one packet only after native case 144 returns success.
The bridge accepts no earlier case for this run. A gate failure or timeout is
not a valid matrix.

Use a newly started tTool process from the Steam rFactor 2 root with
`+tTool +multiple +trace=2`. A same-process TGM reload is not a virgin
scheduler, as measured in `qsa-scheduler-global-reset-xrefs-20261130.md`.
Verify a byte-identical installed `pTool/sp225.tgm`, load it in that exact
process and confirm the cross-section. Before enabling Run Automated, arm:

```powershell
python tyres/tools/capture_rf2_sport_full_grid_matrix.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp225.tgm' --out tyres/output/reconstruction/sport225-full-grid-record28-<run-id> --timeout 7200
```

Start `Run Automated` in the same window only after `ARMED`. Stop it after
the case-144 packet is saved. A failed earlier operating point prevents the
target measurement and must be recorded as a bounded failure, not promoted
to a stored lookup comparison.

The one-point capture took about 83 seconds from `before.json` creation to
`matrix.bin`; the two-pressure capture took about 169 seconds. Linear scaling
of the latter to 145 structural test completions suggests roughly 41 minutes
to case 144. This is only a planning estimate: earlier pressure/temperature/
rotation points may converge at different rates or fail. The recorder's
7,200-second ceiling is a bound, not a promise of completion.

## Comparison after a successful packet

```powershell
python tyres/tools/audit_native_qsa_matrix.py tyres/output/reconstruction/sport225-full-grid-record28-<run-id>
python tyres/tools/compare_sport_full_grid_matrix.py tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130 tyres/output/reconstruction/sport225-full-grid-record28-<run-id> --two-pressure tyres/output/reconstruction/sport225-two-pressure-native-matrix-20261130
```

The comparator checks raw/manifest/snapshot binding, virgin distinct PIDs,
executable and TGM identities, exact matching **target input** record,
geometry, pressure/temperature/rotation and the three expected grid/case
indices. It reports native full-grid matrix/header/node differences against
the one-point and two-pressure runs and compares its output record directly
with the historical original source record 28. The historical source stores
the twelve inverse values and 196 node fields but not its unreduced 6×6
compliance matrix, so there is no direct source C comparison.

If the new full-grid output equals the historical record, the installed
executable can reproduce it under a full preceding-grid trajectory; this
would strongly implicate grid context but would not isolate one scheduler
global. If it differs, the current full-grid history still does not
reproduce the historical source record; the generating executable/version,
settings, numerical environment or another upstream state remain to be
investigated. The static causal route and its limits are in
`sport225-ghidra-grid-history-audit-20261130.md`. Neither outcome validates
physical tyre force.

Offline verification: original source SHA, axes, compact lookup and target
record checks passed; two targeted Python tests, four Node case-gate tests,
and Python/JavaScript syntax checks passed. Native loading and case-144
convergence were subsequently completed as described below.

## Native original-grid result

Fresh PID 27120 loaded the byte-identical original Sport225 TGM, passed the
virgin scheduler/state gates and completed native case 144 at grid index 28.
The bounded output is
`tyres/output/reconstruction/sport225-full-grid-record28-20261130/`, raw
packet SHA-256
`46ef37115d01ab0927ca3b987a9910edaa98aac092d14a2254b5e40549c030d8`.
The target condition was 335,425 Pa absolute, 353.15 K, zero rotation and
11,956 state nodes. `before.json` was created at 04:46:46 and `matrix.bin`
at 05:19:16 local time, about 32.5 minutes apart. The independent
six-column inverse audit reproduced the twelve native stored fields exactly;
maximum identity residual was `3.8706584228150895e-18`.

The target compact **output** record has SHA-256
`cbced08a76a2283bd3ff8220ccbe73064dc8afac4fa6f4298b0c40f8018265ff`.
It differs from the one-point output `42d050535d19d8713ac51840808d93b2d55385dab06f1e6ac967a7a352c09375`,
the two-pressure output
`229962dfd6df7dada9f6050f0cba1bd45ca2d0fbae41d798f1d3cefa3228ca53`,
and the historical source record
`1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`.
The comparator verifies exact target input record and physical operating
point across the three current runs; its output is summarized here:

| Comparison (right minus left) | Matrix C | Packed inverse K | Header | Per-node fields |
|---|---:|---:|---:|---:|
| Full grid vs one point | 4/36 changed, max `3.236300139622744e-08` | 4/12, max `553.652098835606` | 13/24 | 196/196, max `1.437396960887738e-06` |
| Full grid vs two pressures | 4/36, max `3.2177556188319766e-08` | 4/12, max `1977.1719313841895` | 13/24 | 196/196, max `1.2325920003830593e-06` |
| Full grid vs historical source | Source C unavailable | 12/12, max `63003.07775021251` | 21/24 | 196/196, max `1.150149461989769e-06` |

The four matrix entries varying across current grid contexts are C[0,0],
C[0,3], C[3,0] and C[3,3]. The other 32 are bitwise equal among the
one-point, two-pressure and original-grid target captures. For example,
packed K[2] stays `1963656.2638354788` across all three current runs,
whereas the historical source stores `2026659.3415856913`. K[10] likewise
stays `47245.44024137475` versus historical `43481.98887553117`.
The full-grid target baseline X is `9.870551998058303e-06` m; the source
stores `9.841845639279197e-06` m.

Thus one preceding point and the original preceding 28-point grid both
change the current target output, but this particular exact-source,
exact-executable fresh full-grid run **does not reproduce** the historical
record. The result rules out the claim that simply restoring the original
grid trajectory is sufficient under these current conditions. It does not
identify the historical generating executable, whether its input prefix was
later edited without regenerating lookup, its solver settings/numerical
environment, or any other missing provenance. The Ghidra scheduler analysis
in `sport225-ghidra-grid-history-audit-20261130.md` shows a possible route for
grid effects; this experiment does not isolate that route from other
grid-dependent state. Physical tyre-force accuracy remains untested by
these matrix comparisons.
