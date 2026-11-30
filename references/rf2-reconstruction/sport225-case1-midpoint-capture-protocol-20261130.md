# Sport225 Case-1 midpoint capture protocol (2026-11-30)

## Purpose

The linked native Case-1 entry packet and source reconstruction establish the
entry with zero additional force recomputes. The native state around the
source's minimum convergence error near local step 5100 has not been measured.
This recorder takes paired
native packets at local Case-1 counters 4999, 5099, 5299, and 5499. A counter
of 5099 means 5100 completed local integrations. Each pair brackets the
adaptive scheduler: integration exit and the next integration's entry, before
that next integration executes.

## Identity and bounds

- Start from a fresh idle tTool instance loaded with the exact one-point
  Sport225 `sp1.tgm`; the Python preflight checks the TGM SHA-256, compact
  lookup, installed ModMode executable SHA-256, dimensions and axes.
- The hooks record Case-0 completion and Case-1 entry in the **same invocation**
  and require the same QSA, controller, thread, state/profile allocations,
  source code signatures and structural condition at every midpoint.
- They inspect at most 5,501 local Case-1 step entries and detach before the
  local 5,501st integration. The bridge has a bounded timeout and writes each
  packet once, atomically, into a fresh output directory.
- Ten full packets result: Case-0 success, Case-1 entry, and eight midpoint
  phases. Each contains the 0x2a0-byte QSA header, 0x30-byte scheduler globals,
  and all 11,956 state records of 0xb0 bytes each. The total is about 21 MB.

## Measurements and interpretation

The decoder reads QSA ramp (`+0x18`) and damping (`+0x28`), global scheduler
means/counter/stagnation, and per-node stored force (`+0x00`), velocity
(`+0x18`), position (`+0x30`) and previous force (`+0x98`). It reports vector
hashes, stored-force maxima and the maximum speed over all nodes and over the
active 98-node sector. The active stored forces also yield the reconstructed
completion error and threshold. A hash-identical state across exit/scheduled
proves the scheduler did not mutate the node vectors between those points; scheduler globals may
change. The capture does **not** by itself identify a continuous force law,
nor does it provide the unobserved values between selected steps.

## Next native action

1. Prepare a fresh idle one-point `sp1.tgm` tTool process and note its PID.
2. Arm, before starting automated physics:

   `python tyres/tools/capture_rf2_sport_case1_midpoints.py <PID> <absolute-path-to-sp1.tgm> --out tyres/output/reconstruction/sport225-case1-midpoints-<unique-run-id> --timeout 7200`

3. After the recorder prints `ARMED`, start **one** automated tTool run. Wait
   for the recorder to exit successfully; then stop tTool physics. Inspect
   `observation.json`, `manifest.json`, and the eight raw phase packets.

The recorder does not launch or control tTool. No native midpoint result was
obtained while writing this protocol. Static validation: Python compilation,
JavaScript syntax checks, and three packet-integrity tests against the retained
linked Case-1 entry fixture.

## Native result (2026-11-30)

A fresh hash-gated `sp1.tgm` process produced all ten packets. The initial
validator rejected an assumption that all four exit-to-scheduled state pairs
are identical: at 5,000 completed local steps, 294 stored-force triples change
in the active sector and its two adjacent sectors. No position or velocity
changes occur in that pair, and the other three sampled state pairs are
byte-identical. The validator now reports this bounded transition and rejects
changes outside those force fields. The retained raw data, offline-finalized
manifest, independent source comparison, and remaining callsite uncertainty
are documented in `sport225-case1-native-midpoint-force-refresh-20261130.md`.
