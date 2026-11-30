# Sport225 Patch case 5: native midpoint comparison

Recorded and compared locally on 2026-11-30. Fresh ModMode PID 32156 used the
one-point `pTool/sp1.tgm`. The native capture is
`tyres/output/reconstruction/sport225-case5-midpoints-20261130-pid32156/`;
its manifest SHA-256 is
`a600c316c2f72b135e6583858bb6e836e74e69439f7e012ff6b60015ecd27d0a`.
The 14 selected `exit` and `scheduled` packets (counters 32, 33, 64, 128,
256, 511, 512) all pass their manifest hashes and retain one thread, QSA
allocation and state allocation. Each `exit`/`scheduled` pair has identical
node-state bytes; the scheduler counter advances by one. At adjacent
counters 32→33 and 511→512, all 35,868 previous-force components equal the
preceding current-force components bitwise.

`tyres/tools/compare_sport_case5_midpoints.py` resumed the current-format,
hash-bound source counter-32 checkpoint and compared its independent
continuation with these selected native packets. The machine-readable result
is `tyres/output/reconstruction/sport225-case5-midpoint-comparison-20261130-pid32156.json`.
Its identity section binds the native capture, prior start and counter-512
anchor manifests, source payload and replay-source digest. The source and
native values match bitwise at selected counter 32 scheduled, counter 33 exit
and scheduled, and counter 64 exit and scheduled: at each comparison all
35,868 position, velocity and current-force components match, as do the
recorded step, ramp, damping, plane and adaptive scheduler fields. Previous
force also matches at counters 33 and 64.

The first **selected** mismatch is counter 128 exit, hence the earliest
unresolved step lies in 65–128. At that packet no position, velocity, current
force or previous-force component remains bitwise equal; their maximum
absolute differences are respectively `4.724601904149139e-09 m`,
`6.141346477051002e-05 m/s`, `0.004397160329563832 N` and
`0.0043254915302988195 N`. Ramp, plane and global counter still match;
damping differs by about `7.57e-09`, and the adaptive mean histories differ.
At counter 512 exit, the maximum position, velocity and current-force
differences are `7.102940194347873e-09 m`,
`0.00017095561220553668 m/s` and `0.0041530687790318765 N`.

These selected packets do not identify the first divergent integration or
force operation within 65–128, and the associated scheduler differences
could be downstream of an earlier force difference. No causal explanation or
complete Patch convergence follows. A narrower same-invocation capture in
65–128 is needed before changing source arithmetic.
