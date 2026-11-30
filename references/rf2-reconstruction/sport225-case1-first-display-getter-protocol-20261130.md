# Sport225 Case-1 UI getter force-bracket correction (2026-11-30)

The first 1,000-step native run in
`sport225-case1-first-display-native-result-20261130.md` observed two tTool
`Convergence Criteria` getter entries at QSA counter 999 and a 294-row
stored-force-only rewrite between integration return and the next call entry.
Its first recorder captured four ordinary axisymmetric `0xb7280` calls inside
integration, but its force hook incorrectly required `case1Inside`. The outer
`0x99f260` solver call has returned while the panel getter runs, so that
filter excluded precisely the interval requiring causal attribution.

The corrected read-only recorder is
`tyres/tools/capture_rf2_sport_case1_first_display_getter.py` with adjacent
`.js` and `_bridge.mjs` files. It retains the same fresh-process TGM/EXE,
virgin QSA, Case0-to-Case1, allocation, thread, axes, packet and compact
lookup gates as the first recorder. It checks installed in-memory prologues
for the getter `0x7e7a50` and metric `0x9a44c0` in addition to the step and
axisymmetric assembler. At the getter's entry it binds a specific Case-1
QSA counter 999 call on the same thread, and clears that scope on return.
The `0xb7280` hook now admits calls either inside a bounded integration or
nested inside that selected getter. Every force event records `in_getter`,
`getter_index` and `in_integration`; the validator requires exactly one of
the latter two scopes and binds getter indices to the two observed panel
events between the counter-999 exit and scheduled packets. It requires two
distinct nested getter assembler events, one per getter. Each event stores
294 force triples before and after the call, plus caller RVA, refresh flag,
thread and QSA counter. The capture still detaches before integration 1,002.

The local retained decompilation `tyres/output/reconstruction/modmode-runtime/0x1407e7a50.c`
shows the getter passes the QSA mode byte and `recompute=1` to
`0x1409a44c0`; the latter calls `0xb7280` for axisymmetric mode 1. The
installed live run's QSA mode is 1. `0xb82e0` is the full-mode assembler and
is **not** the intended Case-1 hook. The signature bytes for getter and
metric were read from the retained installed `loaded-text.bin`, whose RVA
mapping starts at 0x1000. These source facts make the corrected hook target
specific, while the causal write remains to be demonstrated by a new native
bracket. The first run alone does not prove which of the two getters rewrote
the forces.

Arm only on a new fresh idle tTool process with the exact one-point `sp1.tgm`:

```powershell
python tyres/tools/capture_rf2_sport_case1_first_display_getter.py <PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case1-first-display-getter-<unique-run-id> --timeout 7200
```

After `ARMED`, start one automated tTool run. Wait for successful recorder
exit, then stop the UI run. Compare each nested getter force bracket with
the native step-1,000 exit/scheduled force triples. A matching before/after
pair around the rewrite would attribute it to that assembler call; a mismatch
or no nested call would reject this hypothesis and require another writer
probe. Preparation checks are Python compilation, both JavaScript syntax
checks and targeted packet-integrity tests. No corrected native result is
claimed in this protocol.
