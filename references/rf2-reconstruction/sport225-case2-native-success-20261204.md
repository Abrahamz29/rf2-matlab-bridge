# Sport225 Case 2: same-process native success and first display boundary

Captured and independently revalidated 2026-12-04 under
`tyres/output/reconstruction/sport225-case2-success-20261204-run2/`.
The installed ModMode executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the pinned one-point Sport225 TGM SHA-256 is
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The same QSA/controller and worker thread pass the recorder's Case-0
20,000/display-20, Case-1 entry/display-22 and Case-1
48,000/display-69/global-68,000 gates before Case 2. The offline validator
reopened all packet bytes and hashes, checked allocation and phase identity,
and recomputed the completion criterion from the native stored force vectors.

| Case-2 phase | Local completed steps | Global scheduler | Display | Cumulative getters |
| --- | ---: | ---: | ---: | ---: |
| First display: integration exit | 1,000 | 68,999 | 71 | 138 |
| First display: next scheduled entry | 1,000 | 69,000 | 72 | 140 |
| Successful `99f260` return | 30,000 | 98,000 | 100 | 196 |

At the first display transition, two getters occur under Case-2 ID at QSA
step 999, display 72 and scheduler 69,000. Their indices are 138–139. Across
the whole Case-2 trajectory, there are **58** Case-2 getter calls in **29**
distinct 1,000-step display buckets, exactly two per bucket. This confirms
the Case-1-style getter cadence for this native run through step 29,000.
The scheduler increment follows integration exit, which explains 68,999 at
the step-1,000 exit versus 69,000 at the next scheduled entry. The current
recorder does not isolate each getter's individual force-assembly effect;
the exit and scheduled node states bracket their combined effect.

The successful native residual is **0.00016560232559769636 N**, below the
mass-scaled **0.00019311250722447982 N** threshold. The genuine successful
return occurred after **30,000** local steps and confirms the earlier
independent native Case-2 milestone. This is numerical QSA convergence, not
physical validation of the tyre.

The success packet stores the 11,956-node state, 49 profile records, global
adaptive state, controller and 144 selected bulk cells. The complete raw
packet SHA-256 is
`f532ccea94a3c504fcdff1371621f9a38344ecd3f0d8be9f3e8ed096fc025145`.
Its 0x2a0-byte QSA header **does not extend to the compliance matrix at
QSA+0x2b8**. Therefore this run does not directly record Case-2 matrix
slots `C[3,0]` and `C[3,3]`; no stored-matrix parity is claimed from it.
The earlier separate native structural capture did record those two slots as
`5.262657077345896e-08` and `7.69027226818519e-06`, respectively; see
`sport225-early-structural-native-result-20261130.md`. Ring observations
can be derived from this run's solved nodes and compared with that earlier
oracle, but the missing bytes cannot be reconstructed as a same-process
stored-field observation.

The Case-1 success and Case-2 first scheduled packets in this run match the
separate validated run3 in all **11,956/11,956** force, velocity, position and
mass node rows bitwise. Their complete state-buffer hashes differ because
other per-node fields are outside those four comparisons. This supports a
repeatable dynamic branch without implying full-state byte identity.

Revalidate from repository root:

```powershell
python -B -c "import sys,json,pathlib; sys.path.insert(0,'tyres/tools'); from capture_rf2_sport_case2_success import validate_capture; p=pathlib.Path('tyres/output/reconstruction/sport225-case2-success-20261204-run2'); print(validate_capture(p,json.loads((p/'before.json').read_text()))['computed_convergence'])"
```

Sources are the retained local native packets and existing project code. No
external source was used.
