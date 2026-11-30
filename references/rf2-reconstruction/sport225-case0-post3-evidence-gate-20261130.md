# Sport225 structural Case 0 after counter 3: available evidence gate

Reviewed 2026-11-30 from the retained local `0x1409a3cd0.c` listing,
`tyres/reconstruction/qsa_axisymmetric.py`, `qsa_relaxation.py`, and the
validated combined capture
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568`.
No new native process or binary inspection was used.

The `case0_counter3_exit` and scheduled packets are structural `test_id=0`.
The similarly named `counter32_exit` packet in that folder is **Patch
`test_id=5`**, not structural Case 0; it cannot constrain the Case-0 drift at
counter 32. The structural return packet `early-0` is at step 19,999. Thus
the existing native observations for this Case 0 jump from counter 3 to its
step-20,000 return. The independently TGM-built source is bitwise exact at
counter 3 and numerically converges in the same return block, but its active
end-state position and force fields are not bitwise exact
(`sport225-case0-entry-recompute-parity-20261130.md`,
`sport225-case0-completed-native-comparison-20261130.md`).

The retained `9a3cd0` source shows cell rotations refresh only when
`(step_counter & 31) == 0`; the next refresh after counter 0 is counter 32.
The adaptive controller samples every four integrations, and the counter-3
sample is already bitwise exact. Case 0 has fixed pressure, no selected load,
zero patch force and a plane offset of `-2 m` at the captured early boundary.
These facts make counters 4–7 particularly discriminating: a mismatch at 4
would precede the next rotation refresh and adaptive sample; a first mismatch
at 7 could involve the next sample; a first mismatch at 32 could involve
rotation refresh. They do not prove which operation causes the later drift.

The prepared read-only `capture_rf2_sport_case0_midpoints.py` selects
counters 3, 4, 5, 7, 15–17, 31–33 and 63–65 in **one fresh native
invocation**. It is the minimal existing oracle that can distinguish these
intervals without substituting an unrelated Patch packet. If counter 4 is
the first mismatch, capture that same call's pre/post bulk force, force exit,
integration exit and scheduler entry before changing source arithmetic.
No source correction is justified by the present post-counter-3 evidence.
