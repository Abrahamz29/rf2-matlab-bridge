# Native intermediate matrix after Mx

Local code/static evidence, 2026-11-30. The installed ModMode `0x14099f260`
source export is `tyres/output/reconstruction/modmode-runtime/0x14099f260.c`.
On successful structural test 2, it has written the Fx and Mx coefficients
`C00`, `C03`, `C30`, `C33` into the six-by-six QSA matrix at `qsa+0x2b8`.
Its reset initialized the remaining entries as identity. The native caller
performs six solves and stores the twelve selected inverse fields after each
completed structural test. It writes Fy and My coefficients only after their
own successful tests 3 and 4, respectively. An intermediate test-2 packet can
therefore validate the pre-Fy stages, but it cannot be called the final
structural matrix.

`tyres/tools/capture_rf2_qsa_pre_fy.py` is a separate, opt-in, read-only
recorder. It reuses the exact one-point R1 diagnostic TGM identity, idle virgin
snapshot, live QSA axis gates, process hash and one-shot native hook from
`capture_rf2_qsa_matrix_probe.py`. The selector is restricted to test ID 2,
with return value 1. The retained packet contains the same-return QSA header,
full state/profile, mass, lookup record and adaptive history. Its decoder
checks byte hash, ranges, QSA/controller, source profile, dimensions, operating
point, the four possibly changed matrix positions and the stored inverse
fields. The decoded report includes the maximum absolute difference between
the native stored twelve inverse values and the reconstructed six-solve result.
No artificial Fy/My result is inserted.

Run only on a fresh tTool process with the exact matching-lookup diagnostic
TGM loaded, before Run Automated starts:

```powershell
python tyres/tools/capture_rf2_qsa_pre_fy.py <verified-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1d.tgm' --out tyres/output/reconstruction/r1-onepoint-pre-fy-<run-id> --timeout 900
```

Start Run Automated in tTool only after the recorder prints `ARMED`. A captured
case-2 packet should arrive before the Fy convergence bottleneck. This new
route is prepared and four targeted offline gate tests pass; no native
case-2 packet from a fresh run has yet been captured. Existing original-TGM
record-28 inverse analysis in `r1-stored-matrix-analysis.md` remains a separate
conditional reconstruction, not a same-epoch measurement of this diagnostic
run. A final native 6×6 matrix still requires successful Fy and My tests.
