# Sport225 Case-1 native first 100 steps (2026-11-30)

## Capture and identity

The bounded recorder `tyres/tools/capture_rf2_sport_case1_earlysteps.py` was
armed on fresh idle tTool PID 50872. The loaded one-point `pTool/sp1.tgm` had
SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`;
the installed ModMode executable had SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
Read-only preflight found 49 profile nodes, two layers, 122 sections, QSA step
`0xffffffff`, zero scheduler history and idle physics/automatic flags. The
recorder printed `ARMED` before the UI started one automated run. It exited
successfully after the first 100 Case-1 integrations; the UI then stopped the
automated run. The raw run is
`tyres/output/reconstruction/sport225-case1-earlysteps-20261130-2308`.

The run's `observation.json`, `manifest.json` and `before.json` have SHA-256
`5bbf3757992e7edb3524243d5229415d9e99d1c7131d275feec7502153880e9d`,
`f04d688d75e8bb23eb836df0f5c229134f835ffa55ff9160d299140ea973a333`,
and `d5d17a011f22e47ebfcc2579d949b09d934bfa9dd921f3fcfa8a8c1c5b685f8c`.
Independent offline `validate_capture` passed for this run and the retained
midpoint run. All ten new packets are 2,104,976 bytes and satisfy their
per-packet metadata hashes and structural gates. The eight sampled-phase raw
SHA-256 values match `manifest.json`. Within this run, Case-0 completion,
Case-1 entry and all four early-step pairs share one thread (38244), QSA,
state allocation and profile allocation. Case 0 completes after 20,000
integrations, with force error `0.00014597656711589103 N` below threshold
`0.00019311250722447982 N`. The Case-1 entry records zero force-assembler
calls before its first integration.

## Cross-run entry and early transitions

The earlier midpoint run is
`tyres/output/reconstruction/sport225-case1-midpoints-20261130-2243`.
Its Case-1 entry and this run's Case-1 entry have **11,956 of 11,956
bit-identical three-double vectors** for each of stored force, velocity,
position and previous force. Their complete state payload hashes differ
(`59597d4c...` versus `49e8e523...`) because non-vector bytes in every
record differ; therefore whole-record equality is the wrong cross-process
test. The observed differing byte offsets lie in `+0x51..+0x8c`, outside the
four compared vector triples. This anchors the numeric initial state without
asserting equality of process-local metadata.

| Completed Case-1 steps | Native exit force error (N) | Ramp | Damping | Max active speed (m/s) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 182.0808957551621 | 0.9037999999999831 | 0.9995 | 0.16803500134433658 |
| 2 | 151.6730003973403 | 0.903999999999983 | 0.9978196499865567 | 0.193759921266781 |
| 8 | 132.7797199272031 | 0.9051999999999829 | 0.993271817993652 | 0.7020939842626291 |
| 100 | 80.99231615501668 | 0.9235999999999809 | 0.99 | 2.8466367287917778 |

From Case-1 entry to the first integration exit, exactly 294 of 11,956
state records change, in indices `0..195` and `11858..11955`. All 294 change
stored force, velocity and position; none changes previous force or any other
record bytes. Across exit step 1 to exit step 2, and then across the sampled
gaps to steps 8 and 100, the same 294 records change those three fields;
previous force changes in the active 98 records only. These are sampled
interval comparisons, not a claim about each omitted intermediate step.

Each exit-to-next-scheduled pair at steps 1, 2, 8 and 100 has **zero changed
state records** and zero new UI convergence-getter calls. The scheduler counter
advances respectively `20000→20001`, `20001→20002`, `20007→20008` and
`20099→20100`; the global means can change. Thus the later native
5,000-step force-only rewrite is not present at these four sampled early
boundaries.

## Limit

This establishes a reproducible native early Case-1 trajectory and its
phase boundaries. It does not by itself establish source solver parity or
identify the first divergent force/integration operation. Compare the
independent source trajectory at the same completed steps and phase semantics
before changing the model.
