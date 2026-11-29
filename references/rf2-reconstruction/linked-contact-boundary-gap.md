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

## Seventeen-contact follow-up and fourth boundary

Live capture `r1-native-linked-contact-topology-20261129` now contains17active
records with positive collision candidate depths at collision leave, sector
leave and contacts enter. The same ordered pool IDs and descriptor hashes
persist through those three boundaries, and all packed bristle states are0.
This establishes nonempty collision output but not established contact forces:
candidate_depth_c0 is a collision candidate, whereas989870 separately computes
per-bristle projected depth and admission. Packed0 may remain unchanged on
those no-op branches. No change in persistent force fields cannot distinguish
them from activation followed by cancellation or list removal.

The opt-in recorder now additionally captures **contacts leave**, with identical
pool bounds, unique membership and inverse active-index validation. The bridge
requires both contacts entry and leave before accepting completion. Comparing
ordered IDs distinguishes removal/swap effects; retained descriptor hashes and
packed states distinguish activation/history/thermal changes. A record removed
from the active list is identified by its absence; its post-removal descriptor
is intentionally not read by this minimal active-only recorder.

The three-boundary historical capture cannot answer these post-contact questions
retroactively. Nine capture/decoder tests pass, including new leave-boundary
acceptance, and both modified JS files pass syntax checks. No new attachment
or mutation of historical raw files occurred during this extension.

The second live capture with contact leave observed 20 positive candidate-depth
records both entering and leaving Contacts, with identical active order and
descriptor hashes, packed states zero, and no named force change. An offline
geometry diagnostic using exact contacts-entry ring orientation, center and
descriptors calculates all three per-contact projected depths as negative for
all 20 records (range -0.010402991741744472 to -0.0061692843425451005 m).
The native branch at 98a8e9..98a8f2 skips the contact when its packed states
are zero and none of those projected depths is positive. This is a conditional
explanation of the observed no-op: the profile52 and material thickness inputs
used by the diagnostic came from the idle before snapshot, not the force-entry
epoch. Their current values must be captured before claiming an exact gate
replay. Diagnostic code: `tyres/tools/diagnose_linked_contact_gates.py`.

A fresh R1 invocation after tTool restart captured Runtime52 and all seven
material thicknesses directly at contacts entry. The same diagnostic finds
20/20 contacts at the first whole-contact no-op condition, with all projected
depths between -0.010433225288063286 and -0.006168818035147294 m. The
observed contact entry/exit descriptors are identical. This removes the stale
profile/material-epoch caveat for this invocation; native stack depth
intermediates themselves were not captured, and host trigonometric rounding
has not been proved bitwise identical. Compact provenance:
[current-epoch gate](r1-native-contact-gate-current-epoch.json).
