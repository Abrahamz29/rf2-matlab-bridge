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

To continue from this exact checkpoint, use fresh report/checkpoint paths:

```powershell
python -B tyres/tools/solve_sport_case1_bounded.py --resume tyres/output/reconstruction/sport225-case1-linked-zero-recompute-8-20261130.checkpoint --out tyres/output/reconstruction/<new-case1-report>.json --checkpoint-out tyres/output/reconstruction/<new-case1-report>.checkpoint --entry-recomputes 0 --seconds 300 --max-steps 60000
```

The raw capture, comparator and runner are local project sources; no external
source was used for this result.
