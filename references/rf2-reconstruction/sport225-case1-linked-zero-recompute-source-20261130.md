# Sport225 Case 1 from the linked native entry (2026-11-30)

The linked native Case-0-success/Case-1-entry capture observed **zero**
axisymmetric force-assembler calls between the fresh Case-1 setup and its
first integration step. The hash-bound comparison of that entry with the
independent 20,000-step current-source Case-0 replay found every Case-1
position, velocity, mass, force and contact magnitude bitwise equal for the
zero-recompute candidate. Sources and exact hashes are documented in
`sport225-case0-case1-independent-linked-comparison-20261130.md`.

`tyres/tools/solve_sport_case1_bounded.py` now reads the **current**
`sport225-case0-source-current-20261130.json` and matching data-only
checkpoint, checks them against the linked comparison report, and uses zero
entry recomputes by default. Values 1–3 remain explicit diagnostic
alternatives and are labelled as different from the observed native entry.
The initial source setup passed with global adaptive counter **20,000**,
display counter **19**, and selected X force **452.45002889791925 N**.

A bounded independent eight-step run with `--entry-recomputes 0` completed:

| Quantity | Observed value |
| --- | ---: |
| Case-1 integration steps | 8 |
| Global scheduler counter | 20,008 |
| Combined stored-force error | 132.7797199272031 N |
| Completion threshold | 0.00019311250722447982 N |
| Report SHA-256 | `7a90d4cdc214a29010b2c23aa82c5e26d6d43e3c4dc80f3904ec213c8c3b24cc` |
| Checkpoint manifest SHA-256 | `edb1b603fc9e52c5181d9ef244ff9aac63d41f37d4948cd2e31538f51a22b808` |

The ignored local report is
`tyres/output/reconstruction/sport225-case1-linked-zero-recompute-8-20261130.json`;
its resumable checkpoint has the same stem with `.checkpoint`. The previous
eight-step diagnostic with **two** recomputes gave 132.91193250426616 N and
is not the observed native entry path. This new eight-step result verifies
the source handoff and bounded integration, not Case-1 convergence or
same-step native trajectory parity. The native Case-1 case returned at
48,000 local steps, which is not yet reproduced independently.

A separate one-step resume from that exact eight-step checkpoint succeeded at
local step **9**, global scheduler counter **20,009**, and combined error
**132.713203689272 N**. Its fresh ignored report/checkpoint stem is
`sport225-case1-linked-zero-recompute-9-20261130`. This checks checkpoint
load and continuation; it is still far from the native completion gate.

A subsequent **300-second bounded continuation from step 9** completed at
local step **209**, global scheduler counter **20,209**. The stored-force
error fell from 132.713203689272 N at step 9 to 80.99231615501668 N at
step 100, 65.87115147082041 N at step 200 and **62.650728291416456 N**
at step 209. The completion threshold remains 0.00019311250722447982 N;
this is a decreasing early transient, not convergence. The fresh ignored
report is `tyres/output/reconstruction/sport225-case1-linked-zero-recompute-batch300-20261130.json`
(SHA-256 `c49e44a0abbf6aca51ea9b7bbb4e5c2e397530e2422901cddfb28a62f4e0d3bb`);
the matching checkpoint manifest SHA-256 is
`181d07ec72f25ed97ae709905de986e3ba787808acfcbfd0863f0cca2a311018`.
Its provenance still identifies the current Case-0 report SHA-256
`03dd8f55e9b0629684eb58e80f50d3496a4fa7b6cca97504b03530ff476bcce3`.

A second bounded continuation from that step-209 checkpoint reached local
step **2,260**, global scheduler counter **22,260**, in 304.36 seconds.
The stored-force error fell to **5.008577988594911 N**, still above the
0.00019311250722447982 N threshold. The fresh ignored report
`tyres/output/reconstruction/sport225-case1-linked-zero-recompute-batch300b-20261130.json`
has SHA-256 `555f9a924ff638af6549a1bf55e29e580f44cbac1f6c4b41231911a6c5727c15`;
its checkpoint manifest SHA-256 is
`befe07272a27f5b39c2dabdf2f6a23542a8e9bf50a9ce6abb7188f27ee7a0cb6`.
The report keeps the same current Case-0 provenance hash. This run proves
repeatable bounded progress, not the native Case-1 trajectory or completion.

