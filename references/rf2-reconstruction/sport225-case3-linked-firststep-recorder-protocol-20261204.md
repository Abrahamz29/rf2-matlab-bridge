# Sport225 linked Case-3 setup and first-step recorder

Prepared 2026-12-04 from the validated Case-2 success recorder. Files:
`tyres/tools/capture_rf2_sport_case3_firststep.py`, `.js`, `_bridge.mjs`.
It uses read-only Frida hooks and requires a fresh idle ModMode tTool process
with the pinned one-point Sport225 TGM. The operator starts Run Automated only
after `ARMED`; the recorder does not control the UI or write target memory.

```powershell
python -B tyres/tools/capture_rf2_sport_case3_firststep.py <PID> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/FRESH_CASE3_FIRSTSTEP --timeout 7200
```

The same-process gate requires Case 0 at 20,000/display 20, Case 1 entry at
display 22 and success at 48,000/display 69, Case 2's first display boundary
and actual success at 30,000/global 98,000. At Case-2 success it emits the
existing state packet and a separate 0x138-byte QSA tail from +0x2a0 through
+0x3d7, covering all 36 compliance-matrix doubles at +0x2b8. This closes
the matrix-field omission of the previous Case-2 success recorder for the
new run; it does not retroactively add bytes to that capture.

The recorder then observes the first Case-3 `9917e0` setup exit (the QSA test
ID may still be 2), the first full-3D integration entry and exit, and the
next scheduled integration entry before a second step mutates state. Case-3
packets contain the QSA header through +0x3d7, full 11,956-node state,
profile, controller, adaptive globals and 144 selected bulk cells. The
expected first-step scheduler is 98,000 at enter/exit and 98,001 at the next
scheduled entry. The Python validator first revalidates the Case-2 prefix,
then checks Case-2 matrix packet identity, all Case-3 hashes, phase order,
allocation continuity, full-3D force condition `Fy=40*TotalMass` and getter
chronology.

Both JavaScript files pass `node --check`; the Python file passes syntax and
CLI-help checks. No native Case-3 packet has yet been captured by this tool.
Sources are the installed local ModMode export and retained project captures;
no external source was used.
