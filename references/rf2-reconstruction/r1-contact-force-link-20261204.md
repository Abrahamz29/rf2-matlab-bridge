# R1: contact admission, bristle state and force in two linked steps

Local native evidence from 2026-12-01, audited 2026-12-04. The validated
35-packet capture is
`tyres/output/reconstruction/r1-contact-active-thermal-20261201-run1/`.
`tyres/tools/analyze_r1_contact_force_link.py` reads its raw phase packets,
checks the capture manifest, maps every active pointer into the 504-record
contact pool, and compares the stored force and torque vectors at the exact
boundaries. The report is
`tyres/output/reconstruction/r1-contact-force-link-20261204-v2.json`.
The executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.

In runtime step 1, the collision call admits 41 pool records. All remain
packed bristle state `(0,0)` and the stored rigid force and torque stay zero
across that call. The immediately following `989870` contact call retains
all 41 active records and changes the stored force from zero to
`(0, 123.83719028404589, 20.175242014260384) N` and torque from zero to
`(-5.800727803793904, 4.0191848758863724e-08,
-3.3089653683759934e-08) Nm`. Three adjacent pool records, 128–130 at
angular cell 18 and materials 2–4, change both bristles from `(0,0)` to
`(1,1)` and update their thermal and anchor state. Four other records change
only a cache-index byte at `+0x62`. Thus 41 active topology records do not
mean 41 established bristle pairs; there are three established
pairs at the return boundary.

Before step 2 collision entry, the caller resets the stored force to zero
while retaining the three established pairs. The collision call admits two
more contacts, bringing the active count to 43, without changing force or
torque. The active sector then updates thermal fields without changing the
stored rigid force/torque. The next `989870` call produces
`(-0.00021644443767223232, 107.59147290573455,
53.61728142182438) N` and
`(-15.422229008620226, -8.281129474768932e-07,
-0.0002159116927529272) Nm` from a zero force/torque seed. Only pool
records 128–130 change during this contact phase; their packed states remain
`(1,1)` but their contact thermal and bristle microhistory fields evolve.
The earlier linked sector/gas source comparison is described in
`r1-contact-active-thermal-source-replay-20261201.md`.

These observations locate force generation at the contact phase and link the
persistent bristle state and thermal updates across two native steps. They do
not independently attribute each force component to a particular bristle:
that requires a per-bristle boundary or a full prepared source replay. This
capture contains the 504 contact records and nine material records, but not
the terrain/cache allocations used by `runtime_force_phase.py`. A source
force replay from these packets alone would substitute unrecorded dynamic
inputs. Older exact prepared-force replay for a separate invocation is in
`runtime-force-phase-capture.md`; it does not prove this two-step trajectory.
The packet copies are sequential reads on the selected callback thread, not
a process-wide atomic snapshot.

Reproduce from repository root:

```powershell
python -B tyres/tools/analyze_r1_contact_force_link.py tyres/output/reconstruction/r1-contact-active-thermal-20261201-run1 --out tyres/output/reconstruction/NEW-r1-contact-force-link.json
```

Sources: pinned local R1 TGM, local native ModMode packets and local
reconstruction modules. No external source was used.
