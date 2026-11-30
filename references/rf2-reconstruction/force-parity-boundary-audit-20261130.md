# Force parity boundaries: structural QSA versus runtime contact

Audited 2026-11-30 from retained local code, native comparisons, and the
source notes linked below. No live process, new binary analysis, or external
source was used. "Exact" here means binary-word parity at a named boundary
with explicitly named inputs; it does not imply physical agreement with a
measured tyre.

## Two different force questions

**Structural QSA.** `qsa_force_assembly.py` builds internal node forces during
the pressure/temperature/rotation and Patch solves. At the *first* R1 Fy
force call, TGM-built cell inputs, rotation refresh, post-bulk force and final
force now match the same native call, including all 86,940 final force
components. The corrected polar-normal summation order was necessary. This
does not prove subsequent integration, convergence or every lookup record
([first Fy bulk parity](r1-fy-first-step-bulk-norm-order-20261130.md)).
The Sport225 first Patch force call likewise matches all 35,868 components
at native entry, but has no active plane contact
([first Patch force](sport225-patch-first-force-parity-20261130.md)). At the
later positive-contact call, the tail is exact only when native post-bulk
forces are supplied; source-updated cell history and earlier trajectory are
still needed ([step 538 bulk history](sport225-step538-bulk-history-audit-20261130.md)).
The QSA gap is therefore the **continuing nonlinear state trajectory and
completion** (and, downstream, all serialized structural/Patch records), not
an unknown algebraic meaning of the final 6×6 compliance matrix. The native
matrix inversion already reproduces its twelve stored lookup fields exactly
([QSA audit](matrix-force-completion-audit-20261130.md)).

**Runtime road force.** `runtime_force_phase.py` can replay final force and
moment for captured prepared contacts. The 40-contact R1 phase also accepts a
TGM-built Runtime52 lookup with 52/52 float32 parity and retains exact force
and moment ([Runtime52 overlay](r1-source-runtime52-force-overlay-20261130.md)).
Its contact list, terrain and evolving heat/wear/history entered as native
state. This is a prepared-input force law test, not a force trajectory
generated from a TGM and declared road/motion inputs.

## Earliest currently unsupported runtime transition

For the observed stock R1 load, TGM-derived initial segments match all
3,024 endpoint doubles and the resulting BVH matches all 495 nodes, 504
reordered segments and both 504-entry inverse maps bytewise
([initial segments](r1-initial-segments-source-parity-20261130.md),
[initial BVH](initial-bvh-builder-native-parity-20261130.md)). Thus the old
"initial BVH is the first gap" statement in the dated
[`runtime-first-unclosed-boundary`](runtime-first-unclosed-boundary-20261130.md)
audit has been superseded by its own follow-up section.

On a force-bearing step, the first unproved **same-call** path is the transition
from incoming runtime state through `9ac770` to the `98f150` collision-entry
body. Its lookup/inertia arithmetic matched one linked native packet, but the
old cache, pressure and temperature came from an idle snapshot; no complete
same-call source-to-collision capture has yet validated those inputs and the
prepared frame together
([precontact inertia](r1-9ac770-precontact-inertia-source-parity-20261130.md),
[prepared combined recorder](r1-precontact-terrain-combined-recorder-20261130.md)).
If that collision-entry body is supplied, the next missing producer is the
ordered *same-call* collision chain: 49 grid points, `aac590` terrain sampling,
the post-`aac590` material height correction, updated 504-segment BVH and six
binary32 row queries, triangle/segment candidate order, admission and active
contact persistence ([grid chain](r1-grid-candidate-chain-audit-20261130.md),
[height correction](r1-post-aac590-height-correction-gate-20261130.md)).
The new row-broadphase helper consumes a post-correction grid and updated
tree; its synthetic tests do not close that chain. The `14008f5b0` height
helper and global material table remain unobserved at the needed boundary.

## Smallest discriminating measurement

Use one R1 invocation from `9ac770` entry to `98f150` return, bound to the
same runtime pointer, thread, frame and TGM/executable hashes. The prepared
`capture_r1_precontact_terrain.py` already brackets `9ac770`, `aac590`, the
post-height-correction 49-grid packet at `990765` and the collision return.
Extend it by both `14008f5b0` return lanes and global material table fields,
all six binary32 `aaac90` query/result lists, updated tree/maps and the
ordered candidate/admission/active-list boundaries. Select a frame with at
least one nonempty row query; an all-null broadphase cannot validate that
branch. Compare each producer boundary before replaying contact force, then
carry source-generated contacts across a second step without replacing them
with native intermediate state. This is the first test that could make a
scenario-to-force claim for this path.

The TGM by itself cannot specify a unique road force: terrain geometry,
relative motion, initial pressure/temperature and persistent contact state
are separate scenario inputs. Independent physical force/moment data are a
separate validation gate ([completion audit](matrix-force-completion-audit-20261130.md)).
