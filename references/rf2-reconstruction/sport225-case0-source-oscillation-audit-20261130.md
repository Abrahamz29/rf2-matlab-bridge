# Sport225 case 0: source residual through 12,000 steps

Local audit, 2026-11-30. Input is
`tyres/output/reconstruction/sport225-case0-bounded-source-20261130.json`
(the bounded offline source solver's 100-step samples and 1,000-step
completion checks). Native reference is
`sport225-structural-return-gate-20261130.md`. This audit did not run tTool or
change the solver or its checkpoint.

The source residual is `E = max ||F_i|| + mean ||F_i||`; completion requires
`E <= 0.00019311250722447982 N` at a 1,000-step boundary. The source falls
from `0.073347533 N` at step 5,000 to `0.002736033 N` at 9,000, then rises to
`0.014536796 N` at 9,700, falls to `0.003871901 N` at 10,600, rises to
`0.007366473 N` at 11,200, and falls again to `0.00397552244917132 N` at
12,000. Thus the late residual has at least two resolved excursions. Its
12,000-step value is still 20.59 times the completion threshold. Native case
0 returned after 20,000 steps with `E = 0.00014597656711589103 N`, below the
same threshold. The source and native trajectories cannot be equated merely
because their stopping test matches.

This is an oscillating, still evolving transient in the measured interval,
not evidence of a fixed error floor. The local minima at 9,000 and 10,600
rise rather than form a clean monotone convergence envelope, so this interval
also does not establish eventual convergence. Sampling every 100 steps does
not determine the exact period or rule out faster variation. `damping` remains
`0.9993500866748061` in the 8,100–12,000 samples; ramp stays 1 through
11,300, then drops near 0.75 during the 11,300–11,400 interval and recovers
by `+0.0002` per step to 0.8764 at 12,000. The controller's documented
stagnation cap can cause that drop; the report's 100-step cadence alone does
not locate the triggering four-step sample. There is no evidence here for a
manual damping or convergence-threshold change.

The most informative next native experiment remains a bounded before/after
force-assembly capture at the first case-0 `0b7280` call, as specified in
`sport225-case0-firststeps-native-parity-20261130.md`. That first step already
has different entry force scratch and independently different assembled force
(`Fx` node 0: source `+20.323985970003307 N`, native
`-102.03849480191118 N`). Locating the earliest force-phase divergence is
more useful for exact reconstruction than extending this unmatched source
trajectory or tuning its adaptive controls to make the residual pass.