A third bounded continuation reached local step **4,508**, global scheduler
counter **24,508**, in 303.81 seconds; error dropped to
**0.35667449586296457 N**. Report SHA-256:
`0c6263ec5c1c95ebe850263591b1ce9bf4cf852b726720518b232e4f1ea905ab`;
checkpoint manifest SHA-256:
`491451191fc97cfa26222010c3bdb40317f37e089a430d162ccfe2c1d04d5111`.
It remains above the same 0.00019311250722447982 N threshold. The report
and checkpoint use the same stem `sport225-case1-linked-zero-recompute-batch300c-20261130`.

`tyres/tools/run_sport_case1_series.py` continues from a supplied report and
checkpoint in bounded 300-second child processes. Each child runs at Windows
BelowNormal priority, writes fresh paths, then the wrapper verifies manifest
SHA-256, monotone local/global counters and case identity before proceeding.
It stops at independent completion or local step 48,000. The separate
`--preflight` check passed against the step-4,508 pair. The wrapper does not
read an active checkpoint directory.

Ten lower-priority series batches passed those hash/identity gates:

| Batch | Local step | Global counter | Error (N) | Report SHA-256 | Manifest SHA-256 |
| --- | ---: | ---: | ---: | --- | --- |
| 1 | 4,939 | 24,939 | 0.14860564708798554 | `10a91e8aef1c59c43bb822f8dd30b0c474c96aaba66af57fb3679406b018fdf3` | `45fd3c30e0942d95ecf00193c428d7a86e6ff89f2d7707e822a84fa72ca3cd7f` |
| 2 | 5,485 | 25,485 | 0.147696343261357 | `248dcd4ee21df9a285817d06f526090be3677301ab277c6dccc3e623fac79c6b` | `34305f28d65109f94005df5b0ed63a3b5ee6f493282a16efa75dbc97d06aa60c` |
| 3 | 5,954 | 25,954 | 0.1546081562945282 | `8e9abc96126e3b86d9156c38cf0cd59459258b95eee3374baf645b8ff1f2515e` | `5509b0aae5c35f7631709808f0e0c449ba62d787fef4708b2a154ed519c6c32e` |
| 4 | 6,498 | 26,498 | 0.13409904993328514 | `af860af8352c08ba735c36f888e28fcec1ee3d4447030347c01769eac5e848c6` | `77eb6438f6f2c51070275d6c3d62858114d19b0306828275fc316bf6767df717` |
| 5 | 6,963 | 26,963 | 0.1075206257310122 | `c5bfd6deb53323949463b6a6cd0c6ccf4819f3e9389fd939af5a50be323b3ad6` | `ba349822a2b7b5d3465f94f44ef8522652ad7df50e63c1bfcbef6917dcf1ee3b` |
| 6 | 7,481 | 27,481 | 0.09380989335731643 | `9a01cc014a4f4ac02324cd11018b0a6666dccdda2d750d72200ecd58c46271a1` | `a3836edb814680c8176948e7011d4169906232f7cf96c720c255bd233fc64b04` |
| 7 | 7,905 | 27,905 | 0.09404096249669575 | `363fb92de7e0142a3928f6ce9ecf190596acbcf4d82d78b44fa61d5091023e2d` | `8cb21ea6794d34b7db04f4d916e58ed1ee04efb4869b84f142cef6fbd4dcba74` |
| 8 | 8,330 | 28,330 | 0.09314961406257535 | `ad324e63cfe920006b93758c5913531ac76db893892c95308236cbf06a8fbb1e` | `53ee73f960567ec64ae09f5e876968121ea22e10aa77c494d66a00fce6613d07` |
| 9 | 8,816 | 28,816 | 0.0906809496673435 | `60cb27b6a326b3e3f047cf68deb7be9aa0d71dce4bb09a93851de120048756cd` | `df79ff5f150e40b14aa72bb498a1270e13378a05f1f404ab4b6f70f2928a0db2` |
| 10 | 8,826 | 28,826 | 0.09062780961068945 | `afc8d5bcaf7c142bf5e13529f5d4b620efe5bbf8198656001271042dc50088a6` | `895199d05c2e05a2f78d269d32a1fbfa3882a87fa5d6cb3e0571cbdd0d3bef51` |

