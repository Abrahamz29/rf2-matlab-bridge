# R1 Fy continuation decision after frame 128

2026-11-29. This is an offline continuation of the first R1 QSA operating
point, not an observed native tTool trajectory. The source TGM, scenario,
frame-127 checkpoint, SSE primitive, bulk helper and link/pressure helper
all matched the hashes stored in the checkpoint before the run. The runner
performed exactly one further 100-step block without changing parameters,
controls or the completion threshold. The resulting frame-128 checkpoint
and event log are hash-bound in [the compact comparison](r1-auto-frame128-summary.json).

| Fy steps | Native-style MAX+MEAN of offline node forces | Threshold | Kinetic energy |
|---:|---:|---:|---:|
| 400 (frame 126) | 22.29295 N | 0.016410 N | 1.5271 J |
| 500 (frame 127) | 22.16746 N | 0.016410 N | 1.0558 J |
| 600 (frame 128) | 21.20547 N | 0.016410 N | 0.6651 J |

The frame-128 maximum node force fell 19.337→18.019 N while its mean rose
2.831→3.186 N. The location of the maximum changed from node 22288 to 22012;
the maximum force-vector change between the saved snapshots is 36.24 N.
The controller sampled mean force 25 times in this block: it first fell from
2.659 to 1.450 N and then climbed to 3.186 N. There was no divergence reset
or stagnation cap. This is continuing dynamics, not an equilibrium plateau.
Frame 128 is still test 3 (Fy); test 4 (My) has not begun and no new 6×6
matrix can be claimed.

## Next gate

Another isolated 100-step block would describe one more point of this
oscillation but could not establish whether the *native* solver follows the
same trajectory. The remaining force gap is roughly 1,292 times the fixed
threshold, and the last three block end values do not justify a convergence
time extrapolation. Prior accelerated stage comparisons establish bit parity
for selected individual full steps, not the complete Fy controller trajectory.

The next informative gate is a **same-state native multistep comparison**:
capture the native R1 Fy start state and controller globals at this operating
point, then compare matched post-step positions, velocities, force buffers,
ramp, damping and adaptive history after a bounded set of steps (at least 1,
4 and one rotation-refresh boundary). A hash/profile gate and exact phase
alignment are required. If these remain equivalent across a bounded block,
resume longer unchanged offline integration with explicit checkpoints and
stop-on-convergence. If they diverge, locate the first differing force stage
or controller update before spending more compute on Fy. Do not loosen the
threshold, alter stiffness/damping, or infer My/6×6 values from this state.

This decision does not assert that native capture is already implemented or
that Fy will converge. The long-run wall-clock cost remains high even with
the verified optional C helpers, so native trajectory parity is the stronger
next measurement than another unpaired endpoint.
