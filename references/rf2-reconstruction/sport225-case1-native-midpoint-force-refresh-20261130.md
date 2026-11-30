# Sport225 Case-1 native midpoint boundary (2026-11-30)

## Capture and identity

The bounded recorder `tyres/tools/capture_rf2_sport_case1_midpoints.py`
was armed on fresh, idle tTool PID 54712. The installed ModMode executable had
SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
`pTool/sp1.tgm` had SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The preflight observed 49 profile nodes, two layers, 122 sections, QSA step
`0xffffffff`, zero adaptive history, and both physics/automatic flags off.
One automated run was started after `ARMED`; the recorder detached after
5,500 Case-1 integrations. Its same-invocation packets are in
`tyres/output/reconstruction/sport225-case1-midpoints-20261130-2243`.
All ten 2,104,976-byte packets pass their own SHA-256/size/structure gates,
share one thread and the same QSA/controller/state allocation, and include
Case-0 success at 20,000 integrations followed by Case-1 entry. The current
`observation.json` and `manifest.json` have SHA-256
`0e14a630cb487e1d25011c5e322d9bd47508822496088a691186ad3f82b689a0`
and `cc14d9c8aaccfc41a13aeafdb4a457fd26fce207dcc27efc83ee6b3dcb66f507`.
They were generated offline from the retained raw packets after correcting
the validator's incorrect universal state-equality assumption; no second
native run was made. The original Python command exited with a validation
error, not a recorder or hash error.

## Measured transition

At local integration counter 4,999, `9a3cd0` returns with 5,000 completed
steps. Before the next `9a3cd0` entry, exactly **294** of 11,956 state records
change: indices `0..195` and `11858..11955`. In each changed record only the
three stored-force doubles at offsets `+0x00`, `+0x08`, and `+0x10` change.
All positions (`+0x30`), velocities (`+0x18`), previous forces (`+0x98`), and
the rest of every state record are byte-identical across this pair. The two
UI `Convergence Criteria` getter entries recorded at this boundary increase
the running getter count from 50 to 52, both at local step 4,999. The forces
of the active 98-node sector and its two adjacent 98-node sectors are affected.
The raw packet SHA-256 values are
`928628b042cd0c6c299064b2a31a65cd8a00edf4f77f90c78e814771d1e07790`
(exit) and
`461bb590ffb0cf28f56c62ba88463d69ef5df830942aacea4208d95a9e43d3b8`
(scheduled).

At the other sampled boundaries (5,100, 5,300, 5,500 completed steps), all
11,956 state records are byte-identical across integration exit and next
entry; only scheduler globals change. The getter count remains 52 across
each pair. The force-only rewrite at step 5,000 is therefore a real periodic
inter-integration state transition, not continuous per-step drift.

| Completed local steps | Native exit force error (N) | Native next-entry error (N) | Damping | Max speed, all/active (m/s) |
| ---: | ---: | ---: | ---: | ---: |
| 5,000 | 0.9513385174874471 | 0.9507955670732188 | 0.9928980742570405 | 0.6601925742959578 / 0.10276225405474071 |
| 5,100 | 0.899715320989241 | 0.899715320989241 | 0.9928980742570405 | 0.6601925742959578 / 0.09695107478606978 |
| 5,300 | 0.8058127594111377 | 0.8058127594111377 | 0.9928980742570405 | 0.6601925742959578 / 0.08634714335649793 |
| 5,500 | 0.7223524331866534 | 0.7223524331866534 | 0.9928980742570405 | 0.6601925742959578 / 0.07703512115053937 |

The existing live UI-getter probe proves that `Convergence Criteria` can
invoke a force recomputation (`sport225-step99-ui-force-refresh-candidate-20261130.md`).
This midpoint recorder did **not** hook the force assembler at the 5,000-step
boundary, so it does not identify which call wrote these specific forces.
The source `9a4850` display expansion model alters positions and velocities;
this measured pair does not. Do not equate this force rewrite with display
expansion without a call-bracketing capture.

## Independent source comparison and limit

The new native Case-1 entry and the earlier linked entry have identical
force, velocity, position and previous-force triples at all 11,956 states;
their raw state records differ because process-local pointers differ. This
anchors the initial numeric state across the two native runs. The independent
source diagnostic at step 5,000 is
`tyres/output/reconstruction/sport225-case1-source-display5000b-20261130.json`:
before its modeled display expansion it reports error
`0.13069285613623946 N` and damping `0.9983493856738267`, while native
integration exit reports `0.9513385174874471 N` and damping
`0.9928980742570405`. No position or velocity triple is bitwise equal at
step 5,000. The maximum absolute component differences from source pre-display
are `0.002621770925986977 m` and `0.6601247346852062 m/s`;
source post-display reduces those maxima to `0.0012951110862334247 m`
and `0.582502168582819 m/s` but has no exactly equal row either.
The force triples agree in 11,662 of 11,956 rows, all outside the
294 active/adjacent force records; this large count mostly reflects inactive
state and does not establish active-force parity. The modeled display
expansion changes 11,760 position and 11,760 velocity rows but no forces;
the native exit-to-next-entry pair changes
forces only. Thus the independent trajectory already diverges before this
boundary, and adding only this force refresh cannot establish parity.

The next decisive comparison is an earlier same-step native/source bracket
that captures the exact force assembler call, display counter and full state
around an early 100-step or 1,000-step boundary. This experiment establishes
the observed 5,000-step transition and its limits, not Case-1 convergence or
the full QSA force law.
