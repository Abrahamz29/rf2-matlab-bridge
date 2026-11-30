# Native R1 Fy anchor contribution at the first step

On 2026-11-30, the exact one-point R1 TGM (SHA-256
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`)
was loaded in a fresh native tTool process. The installed ModMode executable
had SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The bounded recorder in `tyres/tools/capture_rf2_onepoint_anchor_force.py`
captured the same force call immediately before RVA `0xb8dfc` and immediately
after the complete anchor loop at RVA `0xb9015`. The return/thread, virgin Fy
case order, profile/state allocation, source bytes and 69×2×210 dimensions
were checked. Raw packets are retained under ignored
`tyres/output/reconstruction/r1-onepoint-fy-anchor-force-20261130/`.

Both 5,100,480-byte state packets have the **same** SHA-256
`f26f6ac24d35a3352c99b722469f40f79f7351e80526d3e5150df7cc7bbca6f4`.
All **28,980** force vectors are byte-identical across the
anchor block. The largest per-node anchor force change is exactly 0 N,
including the two profile endpoints. The endpoint tether stiffness in the
loaded profile is nonzero (`850,000,000 N/m`), but first-step positions are
at their geometric targets; a Python reconstruction using ordinary `math`
trigonometry places every component within `5.55e-17 m` of its target.

Thus the native anchor loop does not add force in the **first virgin Fy force
call**. This does not exclude a large opposing anchor force after the nodes
move, nor identify the source of the first-step force or later Fy residual.
The next discriminating capture is the same pre/post boundary at a later
step, such as 24, with its full step sequence gated from a virgin run.
