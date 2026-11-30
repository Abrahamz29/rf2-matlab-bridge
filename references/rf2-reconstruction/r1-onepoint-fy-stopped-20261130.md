# One-point R1: stopped native Fy state

Captured on 2026-11-30 after the bounded 900-second matrix recorder timed out
without a case-4 packet and `Run Automated` was stopped in tTool. This is a
read-only idle snapshot of ModMode PID 47972, not an atomic observation at the
native convergence return. The source is the one-point R1 variant
`r1_onepoint_matching_lookup.tgm` (SHA-256
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`).
The snapshot lives at
`tyres/output/reconstruction/r1-onepoint-fy-stopped-20261130.json/qsa-snapshot.json`
(SHA-256
`ca9171950f8c407e07839bec7a808fc9a7f73e0df5ebdba044d167649cfe4dc5`).
The preceding recorder directory
`tyres/output/reconstruction/r1-onepoint-native-matrix-20261130/` contains
`before.json` only. No matrix, inverse or final tyre force was captured.

The existing scoped snapshot verified the loaded EXE hash, QSA controller
path, all 69 source profile nodes, 2 layers and 210 sections. It read 28,980
state force vectors after both Run Physics and Run Automated were off and
QSA iterations per frame were zero. The step counter was 151,699 and total
mass 8.409968908207121 kg. The unchanged native full-state criterion is
`MAX(norm(force)) + MEAN(norm(force)) <= (mass + 8)*0.001`.

| Quantity | Value |
| --- | ---: |
| Maximum force norm | 95.1700955250 N |
| Mean force norm | 0.5370527260 N |
| Combined residual | 95.7071482510 N |
| Criterion threshold | 0.01640996891 N |
| Residual / threshold | 5,832.26 |
| Derived criterion score | 1.3094% |

The largest force is at state index 26,357, section 190, outer layer 1,
profile endpoint node 68. Many other leading residuals lie at node 0 or 68
across different sections. At those two endpoints, outer-layer mean norms are
6.101 N and 4.693 N respectively; the interior-node mean is 0.412 N. The
top endpoint forces alternate in the X component between roughly +67 N at
node 0 and -67 N at node 68. This supports prioritizing the endpoint/anchor
mode in a *diagnostic* investigation. It does not prove the mode is the cause
of nonconvergence: the stopped state can differ from a convergence barrier,
and no same-run time series was captured.

The captured profile assigns 850,000,000 N/m positional anchor stiffness to
both endpoint nodes and zero to their adjacent nodes. The earlier full-grid
R1 native Fy trajectory also showed an endpoint-sensitive alternating mode,
but its first measured discrepancy was on the *inner* layer, whereas the
largest forces in this stopped one-point state are on the *outer* layer.
These observations make the stiff boundary a specific code-level lead, not a
causal attribution. Bulk, link, pressure and anchor contributions were not
captured separately in this run, so the force producer and first divergent
step remain unknown. See `r1-fy-alternating-mode-diagnosis.md` for the earlier
native trajectory and its separate limitations.

The visible tTool percent is a convergence indicator, not elapsed progress.
Its last displayed value need not equal this post-stop score. A future run
should retain bounded native criterion-barrier packets at several Fy steps
if it aims to distinguish a decaying transient from persistent oscillation.
No threshold reduction or partial-matrix promotion follows from this snapshot.

Local methods: `tyres/tools/capture_rf2_qsa_snapshot.py`,
`tyres/reconstruction/qsa_convergence.py`, and
`docs/tyre/rf2_qsa_convergence.md`.
