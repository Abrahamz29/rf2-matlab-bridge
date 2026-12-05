# R1 linked terrain → contact → force → heat/gas, 2026-12-05

Native source: `tyres/output/reconstruction/r1-linked-runtime-20261205-run3/`
on the pinned ModMode executable (SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`)
and stock R1 TGM (SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).
The constructor, first 42-contact runtime step and next active-sector/gas
step are linked by one runtime pointer and callback thread. The capture
manifest validates bounded raw packets; read-only hooks alter timing and do
not suspend the whole process atomically.

| Stage | Source/native result | Boundary |
| --- | --- | --- |
| TGM + declared 150 kPa, 298.15 K, stationary unloaded seed | 7,776/7,776 virgin thermal fields and 4/4 gas fields bitwise | Generated 60×52 TGM table; constructor pressure/temperature are scenario inputs. |
| Terrain updated BVH + full 504-segment vector + `e08` pool map | Both late triangles: 21/21 candidates each, **336/336 fields bitwise** | Six early grid rows empty; grid candidate branch still unvalidated for nonempty rows. |
| Ordered admission | **42/42** candidates become active contacts; exact active/force-entry count | Same collision invocation, not a joined older capture. |
| Source collision pool → source force | The ordered source admission produces **133,056/133,056** contact-pool bytes and the exact 42-entry active list at force entry; this generated pool is passed into the force replay. | The initial pool, ring state, and flat terrain/BVH are declared capture inputs. |
| Lazy terrain-friction cache in first `989870` | Source geometry gate enters 10 contacts, skips 32; creates 2 cache records, **384/384 bytes** and **42/42** contact cache indices exact | Flat primitives have no channel flag; channel-bearing geometry and cache growth remain separate branches. |
| First bristle/force phase | **42/42** packed states and active indices; all compared contact thermal/history fields, rigid force and torque have zero error | Cache layout is source-generated; terrain descriptor values and default RGBA are taken from the force-leave packet as static scenario inputs because they were not separately captured at force entry. |
| Source force heat → next sector | The generated force replay writes 42 updated thermal cells into its own source pool: **7,776/7,776** thermal-grid doubles match both first contact leave and next sector entry bitwise; all 504 histories and 504 wear-grip fields carry. | Native first-step motion/collision feedback still supplies the second-step ring and terrain entry. |
| Sector and gas | Runtime-entry angular speed gives **450/450** sector temperatures, 70/70 timers and histories, and gas **4/4** fields bitwise | Current dynamic contact/ring state remains native at each bounded entry. Sector-entry angular speed gives only 369/450 temperatures and is the wrong epoch. |

The first native force is approximately
`(-6.19e-16, 123.6005430458842, 20.175242014260384) N` and torque
`(-5.800121486150153, 4.019184803045835e-08,
0.00011148462980857349) Nm`. The conditional source replay reproduces
each component bitwise. The source force and moment also match the post-gas
ring inputs bitwise. This closes the **bounded first-step** producer and
contact arithmetic for the flat two-triangle tTool case. It does not yet
produce the next ring pose/motion, collision persistence or force from an
independent multistep state, and it does not validate the nonempty 7×7 grid
branch. The force-leave terrain descriptor is a post-boundary observation;
its static nature is plausible but not proven by a force-entry packet.

Wear is enabled, yet the two linked runtime steps have no changed tread
thickness, history `+f0`, or wear grip `+f8` fields. The earlier isolated
R1 wear-step-5 fixture has a genuine `3.0946078424081984e-09 m`
removal with exact bounded source arithmetic, but lacks this producer/ring
trajectory. A linked positive-abrasion run must retain the contact/terrain
entry values, first wear output and the next step's friction force to test
wear feedback causally.

Reproduce the verified reports:

`compose_r1_linked_runtime.py` now passes the generated collision pool and
active list into the force replay. It packs the source force's thermal
outputs, passes the complete pool/left/right input regions directly into
the sector replay, and passes that sector's calculated gas temperature into
the gas replay. The retained report is
`tyres/output/reconstruction/r1-linked-runtime-composed-direct-20261205-run3.json`:
7,776 thermal-grid fields, 450 sector temperatures and four gas fields match;
the force/torque input to the following ring phase also matches bitwise.
Other sector motion/control and incoming gas-state fields remain captured
boundary inputs, so this is not yet a complete independent timestep.

The root review applied a deliberate +1 K input perturbation to one selected
surface cell and, separately, to the incoming gas temperature. Five sector
temperature outputs then changed; only one of four gas fields remained equal
to the unperturbed native target, with pressure changing by about 811 Pa.
`r1-linked-runtime-input-flow-root-review-20261205.json` records this positive
control: the explicit upstream inputs affect the downstream computation.

```powershell
python tyres/tools/audit_r1_source_initial_thermal_gas.py tyres/output/reconstruction/r1-linked-runtime-20261205-run3/thermal --out tyres/output/reconstruction/NEW-r1-seed.json
python tyres/tools/compare_r1_linked_runtime.py tyres/output/reconstruction/r1-linked-runtime-20261205-run3 --out tyres/output/reconstruction/NEW-r1-chain.json
python tyres/tools/compare_r1_lazy_friction_cache.py tyres/output/reconstruction/r1-linked-runtime-20261205-run3 --out tyres/output/reconstruction/NEW-r1-cache.json
python tyres/tools/compare_r1_linked_force_cache_source.py tyres/output/reconstruction/r1-linked-runtime-20261205-run3 --out tyres/output/reconstruction/NEW-r1-force.json
python tyres/tools/compose_r1_linked_runtime.py tyres/output/reconstruction/r1-linked-runtime-20261205-run3 --out tyres/output/reconstruction/NEW-r1-composed.json
python tyres/tools/compose_r1_linked_runtime.py tyres/output/reconstruction/r1-linked-runtime-20261205-run3 --out tyres/output/reconstruction/NEW-r1-composed.json
```

Local sources: retained `0x140989870.c` at lines 406 and 609–661; the
captured Run3 raw packets; modules in `tyres/reconstruction/`. No external
source used.

Root independently checked the dispatcher and the initial thermal/gas audit
against Run3. Its review output is
`tyres/output/reconstruction/r1-source-initial-thermal-gas-root-review-20261205.json`.
