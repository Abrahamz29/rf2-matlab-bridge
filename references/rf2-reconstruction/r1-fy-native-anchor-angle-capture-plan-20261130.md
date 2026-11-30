# R1 first-Fy native anchor-angle capture

Prepared 2026-11-30; the subsequent live acquisition and force-boundary
comparison are documented in `r1-fy-native-anchor-angle-parity-20261130.md`.
Target identity is the installed ModMode EXE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and R1 TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The saved unpacked memory PE
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` has SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
The installed executable is packed on disk, so its file offsets do not yield
the analyzed in-memory instructions directly. The recorder checks live
prologues and the exact `E8 rel32` bytes at all six callsites before arming.

Native `0x1400b82e0.c:333-359` forms one angle per QSA section, then calls
`0x14055eed0` (sine) and `0x14055e720` (cosine) before adding the positional
anchor force. Static scanning of the retained unpacked PE found three direct
callsite pairs inside the force function:

| Site | Sine call → return | Cosine call → return |
| ---: | --- | --- |
| 0 | `0x1400b8e55` → `0x1400b8e5a` | `0x1400b8e60` → `0x1400b8e65` |
| 1 | `0x1400b9b0b` → `0x1400b9b10` | `0x1400b9b1f` → `0x1400b9b24` |
| 2 | `0x1400b9fa9` → `0x1400b9fae` | `0x1400b9fbd` → `0x1400b9fc2` |

The targeted local test verifies their instruction bytes and relative branch
destinations against the saved PE. A static callsite alone does not identify
which branch the first nonaxisymmetric Fy step executes. The recorder therefore
retains all three, bounded to **at most 1,260 register events** (630 sine/cosine
pairs) within one source/profile-gated first Fy force invocation. Each event
contains the callsite, x64 `XMM0` input low 64 bits and `XMM0` output low
64 bits. It does not call a target function or write target memory. The
offline validator groups the events into ordered pairs and identifies any
site whose 210 inputs exactly match `(section * 2π) / 210` for sections 0..209.
The six presently discrepant anchor sectors are 25, 30, 83, 95, 140, 175.

The recorder reuses the earlier virgin-idle snapshot gate: zero force,
velocity, prior force and adaptive history; step counter `UINT32_MAX`; exact
2×210×69 node dimensions; automatic cases 0→1→2→3; first Fy step on one
worker thread. It verifies the native callsites before interception and
detaches at the first selected force return. The result includes the raw
register bytes, trace digest and source identities. Frida changes timing;
this is a narrow instruction-boundary capture, not QSA convergence.

Command after independently selecting a **new virgin R1 tTool instance** with
Run Automated off:

```powershell
python tyres/tools/capture_rf2_fy_anchor_angles.py <verified-pid> tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-native-fy-anchor-angles-<run-id> --timeout 900
```

Arm first, then start Run Automated in tTool. After the recorder completes,
stop Run Automated. Compare the captured candidate pair at all 210 sections
against the current `qsa_pressure.anchor_force` values, then replay the first
force stage. A candidate must remove the 24 previously observed anchor-only
force differences before its callsite is attributed to the anchor loop. The
capture alone cannot establish that or justify a production trigonometric
replacement.

Local evidence: `r1-fy-anchor-trig-seed-20261130.md`,
`r1-fy-first-step-bulk-capture-design.md`,
`tyres/tools/verify_runtime_angle_table.py`,
`tyres/output/reconstruction/modmode-runtime/0x1400b82e0.c` and the retained
unpacked PE. Frida's [JavaScript API](https://frida.re/docs/javascript-api/),
retrieved 2026-11-30, confirms that `Interceptor` exposes the return address
and that vector registers such as `xmm0` are `ArrayBuffer` values; this was
used only to design register capture. The later acquisition established the
observed hook sequence for one first-Fy invocation under the stated gates.
