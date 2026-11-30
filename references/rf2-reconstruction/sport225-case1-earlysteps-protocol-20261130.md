# Sport225 Case-1 first-step native capture protocol (2026-11-30)

## Reason for this probe

The retained same-run native Case-1 midpoint capture has a bit-identical
entry to the source reconstruction, but its convergence error at local step
5,000 is about 0.9513385 N versus 0.1306929 N in the source. The onset of
that difference lies earlier. This short recorder captures the first native
integration and selected early steps without waiting for a full Case-1 run.

## Capture plan

- Start from a fresh idle tTool instance loaded with the exact one-point
  Sport225 `sp1.tgm` (SHA-256
  `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`).
  The recorder also checks the installed ModMode executable, compact lookup,
  dimensions, axes, source signatures, controller and QSA pointers.
- Bind Case-0 completion and Case-1 entry in the same native invocation, on
  the same thread and allocation. These are full-state anchor packets.
- Capture full-state packets immediately after Case-1 local integration
  counters 0, 1, 7, and 99 (completed steps 1, 2, 8, and 100), then again at
  the following integration entry after its scheduler has run. Detach before
  integration 101. The ten packets total about 21 MB.
- Each packet includes the QSA header, scheduler globals and 11,956 state
  records. Decoding reports QSA ramp/damping, scheduler means/counter,
  stored-force convergence error, velocity and stored-force maxima, plus
  hashes of stored force, velocity, position and previous force vectors.
  Bytewise transitions report changed node ranges and changed field counts
  from entry to the first exit, and from each exit to the next scheduled
  entry. They do not assume that scheduler phases preserve force state.

## Next native action

1. Prepare a **new idle** tTool process with the one-point `sp1.tgm` and note
   its PID. Do not reuse the completed midpoint process.
2. Before starting automated physics, run:

   `python tyres/tools/capture_rf2_sport_case1_earlysteps.py <PID> <absolute-path-to-sp1.tgm> --out tyres/output/reconstruction/sport225-case1-earlysteps-<unique-run-id> --timeout 7200`

3. After `ARMED`, start one automated tTool run. Wait for successful recorder
   exit, then stop physics. Inspect `observation.json`, `manifest.json` and the
   raw phase packets. The recorder itself does not launch or control tTool.

No native early-step result was produced while preparing this protocol.
Static checks passed: Python compilation, both JavaScript syntax checks, and
four packet-integrity/transition tests using the retained linked entry fixture.
