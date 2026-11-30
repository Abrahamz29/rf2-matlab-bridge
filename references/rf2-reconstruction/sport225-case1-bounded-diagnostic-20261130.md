# Sport225 Case 1: conditional bounded source run

Measured 2026-11-30 with the hash-bound
`tyres/tools/solve_sport_case1_bounded.py` from the independently completed
Sport225 Case-0 source checkpoint. This is a **diagnostic choice of two**
pre-integration force recomputes. The native Case-1 entry was not captured,
so the choice is not a native fact; see
`sport225-case1-entry-static-boundary-20261130.md`.

One 300-second bounded invocation reached local step **3,152**, global
adaptive counter **23,152**, and combined stored-force error
`2.3254809826546925 N`. The native completion threshold remains
`0.00019311250722447982 N`; no Case-1 completion or matrix row is claimed.
The ignored report is
`tyres/output/reconstruction/sport225-case1-diagnostic-two-recomputes-part1-20261130.json`
(SHA-256 `e32443c8906f04e511a2509f92f713e8b0f7755050047db05b5a95572dab32cd`).
Its checkpoint manifest SHA-256 is
`888fbc9b887175e421a817aa9a7e3e36fbb9068735d2e333efb3dd6de6846814`.
The process exited normally after writing both artifacts; the report states
`complete=false`.

The checkpoint can continue this exact conditional trajectory. Before using
its eventual result to judge native Case-1 behavior, a same-invocation native
Case-1 call-entry force/contact packet must fix the recompute count and
initial controls. The four-step pilot and the split/resume integrity check
are documented in `sport225-case1-resumable-source-20261130.md`.
