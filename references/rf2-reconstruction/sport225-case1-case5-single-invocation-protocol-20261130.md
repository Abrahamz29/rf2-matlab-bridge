# Sport225 Case-1 entry and Case-5 bracket in one tTool invocation

Prepared 2026-11-30 by inspecting the retained local recorder sources. This
is an **untested dual-recorder procedure**, not a native capture result. Both
recorders are read-only but use separate Frida sessions; concurrent attachment
to this ModMode process has not been exercised here.

Both Python front ends require the same fresh idle Sport225 one-point
controller. `capture_rf2_sport_case1_entry.py` additionally requires the
virgin scheduler and waits for Case-0 success at 20,000 updates. Its hook
captures the first Case-1 integration entry and detaches without stopping
tTool. `capture_rf2_sport_case5_111.py` also requires the idle state **when
armed**, ignores tests 0–4, then captures Case-5 counters 97, 99, 103, 107
and 112 before detaching ahead of step 113. Both match the same TGM and
ModMode SHA-256 and compact lookup. Starting the second recorder after the
first has completed is invalid: the controller is then running, so its idle
preflight rejects it and Case 5 could be missed.

The pinned Sport225 TGM SHA-256 is
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`;
the installed ModMode executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

From the repository root, with one freshly loaded `pTool/sp1.tgm`,
`Run Automated` off and PID checked,
start these commands in **two separate terminals** using the same fresh PID
and separate output directories:

```powershell
python -B tyres/tools/capture_rf2_sport_case1_entry.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case1-entry-<run-id> --timeout 7200
```

```powershell
python -B tyres/tools/capture_rf2_sport_case5_111.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case5-bracket-<run-id> --timeout 7200
```

Do not start `Run Automated` until **both** terminals print their respective
`ARMED` messages. If either preflight or attachment fails, leave the
automated run off and resolve that failure before attempting the run. Once
both are armed, start one automated run. The Case-1 terminal should write its
manifest and exit early; leave the tTool run and the Case-5 terminal active.
After the Case-5 terminal writes its manifest, stop the automated run. The
recorders stop only their own hooks, not tTool. Compare the two outputs with
their respective prepared comparators; verify the PID, TGM/executable hashes,
thread, scheduler and packet chronology from each manifest. Cross-recorder
same-invocation identity comes from PID, source/TGM hashes and both saved
`before.json` pointer identities, not from matching filenames.

This procedure can save a second fresh QSA setup **if** dual Frida attachment
works. Static inspection establishes nonoverlapping selected test phases and
both idle preflights; it cannot prove concurrent hook stability or numerical
noninterference. The Case-5 comparator's step-97 exact anchor remains a guard
against an unexpected trajectory change. No claim of Case-1 or Case-5 native
parity follows until both manifests and comparisons are produced.
