# Provisional Sport225 Case-1 counter-20 source run (2026-12-01)

`tyres/tools/solve_sport_case1_bounded.py` was run afresh from the existing
20,000-step source Case-0 checkpoint with Case-1 display counter initialized
to 20 and two force-only getter assemblies after each 1,000-step display
update. The bounded output is
`tyres/output/reconstruction/sport225-case1-counter20-getter5000-source-20261130-step2000.json`
and its matching `step2000.checkpoint/`. The source stopped at exactly 2,000
Case-1 steps (global scheduler counter 22,000). Its post-getter residual is
6.328773023228628 N and its damping is 0.9928950910985498.

This checkpoint has **no matched native step-2,000 reference**. The available
`sport225-case1-intermediate-display-20261130-run1` native capture completed
Case 0 after 18,000 integrations, while this source checkpoint and the older
native getter/midpoint captures completed Case 0 after 20,000. The native
intermediate residual of 6.226820059586711 N therefore cannot be used as a
parity verdict for this run. The native Case-1 display counter after a
20,000-step Case 0 must be measured before continuing this provisional branch.

All cited artifacts are local project outputs; no external source was used.
