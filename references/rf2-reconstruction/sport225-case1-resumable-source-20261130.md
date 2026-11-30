# Sport225 Case 1: bounded resumable source trajectory

Prepared and checked 2026-11-30 from the completed independent Sport225
Case-0 source checkpoint, the one-point TGM and retained local ModMode
decompilation `tyres/output/reconstruction/modmode-runtime/0x14099f260.c`,
`0x1409917e0.c` and `0x1407dc350.c`. The runner is
`tyres/tools/solve_sport_case1_bounded.py`; its data-only, hash-bound
checkpoint format is `tyres/tools/sport_case1_checkpoint.py`. No new native
attachment or tTool run was made.

Case 1 rebuilds fresh TGM geometry and applies the selected X force of
`452.45002889791925 N` at the same one-point grid condition. It carries the
source Case-0 global adaptive history, ramp and damping. The controller's
display counter advances through the Case-0-to-Case-1 transition without a
reset in the inspected path, so the runner carries its value 20. The native
Case-1 return packet confirms the X-force condition and eventual local
48,000/global 68,000 counters. Native **entry** forces were not captured;
`--entry-recomputes 0..3` is therefore an explicit diagnostic input. The
tested choice 2 must not be presented as the native count.

The runner accepts a fresh output report and checkpoint directory for every
bounded invocation. `--resume` reads an earlier checkpoint only after
verifying the source-code hashes, Python runtime, executable/TGM/virgin
snapshot hashes, completed Case-0 report and manifest hashes, entry-recompute
choice, display start, dynamic payload digest, control digest, dimensions and
local/global counters. It preserves Case-1 force/velocity/position and cell
rotation state plus contact and scheduler history. It creates no Patch or
Lookup record from a partial frame. The Case-1 completion test remains the
native 1,000-step block gate.

With diagnostic entry choice 2, an eight-step real source run reaches global
scheduler counter **20,008** and combined stored-force error
`132.91193250426616 N`; it is not converged. The ignored report
`tyres/output/reconstruction/sport225-case1-resumable-8-20261130.json`
has SHA-256 `e7d4241344a96661fffabbb861ec7cdbd4e28b8ee00632bdc1a0addb12267c6c`;
the checkpoint manifest SHA-256 is
`bfea088f01067b80e408f931a3ae0e8e2885e3e022c463b285c2373732bda70c`.
The first four steps reproduce the bounded pilot's final error
`151.14129835673884 N` and scheduler 20,004.

The targeted `test_sport_case1_checkpoint.py` ran eight steps continuously
and as 4+4 split/resume. Decompressed dynamic state and controls matched
bitwise; the final metric/trend matched. Single-byte state/control damage
and a changed entry-recompute provenance were rejected. Python compilation
and `git diff --check` passed.

Example continuation, with **fresh** paths and the same diagnostic choice:

```powershell
python -B tyres/tools/solve_sport_case1_bounded.py --resume tyres/output/reconstruction/sport225-case1-resumable-8-20261130.checkpoint --out tyres/output/reconstruction/sport225-case1-continuation-20261130.json --checkpoint-out tyres/output/reconstruction/sport225-case1-continuation-20261130.checkpoint --entry-recomputes 2 --seconds 300 --max-steps 60000
```

The next discriminating native evidence is a Case-1 call-entry force/contact
packet. Until that fixes the initial recompute count, a 48,000-step source
run under choice 2 is a conditional experiment, not a verified native
trajectory or matrix reconstruction.
