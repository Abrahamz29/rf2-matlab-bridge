# R1: bounded constructor-to-active-sector recorder

Prepared 2026-12-01; **no native run or thermal parity is claimed here**.
Code: `tyres/tools/capture_r1_contact_thermal_trajectory.py`, its `.js`
hook and `_bridge.mjs`. It extends the completed first-step recorder
(`r1-first-thermal-recorder-protocol-20261201.md`) using the pinned local
ModMode RVAs `9ae430` (constructor), `9ac770` (realtime step), `98f150`
(collision), `98d510` (sector), `989870` (contacts), and `9894d0` (gas).

The operator loads a supported **non-R1** TGM in a fresh idle tTool, arms the
recorder, then loads the pinned `pTool\r1.tgm` only after `ARMED`. The recorder
hard-gates the installed EXE hash and R1 file hash, exact constructor filename,
runtime pointer, owner thread, eight constructor-sector calls, phase nesting,
and the pointer grid for all 648 thermal cells. It captures consecutive
realtime calls through the first sector entry with a nonempty active-contact
list after a prior contact phase produced that list. Each runtime step must
have one contacts pair and one gas pair; collision is optional and sectors
precede contacts. The target step includes sector entry/leave, contact
entry/leave, gas entry/leave, and runtime exit. No target function is invoked
and no target memory is written. Frida hook installation itself can affect
timing.

Each packet has the 0x1408-byte runtime header, 504×0x108 contact-pool
records, both 72×0x60 side arrays, all 648 grid pointers, nine prepared
material blocks, the complete active-contact pointer list, gas Cp axes and
values, all three prepared volume axes, and the 60×52 float32 volume table.
Metadata retains step, phase, thread, exact six argument words, low XMM lanes,
active count and SHA-256. The complete consecutive sequence is capped at
32 runtime calls, 512 packets, 250,000 bytes per packet and 30–600 seconds;
the bridge detaches on success or failure. A run with no qualifying sector
within those limits is a **failed measurement**, not evidence that rFactor 2
never runs one.

The fresh native run should set Realtime Deflection to a measured
contact-producing value before enabling Run Physics. In an earlier R1 run,
0.0300 m produced 18 geometric contacts on the first step, while a later
0.0372 m step reached force-bearing bristle admission
(`loaded-contact-capture-preflight.md`). These observations do not prove that
the new process will produce the same contact or heat state. Check tTool's
read-back field and inspect the new manifest. A nonempty active list alone
does not prove a positive thermal or wear delta; compare entry/leave packet
fields after capture.

Example from repository root with an already loaded idle `sp1.tgm`:

```powershell
python tyres/tools/capture_r1_contact_thermal_trajectory.py <fresh-PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1.tgm' --out tyres/output/reconstruction/<fresh-r1-active-sector-output> --timeout 180
```

Offline gate executed before native use:
`python -B tyres/tools/test_capture_r1_contact_thermal_trajectory.py`
(three tests), Python compile, both JavaScript syntax checks, and CLI help.
The sequence test covers a two-step synthetic constructor/contact/sector
chain. Successful native use still requires checking output packet hashes,
captured phase chronology, per-step dt, thermal allocations stable **within
each constructor/runtime epoch** with an explicit transition record,
prepared-volume table, positive first-contact step, and first active-sector
step. Packets read several allocations in sequence and are not an atomic
whole-process snapshot.

The subsequent native run and the observed constructor-to-runtime allocation
transition are documented separately in
`r1-contact-active-thermal-source-replay-20261201.md`.

No external source was used. This protocol is based on the retained local
ModMode listings, the previous R1 first-step packets and the cited loaded
contact observation.
