# Sport225: first positive plane-contact force-step oracle

Prepared and exercised 2026-11-30. It is
scoped to the first automated PatchV1 test (ID 5) of the byte-identified
Sport225 one-point TGM
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`
under the installed ModMode executable
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The prior first-step capture at PID 41896 had zero positive node
`+0x90` contact scalars; the completed ten-test raw packet had 35/637
positive contact samples at test 5. The first activation therefore
occurs in a later solver step that was not previously isolated.

The read-only recorder is
`tyres/tools/capture_rf2_sport_patch_first_contact.py` with its Frida
`.js` and bridge `.mjs`. It reuses the proven virgin/idle QSA,
controller, source-hash, compact-input, one-point-axis and four code
signature gates from the first-step capture. After tTool starts Run
Automated, it watches only ID 5's calls from `0x14099f260` into
`0x1409a3cd0` at `0x1409a09b7`. It requires one thread, sequential
`QSA+0x4` step numbers starting at `0xffffffff`, and the branch into
`0x1400b82e0` at `0x1409a3ed8` followed by its nested bulk
`0x1400ba210` call. The lookup byte equality is checked at idle
only, because native structural tests modify the QSA lookup before ID 5.

For each step, the hook temporarily holds the complete `force_entry`,
`post_bulk` and `force_exit` packets in bounded process memory; it
discards them when every one of the 11,956 node `+0x90` doubles is
nonpositive. The **first** `force_exit` with a finite positive scalar
emits those three packets and then `step_exit` at the same
`0x1409a3cd0` return. The latter is after the caller's
velocity/position integration. The native `0x1400b82e0.c` plane loop
sets outer-node `+0x90` to zero when plane penetration is nonpositive
and otherwise to penetration times profile plane stiffness; this is why
the scalar is a source-backed trigger. The recorder scans all nodes,
including interior nodes, and the bridge records positive count and
maximum for the selected step.

Each emitted packet includes all 11,956 `0xb0`-byte nodes (2,104,256
state bytes), QSA header/contact controls, ID-5 record header and
49×13 samples, and the 48-byte scheduler-global block. The
`force_entry` packet also carries the 49×`0x2d0` profile. Each
packet is below 2.3 MB. The script retains at most one step's
entry/bulk/exit packets at a time and emits only four packets in total;
the default scan bound is 5,000 steps and the default timeout is 1,800
seconds. The in-process copies can slow the native solver. If ID 5
ends without activation or either bound is reached, it fails without a
success manifest; partial files are diagnostic only.

To arm while Run Automated is off in a fresh process with the Sport225
cross section visible:

```powershell
python tyres/tools/capture_rf2_sport_patch_first_contact.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-first-contact-<run-id> --timeout 1800 --max-steps 5000
```

Wait for `ARMED bounded Sport first-contact recorder`, then start Run
Automated. The command does not start, stop or save tTool. The intended
comparison is same-step native force and node-state boundaries before
and after the first actual plane-contact activation, plus the caller's
integration. It will still not provide the full convergence trajectory,
source-only force replay, or physically measured tyre forces.

Static validation: the four hook prologues match retained
`loaded-text.bin` from the analyzed PE, the callsite and
`+0x90` producer are visible in retained Ghidra output, and the
JavaScript/Python syntax plus packet-decoder tests pass. The first native
trial with `--max-steps 100` (PID 50828) reached the scan bound and left
diagnostic `before.json` only. The second trial with `--max-steps 5000`
(PID 56536) emitted all four packets at step 538. The validated native
observations are in `sport225-first-positive-contact-native-20261130.md`.
