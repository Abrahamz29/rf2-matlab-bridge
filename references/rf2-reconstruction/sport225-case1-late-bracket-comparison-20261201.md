# Sport225 Case 1: phase-aligned late bracket

Compared 2026-12-01. The same-process native packets are in
`tyres/output/reconstruction/sport225-case1-late-bracket-native-20261201-run1/`.
Case 0 completed at 20,000 local steps with display counter 20; Case 1 entered
at counter 22. The executable and pinned TGM hashes match the earlier native
captures. The source replay starts from the validated Case-1 step-7,616
checkpoint, captures both integration exit and scheduled state at every sampled
step, and retains full dynamic node state, previous forces, contact, scheduler,
and bulk rotations. Its scheduled 10,000- and 18,000-step states match the
independently validated source checkpoints in every saved dynamic field.

The reproducible tools are
`tyres/tools/capture_source_sport_case1_late_bracket.py` and
`tyres/tools/compare_sport_case1_late_bracket.py`. The full report is
`tyres/output/reconstruction/sport225-case1-late-bracket-comparison-20261201.json`.
The comparison verifies packet, checkpoint and provenance hashes before
comparing all 11,956 node rows and the 144 selected bulk cells at both phases.

| Case-1 step | Exit stored-force rows equal | Scheduled stored-force rows equal | Scheduled residual delta, native minus source |
| ---: | ---: | ---: | ---: |
| 10,000 | 11,956/11,956 | 11,956/11,956 | 0 N |
| 10,001 | 11,956/11,956 | 11,956/11,956 | 0 N |
| 10,100 | 11,956/11,956 | 11,956/11,956 | 0 N |
| 11,000 | 11,956/11,956 | 11,956/11,956 | 0 N |
| 12,000 | 11,956/11,956 | 11,956/11,956 | 0 N |
| 14,000 | 11,956/11,956 | 11,956/11,956 | 0 N |
| 16,000 | 11,662/11,956 | 11,662/11,956 | +2.79554e-10 N |
| 18,000 | 11,662/11,956 | 11,662/11,956 | +5.20606e-10 N |

The first **sampled stored-force and residual** difference occurs at step
16,000 **integration exit**, before that step's display and getter operations.
The exit residual delta is -9.15597e-11 N. The maximum active stored-force
difference is 3.33235e-8 N at exit and 3.33611e-8 N after scheduling. The
16,000-step selected bulk rotations have 5,447/12,960 equal double values;
before that, all 12,960 were bitwise equal at every sampled phase through
14,000. All 54,000 decoded selected bulk values, including static reference
positions, thermal scales, gradients, Lamé coefficients and geometry maps,
are exact at 10,000; all static fields remain exact at 16,000 and 18,000.

Full-state bitwise parity was already lost by step 10,000: one active velocity
row differs by at most 8.67e-18 m/s, 214 inactive velocity rows and 98
inactive position rows differ at the last bits. The active previous-force
slot at node 83 differs by 8.88e-16 N at 10,000 exit/scheduled even though
the stored force at that sample is exact; it is exact again at 10,001. Thus
the first truly divergent force calculation cannot be proved to lie only
within (14,000, 16,000]; a tiny earlier difference may have disappeared at
the sampled stored-force states. The bracket establishes when the persistent
sampled force/residual drift is first visible. Contact and mass rows, ramp,
display counter, and scheduler counter remain exact at all sampled phases.
The observed drift is much smaller than the convergence threshold and does
not affect the Case-1 completion decision.

Sources: local retained native packets, validated source checkpoints, pinned
TGM and executable identity. No external source was used.
