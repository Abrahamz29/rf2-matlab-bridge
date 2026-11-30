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
  observes Case-0 success at the measured local completion step, captures
  its full state, records bounded UI-getter entries, counts at most eight
  gated pre-step `0b7280` calls, and captures the first Case-1 integration
  entry. It detaches at entry.
- `tyres/tools/capture_rf2_sport_case1_entry_bridge.mjs`: bounded local
  attach and atomic packet writes. No tTool UI action is performed.

Each of the Case-0 successful-return and Case-1 first-entry packets contains
the 0x2a0 QSA header, 0x30 global scheduler bytes and all 11,956 states
(0xb0 bytes each), for 2,104,976 bytes per phase. The Case-0 packet also
permits a native-style convergence error/threshold calculation from its
active first-sector forces. A bounded list of up to 128 tTool `Convergence
Criteria` getter entries records test ID, local step and thread; it is an
observation of UI calls, not a cause assertion. Current force is at state
+0x00, velocity
+0x18, position +0x30, contact magnitude +0x90, and previous force +0x98.
Metadata retains each force-call thread, call index, return RVA, pressure and
refresh flag. The decoder requires test ID 1, step `0xffffffff`, selected
force `(total_mass * 40, 0, 0)`, zero selected torque, pressure 335425 Pa,
carcass 353.15 K, zero squared rotation, 2 layers, 122 sections, 49 nodes,
and a global scheduler count equal to Case-0's measured step count plus one.
It checks the Case-0 and Case-1 thread and
allocation pointers and SHA-256 of the raw packet.

## Authorized run sequence when UI control is available

1. Launch a **fresh** ModMode/tTool process and load the exact one-point
   Sport225 TGM. Keep `Run Physics` and automated solve off while attaching.
2. From a separate terminal invoke:

   `python tyres/tools/capture_rf2_sport_case1_entry.py <PID> <exact-one-point-TGM> --out tyres/output/reconstruction/<fresh-case1-entry-name> --timeout 7200`

3. Wait for `ARMED`; start one automated solve. The recorder must wait through
   successful Case 0, observed at **18,000 or 20,000 native steps** in fresh
   Sport225 runs, then stops at the first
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

## Case-0 completion-count correction (2026-11-30)

The first armed run in `sport225-case1-entry-20261130-1907` failed before its
Case-0-success packet because the recorder assumed the successful Case-0
return always occurred after 20,000 steps. A fresh diagnostic run in
`sport225-case1-entry-diagnostic-20261130-1912` observed a successful
return with QSA step counter 17,999, meaning 18,000 completed steps; its
global scheduler and Case-1 entry were not recorded because the old gate
stopped at that boundary. The revised recorder validates a bounded measured
completion at a multiple of 1,000 and requires the global scheduler count
to equal that count. This preserves the exact same-invocation chronology
without imposing the 20,000-step result from another run. Both failed
directories contain only the preflight snapshot and are not Case-1 oracles.
The prepared source comparator still uses a 20,000-step Case-0 checkpoint;
it must be matched to the actual captured completion count before drawing
Case-1 parity conclusions.

The revised linked capture completed in
`sport225-case1-entry-linked-20261130-1916`: Case 0 returned after 20,000
steps, both full-state packets and their SHA-256 manifest passed validation,
and the recorder detached before the first Case-1 integration. See
`sport225-case1-linked-entry-result-20261130.md` for measured convergence,
UI-getter chronology and the zero gated pre-step force-call count. The
source-candidate comparison remains separate from the capture result.
