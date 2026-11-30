# Sport225 Case-1 first 1,000-step boundary, native run 1 (2026-11-30)

## Capture identity

The bounded recorder `tyres/tools/capture_rf2_sport_case1_first_display.py`
was armed on fresh idle tTool PID 35032 with the exact one-point `sp1.tgm`
(SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`).
The installed ModMode executable SHA-256 was
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
Read-only preflight confirmed 49 nodes, two layers, 122 sections, QSA step
`0xffffffff`, zero scheduler history and inactive physics/automatic flags.
The capture is `tyres/output/reconstruction/sport225-case1-first-display-20261130-run1/`;
its `manifest.json`, `observation.json` and `before.json` hashes are respectively
`91820642254a3eea5b17edf70e2340d73372162ca39f6e7cc48ff09bc72fc44f`,
`3eb5e212b9703ce55ce7a7ff38d76cc0fe4e07a1944d754959a7f28faab8395b`,
and `ff3d9c0acdfae7f9964043d3648b62de110843318dc31016909487880bb37b1d`.
After `ARMED`, the UI started one automated run. The recorder detached before
Case-1 integration 1,002; the UI run was then stopped.

Offline `validate_capture` passed: Case 0 completed after 20,000 integrations;
Case 1 entry and six 2,104,976-byte phase packets share one thread (17428),
QSA, profile and state allocation. Each packet passes its own SHA-256,
structural and phase gates. Four 14,112-byte force brackets pass identity,
hash and finite-value checks. `completion.json` reports 1,001 observed Case-1
integrations, 44 getter entries and four bracketed axisymmetric force calls.

## Boundary result

| Completed Case-1 steps | Native exit force error (N) | Next-entry force error (N) | Getter-count change | Changed state records |
| ---: | ---: | ---: | ---: | --- |
| 999 | 14.738381607312814 | same | 0 | none |
| 1,000 | 14.727075733681735 | 14.714405615580906 | 42 to 44 | 294 stored-force only |
| 1,001 | 14.714405615580906 | same | 0 | none |

At completed step 1,000, exactly state indices `0..195` and
`11858..11955` change between integration return and the next integration
entry. In those 294 records only stored-force triples change; positions,
velocities, previous forces and all other record bytes remain identical.
The two added `Convergence Criteria` getter entries are both on the same
thread at Case-1 QSA counter 999 (indices 42 and 43). No getter or state
change appears in the sampled step-999 and step-1,001 pairs.

The four captured `0xb7280` calls occur *inside* the axisymmetric integration
at QSA counters 997, 998, 999 and 1000, each from caller RVA `0x9a3ed6` with
refresh 0. No bracketed call occurs between the step-1,000 return and next
entry. The counter-999 integration bracket's before/after 294-force vectors
match the adjacent scheduled-step-999 and exit-step-1,000 packets exactly;
the counter-1000 bracket similarly matches scheduled-step-1,000 and
exit-step-1,001. These are ordinary per-step force assemblies, not direct
evidence for the inter-call rewrite.

## Cause boundary and corrected probe

This run does **not** identify the writer of the inter-call force rewrite.
The recorder's `0xb7280` filter required `case1Inside`, which is false while
tTool evaluates its panel between outer `0x99f260` solver batches. Thus the
absence of a bracketed call in that interval is a capture omission, not proof
that `0xb7280` was not called. The two getter entries and the force-only state
change are observed in the same interval, but their causal ordering is not
yet directly measured.

Local retained decompilation gives a testable call-chain hypothesis:
`0x1407e7a50.c` passes the QSA mode byte and `recompute=1` to
`0x1409a44c0.c`; that function selects `0x1400b7280` when the mode is
axisymmetric (1), and `0x1400b82e0` only for full mode (0). The earlier
full-mode UI probe in `sport225-step99-ui-force-refresh-candidate-20261130.md`
therefore does not change the Case-1 assembler target. A corrected bounded
recorder must bracket `0xb7280` **during** each getter at counter 999 and
compare its force bytes to the step-1,000 exit/scheduled packets. This will
establish whether a getter assembler call produced the observed rewrite.

All cited source and runtime artifacts are local project files; no external
source was used for this analysis.
