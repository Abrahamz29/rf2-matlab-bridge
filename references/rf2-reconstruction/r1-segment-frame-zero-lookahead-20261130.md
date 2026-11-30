# R1 collision-frame lookahead is zero on the normal tTool step path

Verified 2026-11-30 against the retained Ghidra ASM and live, read-only
memory of exact-source ModMode PID 55912. The installed executable SHA-256
is `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the retained analysis PE SHA-256 is
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
The executable file's code is packed; the live process bytes, not file-offset
bytes, were compared to the retained analysis. The exact live bytes at RVAs
`7dcf16`, `7dcf90`, `7dcfeb`, `9acbb0`, `9acbd2`, and `98f493` all match the
retained image; the live binary64 at RVA `100c0e8` is `-1.0`.

The selected path is `7dc350 → 9ac770 → 98f150 → ab3790`:

1. `7dcf16` loads constant `-1.0` into nonvolatile XMM6. At `7dcf97`, the
   caller copies XMM6 into XMM3 and calls `9ac770` at `7dcfeb` without changing
   XMM6. Thus `9ac770` receives `param_4 = -1.0`. Its XMM1 `param_2` is the
   positive sample interval, `1 / sample_rate` in the normal single-step mode.
2. `9acbb0..9acbd6` passes `max(param_2, param_4)` as XMM2 to `98f150`, while
   XMM1 remains `param_2`. Since `param_4 = -1.0` and the interval is positive,
   both arguments equal `param_2`.
3. `98f493` subtracts XMM7 (its incoming XMM1) from XMM6 (its incoming XMM2)
   before calling `ab3790` at `98f4a1`. The duration is therefore exactly
   `param_2 - param_2 = +0.0 s` on this path.

The same-invocation capture at
`tyres/output/reconstruction/r1-segment-frame-20261130-55912/` measured that
zero duration and matched 35/35 source replay fields. A second 120-second
positive-duration scan after one more UI single step found no selected positive
call, which is consistent with the static path but not needed to prove the
arithmetic. That timeout did not preserve counts of skipped zero calls.

`ab3790` itself is **not** a zero-duration-only function. The earlier
`r1-native-ring-frame-20261123/` capture, from a different direct runtime
integration invocation, measured `dt=0.0004166666666666667 s` and matched
41/41 compared scalars (`r1-native-ring-frame-comparison.json`). It cannot be
spliced into the `98f150` copied body from another process, but it covers the
helper's nonzero-duration arithmetic.

Consequence: another normal tTool single-step capture cannot provide positive
lookahead at `98f150→ab3790`. For TGM-to-runtime segment reconstruction, the
missing work is generating `9ac770`'s prepared rigid body and frame from
upstream state, then terrain candidates and contact updates. The captured
zero-lookahead body is a valid oracle for the normal path. Alternate callers
or changed execution modes would require a separate callsite and argument
audit; this note does not claim a universal zero-duration contract.
