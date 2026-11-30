# Sport225 case-4 endpoint across grid histories

Read-only comparison, 2026-11-30, of the three already recorded native
`matrix.bin` packets:

| Context | Packet SHA-256 | Native global counter |
| --- | --- | ---: |
| One point, `sport225-onepoint-native-matrix-20261130` | `b3166b7d90ebfd4e591bb083e549a3370543ce7a3c4af02dfad82f544a61e821` | 122800 |
| Two pressures, `sport225-two-pressure-native-matrix-20261130` | `17a845d7bb1f257e772895b5310c1849a00135fc5222fc44690954daeafe3cfe` | 241500 |
| Original 60-point grid, `sport225-full-grid-record28-20261130` | `46ef37115d01ab0927ca3b987a9910edaa98aac092d14a2254b5e40549c030d8` | 3901200 |

Each raw SHA matches its `matrix-ranges.json` digest. The selected target
condition, TGM and executable are identical under the gates documented in
`sport225-full-grid-record28-route-20261130.md`. At the successful case-4
return, all three packets have QSA step counter 12399, ramp
`0.9051999999999829`, damping `0.9993807857245779`, and the **same**
three residual-history doubles (`0.004459460467814661`,
`0.004504131169760762`, `0.004459460467814661`) with zero stagnation
count. Their global counters differ but are all divisible by four.

The 11,956 node records have the same 35,868 force, 35,868 velocity,
35,868 position and 35,868 previous-force double words **bitwise** in
one-point versus either other run. Mass and contact-load words also agree.
The complete raw state arrays have different hashes because allocation-
dependent words at record offsets `0x50..0x88` differ; their values must
not be treated as dynamic tyre-state differences. The profile arrays do
differ at many numerical offsets, and the stored target record differs as
reported in the full-grid comparison.

This narrows the current-context effect: the changed `C[0,0]`, `C[0,3]`,
`C[3,0]`, `C[3,3]` and output profile values were accumulated from
**earlier structural observations**, while the final case-4 node dynamics
coincide at the measured return. A matching final ramp/history does not
prove matching earlier trajectories. The historical TGM record remains a
separate unknown-provenance target: its twelve inverse fields differ from
all three current runs, including Y/Z terms that remained identical among
these current contexts.

The assignment chain in `0x14099f260.c:459-555` and
`tyres/reconstruction/qsa_compliance.py` identifies the dependencies:

| Native matrix fields | Required successful observations |
| --- | --- |
| `C[0,0]`, `C[0,3]` (Fx row) | Case 1 minus case 0 X center/rotation |
| `C[3,0]`, `C[3,3]` (Mx row) | Case 2 minus case 0 X center/rotation |
| Rows 1 and 2 (Fy/Fz symmetry) | Case 3 Y/Z center/rotation |
| Rows 4 and 5 (My/Mz symmetry) | Case 4 Y/Z center/rotation |

Across the three current runs, all 32 fields outside the four X-block
entries are bitwise equal, including every case-4-derived row field. The
case-4 full node positions and masses are also bitwise equal. Thus the
source observer `observe_ring` would receive identical numerical inputs
and return identical results. The native observer return values were **not
captured separately** in these packets, so direct bitwise equality of its
internal case-4 output is not independently established. The stored
case-4 matrix contribution is bitwise equal.

The next discriminating native measurement is a same-run packet at the
successful target case-0, case-1 and case-2 returns in both a virgin
one-point and a multi-point run. It should include the ring/profile
observations, QSA ramp, step counter and five residual globals. This
locates the first diverging stored observation before case-4 matrix
assembly. It is a proposed measurement, not an executed comparison.

Local source use: the three packet/range pairs above, with prior provenance
and matrix-index interpretation from
`sport225-full-grid-record28-route-20261130.md` and
`sport225-historical-record28-provenance-audit-20261130.md`. No external
source was used.
