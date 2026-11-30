# R1d Fy step 24: same-call link boundary capture route

Date: 2026-11-30. Source: installed rFactor 2 ModMode PE, SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`;
static force-path analysis in
`references/rf2-reconstruction/r1-fy-pre-anchor-force-producers-20261130.md`;
successful earlier same-call pressure/anchor capture in
`references/rf2-reconstruction/r1d-fy24-native-pressure-parity-20261130.md`.
The source identity gate is the prior ModMode SHA, and the installed one-point
R1d TGM must have SHA-256
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`.

`tyres/tools/capture_rf2_onepoint_links.py` prepares an independent native
recorder. At the selected automated Fy force call (`target_step=24`), it saves:

1. `post_bulk`: `FUN_1400ba210` return, after the bulk-cell producer and before
   the inlined link loop.
2. `pre_pressure`: instruction `0x1400b88c1`, after the link loop and before the
   pressure loop.

Each packet holds the full 69 × 2 × 210 state vector (`0xb0` bytes per state,
5,100,480 bytes) followed by the raw 48-byte QSA span at `QSA+0x30`.
Consequently the recorded bytes directly include outer pressure at `+0x38`
as a double, pressure mode at `+0x40` as a byte, and selected inner pressure
at `+0x48` as a double. The decoder requires the same thread, state allocation,
QSA control bytes, and non-force state bytes at both boundaries. It reports
the per-node force delta and the exact pressure-control bytes. The completed
captures and replay result are in `r1d-fy24-native-link-source-parity-20261130.md`.

For a **fresh loaded virgin idle** R1d process, verify its PID and the exact
TGM path, then arm the recorder before starting Run Automated:

```powershell
python tyres/tools/capture_rf2_onepoint_links.py <PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1d.tgm' --out tyres/output/reconstruction/r1d-fy24-links-<run-id> --target-step 24 --timeout 900
```

Wait for `ARMED bounded one-point R1 link recorder`. The script only attaches
and observes; it does not start or control tTool. It rejects reused output,
wrong source/TGM, nonvirgin state, changed instruction signatures, off-axis
conditions, changed QSA dimensions, step/thread/call-order drift, and incomplete
packets. The output is a single force-call observation, not a converged lookup
entry. A native link capture was made on 2026-11-30; see
`r1d-fy24-native-link-source-parity-20261130.md`.

The successful profile-inclusive repeat used the same command with a fresh
`--out` path and `--capture-profile`. That mode appends the 69 × `0x2d0`
native prepared-profile vector to each packet and checks that its bytes are
unchanged across the two boundaries. It produced
`tyres/output/reconstruction/r1d-fy24-links-profile-20261130/`, which replayed
all 86,940 force components bitwise. The decoder tests, both JS syntax checks,
the Python syntax check and an independent recomputation of the saved comparator
report passed on 2026-11-30. A stopped automatic-run process fails the required
virgin-idle gate.
