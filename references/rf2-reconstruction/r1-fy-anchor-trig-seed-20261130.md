# R1 Fy first-force seed: outer profile anchors and native sine

Investigated 2026-11-30 from retained local artifacts. The first-step virgin
Fy replay uses ModMode EXE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and R1 TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The independent idle force snapshot and its full comparison are
`tyres/output/reconstruction/r1-native-qsa-idleverified-20261122/qsa-snapshot.json`
(snapshot SHA-256 `efabb93d19dbcf589eefe528b6d5759bf8aa7d8a7f94ca2a34a3652923309be3`)
and `references/rf2-reconstruction/r1-native-force-comparison.json`.

The ten largest reported differences occur at profile 0 or 68, the only
profile entries with positional anchor stiffness `850000000 N/m`. For example,
idle state node 19389 (sector 140, outer layer, profile 0) has zero X/Y force
difference and Z difference exactly `2.3592239273284576e-8 N`, equal to
`850000000 * 2.7755575615628914e-17` in binary64. The same signed magnitude
appears in four opposite layer/edge nodes at this sector. The independent
virgin Fy first-step maximum is `2.3592239717373786e-8 N`, and the same-entry
step-24 comparison has `6.534137062938712e-14 N` post-bulk versus
`2.3592242825998255e-8 N` final. These observations localize the dominant
first-force discrepancy to a downstream operation consistent with the anchors.
They do not establish that every smaller component error has the same cause.

## Direct same-entry first-step boundary

A separate virgin PID 39340 capture under
`tyres/output/reconstruction/r1-native-fy-bulk-seed-20261130/` records entry,
post-bulk and final force phases from the **same first Fy invocation**. The
three raw SHA-256 values are `15c699164a89198c6ed708109f44b9bbf6084a0400b62a50b155aceb1967c23e`,
`8cccfa36320c6ade0849288627fa86b9a781886cd4ac9ce4f4566b9b8b18dfc9`,
and `2e36ebf9471c1e033537b1810e6adbd78f36dc000dccd1c6ca5d69338ff93c72`.
The retained capture validator verifies same source/TGM, thread, allocation,
step, phase order and packet hashes.

`tyres/tools/audit_fy_first_after_bulk.py` starts with the **native post-bulk
force vector** and replays only the links, boundary pressure, positional
anchors and outer plane. All 84,420 components outside profile 0/68 match the
native final vector bitwise. Among the 2,520 anchor-node components, 2,496
match; the 24 differences lie in sectors 25, 30, 83, 95, 140 and 175, always
in the circumferential Y/Z component. The maximum is
`2.3592242825998255e-8 N`; 86,916 of all 86,940 components match. No node
enters the plane branch. This directly localizes the residual **after native
bulk input** to anchor nodes; it does not by itself prove source-to-native bulk
parity or every intermediate link/pressure value.
The 24 differing components are strongly consistent with sine/cosine rounding,
but native trig values for all six sectors have not been captured, so only
sector 140 has the independent angle-value proof below.

At `0x1400b82e0.c:333-359`, native ModMode calculates
`angle=(section*2*pi)/sections`, calls its own `0x14055eed0` (sine) and
`0x14055e720` (cosine), and adds `stiffness*(radius*sin(angle)-position_z)`
to the Z force. The offline `qsa_pressure.anchor_force` uses Python
`math.sin/cos`. A separate captured runtime angle table, documented in
`runtime-angle-profile-provenance.md`, has the *identical binary64 angle*
`0x1.0c152382d7365p+2` at index 48/72 and sector 140/210. Its native sine is
`-0.8660254037844384`; Python gives `-0.8660254037844385` (one ULP).

A diagnostic run changed only the sector-140 sine used by the offline anchor
to this independently captured native value. The four `2.359223927e-8 N`
sector-140 residuals disappeared from the worst-node list; the RMS over all
28,980 nodes fell from `5.879714331e-10 N` to `2.771723917e-10 N`. The largest
residual remained `2.359223927e-8 N` and moved to sector 79. The diagnostic
is retained under ignored
`tyres/output/reconstruction/r1_anchor_trig_experiment.py`; it is an
experiment, not a production correction.

The retained `0x14055eed0.c` and `0x14055e720.c` show the range reduction and
polynomial branches. A direct Python translation of that pseudocode matched
141/144 recorded 72-table components bitwise, versus 140/144 for host
`math.sin/cos`, but still missed three sine values by one ULP. This is not
enough to replace the production trigonometric path. The next gate is exact
machine-operation order (or a bounded native 210-sector angle capture),
followed by a new full force comparison and trajectory check. No completed
Fy equilibrium, compliance matrix or runtime lookup is implied.
