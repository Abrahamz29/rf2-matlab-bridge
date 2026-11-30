# Sport225 fresh-process matrix repeat

Native local experiment on 2026-11-30. The exact procedure and gates are in
`sport225-fresh-matrix-repeat-protocol-20261130.md`. Both runs used ModMode
SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
one-point TGM SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`,
and the exact original compact legacy input record SHA-256
`1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`.
Both read-only before-snapshots had `step_counter=0xffffffff`, disabled run
flags and stable all-zero adaptive scheduler history. Fresh distinct PIDs were
52016 and 29532. Both completed native structural case 4 at grid index 0,
335,425 Pa absolute, 353.15 K, zero rotation and 11,956 state nodes.

The first raw packet at
`tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/`
has SHA-256 `b3166b7d90ebfd4e591bb083e549a3370543ce7a3c4af02dfad82f544a61e821`.
The second packet at
`tyres/output/reconstruction/sport225-onepoint-native-matrix-repeat-20261130/`
has SHA-256 `86f7a5f7034509ee21382086a0dea5e986469427bdf2a93afdf6e9525c595e57`.
The second native matrix independently inverts to its twelve stored fields
with zero field error and maximum identity residual
`3.8706584228150895e-18`.

The following exact-identity comparison was rerun after capture:

```powershell
python tyres/tools/audit_native_qsa_matrix.py tyres/output/reconstruction/sport225-onepoint-native-matrix-repeat-20261130
python tyres/tools/compare_native_qsa_captures.py tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130 tyres/output/reconstruction/sport225-onepoint-native-matrix-repeat-20261130
```

| Native output | Compared values | Changed values | Maximum absolute difference |
|---|---:|---:|---:|
| Compliance matrix C | 36 | 0 | 0 |
| Packed inverse K | 12 | 0 | 0 |
| Compact lookup header | 24 | 0 | 0 |
| Compact per-node fields | 196 | 0 | 0 |

The entire 1,760-byte compact output record is byte-identical, SHA-256
`42d050535d19d8713ac51840808d93b2d55385dab06f1e6ac967a7a352c09375`.
Raw packet SHA-256 values differ because `matrix.bin` also contains process
addresses, full state and scheduler ranges. Therefore the current *fresh,
one-point* native computation is bitwise repeatable for the measured output
under these two runs. The difference from original source record 28 (compact
SHA-256 `1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`)
is not explained by run-to-run variation at this diagnostic point. That does
not establish a unique historical cause: the source file does not identify
its generating executable or preserve its multi-point scheduler trajectory.

## Next discriminating native test

The original Sport grid has 5 pressure × 3 temperature × 4 rotation points.
Record 28 is zero-based, so its final structural case is automated test
`28*5+4=144`; reaching it from index 0 requires 145 structural test
completions. The original file's full automated schedule has at least
`60*5=300` structural tests, plus patch tests. A full-grid run to index 144
is technically possible with a new hash-gated recorder but is materially
longer than this one-point repeat. The current one-point recorder explicitly
requires a single axis point and case 4, so it cannot validly be reused for
case 144 without a separate gate/decoder revision.

A smaller two-pressure diagnostic (original 160,000 Pa and 234,100 Pa gauge
records at 353.15 K and zero rotation) would reach the target after ten
structural cases and directly test whether even one preceding grid point
changes the final matrix. It would **not** replicate all 28 preceding
source-grid points or determine the historical executable version. If that
smaller test is bitwise equal to the one-point result, a full original-grid
run remains the discriminating test for longer scheduler history. Physical
force accuracy and every other grid location remain outside this result.
