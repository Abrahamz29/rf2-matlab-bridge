# Sport225 PatchV1: first contact force-step oracle

Prepared 2026-11-30. The purpose is one bounded native observation of the
first `FUN_1409a3cd0` step after automated contact test ID 5 has been
initialized. No new simulator run was made while preparing this capture.
Primary local sources are
`tyres/output/reconstruction/modmode-runtime/0x14099f260.asm`,
`0x1409a3cd0.asm/.c`, `0x1400b82e0.c`, and
`loaded-text.bin` (SHA-256
`898974211881c8ec55aed4bb391bab6909b9fcb820a9d34f87865dd409474486`).
The installed packed ModMode executable is gated by SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3e48ac07584edb4e938460`;
the one-point Sport225 TGM is gated by SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.

The recorder is
`tyres/tools/capture_rf2_sport_patch_step.py` plus its Frida
`.js` and bridge `.mjs`. It requires a fresh, loaded, idle one-point
process, virgin adaptive scheduler, matching compact source lookup at idle,
and exact analyzed code signatures. It waits for ID 5 and the same-thread
call at `0x1409a09b7` into `0x1409a3cd0`, with the first-step counter
`QSA+0x4 = 0xffffffff`. The native step increments the counter and calls
`0x1400b82e0` at `0x1409a3ed8`. The latter calls the bulk dispatcher
`0x1400ba210` before remaining link, pressure, anchor and ground work.
Four ordered packets are captured:

| Packet | Boundary | What it observes |
| --- | --- | --- |
| `step_entry` | `0x1409a3cd0` entry | Initialized contact state before this integration step |
| `force_entry` | `0x1400b82e0` entry | State after step setup, before force assembly |
| `post_bulk` | `0x1400ba210` return | Completed native bulk stage |
| `force_exit` | `0x1400b82e0` return | Final assembled force and state before the caller's velocity/position integration |

Every packet includes the full 49×2×122 = 11,956 node records at
`QSA+0x150` (`0xb0` bytes each, 2,104,256 state bytes), `0x2a0`
QSA header bytes, `QSA+0x3d8..0x3ff` contact controls, the current
`0xb8`-byte contact header and 49×13×`0x20` sample bytes. The packet
also carries 48 bytes from process-global `0x144d1bfb0` covering three
recent/reference residual means, the global step count and stagnation
counter. `step_entry` additionally includes 49×`0x2d0` profile
bytes. Each packet is capped at 2.3 MB; four packets total about 8.5 MB.
State/profile allocation, thread, test ID, step counter, QSA axes,
controller and phase order must remain stable. The source compact lookup
is checked **only at idle attachment**, because the automated structural
tests write it before contact test 5.

The chosen boundaries isolate a same-step full-state force entry, post-bulk
state and complete-force return without recording 100 or 1000 solver steps.
They allow a source replay of the first native contact force stage from
identical initial state. They do **not** capture all bulk-cell internals,
an entire converged contact solve, or the full contact trajectory. The
`force_exit` boundary precedes the caller's velocity/position integration;
that later state is not captured here. Because this is a
fresh capture design, the hook reachability and packet semantics require
one live run before claiming native parity.

To arm before Run Automated in a fresh process with the Sport225 cross
section visible:

```powershell
python tyres/tools/capture_rf2_sport_patch_step.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-patch-step-<run-id> --timeout 1800
```

Wait for `ARMED bounded Sport Patch first-step recorder`, then start
Run Automated. The command only attaches read-only instrumentation; it does
not start, stop, save or alter tTool. A phase mismatch, missed first step,
source/layout change or timeout yields no success manifest. Partial
packets are diagnostic only.

Static verification: the four runtime signatures match the retained
`loaded-text.bin` at RVAs `99f260`, `9a3cd0`, `0b82e0` and
`0ba210`; the first-step and force callsite addresses match the
Ghidra assembly. JavaScript/Python syntax and three focused decoder
tests pass. Native replay and solver-force parity remain open.

The later PID 41896 run reached all four hook boundaries and wrote a
complete manifest. Its measured phase changes and a corrected 32-bit
global step-counter decode are in
`sport225-patch-first-force-step-native-20261130.md`. The raw packets
remain the authority; the capture-time `observation.json` used the
incorrect 64-bit width for that one counter.
