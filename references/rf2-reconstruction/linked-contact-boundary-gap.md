# First remaining connected contact-input gap

2026-11-29. Existing linked-replay capture before.json reports active_count=0
and contacts=[]. The fourteen barrier byte ranges exclude runtime700/708 and
d68/d70; collision-leave and contact-entry active counts therefore cannot be
derived from these raw bytes. Unchanged force accumulators are not evidence
that no contact existed. Earlier exact54-contact replay belongs to a different
invocation. This is the first measurable gap in connecting collision/sector
outputs to nonempty contact forces in the new same-invocation recording.

Minimal optional preparation is `--contact-topology` on the existing gated
linked runner. It captures collision leave, every sector leave and contacts
enter in the same invocation/thread. Source offsets from retained98f150 and
989870 are pool count700/pointer708, active countd68/pointerd70, poolstride108hex,
signed inverse active index60, packed states67. Only active descriptors are
read, not the whole allocation. The fixed source layout requires504 pool
records, active<=504, unique pointers aligned to record boundaries, and inverse
indices equal their positions. Empty lists capture only four named headers.
An active descriptor contains the already documented264bytes of thermal,
history, anchors and candidate geometry. Total budget150KB per boundary.

`capture_linked_contact_topology.js` wraps the existing phase observer;
`rf2_linked_contact_topology.py` independently verifies membership/identities
and produces active order, descriptor hashes and selected scalar diagnostics.
Raw files and metadata remain atomically stored; manifest binds their hashes.
The runner reuses exact EXE/TGM/profile gates and checks boundary sequence.
No live run occurred. Four mock tests cover empty/nonempty lists, duplicate
membership and thread rejection.

This is sufficient to observe changes in active order, thermal/history state
between the three phases. It does not yet supply terrain-cache/material inputs
required for full force replay; the existing force-phase capture schema remains
the reference for that subsequent bounded extension. A genuinely loaded native
step must be selected by the parent/UI before claiming connected contact-force
coverage.
