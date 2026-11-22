# Initial collision-list pruning

Source: loaded Mod Mode98f150, C and ASM retained under
`tyres/output/reconstruction/modmode-runtime/`; inspected2026-11-23.
ASM evidence `ev_8fb25525b9c53e41889712b09f4c5d2ba42df938e356044a33fdd46b2c4f409f`,
exported in evidence-checkpoint-227.json. Exact prefix98f409..98f47d precedes
the rigid-body copy0b1560 and predicted-pose driftab3790.

The prefix visits the complete active pointer list. If previous candidate depth
contact+c0 is nonpositive, it decrements count, swaps the last pointer into the
current slot, updates that contact's signed index, sets the removed index to-1,
and visits the replacement without incrementing. Positive depths instead receive
the exact binary64 bit pattern `c7efffffe0000000` before advancing. Packed bristle
state is not a condition of this pruning stage. The implementation admits finite
depths only; unordered COMISD/NaN behavior is not claimed.

`runtime_collision_prune.py` reconstructs this stage with explicit index and
depth writes and an ordered trace. Four tests cover swap revisiting, removing
the final entry, signed zero, sentinel identity and invalid inputs. This is not
the later989870 bristle-state removal predicate.

Native measurement hooked98f150 entry and98f47f in one source/profile-gated
SingleTimestep, matching the runtime pointer and thread. All52 incoming contacts
survived in this sample. Active order, indices and all52 depth resets matched
exactly. Therefore the removal branch is analytically checked but not exercised
by this native pair. Full pool bytes are retained for bounded offline decoding;
only entry-active depths are compared. Both hooks and the Frida session detached
successfully before the capture process returned exit0.

Reproduction: `python tyres/tools/capture_collision_prune.py PID SOURCE.tgm
--out NEW_DIRECTORY --timeout 60`, followed by one authorized SingleTimestep.
The tool performs the existing executable/profile/idle gates before attaching;
the interceptor changes code/timing but does not invoke target functions or
write physics fields. Raw hashes and result are recorded in
`r1-native-collision-prune-comparison.json`. Candidate generation, terrain
intersection, new-contact admission and refresh after98f47f remain open.
