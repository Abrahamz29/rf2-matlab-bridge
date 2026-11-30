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

## What can be isolated from the retained case-0 header

The target `lookup_record` contains 24 header and 196 profile doubles.
At successful structural case 4, fields 0-8 have already been written from
the baseline test; header fields 9-11 are zero in all three packets because
the subsequent Patch/volume work has not run. The common total mass is
`11.311250722447982` kg, so the native Fx and Mx amplitudes are
`452.45002889791925` N and `141.39063403059978` Nm.

Relative to the virgin one-point run, **all 196 profile doubles differ** in
each other context, with maximum absolute differences `1.548295685049883e-06`
(two pressures) and `1.437396960887738e-06` (full grid). Each of the four
per-node profile fields differs at all 49 nodes. Header baseline X center
(`header[3]`) changes by `+8.75260815820358e-09` m and
`-5.9905382855591675e-09` m respectively; baseline X rotation
(`header[4]`) changes by `+3.636064631167273e-10` and
`+5.883143042627356e-10` rad. Baseline inertia and gas-volume fields
0-2 and 5-8 also change. This directly establishes a case-0 output
difference before Fx/Mx matrix assembly.

The changed four X-block C fields cannot be explained by that baseline
shift alone. Using the observed baseline difference and the native
`(loaded_response - baseline) * (1/amplitude)` formula gives:

| Context vs one point | C field | Actual ΔC | ΔC if only baseline changed | Implied loaded-response change, approximate |
| --- | --- | ---: | ---: | ---: |
| Two pressures | `C[0,0]` | `-7.585712812407498e-09` | `-1.934491678456346e-11` | `-3.4234033730269403e-06` m |
| Two pressures | `C[0,3]` | `-4.774542787614851e-10` | `-8.036389432936988e-13` | `-2.156605957599552e-07` rad |
| Two pressures | `C[3,0]` | `-1.738759033841787e-08` | `-6.190373371060305e-11` | `-2.44968981405503e-06` m |
| Two pressures | `C[3,3]` | `-1.8544520790767557e-10` | `-2.5716446185398357e-12` | `-2.5856609060879304e-08` rad |
| Full grid | `C[0,0]` | `+1.2881952302035942e-09` | `+1.3240220804385758e-11` | `+5.76853430846137e-07` m |
| Full grid | `C[0,3]` | `+7.88609467798303e-11` | `-1.3002857038063528e-12` | `+3.626895195371643e-08` rad |
| Full grid | `C[3,0]` | `+4.435748112751434e-09` | `+4.2368706574034414e-11` | `+6.211826997764024e-07` m |
| Full grid | `C[3,3]` | `-3.236300139622744e-08` | `-4.160914252180329e-12` | `-4.575236972241461e-06` rad |

The last column reconstructs `baseline + C*amplitude` from stored
rounded doubles; it is not a captured native observer return. The
baseline-only column is at most about 1.7% of the actual change in
magnitude. Thus the case-1 and case-2 loaded X responses also changed.
The retained final case-4 packet does not reveal **when within** cases
0-2 the histories first diverged. A case-0 success packet is the first
needed checkpoint; cases 1 and 2 then distinguish their individual loaded
responses. The historical original TGM record is not among these three
fresh native contexts and is not assigned this explanation.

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
