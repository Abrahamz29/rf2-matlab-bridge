# R1 source caller preparation and four-step ring carryover

Checked 2026-12-05 against
`tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1`.
Pinned source identities and scene readbacks are recorded in
`r1-source-force-ring-composition-20261205.md`.

`runtime_caller_prepare.py` extracts the enabled `9ac770` prefix arithmetic
previously exercised by `compare_r1_precontact_samecall.py`. A TGM-derived
52-float lookup first changes principal inertia while retaining momentum.
The eight sector inertia contributions are then replaced, retaining the
resulting angular velocity and recomputing momentum. Ring mass is obtained
by sequentially subtracting the eight sector masses from the base ring mass.
Position, orientation and velocity do not drift in this prefix. Enabled
force and torque accumulators are reset before collision.

`compare_r1_linked_precontact.py` reproduces all 208 Runtime52 floats and
all 184 checked prefix scalars across the four runtime steps, bitwise.
Its complete runtime-entry packets remove the earlier dependency on an idle
cached-inertia snapshot. The input lookup uses incoming angular speed;
collision-entry angular speed is already changed by inertia preparation.
Report: `tyres/output/reconstruction/r1-linked-precontact-source-20261205-run1.json`.

The next-segment and collision tools accept the generated prefix state and
lookup profile. All 12,096 segment doubles match across four steps. Source
BVH refit, ordered triangle candidates, contact pruning and admission match
all 133,056 pool bytes and the complete active list at each step. The two
flat scene triangles, initial tree topology and index maps remain explicit
same-run prepared inputs. Each isolated collision comparison initially used
its captured prior contact pool; this fact is not hidden by exact outputs.

`compose_r1_linked_runtime.py` now passes the generated prefix state and
profile into segment/BVH/collision production for the first step, then
passes that produced pool through source cache/force, coupling and ring
integration. Source Runtime52 fields 12–23 feed the coupling coefficients
directly. Its thermal branch still passes generated heat into sector and gas.
Report:
`tyres/output/reconstruction/r1-linked-first-source-prefix-collision-force-ring-20261205-run1.json`.

`compose_r1_linked_ring_steps.py` additionally passes each generated frame
state into the next source prefix. All four steps retain bitwise identity:
46 prefix scalars, 56 observed coupling scalars, 41 frame scalars and 52
lookup floats per step. The contact forces consumed by the ring are actual
source force results. Their later dynamic contact entries still come from
native packets; hub inputs, sector records and prepared spring/damper values
also remain explicit captured inputs. The report therefore declares
`source_only=false` rather than claiming an independent four-step tyre scene:
`tyres/output/reconstruction/r1-linked-four-source-ring-steps-20261205-run1.json`.

Remaining work is to carry the complete source contact pool through force,
thermal sectors and subsequent collision, and replace the remaining prepared
initialization inputs. Evidence uses retained local disassembly, the pinned
TGM, same-run native packets and existing source primitives; no new external
source was used.
