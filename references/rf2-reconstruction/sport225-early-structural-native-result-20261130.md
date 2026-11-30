# Sport225 native structural cases 0–2 in one fresh process

Recorded 2026-11-30 by `tyres/tools/capture_rf2_sport_combined_firststeps.py`
from fresh ModMode PID 46568 using the one-point `pTool/sp1.tgm`.
The hash-gated packet directory is
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568/`.
Its manifest, before-snapshot and decoded observation validate executable,
TGM, compact input, live axes, array dimensions and each packet's SHA-256.
The automated run was stopped after the recorder captured the first successful
Patch case. This note covers only the successful structural returns 0–2.

| Structural case | Last native step counter | Cumulative scheduler counter | Live matrix entries established | Compact record SHA-256 |
|---|---:|---:|---|---|
| 0 | 19,999 | 20,000 | Identity remains | `6fb68ba05c3e76bebcdc1c1e5e4f14c302f347a13585d7c6c651a9ed557099f8` |
| 1 | 47,999 | 68,000 | Row-major entries 0, 3 | `621fa58c244c47814a479033eede379d90bb2c2b89e5c63cb5e4a66c6f6cf044` |
| 2 | 29,999 | 98,000 | Adds entries 18, 21 | `0a6f640df217772671c8bee59fa05223d66ca8f1289ad357583fb2b90adaadcb` |

The same native worker thread returned all three cases. Total mass was
`11.311250722447982 kg` at each return. The 49-node outer cross-section
equaled the idle outer geometry. The complete live profile memory had the
same SHA-256 `b694aab08e396225e36197cce9566853fada7b30845f151bfc29bd116c95096a`
at all three returns. Its raw bytes differ from the older case-4 packet in a
different process; the profile range includes pointers and other fields, so
that hash difference does not establish an outer-geometry difference.

The three return packets also satisfy the native stored-force completion
criterion: their combined errors are respectively `0.00014597656711589103`,
`0.0001324181390840519`, and `0.00016560232559769636` N against a common
threshold of `0.00019311250722447982` N. The caller checks this criterion
after each 1,000-step block and advances only when it reaches 100 percent;
see `sport225-structural-return-gate-20261130.md`. This is numerical QSA
convergence, not independent physical-tyre validation.

The nine baseline/header doubles were recomputed by case 0. Every one differs
from the original compact input; they then remain byte-identical through
cases 1–2 and match the independent native one-point case-4 capture exactly.
In particular, baseline X/Rx is `9.876542536343862e-06 m` and
`8.742740175191248e-09 rad`. The 1,568-byte per-node compact region from
offset 192 onward also already matches the prior case-4 output at case 0,
while differing from the original compact input in 862 bytes. In contrast,
the 12 compact inverse doubles at offsets 96–191 are still the original input
at case 0. They change when the loaded cases populate the matrix.

The case-1 matrix positions 0 and 3 are bitwise equal to the prior native
case-4 final values `2.086402929716259e-06` and
`1.0297635522232246e-07`. Case 2 adds positions 18 and 21, also bitwise
equal to the prior final values `5.262657077345896e-08` and
`7.69027226818519e-06`. This directly observes incremental matrix
construction for this one-point schedule. It does not prove the remaining
matrix rows, the completed source replay, Patch parity, runtime force, or
physical real-tyre accuracy.

Reproduction used direct byte comparison of the labelled packet ranges
`early-0.bin` through `early-2.bin` against the retained `matrix.bin` under
`tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/`, and
against the original compact bytes returned by `probe_record(sp1.tgm)`.
The previous one-point capture and its independent repeat are documented in
`sport225-fresh-matrix-repeat-result-20261130.md`.
