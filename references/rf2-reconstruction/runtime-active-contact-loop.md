# Prepared active contact loop

`runtime_active_contacts.replay_active_contacts` executes a complete prepared list using the two-bristle callback. Each receives its current active index. Removal swaps the last pointer into that slot; the next iteration visits that swapped contact. Both bristles and thermal tails still execute after j0 removal. Explicit incoming force e20/e28/e30 and torque f38/f40/f48 are required; partial contact outputs reject the aggregate.

## Exact-boundary validation2026-11-23

The scoped989870 hook validates54 contacts, their complete active list and indices, all force/torque components, packed states, anchors, tangent/microhistory, temperatures, thickness, transfer coefficients, timers and wear-grip exactly. See r1-native-force-phase-comparison.json and its full v4 report hash.

The original false removal of pool10 was a scratch-state interpretation bug, not a collision epoch discrepancy. ASM98b14c assigns only the current bristle local; j0 removal at98cbd1 reads the preceding processed contact's j1 slot before current j1 is loaded. Previous pool493 j1=1 prevents removal although pool10 packed j1=0. The reconstructed loop now carries this state, preserves it across whole-contact gates, and rejects unknown incoming scratch only if actually read. A targeted test distinguishes identical current packed states with different prior scratch.

`runtime_contact_torque_tail` forms auxiliary normal load times normal components first, then arm products using final anchor minus ring center; accumulates positive bristles in traversal order; and subtracts the normal torque projection on axisA. ASM98c084..0f0,98c72c..787,98cb4f..bac and98d32b establish arithmetic grouping. The underlying loop still exposes sums before this correction; the force-phase comparison applies it before comparing leave torque.

## Scope and capture

`runtime_force_phase` combines source-produced springs, adhesion, WLF, pressure and normal damping with complete bounded onEnter geometry/cache/runtime52 and thermal coefficients. Sector prephase has already run at this boundary and is not repeated. All entry records are compared, including removed ones preserved from the full raw pool. No retained-post subset is labelled a whole force sum.

Collision admission and fresh-record initialization in98f150 remain upstream. Reconstructing them independently requires pool allocation/index, primitive/cache/plane, geometry/material, packed states, anchors/history and thermal/wear initial state. Idle-before/after snapshots cannot provide unobserved initialization by copying final values backward. Subsequent988a30 coupling,9ac770 corrections/gravity and integration remain outside this validated function boundary.

Sources: retained local modmode-runtime/0x140989870.c/.asm and0x1409ac770.c/.asm, reviewed2026-11-23. Removal98cd64, bristle increment98d165 and loop98d188 confirm swap order and continued processing. Entry accumulator snapshots9899cf..a1a require explicit seeds. This is one real prepared-input invocation, not full tyre-model validation.

## Earlier isolated-contact reports

Earlier retained-contact reports preserve actual native measurements and their recorded state/force/thermal comparisons. Their isolated per-contact removal replay did not establish incoming prior-contact j1 scratch. Running those older standalone commands can now correctly reject a j0 removal read unless that input is supplied; the current contact's other packed bit is not a valid substitute. Full-list replay establishes carry from preceding entered contacts. The first unknown scratch is rejected only if read before j1 has written it; test_removal_uses_prior_contact_j1_scratch_not_current_packed_j1 verifies this guard.