The error was **0.12119481840665677 N at step 5,100**, then rose; the
adaptive ramp fell from 1.0 to 0.7612 by step 5,300 as the stagnation cap
activated. This is not monotone convergence. A later same-run native capture
now provides Case-1 packets at 5,000, 5,100, 5,300 and 5,500 completed steps;
its stored-force errors differ substantially from this source trajectory.

At the completed step-5,485 checkpoint the maximum source velocity is
0.11497353403995773 m/s at **inactive node 281**, whereas the maximum among
the 98 active axisymmetric nodes is only 0.06564356074033673 m/s. The
auto-damping scan uses all 11,956 velocities, so the inactive maximum explains
the held source damping value 0.9983502646596005 between display refreshes.
It does not prove that native Case 1 uses the same refresh cadence; a native
same-invocation midpoint packet must include velocities, damping and ramp.
The source display counter starts at 19 and is advanced once per 1,000 local
steps. Its sector expansion fires only when that counter is divisible by
eight: counter 24 at step 5,000 refreshed all inactive velocities; counter 32
will not occur until step 13,000. At step 6,498, completed-checkpoint node 281
still has the same maximum speed, while active maximum speed has fallen to
0.045164209662084225 m/s and damping remains 0.9983502646596005. This
explains the source plateau through that point. Error resumed declining by
step 6,963 despite the held damping. The native controller's
actual display cadence across Case 1 has not been measured at these counters.
From steps 7,481 to 8,330 the error is almost flat near 0.093 N, still about
480 times the completion threshold. The series stopped at step 8,826 after
the native midpoint packet showed substantial earlier trajectory divergence.

A fresh same-invocation native Case-1 midpoint run later established a much
larger native/source difference already at local step 5,000, despite bitwise
equal Case-1 entry vectors. The source branch from immutable step-4,939
checkpoint captured separate step-4,999 and step-5,000 pre/post-display
states in `tyres/output/reconstruction/sport225-case1-source-display5000b-20261130-*`.
The diagnostic report SHA-256 is
`133dc00d130408e96ef57960f0aa7bebd8e9910ab789fafa5b243799f9904f52`,
and it binds the resume manifest SHA-256
`45fd3c30e0942d95ecf00193c428d7a86e6ff89f2d7707e822a84fa72ca3cd7f`.
Its display expansion changed 11,760 position and velocity rows and no force
rows; the native exit-to-scheduled pair changed 294 stored force rows and no
position/velocity rows. These observations refer to different controller
operations, and the divergence precedes that native force refresh. See
`sport225-case1-native-midpoint-force-refresh-20261130.md` for the native
packet and comparison.

After the verified step-8,826 checkpoint, the lower-priority source series
was stopped at the next batch boundary to pursue the earliest divergent
integration step. Its process session exited; no batch-11 report/checkpoint
path was created. The step-8,826 checkpoint remains valid. No independent
Case-1 convergence or native midpoint parity is claimed.

To continue from this exact checkpoint, use fresh report/checkpoint paths:

```powershell
python -B tyres/tools/solve_sport_case1_bounded.py --resume tyres/output/reconstruction/sport225-case1-series-20261130/case1-source-010.checkpoint --out tyres/output/reconstruction/<new-case1-report>.json --checkpoint-out tyres/output/reconstruction/<new-case1-report>.checkpoint --entry-recomputes 0 --seconds 300 --max-steps 60000
```

The raw capture, comparator and runner are local project sources; no external
source was used for this result.
