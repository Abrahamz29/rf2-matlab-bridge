# R1 first linked thermal trajectory recorder

Prepared 2026-12-01 from the pinned local ModMode decompilations
`tyres/output/reconstruction/modmode-runtime/0x1409ae430.c`,
`0x1409ac770.c`, `0x14098d510.c` and the existing exact-allocation reader
`tyres/tools/rf2_runtime_contact_snapshot.py`. This is a capture tool and
offline validation protocol, **not** a new native observation or source-model
parity result.

`tyres/tools/capture_r1_first_thermal_trajectory.py` preflights a fresh idle
tTool containing a supported 49- or 69-node TGM through the proven UI path.
It pins the executable hash and the currently loaded profile, then arms
read-only Frida hooks for `9ae430` construction, its eight nested `98d510`
calls, the first `9ac770` runtime call and its collision, thermal-sector,
contact and gas subcalls. The runtime object is the checked controller
pointer plus `0x1f8`. The intended target is the pinned
`pTool\r1.tgm` (SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).
Load the target through tTool **only after** the recorder prints `ARMED`;
then trigger one single realtime step if the tool does not advance on its
own. A different filename, runtime pointer, thread or call order is rejected.

Example, with the tested Sport225 file already loaded and all physics
controls idle:

```powershell
python tyres/tools/capture_r1_first_thermal_trajectory.py <fresh-PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1.tgm' --out tyres/output/reconstruction/<fresh-r1-thermal-output> --timeout 120
```

Every phase stores one raw packet with the 0x1408-byte runtime header, all
504×0x108 contact-pool records, both 72×0x60 side arrays, all 648 grid
pointers, nine material blocks, the active contact pointer list, and bounded
gas-Cp axis/value vectors. The pool and side records contain five temperatures,
timers, depth and coupling coefficients; the runtime header contains eight
sector records, angular/phase state, flags, gas and pressure fields. Entry metadata
also retains six raw argument words and low 64-bit XMM0–XMM3 lanes. The first
constructor sector entry is the prepared pre-sector state. Packet size is
at most 230,000 bytes; the first runtime may contain zero to 32 sector calls.

The Python validator independently checks ordered constructor/runtime phases,
SHA-256, full packet size, all 648 grid pointer identities against the exact
pool/side allocation formula, active-contact pool membership, Cp vector
bounds, and allocation stability across phases. The offline synthetic test
checks a valid packet and rejects a corrupted grid pointer and missing phase.
The remaining gate is a **real run**: only its manifest can establish that
the constructor's selected filename and callsites behave as expected and
that the capture spans the first native thermal transition. The recorder
reads the nine memory ranges sequentially rather than suspending all process
threads; a phase packet is therefore a bounded observation, not an atomic
whole-process snapshot. It
does not call target functions, write target memory, reconstruct contact
physics, or prove that a same-file reload has the same prestate as a fresh
process load. A fresh process with a supported non-R1 TGM loaded first is
preferred for that reason.

No external source was used; the layout and phase claims above come from
the listed local artifacts. Compare with
`r1-first-thermal-trajectory-capture-schema-20261201.md` after native capture.
