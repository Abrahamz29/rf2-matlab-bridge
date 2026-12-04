# Sport225 Case 2: bounded source-only continuation

Observed 2026-12-04 from the pinned source entry
`tyres/output/reconstruction/sport225-case2-source-entry-20261201/` and its
scheduled first-step checkpoint
`tyres/output/reconstruction/sport225-case2-source-firststep-20261201/`.
The first-step comparison against one same-process native capture is recorded
separately in `sport225-case2-native-firststep-comparison-20261204.md`.

`tyres/tools/solve_sport_case2_bounded.py` reads and checks both predecessor
manifests, every first-step payload hash and the structural checkpoint. It
continues the source axisymmetric solve with the inherited adaptive scheduler,
fixed-pressure gas, Case-2 torque and contact magnitudes. Its companion
`tyres/tools/sport_case2_checkpoint.py` binds the output to the source files,
Python runtime, TGM, executable identity and both predecessor manifests.
The checkpoint carries node/bulk state, contact magnitudes, scheduler history,
step count, display counter and trend. Loading rejects changed provenance or
payload hashes.

The bounded 100-step run is
`tyres/output/reconstruction/sport225-case2-source-bounded-100-20261204.json`
with checkpoint in the same stem's `.checkpoint` directory. It reached global
scheduler counter **68,100**, residual **78.10203871006964 N**, threshold
**0.00019311250722447982 N**, and remains **incomplete**. The first-step
residual was **182.08096521710706 N**. No lookup cell or 6×6 matrix is
claimed from this partial trajectory.

A resumed run to local step **999**, immediately before the first assumed
Case-2 display/getter boundary, is retained as
`tyres/output/reconstruction/sport225-case2-source-bounded-999-20261204.json`
with a same-stem checkpoint. It reached global scheduler counter **68,999**
and residual **14.298914705376008 N**, still above the same threshold.
It resumes from the validated 100-step checkpoint; no Case-2 display/getter
policy is exercised in these 999 steps. There is no matched native Case-2
packet at step 999, so this is source-only trajectory evidence.

An independent direct eight-step run and a four-step run resumed to step eight
produced identical decompressed state bytes, identical control bytes and the
same final metric. The final script revision only added an explicit display
policy label; the 100-step checkpoint uses that revision. The source continuation
has **native parity only through the first scheduled Case-2 step**. Its
display update and two force getters at later 1000-step boundaries carry the
Case-1 policy as an unverified hypothesis until a matched native Case-2 packet
is captured. The 100-step result precedes that boundary.

Reproduce the bounded run from repository root with fresh output paths:

```powershell
python -B tyres/tools/solve_sport_case2_bounded.py --out tyres/output/reconstruction/case2-next.json --checkpoint-out tyres/output/reconstruction/case2-next.checkpoint --seconds 240 --max-steps 100
```

To continue, pass `--resume` with a verified checkpoint folder and a larger
absolute `--max-steps`. Sources: pinned local Sport225 TGM, source Case-2
entry/first-step checkpoints and local QSA implementation. No external source
was used.
