# R1 `9ac770` same-call prefix oracle

Prepared 2026-11-30; no native attachment was made for this new recorder when
the tools were authored. The separate source-derived comparison in
`r1-9ac770-precontact-inertia-source-parity-20261130.md` matches Runtime52
and 18 inertia/rotation/momentum components, but its old cached inertia,
pressure and temperature come from an idle snapshot. This oracle removes
that cross-epoch dependency.

`tyres/tools/capture_r1_precontact_frame.py` first checks the exact stock R1
TGM and installed ModMode SHA, 69 profile nodes, 504 contact-pool records,
idle normal single-step controller, retained analysis PE SHA and seven code
signatures. It arms a read-only Frida script only after those gates pass. The
outer hook selects `9ac770` with the expected `7dcff0` caller return and
runtime pointer; the inner hook selects that same thread/runtime at
`98f150` with return address `9acbdb`. Each boundary copies exactly the
0x1408-byte Runtime prefix. The bridge requires two ordered packets, identical
caller identity and bounded sizes, then unhooks. This reads 10,256 bytes of
target memory total; no target values are changed. Frida instrumentation can
change timing.

`tyres/tools/compare_r1_precontact_samecall.py` verifies raw packet/manifest
hashes, source and TGM identity, the saved preflight PID/base/runtime allocation,
and the exact generated Frida script SHA-256 before deriving from the *entry
packet*:

- Gauge pressure at Runtime+`12c8`, angular speed squared from the entering
  rigid state, and weighted mean carcass temperature from eight sector
  Runtime+`450+60*i` values and Runtime+`3f0`.
- The TGM-derived 52-float Runtime lookup for that exact query.
- `ab41f0` first principal inertia, world inverse inertia and angular velocity
  using the old Runtime+`f70:f80` cached inertia.
- Eight-sector replacement inertia at Runtime+`438/440/448+60*i` for `ab4180`,
  then `ab4330` angular momentum from preserved angular velocity.
- Ring mass as Runtime+`f68` minus eight sector Runtime+`418+60*i` masses,
  then inverse mass; enabled-path force/torque reset.

It compares all 35 decoded rigid-body fields, all 52 lookup float32 values,
temperature, three cached inertia values, ring mass and six reset force/torque
values at the **same invocation's** collision entry. Pose, velocity and
sector state still enter from native runtime; this tests the prefix producer,
not their earlier trajectory or later contact/force law.

Once a fresh or verified idle R1 tTool process is available, arm the recorder,
wait for `ARMED bounded R1 9ac770 precontact recorder`, and trigger exactly
one `Run Single Timestep` UI action. Use fresh output paths:

```powershell
python tyres/tools/capture_r1_precontact_frame.py verify-static
python tyres/tools/capture_r1_precontact_frame.py capture <pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1.tgm' --out tyres/output/reconstruction/r1-precontact-samecall-<run-id> --timeout 60
python tyres/tools/build_runtime_table.py 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1.tgm' --out tyres/output/reconstruction/r1-precontact-table-<run-id>.json
python tyres/tools/compare_r1_precontact_samecall.py tyres/output/reconstruction/r1-precontact-samecall-<run-id> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1.tgm' tyres/output/reconstruction/r1-precontact-table-<run-id>.json --out tyres/output/reconstruction/r1-precontact-samecall-<run-id>/comparison.json
```

The static signature check, Python/JavaScript syntax and two synthetic packet
tests pass. No numerical result for this new same-call oracle exists until the
native action above completes.

Read-only local preflight on 2026-11-30 confirmed seven source signatures,
the stock `pTool/r1.tgm` file and the installed Frida Node binding. The focused
three-test suite now also rejects a changed generated-script hash or a runtime
address that disagrees with the saved preflight packet. These are recorder
identity checks, not evidence that a future UI-triggered call will match the
source arithmetic.
