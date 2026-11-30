# R1 rigid ring frame: bounded native single-step observation

Observed 2026-11-30 in the user-operated tTool process PID 55912. The
agent armed a read-only recorder while idle; the user triggered exactly
one **Run Single Timestep** click. Capture folder:
`tyres/output/reconstruction/r1-segment-frame-20261130-55912`.
The loaded ModMode executable SHA-256 was
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
stock R1 TGM SHA-256 was
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
Five code signatures matched the retained analysis PE SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
The idle snapshot showed 69 profile nodes and a 504-element runtime
contact pool. The first unelevated OpenProcess attempt was denied by
Windows before the recorder armed; the elevated attempt passed all
identity and idle gates.

The native same-call packets contain 656 bytes at pre-drift, 8 bytes
of binary64 duration, and 328 bytes at post-drift. Packet SHA-256 values
are, in phase order,
`62d0e4fae47135d96afca5ba3f5d759926186e99610e66060fde16ac19ffa714`,
`af5570f5a1810b7af78caf4bc70a660f0df51e42baf91d4de5b2328de0e83dfc`,
and `523cfac5eacba22342ed468a732c617cc396372730ffbf10f1993d32b0e90caf`.
The bridge completion and Python decoder verify the ordered phases,
same runtime/thread/copied body and caller return, range addresses,
sizes and hashes. `compare_r1_segment_frame.py` replays the captured
copied body through `drift_step` using the measured duration.

The runtime body and copied body match bit for bit across all 35 decoded
fields. The replay matches the native returned body across all 35
decoded fields; all 12 position/orientation fields also match. The
measured duration is **0.0 s**. In the raw body, `ab3790` still changes
the low rotation-counter word from `0x3f5c` to `0x3f5b` and changes a
negative zero at body offset `0xb8` to positive zero. Thus this is a
real invocation and a useful call-boundary/decoder validation, but it
does not exercise nonzero translation or rotation in this collision-frame
copy. The normal tTool call path deliberately supplies equal time bounds, as
proved by live code and constant bytes in
`r1-segment-frame-zero-lookahead-20261130.md`. A separate native integration
capture exercised the same `ab3790` helper at positive duration and matched
41/41 scalars; it belongs to a different state and invocation.

After a second user-operated single timestep, a separate recorder attempt
with `--require-positive-dt --max-frame-calls 64 --timeout 120` ended at
the time limit. Its diagnostic folder
`tyres/output/reconstruction/r1-segment-frame-positive-20261130-55912`
contains `before.json` only, with no phase packet or success manifest.
This establishes only that no positive-duration selected invocation was
captured in the bounded window. The current bridge does not persist counts
of skipped zero-duration calls on timeout, so it cannot distinguish no
relevant call from one or more zero-duration calls in that second step. The
static normal-path argument proof explains why another equivalent UI step
cannot produce positive duration at this particular nested call.

To inspect the captured comparison without running tTool, read
`comparison.json` in the capture folder. This one nested drift says
nothing about earlier `9ac770` state preparation or subsequent
terrain/contact force processing. The read-only Frida hook can change
timing.
