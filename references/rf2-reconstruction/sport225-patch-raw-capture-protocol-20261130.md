# Sport225 PatchV1 raw test capture protocol

Prepared 2026-11-30 against the retained ModMode analysis PE
(SHA-256 `f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
its `0x14099f260.asm` and `0x14099f260.c` exports, and the installed
packed executable (SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`).
The exact source input is
`tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm`
(SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`).
The initial protocol had not yet been exercised. Its later successful
capture and comparison are documented in
`sport225-patch-raw-native-parity-20261130.md`.

The bounded recorder comprises
`tyres/tools/capture_rf2_sport_patch_raw.py`,
`capture_rf2_sport_patch_raw.js`, and
`capture_rf2_sport_patch_raw_bridge.mjs`. It checks source/TGM hashes,
virgin scheduler, tTool controller, one-point axes, attach-time compact source lookup,
geometry dimensions and three exact instruction signatures. It observes only
automated IDs 5 through 14 in order and waits for each completed return.
Repeated `FUN_14099f260` calls for the same ID are expected: initialization
returns 0 and later calls step the solver until the completed return is 1.

Three exact native code boundaries establish the phase labels:

- `0x14099f260` receives the automated ID and guards the selected call.
- `0x1409a05dc` is the instruction immediately after
  `CALL 0x1409917e0` at `0x1409a05d7`. The prepared packet is taken
  here, after source state construction and before `FUN_1409a3cd0`
  stepping.
- `0x1409a1dbb` follows the loop that writes each profile node's thirteen
  samples from solved outer-layer positions and state `+0x90`. The
  case-0 tenth-test branch at `0x1409a1dc1` then enters area normalization,
  fallback and D construction. The post packet is taken at `0x1409a1dbb`,
  so test 14 is retained **before** those mutations.

Each of the ten packets contains one pre and one post snapshot: QSA controls,
contact controls, the current `0xb8`-byte header, its 49×13×`0x20`-byte
samples, and the 13 outer-layer sections around the contact center as
49×`0xb0`-byte node records. The complete raw series is about 2.7 MB.
The bridge verifies ordered IDs, per-packet shape and SHA-256; the Python
decoder checks layout, operating point, finite controls, unchanged imposed
plane height and completed raw header. The packets expose the inputs and
outputs of the nonlinear solve, but omit the full 49×2×122 volume state.
They therefore cannot by themselves prove all internal force and equilibrium
calculations.

With a fresh process whose loaded one-point Sport225 profile is visible,
arm the recorder while Run Automated is off:

```powershell
python tyres/tools/capture_rf2_sport_patch_raw.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-patch-raw-<run-id> --timeout 7200
```

Wait for `ARMED bounded Sport raw PatchV1 recorder`, then start automated
tests in tTool. The command attaches read-only instrumentation, observes
memory, and exits after completed ID 14. It neither starts nor stops tTool.
Failed convergence, skipped IDs, altered executable/input, layout changes,
or a timeout produce no success manifest. Partial files remain for diagnosis
and must not be treated as a completed ten-test series.

Static checks passed: JavaScript syntax for both scripts, Python syntax,
three targeted packet-decoder tests and `git diff --check`. Native hook
timing, raw record semantics and exact sample replay remain to be verified
in a fresh native run.

An initial live attach to fresh PID 15488 failed before arming because the
first script version required the Run Automated flag to be set at attach,
contrary to the idle snapshot requirement. The gate now requires it off at
attach and on inside the two selected test phases. That process exited
before a second attach, so there is no native raw-test observation from it.
Top-level identity failure is delivered by Frida as a script error; the
bridge rejects and detaches in its `finally` path. In-hook failures send
one failure message and detach all installed hooks. The new flag split
still needs a successful live arm and capture.

A second fresh process (PID 26520) armed successfully, but its first contact
phase rejected the compact-lookup gate. The earlier structural tests had
already written into `QSA+0xb48`, so equality with the original TGM lookup
is not an invariant during automated execution. That comparison now runs
only during idle attachment; the live phases retain the controller, QSA axes,
dimensions, source/executable hash and test-order checks. Run Automated was
stopped at test 6 after this failure. The retained attempt directory contains
only `before.json`, no completed test packet or success manifest. This
change needs validation in another fresh process.

The third fresh process (PID 52324) armed but the recorder rejected the
first contact invocation with `Contact test failed or raw phase missed`
before writing a test packet. The return gate read all 32 low bits of RAX.
The retained `0x14099f260.asm` shows `MOV AL,0x1` at
`0x1409a3bde` and `XOR AL,AL` at `0x1409a3bef`; both write only the
low byte, leaving the higher return-register bits unspecified. The
initialization call legitimately returns false/0 before the solver has
completed, so its full `RAX & 0xffffffff` need not equal zero. The
recorder now gates on `RAX & 0xff`, the actual Boolean return value.
This explains the failure without requiring a different contact hook
position; the `0x1409a05dc` and `0x1409a1dbb` instruction boundaries
remain the source-derived pre/post points.

The fourth fresh process (PID 18132) completed all ten bounded packets with
the corrected return gate. Their validation and cross-run comparison are
recorded in `sport225-patch-raw-native-parity-20261130.md`.
