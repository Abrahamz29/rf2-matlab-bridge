# Bounded read-only R1 QSA progress sampler

Prepared 2026-11-30 while the native tTool Fy test and the completed-matrix
recorder were running. **No live process was accessed for this preparation.**
The sampler is `tyres/tools/sample_rf2_qsa_progress.py`. Its process identity
comes from the already completed R1 Fy trajectory `before.json`; that file
binds PID, loaded image base, controller, QSA, EXE/TGM hashes and 69 profile
triples. Source EXE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.

The host rechecks the loaded module path, base and SHA-256, controller vtable,
QSA embedding and vector dimensions. It checks every profile outer triple
before reading any state. Each of at most eight samples reads the 28,980
native 0xb0-byte state records in one bounded 5,100,480-byte
`ReadProcessMemory` call, then computes the maximum and mean Euclidean norm of
the three current force doubles at each record's start. It also records the
test ID, step counter, Run Automated/Run Physics bytes, adaptive-history
globals, the force-read hash and QSA header fields before and after the read.
The full state vector is not written to disk.

No target function is invoked and no target memory is written, hooked or
suspended. Even if before/after headers agree, a read of a running integrator
is **not atomic**: the force array may be partly updated within one step. The
force norm is a diagnostic trend, not an accepted `99f260` completion marker.
Use repeated samples and the epoch-stability flag to distinguish broad trends;
do not use this probe alone to certify convergence or matrix correctness.

Parent invocation after review (one fresh output path, three samples 15 s
apart):

```powershell
$env:PYTHONPATH='tyres/tools'
python tyres/tools/sample_rf2_qsa_progress.py 57124 --identity tyres/output/reconstruction/r1-native-fy-trajectory-20261129/before.json --out tyres/output/reconstruction/r1-live-qsa-progress-20261130.json --samples 3 --interval 15
```

The output includes the raw test/step counters and `max_plus_mean_n` for each
sample. A changed test ID means the native run advanced; a stable test ID
with advancing step counter and force trend means it is still integrating.
If the process has exited, been replaced or its profile changed, the tool
fails closed. The intended result is local and ignored, not a source artifact.
Three synthetic decoder/admission tests and Python syntax checks passed.
