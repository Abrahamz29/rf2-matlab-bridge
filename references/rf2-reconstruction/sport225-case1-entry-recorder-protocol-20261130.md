# Sport225 Case 1: first integration-entry probe protocol

Prepared 2026-11-30. This is a read-only recorder design, not a new native
observation. Source evidence: local ModMode disassembly listed in
`sport225-case1-entry-static-boundary-20261130.md`; retained native fixture
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568`.

## Question and boundary

The automated controller's own `9a44c0` convergence call does not refresh
forces. A UI callback can call it with the refresh flag and invoke `0b7280`
between Case-0 completion and Case-1's first integration. The count is not
established by a Case-1 successful-return packet. Observe the first Case-1
`9a3cd0` entry (from `99f260` at return RVA `9a09bc`), before that step changes
node state. Count `0b7280` exits during this interval, and retain the entire
force/contact state to resolve whether the stored field agrees with that count.

## Prepared tools

- `tyres/tools/capture_rf2_sport_case1_entry.py`: validates exact Sport225
  one-point TGM, executable, fresh idle state and compact lookup, then decodes
  the packet and checks same-invocation chronology.
- `tyres/tools/capture_rf2_sport_case1_entry.js`: Frida read-only hooks. It
  observes Case-0 success at local step 19999, at most eight pre-step `0b7280`
  calls, and the first Case-1 integration entry. It detaches at entry.
- `tyres/tools/capture_rf2_sport_case1_entry_bridge.mjs`: bounded local
  attach and atomic packet writes. No tTool UI action is performed.

The packet contains the 0x2a0 QSA header, 0x30 global scheduler bytes and all
11,956 states (0xb0 bytes each). Current force is at state +0x00, velocity
+0x18, position +0x30, contact magnitude +0x90, and previous force +0x98.
Metadata retains each force-call thread, call index, return RVA, pressure and
refresh flag. The decoder requires test ID 1, step `0xffffffff`, selected
force `(total_mass * 40, 0, 0)`, zero selected torque, pressure 335425 Pa,
carcass 353.15 K, zero squared rotation, 2 layers, 122 sections, 49 nodes,
and global scheduler count 20000. It checks the Case-0 and Case-1 thread and
allocation pointers and SHA-256 of the raw packet.

## Authorized run sequence when UI control is available

1. Launch a **fresh** ModMode/tTool process and load the exact one-point
   Sport225 TGM. Keep `Run Physics` and automated solve off while attaching.
2. From a separate terminal invoke:

   `python tyres/tools/capture_rf2_sport_case1_entry.py <PID> <exact-one-point-TGM> --out tyres/output/reconstruction/<fresh-case1-entry-name> --timeout 7200`

3. Wait for `ARMED`; start one automated solve. The recorder must wait through
   successful Case 0, normally **20,000 native steps**, then stops at the first
   Case-1 integration entry. The 7200-second timeout is an upper bound; no
   additional case or lookup generation is required by this recorder.
4. Inspect `observation.json` and `case1-entry-ranges.json`; compare all current
   force and contact bytes with bounded source candidates for 0..3
   `entry_recomputes` before locking the source runner to one count. The raw
   call count alone identifies observed `0b7280` invocations in the measured
   interval, while full-field parity tests whether they all affected the
   state as expected.

An executable mismatch, changed TGM, reused output directory, unexpected
callsite, wrong thread/pressure, more than eight pre-step calls, or altered
scheduler state aborts the capture. An interrupted or timed-out packet is not
a Case-1 entry oracle. The retained-fixture unit test synthesizes a packet
from Case-0 bytes solely to exercise decoder guards; it does not provide the
missing native Case-1 measurement.
