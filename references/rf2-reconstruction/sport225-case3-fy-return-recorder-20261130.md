# Sport225 Case-3 Fy return boundary

Prepared 2026-11-30 from the installed ModMode `99f260` caller and the
existing one-point Sport225 QSA capture route. The source for the code gate is
the retained `tyres/tools/capture_rf2_qsa_matrix.js`; the exact executable
and one-point TGM SHA-256 values are enforced by
`capture_rf2_sport_case3_success.py`. No new native Case-3 packet has yet been
captured.

The earliest unobserved structural response after the same-run successful
Cases 0–2 is the *solved* Fy Case 3. The four X-block compliance entries are
already established by Cases 1 and 2. Case 3 writes the Fy/Fz symmetric rows;
its stored result can be checked against the independently computed ring
center/rotation only if the Case-3 solved node state is available. The retained
Case-4 packet contains the final matrix but not the Case-3 state. The earlier
R1 Fy batch packets are progress snapshots, not a successful return.

`tyres/tools/capture_rf2_sport_case3_success.py` prepares one bounded packet
at the successful `99f260` return for Case 3. It reuses the established
Sport225 one-point preflight and generic matrix bridge, narrowing the hook in
memory to test ID 3. It requires the exact source TGM and executable, a fresh
idle controller, fixed pressure, full-state mode, the expected three singleton
axes, 49×2×122 states, matching source profile and the same QSA/controller.
The raw packet includes the 11,956 node states, profile, matrix header,
lookup record, mass and five scheduler globals. The decoder independently
checks byte length, hash, addresses, selected Fy force, 100-step boundary and
the native-style completion criterion on the complete force vector. The
returned state is an oracle for a later source observer comparison; it is not
a source-driven Case-3 trajectory.

After loading the one-point `sp1.tgm` in a fresh tTool and before starting
`Run Automated`, arm:

```powershell
python tyres/tools/capture_rf2_sport_case3_success.py PID tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/FRESH_CASE3_DIRECTORY --timeout 7200
```

Wait for `ARMED bounded QSA matrix recorder`, start the automated run, and
retain the capture until Case 3 succeeds. The script detaches on capture or
timeout. A timeout is not a converged Case-3 result. The generic recorder
changes native timing through a Frida hook; compare repeated native runs
before drawing conclusions about deterministic convergence timing.

Preparation checks: four synthetic packet/selection tests pass; Python
compilation and `git diff --check` pass. The synthetic zero-force fixture
tests only packet validation. A real Case-3 packet and source-generated
Fy trajectory remain necessary.
