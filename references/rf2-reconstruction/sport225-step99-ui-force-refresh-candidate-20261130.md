# Sport225 step 99: UI force-refresh candidate

Static analysis on 2026-11-30 identifies a likely writer for the force-only
change observed between `counter99_exit` and `counter99_scheduled` in
`tyres/output/reconstruction/sport225-case5-111-20261130-1827`. The latter
packet is taken at the next solver-step entry, so the interval includes the
return and re-entry of tTool's outer 100-step batch. The raw capture proves
that all 11,956 node `current_force` vectors change in this interval while
the other node fields and stored cell rotations remain unchanged. It does not
identify the call that wrote the new forces.

## Static call path

- `tyres/output/reconstruction/modmode-runtime/0x14099f260.c:265-325`
  calls the step solver 100 times, samples the convergence criterion with
  `FUN_1409a44c0(..., 0, 0)` every fourth step, then calls
  `FUN_1409a46b0` and can return while convergence is below 100%. The
  completion function also calls `FUN_1409a44c0` with its recompute flag 0
  (`0x1409a46b0.c:19`). These calls only read the existing forces.
- The tTool panel registers `FUN_1407e7a50` as the getter for the displayed
  `Convergence Criteria` value (`0x1407e36e0.c:948-952`). The getter calls
  `FUN_1409a44c0` with `recompute=1` (`0x1407e7a50.c:4`). With that flag, the function
  invokes the force assembler `FUN_1400b82e0` in the non-axisymmetric mode
  (`0x1409a44c0.c:22-34`). The assembler writes the three doubles at each
  node's `current_force` offset (`0x1400b82e0.c:181-194,284-310`).

The UI can evaluate its getter between 100-step batches, while it cannot do
so during the blocking solver call. This fits the observed force-only rewrite
at step 99. Another call in the same interval could also invoke the assembler.

## Bounded dynamic check

A read-only Frida probe on the same stopped Sport225 process (PID 54060)
verified the live call chain on 2026-11-30. The process was idle, with
`Run Physics` and `Run Automated` off, 49 nodes, two layers, 122 sections,
and the expected EXE/TGM SHA-256 hashes. On thread 18532 at QSA counter 6399,
one UI getter call (`0x7e7a50`) entered `0x9a44c0` with `mode=0` and
`recompute=1`, then entered and left `0xb82e0` before the getter returned.
The complete node-force SHA-256 was unchanged across that idle call:
`662a863bc9a5f7c2f1c21962a5be7bb8be3beb8f2e46591d2c1f2b8d3d774769`.
The bounded hook detached after one getter call. Its report is
`tyres/output/reconstruction/sport225-ui-getter-probe-20261130-1855.json`;
the source and idle snapshot are in
`tyres/tools/probe_rf2_sport_ui_force_getter.mjs` and
`tyres/output/reconstruction/sport225-ui-getter-preflight-20261130-1855`.

This proves the UI getter invokes the force assembler in the live tTool.
It does **not** prove that this same getter caused the force rewrite at the
step-99 batch boundary: the probe ran later while idle, and no force bytes
changed in that call.

The remaining causal proof is a bounded hook at `FUN_1407e7a50` and
`FUN_1400b82e0`, recording entry and exit force-vector hashes, test ID,
step counter and return address across one batch boundary. A matching hash
transition inside the assembler call would attribute the write. Until then,
the physical force assembly and tTool's UI-triggered refresh must be kept
separate in the model specification; reproducing a display callback may be
necessary for tTool replay parity without being a tyre material law.

Source: local hash-bound ModMode decompilation paths cited above and the
same-invocation capture; no external source was used.
