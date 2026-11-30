# Sport225 Case-1 first display boundary protocol (2026-11-30)

## Reason and scope

The same-invocation native and independent source Case-1 states agree bitwise
through completed step 8 and differ only by a few last-bit force/velocity
components at step 100. Their step-5,000 force errors later differ by more
than 0.8 N. The source scheduler invokes its display update every 1,000
completed steps. At 1,000 the source display counter increments 19 to 20,
without the modeled expansion that first occurs when it reaches 24 at 5,000.
The first 1,000-step boundary is therefore a narrow place to inspect native
UI getter and force-assembler behavior before assuming a later divergence
mechanism.

`tyres/tools/capture_rf2_sport_case1_first_display.py` arms on a **fresh idle**
tTool process loaded with the exact one-point `pTool/sp1.tgm`, SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
It checks the installed ModMode executable signature/hash, compact lookup,
49 nodes, two layers, 122 sections, QSA axes, allocations and virgin
controller state. It does not launch or operate tTool. After `ARMED`, the
operator starts one automated run and stops it after recorder completion.

The read-only Frida hooks bind Case-0 completion and Case-1 entry in the same
invocation/thread/allocation. They capture full-state native packets at
Case-1 local counters 998, 999 and 1000, both immediately after integration
return (`exit`) and at the following integration entry (`scheduled`):
completed steps 999, 1,000 and 1,001. The recorder detaches at the next entry,
before integration 1,002. It also logs all matching UI convergence-getter
entries and brackets up to 16 `b7280` force-assembler calls while the native
counter is 997..1001. Each force bracket stores the 294 force triples from
the active sector and its two adjacent sectors before and after the call,
plus step, thread, caller RVA, refresh argument, getter count and whether the
call was inside the integration. A zero-call result is retained as a result,
not silently treated as success of a force-refresh hypothesis.

`validate_capture` checks every packet hash/size, exact TGM/EXE and allocation
identity, phase and scheduler order, UI getter chronology, and each bounded
force-bracket hash and finite changed vector. The resulting `observation.json`
reports field-level changes between `exit` and `scheduled`; it does not assume
that the scheduler preserves force state. The recorder never changes the tyre
or invokes the native force routine itself.

## Execution and validation

From a project shell in the regular user context, with a new virgin tTool PID:

```powershell
python tyres/tools/capture_rf2_sport_case1_first_display.py <PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case1-first-display-<unique-run-id> --timeout 7200
```

Start `Run Automated` in tTool only after the recorder prints `ARMED`.
Wait for successful recorder exit, then turn `Run Automated` off. Inspect
`completion.json`, `manifest.json`, `observation.json`, six phase packets and
any `force-NNN` bracket files. The output path must be fresh. A timeout,
identity mismatch, wrong phase, extra event or nonfinite bracket fails closed.

Preparation checks on 2026-11-30: Python compilation, both JavaScript syntax
checks, and three targeted fixture tests passed. No native 1,000-step result
is claimed in this protocol; the file records the bounded measurement design.
The next comparison should align the native packets with source
`exit`, `scheduled_model` and the separate `after_display` state at step 1,000,
then locate the first field and call where equality breaks.
