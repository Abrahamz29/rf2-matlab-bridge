# Sport225 Case 5: adaptive history narrows divergence to step 107

Date: 2026-11-30. This read-only audit uses the retained PID-28844 native
counter-112 packet, the earlier source comparison, and the source replay with
native plane offset and scheduler epoch. It does not attach to tTool or inspect
a new binary. Run `python -B tyres/tools/audit_sport_case5_history_bound.py`.

The native scheduled step-112 global counter is `121913`, one past a
multiple-of-four sample. The reconstructed `adaptive_update` shifts
`previous_mean` into `previous_previous_mean` at each sample. The most recent
samples were steps 99, 103, 107 and 111; therefore the step-112
`previous_previous_mean` is the **step-107 mean force**, not a step-112
measurement. Its native value is `16.797676533260958 N`, while the source
replay stored `16.79738621535762 N`. The step-97 anchor's same history
field is bit-identical. The normalized-control replay preserves exact node
vectors at 97, matches native offset and absolute global counter at 97/112,
but still diverges at 112. Its source steps 33–112 have no plane contact,
Patch-force change or width update, and shifting the counter by −1000 keeps
the sampling phase. These checks support applying the retained source
step-107 mean comparison to the normalized replay.

The first divergent **sampled adaptive force mean** is thus bounded to
**steps 99–107** under the source replay and scheduler assumptions. An
underlying force or reduction difference may begin as early as step 98. This
improves the older 98–111 endpoint bound for that scalar history. It does not
locate the first different operation: a mean discrepancy can originate from
earlier node or force differences or from the reduction itself, and no native
step-98–107 state packet is retained. The first differing integrated position
may occur later. The prepared recorder's 103
and 107 phases remain informative; its 111/112 phases are useful continuity
checks. A same-step force/bulk input/output capture is still required once
the first differing state is found.

The audit pins native manifest SHA-256
`7fd90f4cecc54208a4a17f9c59d0d3ff9aed26fd20c816d0ad6528a26b4f6e0a`
and the original comparison SHA-256
`0ef3665d68643f5834216cb6a18d9edf1b93606f39918a52c3e96e820535747a`,
and normalized replay SHA-256
`f8fb1ee2a6ee5c9cf2210d75ec85cd8f12d03c80124e2a7ea977a6a912821202`.
