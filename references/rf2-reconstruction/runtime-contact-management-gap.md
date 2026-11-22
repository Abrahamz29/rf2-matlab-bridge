# Remaining contact-management branches

Audit2026-11-22 against local ModMode `0x140989870.c/.asm` and `r1-two-bristle-wear-cp-comparison.json`. Among29 partial contact replays:13 stop at the whole-contact gate,10 at a negative new-bristle load,6 at nonpositive effective load of an established bristle. This is a classification of the earliest stopping branch per contact, not an exhaustive count of both bristles.

Two cases already have executable control-flow evidence:

- C around604: packed byte67==0 and all three geometric depths<=0 skips the whole contact. Its bristle/thermal state is unchanged by989870. This is an exact no-op, not an unknown force model.
- C around950: state0 and normalLoad<0 bypasses the friction/history/thermal/force block and advances to the other bristle. It retains that bristle's state/anchor/history; patch/normal diagnostic increments have already occurred. Stopping the whole two-bristle replay here is overly conservative and prevents replay of the other admitted bristle.

Concrete next implementation: represent these as proven no-op outcomes in a separate contact-management helper; let the ordered two-bristle wrapper continue after negative new-bristle load and return unchanged state for the whole-contact gate. Do not invent thermal increments for a bypassed block.

The established nonpositive-load branch (C1144..1188) sets the current two-bit state to0. If both bristle states are then0, active index is nonnegative and two normal separation velocities are positive, it decrements runtime d68, swaps the last active contact pointer into the removed slot, updates the swapped contact's signed active index, sets the removed index to-1 and decrements the loop index so the swapped entry is processed. Exact velocity operand mapping and arithmetic grouping are under ASM review; pool-list mutation must be modeled separately from a local bristle state result. The branch still reaches later history storage/diagnostics, so it is not equivalent to the new-negative bypass.

Subsequent implementation closes the two proven no-op branches and established state clearing. ASM98cbb6..cd7a confirms nonpositive effective load bypasses world force/torque accumulation; uncertain scratch tangent registers are not represented as physical force. The tail still stores float32 microhistory and runs the thermal postphase. The local state result therefore reports zero **accumulation**, unchanged anchor/velocity history and cleared state0.

`runtime_contact_removal.py` implements the independent strict-separation predicate using unprojected relative geometry samples0 and2, and the native swap-removal/list-index semantics. Final active-list correspondence remains open: two predicted transient removals remain present in the idle postcapture, so this is not presented as an observed final topology match.

The same positive-wear pair now reproduces104 bristles across52 retained contacts, all anchors/histories,260 temperatures, thickness, reciprocal/transfer coefficients, timers and grip exactly. Native-tested paths include22 whole-contact no-ops,30 negative-new-bristle no-ops and5 established state clears. Four precontacts lacking a resolved retained post association remain excluded. See `r1-native-contact-management-comparison.json`;13 focused tests cover branch continuations, preserved no-op thermal state, separation strictness and swap-removal indexing.
