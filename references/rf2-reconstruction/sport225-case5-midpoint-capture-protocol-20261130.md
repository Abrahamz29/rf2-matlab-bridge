# Sport225 Patch case 5: selected midpoint oracle

Prepared 2026-11-30 from the retained local ModMode executable and the
same-invocation counter-32 result in
`sport225-case5-same-invocation-counter32-parity-20261130.md`. No new native run
has been made for this protocol. The recorder is
`tyres/tools/capture_rf2_sport_case5_midpoints.py` with its adjacent Frida and
bridge scripts. It reads process memory only and does not control tTool.

## Why these counters

The TGM-built source replay and native case-5 state match all 35,868 position,
velocity and current-force words at counter 32. An independently captured
native counter-512 packet differs from the full source replay. The first
divergent step in `(32,512]` is unknown. The selected post-integration counters
are `32, 33, 64, 128, 256, 511, 512`. Each is followed by a second packet
at the next `9a3cd0` entry after the adaptive scheduler has run. The second
packet has unchanged node-state bytes and an incremented scheduler counter.
The bracketing distinguishes numerical solver state from scheduler changes
and supports narrowing the first differing interval without recording every
step. If the first mismatch lies between two selected counters, a later
narrower probe is required.

Each packet contains the `0x2a0` QSA header, `0x30` scheduler globals and all
11,956 node records of `0xb0` bytes: 2,104,976 bytes per phase, 14 phases in
one fresh invocation. Current force is at node `+0x00`, velocity at `+0x18`,
position at `+0x30`, previous force at `+0x98`. The validator computes separate
SHA-256 digests for those four three-double vectors and checks packet hashes,
conditions, chronology, allocation and thread. The recorder stops after the
counter-512 scheduler packet; the operator then stops `Run Automated` in tTool.
The `99f260` wrapper can return zero while the case-5 solve continues. Only
a successful return before the selected target is treated as a premature
completion. Step ordinal 512 is captured on integration return; its scheduled
packet is captured at the next step-function entry, before step 513 runs.
Full cell rotations are **not** included in this bounded recorder. The prior
step-512 rotation-refresh oracle captures them from a native position seed;
if a midpoint state mismatch points to rotation refresh, a targeted cell
capture can follow.

Later phase audit (2026-11-30): that earlier counter-512 packet was captured
at entry/return of the **bulk** function, before step-512 integration, while
the source state was post-integration. Its 3.617 µm position gap was not a
phase-aligned source error. The new selected-counter capture and comparator
are phase aligned; they show exact parity through counter 64 and a mismatch
at selected counter 128, within steps 65–128. See
`sport225-step512-cross-run-phase-audit-20261130.md` and
`sport225-case5-midpoint-native-comparison-20261130.md`.

## Run only after separate UI authorization

Start a fresh ModMode `+tTool +multiple +trace=2` process from the installed
rFactor 2 root. Load the byte-identical `pTool/sp1.tgm` with the tTool File Name
and Load File controls; confirm 49 cross-section nodes. With Run Automated off,
start exactly one recorder against that fresh PID:

```powershell
python -B tyres/tools/capture_rf2_sport_case5_midpoints.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case5-midpoints-<run-id> --timeout 7200
```

Wait for `ARMED Sport case-5 midpoint recorder`, then turn on Run Automated in
that same window. After the recorder exits successfully and writes
`manifest.json`, turn Run Automated off. The runner requires the virgin idle
state, zero stable scheduler history, exact executable/TGM/compact lookup
hashes, one-point axes, fixed dimensions, function signatures and a fresh
output directory. Frida additionally gates selected caller thread, call site,
case ID, running flag, step sequence and stable state/profile allocation.
Any missing phase, unexpected return or changed identity fails the run.

Static verification: `python -m unittest
tyres.tools.test_capture_rf2_sport_case5_midpoints` passed (three tests) with the retained
counter-32 exit/scheduler pair, including a rejected modified state byte.
Both JavaScript files passed `node --check`; Python files passed
`py_compile`. This establishes recorder preparation and validator behavior,
not a new native midpoint result.
