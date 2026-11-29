# Same-return Fy batch progress oracle

Prepared 2026-11-30 from the retained ModMode `0x14099f260.c` and
`0x1409a46b0.c`, the exact R1 Fy `before.json` identity, and the read-only
sample `tyres/output/reconstruction/r1-live-qsa-progress-20261130.json`.
The ModMode executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The first live attempt stopped safely before installing a hook because the
already armed matrix recorder had patched the `99f260` prologue. The second
attempt armed a hook on that already patched function but stopped on the first
return because its RAX return was not 0 or 1; it captured no raw packets.
The revised recorder hooks only `9a46b0`, leaving the matrix recorder's
`99f260` hook untouched. It requires the matrix recorder's exact same-process
`identity.json`, verifies live module path/base/EXE hash, controller/QSA
vtable, the exact existing `99f260` patch and the unpatched `9a46b0` entry.
The read-only observed bytes for PID 57124 are
`e9a30d65ff66908950104889480855` at `99f260` and
`40534883ec30440fb6190f29742420` at `9a46b0`. The callsite bytes at
`9a0b17` are gated against the analysed image. A changed hook or process
fails closed.

The three read-only process samples saw test ID 3 advance from step counter
567629 to 573823, but their before/after headers changed during each 5.1 MB
read. Their apparent MAX+MEAN force values (0.64, 88.75 and 2.67 N) are
non-atomic diagnostics, not native batch-end residuals. A successful result
from this recorder captures at the return of `9a46b0` to the exact
`99f260` callsite `9a0b1c`. The caller passes RCX=QSA, compares the returned
XMM0 percentage against 100, and branches to the incomplete case if it is
less. The hook selects only this stack return address, QSA identity and test
ID 3 while the worker thread is paused. It requires nonaxisymmetric
fixed-pressure automated mode,
exact R1 dimensions/profile, one worker thread and 100-step counter increments.

Up to eight consecutive return epochs are retained, each as a bounded
5.1 MB packet containing the 0x2a0-byte QSA header, the complete 28,980
state-node force vector, total mass and five adaptive-controller globals.
Each raw packet is SHA-256 checked on decode. The host computes the same
MAX+MEAN norm and threshold `(TotalMass+8)*0.001` used by `9a46b0`, then
reports the implied progress percentage. It stops early if the force
criterion is met; this is a criterion observation immediately before the
caller branch, not proof that the caller stored and committed case 3. The result
is **not** a completed matrix: successful case 4 must still finish.

The hook changes timing and requires a separate temporary Frida attachment
while the matrix recorder is already armed. The Python/JavaScript files make
no target-memory writes or target-function calls; `Interceptor.attach`
temporarily patches the `9a46b0` entry trampoline and is removed on completion,
failure or timeout. The source/TGM files, prior PID/base/controller/QSA,
native function prologue, callsite, profile and packet lengths are gated. A
changed process or skipped batch fails closed. The current matrix recorder's
hook is left untouched.

Parent invocation, after reviewing that the native Fy test is still active:

```powershell
python tyres/tools/capture_rf2_qsa_batch_progress.py 57124 --identity tyres/output/reconstruction/r1-native-fy-trajectory-20261129/before.json --matrix-identity tyres/output/reconstruction/r1-native-matrix-first-grid-20261129/identity.json --expected-hook-prologue e9a30d65ff66908950104889480855 --out tyres/output/reconstruction/r1-qsa-fy-batch-progress-v3-20261130 --timeout 180
```

The output directory must be fresh. Re-read the live prologue immediately
before starting; do not reuse the literal example if it changed. Eight
packets require about 41 MB and
normally finish after eight 100-step batches. Interpret their exact return
barrier trends, adaptive history and counter together; a few samples cannot
prove mathematical nonconvergence of a nonlinear iterative solver. If the
test advances before arming, the recorder times out without a completed
observation rather than silently sampling a later test.

Preparation verification: four synthetic decoder/admission tests passed;
`python -m py_compile` and `node --check` passed for the host, hook and bridge.
