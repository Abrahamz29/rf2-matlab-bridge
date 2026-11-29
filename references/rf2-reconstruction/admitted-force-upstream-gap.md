# Remaining native collision inputs before exact force replay

2026-11-29; `r1-native-admitted-linked-force-20261129` contains40active contacts
at collision leave, contacts enter and contacts leave. No sector call occurs
in this invocation. The full-force adapter regenerates proven material,
pressure, thermal and wear constants from TGM but overlays actual onEnter
contact descriptors and terrain/cache state. Thus exact force replay does not
establish independent production of active contact geometry or primitive IDs.
The idle-before list had42records; collision removes pools140and146 without
adding new IDs. Collision-leave descriptors and order equal contacts-enter
exactly. Contacts changes the same six admitted pools123,130,129,122,121,128.
Consequently this particular invocation tests pruning and retained contact
refresh, not creation of a new material/contact assignment.

The next concrete boundary is the98f150 terrain candidate pipeline:

1. aaac90 supplies ordered segment indices from the runtime df8 segment array.
2. Native code assigns them to six Z-row buckets.
3. Each row's two terrain triangles are intersected with oriented segments;
   existing `runtime_collision_candidate_producer` covers prepared intersections.
4. e08 maps segment IDs to pool IDs; native primitive choice calls aac390.
5. A separate aab010 producer supplies late triangle candidates consumed by
   the already reconstructed admission reducer.

Step2 is now implemented exactly in `runtime_collision_buckets.py`, supported
by retained98f150 ASM990990..990a60. Segment records are six doubles (start/end
xyz), stride30hex. For each incoming segment, lower bucket is truncation of
max(0,(minZ-rowOriginZ)*inverseSpacing); upper is min(trunc((maxZ-origin)*inverse),5).
Both ends are included; preserve incoming order. CVTTSD2SI truncates toward
zero, not floor: an upper value-.2 selects bucket0, a subtle boundary behavior
that a conventional floor-based grid implementation would change.

Four analytic tests check native order, inclusive integer boundaries, negative
fraction truncation, reversed segments, clipping and explicit overflow rejection.
This deterministic stage has no native numerical comparison yet. It intentionally
accepts prepared broadphase indices and does not pretend to reconstruct aaac90.

Smallest next independent oracle: capture the bounded aaac90 output indices,
their referenced df8 six-double segments, row origin and inverseSpacing728
before bucket assignment, then the six bucket results. No need to recapture
materials or the whole heap. That requires a reviewed new capture point or
retained helper export; the current full-force capture includes pointer headers
but not df8 allocation or aaac90 temporary outputs. Reopening static analysis
for aaac90/aac590/aac390/aab010 would remove more source-side uncertainty.
No live attachment, capture-runner edit, QSA change or commit occurred here.
