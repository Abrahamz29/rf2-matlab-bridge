# Sport225 case-5 source replay to counter 512

Run 2026-11-30: `tyres/tools/compare_sport_case5_start_to512.py` generated
counter 0 through 512 from the Sport225 one-point TGM and the native case-5
controls and adaptive globals in PID 41896. It used the hash-bound
`rf2_bulk.dll`; its complete-step parity against the Python kernel at the
case-5 start and independent counter-512 seed is documented in
`sport225-native-hex-kernel-audit-20261130.md`. The independent native target
is PID 30684, captured before its counter-512 bulk pass. Both runs have the
same executable SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.

The source start positions, velocities and reset forces each match
35,868/35,868 native components; the first force call also matches
35,868/35,868 components. The replay finished all 513 steps in 956.94 s.
At counter 512, **0/35,868** position components, **0/35,868** velocity
components and **0/35,868** previous-force components match bitwise.
Maximum absolute differences are 3.6171793462158597e-6 m,
0.02720325694020942 m/s and 0.003857313295630327 N respectively.
The ramp is 1.0 in both; source damping is 0.996453418925401 and native
damping is 0.9964543062390971.
The native plane offset is bitwise identical between the case-5 start and
counter-512 target (`-0.3163563045299788` m). Their target-load field is
`-1.0`, so the positive-target plane controller is inactive over this
interval; a moving plane does not explain the observed state difference.

Report: `tyres/output/reconstruction/sport225-case5-start-to512-compiled-20261130.json`,
SHA-256 `56e0eb3e6b335b768e3aec7b72bd359ca3ef2505c6307ab2ffcc800abbce0bf1`.
The two native endpoints are from different processes. Their same-executable,
same-TGM and case-control gates make this a useful diagnostic, but they do
not establish a matched integration epoch. No intermediate native step
state is present, so the first divergent operation is unknown. The next
discriminating observation is the prepared single-invocation native capture
at integration exit and post-scheduler for counters 0, 3 and 32, followed
by a successful case-5 full-state capture. The previous exact 512-to-538
replay remains valid **from its captured native counter-512 seed**.
