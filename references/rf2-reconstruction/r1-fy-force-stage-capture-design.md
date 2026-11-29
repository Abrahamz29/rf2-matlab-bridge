# R1 Fy: bounded native force-stage oracle

Prepared 2026-11-30 from the retained ModMode `0x1409a3cd0.asm`,
`0x1400b82e0.c`, `0x1400ba210.c`, the R1 native trajectory captures, and
`docs/tyre/rf2_qsa_force_assembly.md`. This is a capture design, **not** a
native stage observation. Use only the exact ModMode EXE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and R1 TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The implementation is `tyres/tools/capture_rf2_fy_force_stages.py` with its
JavaScript hook and bridge. It was syntax/schema tested, but has not been
attached to a live process.

Read-only `ReadProcessMemory` of untouched virgin R1 PID 24120 at module base
`0x7ff6ca990000` returned these 14-byte entry signatures on 2026-11-30:

| Function RVA | Exact runtime bytes |
| --- | --- |
| step `0x9a3cd0` | `488bc45556574154415541564157` |
| bulk `0x0ba210` | `48895c2408555657415641574883` |
| force `0x0b82e0` | `488bc4f20f114810555657415441` |

The on-disk EXE SHA was rechecked in the same read-only session. The disk
`.text` bytes are packed/obfuscated and do not equal these runtime prologues;
the retained disassembly establishes the call structure. The recorder fixes
all three runtime signatures and refuses a changed or already patched entry.

## Exact phase boundaries

The nonaxisymmetric step `0x1409a3cd0` increments QSA+4, then calls
`0x1400b82e0` at `0x1409a3ed8`; the return address is `0x1409a3edd`.
`0b82e0` initializes each node force and calls `0x1400ba210` after the
initial-force pass. A **same-thread** `0ba210` return contains the complete
eight-color bulk contribution. A `0b82e0` return contains the later inner
links, boundary pressure, anchors and plane contact too. The force vector is
the first three float64 values of each 0xb0-byte QSA state record. The
state allocation is QSA+0x150..+0x158, with 69×2×210 = 28,980 records.

For target integration step *n*, the step-entry counter is *n−2*, then
`0b82e0` sees *n−1* after the increment. Capture a full state at
`0b82e0` entry, another at `0ba210` leave, and a third at `0b82e0` leave.
Retain the 0x2a0-byte QSA header and 69×0x2d0-byte profile once, plus the
complete state array at each phase. The three state copies cost about
15.3 MB; cap each individual packet at 5.3 MB and the entire attempt at
16 MB. The entry copy makes the offline replay use **exactly the same**
positions, velocities, prepared profile and force history. The bulk copy
tests whether error appears before the link/pressure/anchor/contact phases;
the final copy tests their combined effect. If bulk already differs, a later
capture can inspect `0ba210`'s eight color returns and edge bulk cells.

## Admission and fail-closed gates

1. Use a newly loaded, genuinely fresh R1 process. A same-process `Load File`
   alone is insufficient: the 2026-11-30 reload reset QSA+4 to `0xffffffff`
   but retained adaptive counter 868500 and an 82.017358 N start-force peak.
   The earlier virgin start had zero force, velocity and previous force.
   Before arming,
   require idle UI flags, exact EXE/TGM/profile/dimensions, QSA step counter
   `0xffffffff`, zero state force/velocity/previous force, and automatic
   scheduler counter zero; preserve this read-only snapshot and its hashes.
   Require a fresh automated sequence through tests 0–2 before Fy. Adaptive
   history at the virgin Fy start need not be zero:
   the earlier valid run carried counter 123000 from preceding cases. If any
   gate fails, do not run.
2. After a fresh automated start, admit only QSA test ID 3, full-state mode
   (QSA+0=0), fixed pressure (QSA+0x40=1), automated flag on, same
   QSA/controller/thread/allocations, and Fy = 40×TotalMass with Fx=Fz=0.
   Require successive step entries through the chosen *n*; never skip to a
   currently running test. Select *n* only after the eight-point trajectory
   replay establishes the earliest divergent interval. A second run at a
   different initial state is a separate experiment.
3. Verify the exact in-memory prologues of `9a3cd0`, `0b82e0` and `0ba210`
   against the three fixed, hash-bound runtime signatures above **before**
   attaching.
   Require `0b82e0`'s caller return address `0x1409a3edd`, one nested
   `0ba210` invocation and the same thread. Missing, repeated or reordered
   phases are capture failures.
4. Copy buffers synchronously while the selected hook callback holds the
   thread; hash each raw packet, record exact addresses and lengths, and
   detach all hooks after the final packet or any failure/timeout. Report a
   timeout or changed code as missing evidence, never as a force mismatch.
   Do not alter the convergence threshold, damping, material, timestep or
   tyre file for this oracle.

Compare native entry and both stage-force arrays with
`tyres/reconstruction/qsa_force_assembly.py` initialized from the captured
entry state. Report maximum/RMS force-vector error by phase and by profile
node 0/1/67/68 in sectors 25–32 for both layers. Their state index is
`((sector*2 + layer)*69 + profile_node)`. Record signs and raw vectors, not
only magnitudes; a sector alternation can cancel in aggregate. A passing
same-state stage comparison is local algorithm parity, not equilibrium,
a completed 6×6 matrix or a physical tyre-force validation.
