# Native R1 Fy anchor force at step 24: bounded route

The first virgin Fy force call produced identical pre/post anchor state packets
(`r1-onepoint-fy-anchor-first-step-20261130.md`). That observation does not
measure the anchor contribution after nodes move. The same recorder now accepts
`--target-step 24` while retaining step 1 as its default.

The Frida step hook requires the virgin automated case sequence 0, 1, 2, 3,
the first Fy call with step counter `0xffffffff`, and then the uninterrupted
same-thread counters through step 22. It selects the 24th Fy step only when
that sequence is intact. The selected force call must be from the expected
QSA callsite, with counter 23, unchanged state and profile allocations,
unchanged geometry, exact source and one-point TGM hashes, and the same native
pre/post anchor instruction signatures at RVAs `0xb8dfc` and `0xb9015`.
The bridge and Python decoder both reject packets for a different requested
step. The step-1 route remains the default and is regression tested.

Run against a **fresh idle** tTool process containing the exact
`pTool/r1d.tgm` (SHA-256
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`):

```powershell
python tyres/tools/capture_rf2_onepoint_anchor_force.py <verified-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1d.tgm' --out tyres/output/reconstruction/r1-onepoint-fy-anchor-step24-<run-id> --target-step 24 --timeout 900
```

Wait for `ARMED`, start Run Automated in that same tTool process, and stop it
after the packet or timeout. The output is a same-call force contribution of
the anchor assembly. It is not a completed Fy equilibrium or tyre-force
lookup. The code passed two targeted decoder tests, Python compilation, and
Node syntax checks.

## Completed native result, 2026-11-30

A fresh ModMode process loaded the exact `r1d.tgm`, the recorder printed
`ARMED`, and native Run Automated passed the gated Fy step sequence. The
successful same-call packets are retained under ignored
`tyres/output/reconstruction/r1-onepoint-fy-anchor-step24-20261130/`.
Their SHA-256 digests are `a99baa028907254758965ca4ba4413dc564f1163105153b7913d2ef5111a96c7`
(pre) and `60645120d62b0667129ddf85017d9e9dfd9b166f4e75fb0633340868a955005b`
(post). Each contains 28,980 complete 0xb0-byte state records. The recorder
validated source/TGM identity, packet size and hashes, same thread, same state
allocation, exact Fy call, and target step 24.

All 28,140 non-endpoint nodes are byte-identical across the anchor block.
Only the 840 endpoint states change. At those endpoints, mean pre-anchor force
norm is 43.77448983525503 N, mean anchor contribution norm is
46.445663859257536 N, and mean post-anchor force norm is
2.891688699249625 N. Every endpoint anchor contribution has negative dot
product with its pre-anchor force. The maximum individual contribution is
54.140015605131886 N. These are vector norms over the 420 states at each
profile endpoint, not net tyre forces or a QSA convergence measure.

The native anchor largely cancels a stronger upstream force at this step.
This directly supports the earlier stopped-state force partition without
identifying the upstream producer or proving that Fy will converge. A
same-entry check with `tyres/tools/verify_native_anchor_force.py` recomputes
the Ghidra-derived anchor formula from each native pre-state and profile.
All 2,520 endpoint force components match the native post-state **bit for
bit**, while the 28,140 non-endpoint records and every non-force field in the
840 endpoint records remain byte-identical. The same verifier also passes the
virgin step-1 capture with 2,520 exact components. This proves the local
anchor arithmetic for these two states; the upstream force producer and full
Fy equilibrium remain separate work.

```powershell
python tyres/tools/verify_native_anchor_force.py tyres/output/reconstruction/r1-onepoint-fy-anchor-step24-20261130 --target-step 24
python tyres/tools/verify_native_anchor_force.py tyres/output/reconstruction/r1-onepoint-fy-anchor-force-20261130 --target-step 1
```
