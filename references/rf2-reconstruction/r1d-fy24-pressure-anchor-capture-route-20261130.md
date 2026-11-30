# Bounded Fy step-24 pressure/anchor recorder

Prepared offline on 2026-11-30. The separate opt-in recorder
`tyres/tools/capture_rf2_onepoint_pressure_anchor.py` targets the diagnostic
one-point R1 TGM with SHA-256
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`.
The installed byte-identical copy is
`C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1d.tgm`.
The similarly named installed `r1_onepoint_probe.tgm` and `r1p.tgm` have a
different hash and are rejected. The ModMode executable hash is gated to
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

The new JavaScript hook copies all 69×2×210 state records at three instruction
boundaries in **one selected force call of Fy step 24**:

| Phase | Loaded-image RVA | Meaning |
| --- | --- | --- |
| `pre_pressure` | `0xb88c1` | Link loop finished; pressure-quad setup begins |
| `pre_anchor` | `0xb8dfc` | Pressure loop finished; anchor setup begins |
| `post_anchor` | `0xb9015` | Anchor loop finished; plane loop not begun |

The `0xb88c1` signature is the first 15 bytes
`f20f10b528010000448bae1c010000` from the retained unpacked PE. The two
anchor signatures are checked as in the independent anchor recorder. The
step hook requires a virgin idle start, ordered automated cases 0→3, exactly
24 continuous Fy step entries, correct mode, load and dimensions, unchanged
profile/state allocations, and the expected force caller/thread. The bridge
requires the ordered three packets, exact byte budget, thread and identity;
the Python decoder rechecks hashes, state pointer, boundary labels and that
all non-force state bytes are unchanged across these three phases. It reports
separate native pressure and anchor force increments and the largest endpoint
deltas. Each raw state packet is 5,100,480 bytes; the hook bounds reads to
5,200,000 bytes. Partial output is not a successful manifest.

After a **fresh** tTool process has loaded `r1d.tgm` and Run Physics is off,
arm the recorder before enabling Run Automated:

```powershell
python tyres/tools/capture_rf2_onepoint_pressure_anchor.py <verified-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1d.tgm' --out tyres/output/reconstruction/r1d-fy24-pressure-anchor-<run-id> --target-step 24 --timeout 900
```

Wait for `ARMED bounded one-point R1 pressure/anchor recorder`, then start
Run Automated in that same process. Stop the automated run after a complete
capture or bounded timeout. The recorder neither launches tTool nor presses
its controls. Three synthetic decoder tests plus Python/Node syntax checks
passed. No native run had been performed when this route was prepared.

The pressure increment is a native same-call observation, not yet a comparison
to independently computed `qsa_pressure.pressure_quad`. It does not establish
Fy convergence, a completed 6×6 matrix, physical tyre-force validity or
multi-step force stability.
