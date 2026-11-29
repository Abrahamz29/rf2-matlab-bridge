# Twenty positive collision candidates, zero projected bristle depth

2026-11-29; input `r1-native-linked-contact-topology-leave-20261129`.
Offline executable diagnostic: `tyres/tools/diagnose_linked_contact_gates.py`.
Report: `tyres/output/reconstruction/r1-linked-contact-gates-20261129.json`.

The diagnostic validates base raw hashes and the contacts-enter topology hash,
then uses exact phase orientation/center and each captured descriptor's plane,
normal, cell, remaining thickness and packed states. Existing geometry module
computes all three sample depths. For all20 records, all three are negative:
the overall range is approximately -10.403mm to -6.169mm, while c0 collision
candidate depths are positive. Every packed state is zero.

Retained989870 ASM98a8c4..98a8dd computes depth, counts strict-positive results;
98a8e9 compares packed67 to zero,98a8ef tests the count, and98a8f2 jumps to
98d1a9 when both are zero. This is before terrain-cache selection98a8f8 onward
and before the bristle loops. Thus the first geometric whole-contact bypass
explains unchanged descriptors and force accumulators without requiring a
material flag or friction/load threshold. c0 is not this geometric depth.

Qualification: the linked raw range does not contain current profile1020..10ec
or material68. The diagnostic uses idle-before52values and original material
thicknesses (available for all seven materials) and host sin/cos. It therefore
establishes a reproducible **conditional** gate diagnosis, not a measured native
intermediate equality. The negative margins are millimeters, but no unmeasured
profile change is silently assumed zero. To close the epoch gap, capture208bytes
of current52floats and seven material68doubles at contacts enter, or reconstruct
that exact query and independently verify its native output. No live capture,
target alteration, model fit or historical raw modification was performed.

Prepared follow-up: contacts-enter topology now includes exact208bytes at
runtime1020 and the material-array pointer1248 plus seven doubles at
materials+(materialIndex+1)*1cf8+68. The +1 skips the first sidewall material,
matching the established contact snapshot schema. Material pointer alignment,
user-address bounds and revalidation are enforced; decoder rejects nonfinite
profile/thickness and negative original thickness. These272additional bytes
are covered by the same raw SHA and150KB ceiling. New captures require these
inputs; historical captures remain readable with an explicit idle-epoch caveat.
The diagnostic automatically selects current inputs when present. Twelve
targeted host/topology tests pass, including exact schema, hash sensitivity,
invalid thickness and wrong-epoch rejection. No live run performed.

## Same-epoch confirmation

The parent subsequently restarted tTool, loaded the same R1 source, set and
read back Realtime Deflection=0.03000 m, and captured one more bounded
single-step under `r1-native-linked-contact-gate-epoch-restart-20261129`.
Runtime52 and all seven material thicknesses came from **contacts enter in
that same invocation**. The offline diagnostic again finds 20/20 contacts
at the whole-contact bypass, with all three projected depths per contact
negative (overall -10.433225288063286 to -6.168818035147294 mm).
The entry and exit descriptors remain unchanged. See the compact
[same-epoch provenance](r1-native-contact-gate-current-epoch.json).
This supports the branch explanation for this captured state; native stack
depth intermediates and bitwise equivalence of host trigonometry remain open.
