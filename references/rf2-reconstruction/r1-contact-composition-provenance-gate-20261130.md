# R1 contact composition: same-call provenance gate

Audited 2026-11-30 from the retained local modules
`tyres/reconstruction/runtime_grid_row_broadphase.py`,
`runtime_terrain_grid_selector.py`, `runtime_collision_candidate_producer.py`,
`runtime_collision_prune.py`, `runtime_collision_admission.py` and
`runtime_active_contacts.py`, and the local packet directories named below.
No live process or new binary inspection was used.

The source translations cover several consecutive operations, but their
inputs cannot yet be joined into a verified **one-call contact producer**.
`query_grid_rows` requires 49 positions *after* material height correction,
the updated 504-segment BVH, 504 same-call segment records and inverse
spacing. The grid-cell and candidate functions additionally require all 49
surface pointers, the `e08` segment-to-pool map, the ordered primitive
metrics/pointers and the previous active pool state. Admission must receive
the complete event order from both the six-row grid branch and the later
`aab010` triangle branch before its output can seed `replay_active_contacts`.

The prepared `capture_r1_precontact_terrain.py` captures the 49-position and
pointer arrays immediately after `aac590` at `9906bd`. That is **before** the
49 material height corrections at `9906f0..990765`; it does not yet capture
the six `aaac90` query results or the updated tree and `e08` map from that
same collision call. The existing `r1-native-full-bvh-20261129` packet
contains a different BVH/segment pool; combining it with the prepared
terrain packet would create a fictitious invocation. The retained
`r1-native-collision-buckets-diagnostic-20261129/failure.json` records six
identity-matched but **empty** `aaac90` results, and contains no nonempty
grid-branch candidate event stream. The separate collision-prune and
triangle-admission packets establish their own bounded stages, not the
missing same-call join. These facts preclude a meaningful real-fixture test
of the complete grid-to-contact composition today.

The smallest next oracle is one linked `98f150` call with the post-height
49-point/pointer grid at `990765`, the updated tree/segments and `e08` map,
all six binary32 row query boxes and ordered results, the ordered two-triangle
grid events (including primitive selection and pool IDs), the later triangle
events, and the collision-leave active pool. Capture a call with at least one
nonempty row result. Bind every packet to the same runtime pointer, thread,
frame, executable/TGM hashes and allocation identities. Then test each
producer boundary before composing the complete list and carrying it to the
next step without native state substitution. See
`r1-grid-candidate-chain-audit-20261130.md` and
`r1-precontact-terrain-combined-recorder-20261130.md` for the source order and
prepared first portion of that capture.
